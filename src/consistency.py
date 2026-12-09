"""Character and color-palette consistency checker for generated shots.

Pixels are decoded for real: ffmpeg scales the frame to a small RGB thumbnail
when it is installed, and a pure-Python PNG decoder (with the per-row
Sub/Up/Average/Paeth filters undone) is the fallback. Sampling raw IDAT bytes
would read filter-encoded noise on any real FLUX PNG.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import shutil
import struct
import subprocess
from typing import Optional
import zlib

from src.storyboard import CharacterRef, ShotSpec


THUMB_SIZE = 16
# Frames within this relative aspect error of the target pass the resolution gate.
ASPECT_TOLERANCE = 0.06
# Frames smaller than this fraction of the target on either edge fail (no 2x upscales).
MIN_SCALE = 0.6
# Default cut-off for the colour-layout distance to the anchor frame.
DEFAULT_MAX_ANCHOR_DRIFT = 0.35



@dataclass(frozen=True)
class PaletteDriftReport:
    """Consistency verification result for a single generated shot frame."""

    shot_id: str
    width: int
    height: int
    resolution_ok: bool
    mean_rgb: tuple[int, int, int]
    dominant_hex: str
    max_palette_delta: float
    passed: bool
    warnings: list[str] = field(default_factory=list)
    anchor_drift: Optional[float] = None
    upscale_factor: float = 1.0

    def to_dict(self) -> dict[str, object]:
        return {
            "shot_id": self.shot_id,
            "width": self.width,
            "height": self.height,
            "resolution_ok": self.resolution_ok,
            "upscale_factor": self.upscale_factor,
            "mean_rgb": list(self.mean_rgb),
            "dominant_hex": self.dominant_hex,
            "max_palette_delta": self.max_palette_delta,
            "anchor_drift": self.anchor_drift,
            "passed": self.passed,
            "warnings": list(self.warnings),
        }


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (
        int(cleaned[0:2], 16),
        int(cleaned[2:4], 16),
        int(cleaned[4:6], 16),
    )


def _rgb_distance_norm(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    """Normalized Euclidean RGB distance in [0.0, 1.0]."""
    max_dist = math.sqrt(3 * (255**2))
    dist = math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)
    return round(dist / max_dist, 4)


# --------------------------------------------------------------------- headers


_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}


def _ffprobe_video_dimensions(media_path: Path) -> Optional[tuple[int, int]]:
    """Probe the primary video stream dimensions via ffprobe (for flux-3-video MP4 clips)."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=s=x:p=0",
                str(media_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    for line in proc.stdout.splitlines():
        parts = line.strip().lower().split("x")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            w, h = int(parts[0]), int(parts[1])
            if w > 0 and h > 0:
                return w, h
    return None


def image_dimensions(image_path: Path) -> tuple[int, int]:
    """Width and height from PNG IHDR, JPEG SOF header, or ffprobe for MP4 video clips."""
    raw = image_path.read_bytes()
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", raw[16:24])
        return int(width), int(height)
    if raw[:3] == b"\xff\xd8\xff":
        pos = 2
        while pos + 9 < len(raw):
            if raw[pos] != 0xFF:
                pos += 1
                continue
            marker = raw[pos + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                pos += 2
                continue
            length = struct.unpack(">H", raw[pos + 2 : pos + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", raw[pos + 5 : pos + 9])
                return int(width), int(height)
            pos += 2 + length
        raise ValueError(f"JPEG has no SOF header: {image_path}")
    if (len(raw) >= 8 and raw[4:8] == b"ftyp") or image_path.suffix.lower() in _VIDEO_EXTS:
        probed = _ffprobe_video_dimensions(image_path)
        if probed is not None:
            return probed
    raise ValueError(f"Unsupported image format (expected PNG, JPEG, or decodable video): {image_path}")


# --------------------------------------------------------------------- decode


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png_rgb(image_path: Path) -> tuple[int, int, list[list[tuple[int, int, int]]]]:
    """Pure-Python PNG decoder: 8-bit gray/RGB/palette/gray-alpha/RGBA, filters undone."""
    raw = image_path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Unsupported image format (expected PNG): {image_path}")
    pos = 8
    width = height = 0
    bit_depth = 8
    color_type = 2
    interlace = 0
    palette: list[tuple[int, int, int]] = []
    idat: list[bytes] = []
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        chunk_type = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, _c, _f, interlace = struct.unpack(
                ">IIBBBBB", data[:13]
            )
        elif chunk_type == b"PLTE":
            palette = [tuple(data[i : i + 3]) for i in range(0, len(data), 3)]  # type: ignore[misc]
        elif chunk_type == b"IDAT":
            idat.append(data)
        elif chunk_type == b"IEND":
            break
    if bit_depth != 8 or interlace:
        raise ValueError(
            f"PNG bit depth {bit_depth} / interlace {interlace} needs ffmpeg to decode: {image_path}"
        )
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None:
        raise ValueError(f"Unsupported PNG color type {color_type} in {image_path}")
    if color_type == 3 and not palette:
        raise ValueError(f"Palette PNG without PLTE chunk: {image_path}")

    stream = zlib.decompress(b"".join(idat))
    stride = width * channels
    bpp = channels
    previous = bytearray(stride)
    rows: list[list[tuple[int, int, int]]] = []
    offset = 0
    for _y in range(height):
        filter_type = stream[offset]
        line = bytearray(stream[offset + 1 : offset + 1 + stride])
        offset += 1 + stride
        if filter_type == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                line[i] = (line[i] + previous[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                up_left = previous[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, previous[i], up_left)) & 0xFF
        elif filter_type != 0:
            raise ValueError(f"Bad PNG filter type {filter_type} in {image_path}")
        previous = line
        if color_type == 2 or color_type == 6:
            row = [(line[i], line[i + 1], line[i + 2]) for i in range(0, stride, channels)]
        elif color_type == 3:
            row = [palette[index] for index in line]
        else:  # grayscale with or without alpha
            row = [(line[i], line[i], line[i]) for i in range(0, stride, channels)]
        rows.append(row)
    return width, height, rows


def _thumbnail_from_rows(
    rows: list[list[tuple[int, int, int]]], width: int, height: int, size: int
) -> list[tuple[int, int, int]]:
    """Box-average decoded rows into a size x size grid of RGB cells (row-major)."""
    cells: list[tuple[int, int, int]] = []
    for gy in range(size):
        y0 = gy * height // size
        y1 = max(y0 + 1, (gy + 1) * height // size)
        for gx in range(size):
            x0 = gx * width // size
            x1 = max(x0 + 1, (gx + 1) * width // size)
            r = g = b = n = 0
            for y in range(y0, min(y1, height)):
                row = rows[y]
                for x in range(x0, min(x1, width)):
                    pr, pg, pb = row[x]
                    r += pr
                    g += pg
                    b += pb
                    n += 1
            n = max(1, n)
            cells.append((round(r / n), round(g / n), round(b / n)))
    return cells


def _ffmpeg_thumbnail(image_path: Path, size: int) -> Optional[list[tuple[int, int, int]]]:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return None
    try:
        proc = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-i",
                str(image_path),
                "-frames:v",
                "1",
                "-vf",
                f"scale={size}:{size}:flags=area",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-",
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    data = proc.stdout
    if proc.returncode != 0 or len(data) != size * size * 3:
        return None
    return [(data[i], data[i + 1], data[i + 2]) for i in range(0, len(data), 3)]


def decode_thumbnail(image_path: Path, size: int = THUMB_SIZE) -> list[tuple[int, int, int]]:
    """size x size RGB thumbnail of real decoded pixels (ffmpeg, else pure-Python PNG)."""
    cells = _ffmpeg_thumbnail(image_path, size)
    if cells is not None:
        return cells
    width, height, rows = decode_png_rgb(image_path)
    return _thumbnail_from_rows(rows, width, height, size)


def inspect_png_metrics(image_path: Path) -> tuple[int, int, tuple[int, int, int]]:
    """Width, height and mean RGB of decoded pixels. Accepts PNG and JPEG."""
    width, height = image_dimensions(image_path)
    cells = decode_thumbnail(image_path)
    count = len(cells)
    mean_rgb = (
        round(sum(c[0] for c in cells) / count),
        round(sum(c[1] for c in cells) / count),
        round(sum(c[2] for c in cells) / count),
    )
    return width, height, mean_rgb


def anchor_drift(anchor_path: Path, image_path: Path, grid: int = 4) -> float:
    """Colour-layout distance between a shot and the anchor frame, in [0, 1].

    Both frames are reduced to a grid x grid map of mean colours and compared
    cell by cell. It is a cheap continuity proxy (costume, palette, light key),
    not face identity.
    """
    a = decode_thumbnail(anchor_path, grid)
    b = decode_thumbnail(image_path, grid)
    total = sum(_rgb_distance_norm(x, y) for x, y in zip(a, b))
    return round(total / len(a), 4)


# --------------------------------------------------------------------- check


def resolution_gate(width: int, height: int, target_w: int, target_h: int) -> tuple[bool, float, str]:
    """Aspect within ASPECT_TOLERANCE and at least MIN_SCALE of the target on both edges.

    The assembler scales and pads every frame to the target, so FLUX.2 at
    1920x1088 or Kontext at about 1 MP both pass. Returns (ok, upscale, reason).
    """
    if width <= 0 or height <= 0:
        return False, 0.0, f"invalid frame size {width}x{height}"
    target_aspect = target_w / target_h
    aspect_err = abs((width / height) - target_aspect) / target_aspect
    scale = min(width / target_w, height / target_h)
    upscale = round(1.0 / scale, 4) if scale > 0 else 0.0
    if aspect_err > ASPECT_TOLERANCE:
        return False, upscale, (
            f"Resolution mismatch: expected aspect of {target_w}x{target_h}, got {width}x{height} "
            f"({aspect_err:.1%} off)"
        )
    if scale < MIN_SCALE:
        return False, upscale, (
            f"Resolution mismatch: expected {target_w}x{target_h}, got {width}x{height} "
            f"(needs {upscale:.2f}x upscale)"
        )
    return True, upscale, ""


def check_shot_consistency(
    image_path: Path,
    shot: ShotSpec,
    characters: dict[str, CharacterRef],
    max_delta: float = 0.45,
    anchor_image_path: Optional[Path] = None,
    max_anchor_drift: float = DEFAULT_MAX_ANCHOR_DRIFT,
) -> PaletteDriftReport:
    """Verify the resolution gate, palette drift, and (optionally) drift from the anchor frame."""
    width, height, mean_rgb = inspect_png_metrics(image_path)
    resolution_ok, upscale, reason = resolution_gate(width, height, shot.width, shot.height)
    dominant_hex = f"#{mean_rgb[0]:02X}{mean_rgb[1]:02X}{mean_rgb[2]:02X}"
    warnings: list[str] = []

    if not resolution_ok:
        warnings.append(reason)

    deltas: list[float] = []
    for ref_name in shot.character_refs:
        char = characters.get(ref_name)
        if not char or not char.anchor_hex_palette:
            continue
        best_char_delta = min(
            _rgb_distance_norm(mean_rgb, _hex_to_rgb(hex_c))
            for hex_c in char.anchor_hex_palette
        )
        deltas.append(best_char_delta)
        if best_char_delta > max_delta:
            warnings.append(
                f"Character '{ref_name}' palette drift {best_char_delta:.3f} > {max_delta:.3f}"
            )

    drift: Optional[float] = None
    if anchor_image_path is not None and Path(anchor_image_path) != Path(image_path):
        drift = anchor_drift(Path(anchor_image_path), Path(image_path))
        if drift > max_anchor_drift:
            warnings.append(f"Anchor drift {drift:.3f} > {max_anchor_drift:.3f}")

    worst_delta = max(deltas) if deltas else 0.0
    passed = (
        resolution_ok
        and (worst_delta <= max_delta)
        and (drift is None or drift <= max_anchor_drift)
    )
    return PaletteDriftReport(
        shot_id=shot.shot_id,
        width=width,
        height=height,
        resolution_ok=resolution_ok,
        mean_rgb=mean_rgb,
        dominant_hex=dominant_hex,
        max_palette_delta=worst_delta,
        passed=passed,
        warnings=warnings,
        anchor_drift=drift,
        upscale_factor=upscale,
    )
