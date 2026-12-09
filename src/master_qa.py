"""Broadcast mastering auditor and storyboard contact-sheet generator for FLUX: In Production."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
from typing import Any, Callable
import zlib

from src.bfl_client import _png_chunk


LUFS_SUMMARY_RE = re.compile(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS")


@dataclass(frozen=True)
class BroadcastSpec:
    """Target broadcast and cinema delivery invariants."""

    expected_width: int = 1920
    expected_height: int = 1080
    expected_fps: float = 24.0
    fps_tolerance: float = 0.05
    min_duration_sec: float = 1.0
    max_duration_sec: float = 120.0
    target_lufs: float = -14.2
    lufs_tolerance: float = 1.0


@dataclass(frozen=True)
class MP4ProbeResult:
    """Measured technical metadata from an assembled MP4 master."""

    width: int
    height: int
    fps: float
    duration_sec: float
    integrated_lufs: float | None
    video_codec: str
    audio_codec: str | None
    probe_backend: str


@dataclass(frozen=True)
class MasterQAReport:
    """Full broadcast QA and shot-continuity audit report."""

    mp4_path: str
    passed: bool
    resolution_ok: bool
    fps_ok: bool
    duration_ok: bool
    lufs_ok: bool
    probe: MP4ProbeResult
    checks: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    contact_sheet_path: str | None = None
    shots_summary: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a JSON-compatible dictionary."""
        return {
            "mp4_path": self.mp4_path,
            "passed": self.passed,
            "resolution_ok": self.resolution_ok,
            "fps_ok": self.fps_ok,
            "duration_ok": self.duration_ok,
            "lufs_ok": self.lufs_ok,
            "probe": asdict(self.probe),
            "checks": self.checks,
            "warnings": self.warnings,
            "contact_sheet_path": self.contact_sheet_path,
            "shots_summary": self.shots_summary,
        }


def _parse_fps(rate_str: str) -> float:
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        den = float(den_s)
        if den == 0:
            return 0.0
        return round(float(num_s) / den, 4)
    return round(float(rate_str), 4)


def parse_ebur128_lufs(stderr_text: str) -> float | None:
    """Extract integrated LUFS from ffmpeg ebur128 filter output."""
    matches = LUFS_SUMMARY_RE.findall(stderr_text)
    if not matches:
        return None
    return float(matches[-1])


def probe_mp4(mp4_path: Path) -> MP4ProbeResult:
    """Inspect MP4 stream geometry, frame rate, duration, and EBU R128 loudness via ffprobe/ffmpeg."""
    if not mp4_path.exists():
        raise FileNotFoundError(f"MP4 file not found: {mp4_path}")
    if shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None:
        raise RuntimeError("ffprobe and ffmpeg must be installed in PATH to probe MP4 masters.")

    ffprobe_cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(mp4_path),
    ]
    probe_proc = subprocess.run(ffprobe_cmd, check=True, capture_output=True, text=True)
    info = json.loads(probe_proc.stdout)
    streams = info.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video_stream is None:
        raise RuntimeError(f"No video stream found in {mp4_path}")

    width = int(video_stream["width"])
    height = int(video_stream["height"])
    fps = _parse_fps(str(video_stream.get("r_frame_rate") or video_stream.get("avg_frame_rate") or "0"))
    duration_raw = video_stream.get("duration") or info.get("format", {}).get("duration") or 0.0
    duration_sec = round(float(duration_raw), 3)
    video_codec = str(video_stream.get("codec_name", "unknown"))
    audio_codec = str(audio_stream.get("codec_name")) if audio_stream else None

    integrated_lufs: float | None = None
    if audio_stream is not None:
        ebur_cmd = [
            "ffmpeg",
            "-nostats",
            "-i",
            str(mp4_path),
            "-af",
            "ebur128",
            "-f",
            "null",
            "-",
        ]
        ebur_proc = subprocess.run(ebur_cmd, check=False, capture_output=True, text=True)
        integrated_lufs = parse_ebur128_lufs(ebur_proc.stderr)

    return MP4ProbeResult(
        width=width,
        height=height,
        fps=fps,
        duration_sec=duration_sec,
        integrated_lufs=integrated_lufs,
        video_codec=video_codec,
        audio_codec=audio_codec,
        probe_backend="ffprobe+ffmpeg_ebur128",
    )


def _read_unfiltered_rgb_png(path: Path) -> tuple[int, int, bytes]:
    raw = path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a PNG file: {path}")
    pos = 8
    width = height = 0
    color_type = 2
    idat: list[bytes] = []
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        data = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, _bd, color_type = struct.unpack(">IIBB", data[:10])
        elif ctype == b"IDAT":
            idat.append(data)
        elif ctype == b"IEND":
            break
    if color_type != 2:
        raise ValueError(f"Pure-Python contact sheet supports RGB PNGs, got color_type={color_type}")
    decompressed = zlib.decompress(b"".join(idat))
    stride = 1 + width * 3
    rgb_rows = bytearray()
    for y in range(height):
        row_start = y * stride
        if decompressed[row_start] != 0:
            raise ValueError("Non-zero PNG filter requires ffmpeg backend")
        rgb_rows.extend(decompressed[row_start + 1 : row_start + stride])
    return width, height, bytes(rgb_rows)


def generate_contact_sheet(
    frame_paths: list[Path],
    out_path: Path,
    columns: int = 3,
    thumb_width: int = 320,
    thumb_height: int = 180,
) -> Path:
    """Generate a PNG storyboard contact sheet from ordered shot frames."""
    if not frame_paths:
        raise ValueError("frame_paths must not be empty")
    for p in frame_paths:
        if not p.exists():
            raise FileNotFoundError(f"Frame not found for contact sheet: {p}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = max(1, min(columns, len(frame_paths)))
    rows = math.ceil(len(frame_paths) / cols)

    try:
        decoded = [_read_unfiltered_rgb_png(p) for p in frame_paths]
        pad = 8
        sheet_w = cols * thumb_width + (cols + 1) * pad
        sheet_h = rows * thumb_height + (rows + 1) * pad
        canvas = bytearray([17, 20, 27] * (sheet_w * sheet_h))

        for idx, (src_w, src_h, src_rgb) in enumerate(decoded):
            grid_r = idx // cols
            grid_c = idx % cols
            origin_x = pad + grid_c * (thumb_width + pad)
            origin_y = pad + grid_r * (thumb_height + pad)
            for ty in range(thumb_height):
                sy = min(src_h - 1, (ty * src_h) // thumb_height)
                dst_row = (origin_y + ty) * sheet_w
                src_row = sy * src_w
                for tx in range(thumb_width):
                    sx = min(src_w - 1, (tx * src_w) // thumb_width)
                    s_off = (src_row + sx) * 3
                    d_off = (dst_row + origin_x + tx) * 3
                    canvas[d_off : d_off + 3] = src_rgb[s_off : s_off + 3]

        row_stride = thumb_width  # unused; write full rows with filter byte 0
        _ = row_stride
        raw_png_rows = bytearray()
        for y in range(sheet_h):
            raw_png_rows.append(0)
            start = y * sheet_w * 3
            raw_png_rows.extend(canvas[start : start + sheet_w * 3])

        ihdr = struct.pack(">IIBBBBB", sheet_w, sheet_h, 8, 2, 0, 0, 0)
        png_bytes = (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw_png_rows), level=6))
            + _png_chunk(b"IEND", b"")
        )
        out_path.write_bytes(png_bytes)
        return out_path
    except ValueError:
        if shutil.which("ffmpeg") is None:
            raise
        cmd: list[str] = ["ffmpeg", "-y"]
        for p in frame_paths:
            cmd.extend(["-i", str(p)])
        if len(frame_paths) == 1:
            filter_complex = (
                f"[0:v]trim=end_frame=1,setpts=PTS-STARTPTS,"
                f"scale={thumb_width}:{thumb_height}:force_original_aspect_ratio=decrease,"
                f"pad={thumb_width}:{thumb_height}:(ow-iw)/2:(oh-ih)/2:color=#11141B,setsar=1[sheet]"
            )
        else:
            inputs = "".join(
                f"[{i}:v]trim=end_frame=1,setpts=PTS-STARTPTS,"
                f"scale={thumb_width}:{thumb_height}:force_original_aspect_ratio=decrease,"
                f"pad={thumb_width}:{thumb_height}:(ow-iw)/2:(oh-ih)/2:color=#11141B,setsar=1[t{i}];"
                for i in range(len(frame_paths))
            )
            t_refs = "".join(f"[t{i}]" for i in range(len(frame_paths)))
            filter_complex = f"{inputs}{t_refs}xstack=inputs={len(frame_paths)}:layout="
            layouts = [
                f"{(i % cols) * (thumb_width + 8)}_{(i // cols) * (thumb_height + 8)}"
                for i in range(len(frame_paths))
            ]
            filter_complex += "|".join(layouts) + ":fill=#11141B[sheet]"
        cmd.extend(["-filter_complex", filter_complex, "-map", "[sheet]", "-frames:v", "1", str(out_path)])
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        return out_path


def audit_master(
    mp4_path: Path,
    spec: BroadcastSpec | None = None,
    manifest_path: Path | None = None,
    report_out_path: Path | None = None,
    contact_sheet_out_path: Path | None = None,
    probe_fn: Callable[[Path], MP4ProbeResult] | None = None,
) -> MasterQAReport:
    """Validate an MP4 master against broadcast invariants and write a QA report JSON."""
    target = spec or BroadcastSpec()
    probe = (probe_fn or probe_mp4)(mp4_path)

    resolution_ok = (
        probe.width == target.expected_width and probe.height == target.expected_height
    )
    fps_ok = abs(probe.fps - target.expected_fps) <= target.fps_tolerance
    duration_ok = target.min_duration_sec <= probe.duration_sec <= target.max_duration_sec
    lufs_ok = (
        probe.integrated_lufs is not None
        and abs(probe.integrated_lufs - target.target_lufs) <= target.lufs_tolerance
    )

    warnings: list[str] = []
    if not resolution_ok:
        warnings.append(
            f"Resolution {probe.width}x{probe.height} != expected "
            f"{target.expected_width}x{target.expected_height}"
        )
    if not fps_ok:
        warnings.append(
            f"Frame rate {probe.fps} fps outside {target.expected_fps} +/- {target.fps_tolerance}"
        )
    if not duration_ok:
        warnings.append(
            f"Duration {probe.duration_sec}s outside [{target.min_duration_sec}, {target.max_duration_sec}]s"
        )
    if not lufs_ok:
        warnings.append(
            f"Loudness {probe.integrated_lufs} LUFS outside "
            f"{target.target_lufs} +/- {target.lufs_tolerance} LUFS"
        )

    checks = [
        {
            "name": "resolution_1080p",
            "passed": resolution_ok,
            "actual": f"{probe.width}x{probe.height}",
            "expected": f"{target.expected_width}x{target.expected_height}",
        },
        {
            "name": "framerate_24fps",
            "passed": fps_ok,
            "actual": probe.fps,
            "expected": f"{target.expected_fps} +/- {target.fps_tolerance}",
        },
        {
            "name": "duration_bounds",
            "passed": duration_ok,
            "actual": probe.duration_sec,
            "expected": f"[{target.min_duration_sec}, {target.max_duration_sec}]",
        },
        {
            "name": "audio_loudness_lufs",
            "passed": lufs_ok,
            "actual": probe.integrated_lufs,
            "expected": f"{target.target_lufs} +/- {target.lufs_tolerance}",
        },
    ]

    shots_summary: list[dict[str, Any]] = []
    frame_paths: list[Path] = []
    if manifest_path is not None and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for shot in manifest.get("shots", []):
            shots_summary.append(
                {
                    "shot_id": shot.get("shot_id"),
                    "flux_model": shot.get("flux_model"),
                    "seed": shot.get("seed"),
                    "duration_sec": shot.get("duration_sec"),
                    "consistency_passed": shot.get("consistency", {}).get("passed"),
                    "dominant_hex": shot.get("consistency", {}).get("dominant_hex"),
                }
            )
            artifact = shot.get("artifact_path")
            if artifact:
                p = Path(artifact)
                if not p.is_absolute():
                    candidate = manifest_path.parent.parent.parent / p
                    if candidate.exists():
                        p = candidate
                if p.exists():
                    frame_paths.append(p)

    contact_sheet_written: str | None = None
    if contact_sheet_out_path is not None and frame_paths:
        sheet = generate_contact_sheet(frame_paths, contact_sheet_out_path)
        contact_sheet_written = str(sheet)

    passed = resolution_ok and fps_ok and duration_ok and lufs_ok
    report = MasterQAReport(
        mp4_path=str(mp4_path),
        passed=passed,
        resolution_ok=resolution_ok,
        fps_ok=fps_ok,
        duration_ok=duration_ok,
        lufs_ok=lufs_ok,
        probe=probe,
        checks=checks,
        warnings=warnings,
        contact_sheet_path=contact_sheet_written,
        shots_summary=shots_summary,
    )

    if report_out_path is not None:
        report_out_path.parent.mkdir(parents=True, exist_ok=True)
        report_out_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")

    return report
