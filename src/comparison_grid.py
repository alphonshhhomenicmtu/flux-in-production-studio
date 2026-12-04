"""Deterministic pure-Python PNG comparison grid exporter for Hell-vs-Heaven shot pairs.

Renders side-by-side Baseline (Hell) vs. Compiled (Heaven) tiles alongside anchor
palette hex swatches, CIEDE2000 color error, Gaussian Structural SSIM, per-shot
USD cost, and PASS/FAIL badges with zero third-party image dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import shutil
import struct
import subprocess
from typing import Any, Sequence
import zlib

from src.bfl_client import _png_chunk, redact_secrets, sha256_hex, usd_to_micro_usd
from src.consistency import decode_png_rgb
from src.evaluator import (
    MAX_PALETTE_DE2000,
    hex_to_rgb,
    image_structural_ssim,
    min_palette_distance,
)


# Compact 5x7 bitmap glyphs (each row is a 5-bit bitmask, MSB on left).
_FONT_5X7: dict[str, tuple[int, ...]] = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1E),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F),
    "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x10, 0x1E, 0x01, 0x01, 0x1E),
    "6": (0x0E, 0x10, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x01, 0x0E),
    ":": (0x00, 0x04, 0x04, 0x00, 0x04, 0x04, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    "+": (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00),
    "/": (0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10),
    "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F),
    "|": (0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "$": (0x04, 0x0F, 0x14, 0x0E, 0x05, 0x1E, 0x04),
    "#": (0x0A, 0x0A, 0x1F, 0x0A, 0x1F, 0x0A, 0x0A),
    "%": (0x19, 0x1A, 0x02, 0x04, 0x08, 0x0B, 0x13),
}


@dataclass(frozen=True)
class ComparisonShot:
    """Single Hell (baseline) vs. Heaven (compiled) image pair for grid export."""

    shot_id: str
    scene_title: str
    baseline_path: Path
    candidate_path: Path
    anchor_hex_palette: tuple[str, ...]
    cost_usd: float = 0.0
    max_delta_e: float = MAX_PALETTE_DE2000
    min_ssim: float = 0.70

    def __post_init__(self) -> None:
        if not isinstance(self.shot_id, str) or not self.shot_id.strip():
            raise ValueError("shot_id must be a non-empty string")
        if not self.anchor_hex_palette:
            raise ValueError(f"shot '{self.shot_id}' requires at least one anchor hex color")
        for hex_c in self.anchor_hex_palette:
            hex_to_rgb(hex_c)
        usd_to_micro_usd(self.cost_usd)
        if (
            isinstance(self.max_delta_e, bool)
            or not isinstance(self.max_delta_e, (int, float))
            or not math.isfinite(self.max_delta_e)
            or self.max_delta_e <= 0.0
        ):
            raise ValueError(f"max_delta_e must be finite and > 0, got {self.max_delta_e!r}")
        if (
            isinstance(self.min_ssim, bool)
            or not isinstance(self.min_ssim, (int, float))
            or not math.isfinite(self.min_ssim)
            or not (-1.0 <= self.min_ssim <= 1.0)
        ):
            raise ValueError(f"min_ssim must be finite in [-1.0, 1.0], got {self.min_ssim!r}")


def safe_output_path(base_dir: Path, relative_name: str) -> Path:
    """Resolve an output path strictly within base_dir, rejecting traversal or null bytes."""
    if not isinstance(relative_name, str) or not relative_name.strip():
        raise ValueError("relative_name must be a non-empty string")
    if "\x00" in relative_name:
        raise ValueError("Null byte not allowed in output path")
    candidate = Path(relative_name)
    if candidate.is_absolute():
        raise ValueError(f"Absolute output paths are disallowed: {relative_name!r}")
    base_resolved = base_dir.resolve()
    target_resolved = (base_resolved / candidate).resolve()
    if base_resolved != target_resolved and base_resolved not in target_resolved.parents:
        raise ValueError(f"Path traversal detected: {relative_name!r}")
    return target_resolved


def _decode_scaled_tile(image_path: Path, tile_w: int, tile_h: int) -> bytes:
    """Decode PNG or JPEG to tightly packed RGB bytes of exact size tile_w x tile_h."""
    if not image_path.is_file():
        raise FileNotFoundError(f"Image not found: {image_path}")
    raw_head = image_path.read_bytes()[:8]
    if raw_head == b"\x89PNG\r\n\x1a\n":
        try:
            src_w, src_h, rows = decode_png_rgb(image_path)
            out = bytearray(tile_w * tile_h * 3)
            pos = 0
            for ty in range(tile_h):
                sy = min(src_h - 1, (ty * src_h) // tile_h)
                src_row = rows[sy]
                for tx in range(tile_w):
                    sx = min(src_w - 1, (tx * src_w) // tile_w)
                    r, g, b = src_row[sx]
                    out[pos] = r
                    out[pos + 1] = g
                    out[pos + 2] = b
                    pos += 3
            return bytes(out)
        except ValueError:
            pass
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise ValueError(f"Cannot decode {image_path} without ffmpeg")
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
            f"scale={tile_w}:{tile_h}:flags=area",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        timeout=60,
        check=True,
    )
    expected = tile_w * tile_h * 3
    if len(proc.stdout) != expected:
        raise ValueError(f"Decoded frame size mismatch for {image_path}")
    return proc.stdout


class _Canvas:
    """Simple RGB pixel canvas written out as an uncompressed-filter PNG."""

    def __init__(self, width: int, height: int, bg: tuple[int, int, int]) -> None:
        self.width = width
        self.height = height
        self.buf = bytearray(bytes(bg) * (width * height))

    def fill_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int]) -> None:
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        row_bytes = bytes(color) * (x1 - x0)
        for py in range(y0, y1):
            start = (py * self.width + x0) * 3
            self.buf[start : start + len(row_bytes)] = row_bytes

    def stroke_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int]) -> None:
        self.fill_rect(x, y, w, 1, color)
        self.fill_rect(x, y + h - 1, w, 1, color)
        self.fill_rect(x, y, 1, h, color)
        self.fill_rect(x + w - 1, y, 1, h, color)

    def blit_rgb(self, x: int, y: int, w: int, h: int, rgb_bytes: bytes) -> None:
        stride = w * 3
        for ry in range(h):
            py = y + ry
            if py < 0 or py >= self.height:
                continue
            src_start = ry * stride
            dst_start = (py * self.width + x) * 3
            self.buf[dst_start : dst_start + stride] = rgb_bytes[src_start : src_start + stride]

    def draw_text(self, x: int, y: int, text: str, color: tuple[int, int, int], scale: int = 1) -> None:
        cursor_x = x
        for ch in text.upper():
            glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
            for row_idx, bits in enumerate(glyph):
                for col_idx in range(5):
                    if bits & (1 << (4 - col_idx)):
                        self.fill_rect(
                            cursor_x + col_idx * scale,
                            y + row_idx * scale,
                            scale,
                            scale,
                            color,
                        )
            cursor_x += 6 * scale

    def encode_png(self) -> bytes:
        row_len = self.width * 3
        raw = bytearray()
        for y in range(self.height):
            raw.append(0)
            start = y * row_len
            raw.extend(self.buf[start : start + row_len])
        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=6))
            + _png_chunk(b"IEND", b"")
        )


def render_comparison_grid(
    shots: Sequence[ComparisonShot],
    output_path: Path,
    *,
    title: str = "FLUXSPEC STUDIO: HELL VS HEAVEN COMPARISON GRID",
    tile_size: tuple[int, int] = (256, 144),
    ssim_size: int = 32,
) -> dict[str, Any]:
    """Render a deterministic Hell-vs-Heaven visual comparison PNG and return a summary dict."""
    if not shots:
        raise ValueError("shots must contain at least one ComparisonShot")
    tile_w, tile_h = tile_size
    if (
        isinstance(tile_w, bool)
        or isinstance(tile_h, bool)
        or not isinstance(tile_w, int)
        or not isinstance(tile_h, int)
        or tile_w < 16
        or tile_h < 16
    ):
        raise ValueError(f"tile_size dimensions must be integers >= 16, got {tile_size!r}")

    palette_unique: list[str] = []
    for shot in shots:
        for hex_c in shot.anchor_hex_palette:
            upper = hex_c.upper()
            if upper not in palette_unique:
                palette_unique.append(upper)

    margin = 20
    header_h = 72
    row_h = tile_h + 40
    metrics_w = 240
    canvas_w = margin * 4 + tile_w * 2 + metrics_w
    canvas_h = header_h + len(shots) * row_h + margin

    canvas = _Canvas(canvas_w, canvas_h, (15, 23, 42))
    canvas.draw_text(margin, 14, title[:70], (248, 250, 252), scale=2)
    canvas.draw_text(margin, 42, "ANCHOR PALETTE:", (148, 163, 184), scale=1)

    swatch_x = margin + 98
    for hex_c in palette_unique[:6]:
        rgb = hex_to_rgb(hex_c)
        canvas.fill_rect(swatch_x, 38, 22, 16, rgb)
        canvas.stroke_rect(swatch_x, 38, 22, 16, (226, 232, 240))
        canvas.draw_text(swatch_x + 28, 42, hex_c, (226, 232, 240), scale=1)
        swatch_x += 84

    rows_summary: list[dict[str, Any]] = []
    for idx, shot in enumerate(shots):
        y_top = header_h + idx * row_h
        x_base = margin
        x_cand = margin * 2 + tile_w
        x_meta = margin * 3 + tile_w * 2

        base_tile = _decode_scaled_tile(shot.baseline_path, tile_w, tile_h)
        cand_tile = _decode_scaled_tile(shot.candidate_path, tile_w, tile_h)

        primary_hex = shot.anchor_hex_palette[0].upper()
        base_de = round(min_palette_distance(shot.baseline_path, primary_hex), 2)
        cand_de = round(min_palette_distance(shot.candidate_path, primary_hex), 2)
        de_gain = round(base_de - cand_de, 2)
        ssim_val = round(image_structural_ssim(shot.baseline_path, shot.candidate_path, size=ssim_size), 4)
        passed = bool(cand_de <= shot.max_delta_e and ssim_val >= shot.min_ssim)

        canvas.draw_text(x_base, y_top + 4, f"{shot.shot_id} | HELL BASELINE", (248, 113, 113), scale=1)
        canvas.draw_text(x_cand, y_top + 4, f"{shot.shot_id} | HEAVEN COMPILED", (56, 189, 248), scale=1)
        canvas.blit_rgb(x_base, y_top + 18, tile_w, tile_h, base_tile)
        canvas.blit_rgb(x_cand, y_top + 18, tile_w, tile_h, cand_tile)
        canvas.stroke_rect(x_base, y_top + 18, tile_w, tile_h, (71, 85, 105))
        canvas.stroke_rect(x_cand, y_top + 18, tile_w, tile_h, (56, 189, 248))

        badge_bg = (34, 197, 94) if passed else (239, 68, 68)
        badge_label = "PASS" if passed else "FAIL"
        canvas.fill_rect(x_meta, y_top + 18, 68, 22, badge_bg)
        canvas.draw_text(x_meta + 10, y_top + 22, badge_label, (15, 23, 42), scale=2)

        metric_lines = [
            f"SHOT:   {shot.shot_id}",
            f"ANCHOR: {primary_hex}",
            f"COST:   ${shot.cost_usd:.3f}",
            f"HELL:   DE00 {base_de:.2f}",
            f"HEAVEN: DE00 {cand_de:.2f}",
            f"GAIN:   {de_gain:+.2f}",
            f"SSIM:   {ssim_val:.4f}",
        ]
        line_y = y_top + 50
        for line in metric_lines:
            canvas.draw_text(x_meta, line_y, line, (226, 232, 240), scale=1)
            line_y += 16

        rows_summary.append(
            {
                "shot_id": shot.shot_id,
                "scene_title": shot.scene_title,
                "primary_anchor_hex": primary_hex,
                "cost_usd": round(shot.cost_usd, 6),
                "cost_micro_usd": usd_to_micro_usd(shot.cost_usd),
                "baseline_de2000": base_de,
                "candidate_de2000": cand_de,
                "delta_e_improvement": de_gain,
                "structural_ssim": ssim_val,
                "max_delta_e": shot.max_delta_e,
                "min_ssim": shot.min_ssim,
                "passed": passed,
            }
        )

    png_bytes = canvas.encode_png()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(png_bytes)

    return redact_secrets(
        {
            "grid_path": str(output_path),
            "width": canvas_w,
            "height": canvas_h,
            "bytes": len(png_bytes),
            "sha256": sha256_hex(png_bytes),
            "shot_count": len(shots),
            "pass_count": sum(1 for row in rows_summary if row["passed"]),
            "rows": rows_summary,
        }
    )
