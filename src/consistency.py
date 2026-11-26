"""Character and color-palette consistency checker for generated shots."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path
import struct
import zlib

from src.storyboard import CharacterRef, ShotSpec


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


def inspect_png_metrics(image_path: Path) -> tuple[int, int, tuple[int, int, int]]:
    """Read PNG width, height, and sampled mean RGB without external dependencies."""
    raw = image_path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Unsupported image format (expected PNG): {image_path}")

    pos = 8
    width = 0
    height = 0
    color_type = 2
    idat_chunks: list[bytes] = []

    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        chunk_type = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if chunk_type == b"IHDR":
            width, height, _bit_depth, color_type = struct.unpack(">IIBB", data[:10])
        elif chunk_type == b"IDAT":
            idat_chunks.append(data)
        elif chunk_type == b"IEND":
            break

    if color_type not in (2, 6):
        raise ValueError(f"Unsupported PNG color type {color_type} in {image_path}")

    channels = 3 if color_type == 2 else 4
    decompressed = zlib.decompress(b"".join(idat_chunks))
    stride = 1 + width * channels

    r_sum = g_sum = b_sum = count = 0
    row_step = max(1, height // 16)
    col_step = max(1, width // 16)
    for y in range(0, height, row_step):
        row_start = y * stride + 1
        for x in range(0, width, col_step):
            px = row_start + x * channels
            r_sum += decompressed[px]
            g_sum += decompressed[px + 1]
            b_sum += decompressed[px + 2]
            count += 1

    mean_rgb = (
        round(r_sum / count),
        round(g_sum / count),
        round(b_sum / count),
    )
    return width, height, mean_rgb


def check_shot_consistency(
    image_path: Path,
    shot: ShotSpec,
    characters: dict[str, CharacterRef],
    max_delta: float = 0.45,
) -> PaletteDriftReport:
    """Verify resolution lock and palette drift against character anchors."""
    width, height, mean_rgb = inspect_png_metrics(image_path)
    resolution_ok = (width == shot.width) and (height == shot.height)
    dominant_hex = f"#{mean_rgb[0]:02X}{mean_rgb[1]:02X}{mean_rgb[2]:02X}"
    warnings: list[str] = []

    if not resolution_ok:
        warnings.append(
            f"Resolution mismatch: expected {shot.width}x{shot.height}, got {width}x{height}"
        )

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

    worst_delta = max(deltas) if deltas else 0.0
    passed = resolution_ok and (worst_delta <= max_delta)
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
    )
