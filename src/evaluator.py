"""Deterministic Heaven-vs-Hell spec-adherence harness.

Two arms are compiled from the same storyboard shot:

- **Hell** is the naive single call most quickstarts make: the raw brief text,
  no seed, the storyboard's 1920x1080 sent as-is, ``prompt_upsampling`` on, no
  camera/lighting/palette directives and no continuity reference.
- **Heaven** is what ``BFLClient.build_payload`` actually sends.

Each payload is scored against the same spec checks, so the comparison is
about the request, which we control, not about image quality, which needs
real FLUX output. The Heaven arm is then rendered twice through the offline
fixture path to prove the artifact side (format, frame size, byte-identical
reproduction, receipt, anchor palette in CIEDE2000) works end to end. Those
artifact numbers are pipeline checks on fixtures, not claims about FLUX.

The output has no timestamps or temp paths, so it is byte-stable across runs
and can be committed (``evals/results.json``) and diffed in review.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import tempfile
from typing import Any, Optional, Sequence

from src.bfl_client import (
    BFLClient,
    BFLConfig,
    FLUX2_MODELS,
    FLUX3_VIDEO_MAX_DURATION_SEC,
    FLUX3_VIDEO_MIN_DURATION_SEC,
    SEEDED_MODELS,
    _entry_micro_usd,
    aspect_ratio_string,
    canonical_payload,
    compute_spec_hash,
    has_negative_syntax,
    micro_usd_to_usd,
    planned_shot_cost_usd,
    requested_dimensions,
    sha256_hex,
    sniff_media_extension,
    validate_model_payload,
)
from src.consistency import decode_thumbnail, image_dimensions, resolution_gate
from src.storyboard import FluxModel, ShotSpec, Storyboard, load_storyboard, validate_storyboard

EVAL_SCHEMA_VERSION = 1
# CIEDE2000 distance at which a brand colour reads as "the same" to a colourist.
MAX_PALETTE_DE2000 = 5.0

PASS, FAIL, NA = "pass", "fail", "n/a"

CHECK_DESCRIPTIONS: dict[str, str] = {
    "schema_valid": "Payload passes the per-model pre-flight validator (verified against api.bfl.ai/openapi.json)",
    "seed_locked": "Seed sent equals the storyboard seed (n/a for endpoints without a seed field such as flux-3-video)",
    "upsampling_off": "FLUX.2 [pro] sets disable_pup=true; Kontext/Ultra set prompt_upsampling=false",
    "frame_spec": "FLUX.2: width/height multiples of 16 (>=64) at aspect; Kontext/Ultra/Video: aspect_ratio (+ mode/duration for video) matches",
    "palette_tokens": "Every anchor #RRGGBB of the referenced characters is in the prompt",
    "camera_directive": "Camera rig text is in the prompt",
    "lighting_directive": "Lighting key text is in the prompt",
    "continuity_reference": "Shots after a character's first appearance carry a reference (input_image, image_prompt, keyframes, or images)",
    "no_negative_syntax": "No negative-prompt or --flag syntax (FLUX has no negative prompt)",
    "quoted_typography": "Every quoted string in the brief reaches the prompt verbatim",
}

ARTIFACT_CHECK_DESCRIPTIONS: dict[str, str] = {
    "format_sniffed": "Artifact magic bytes are PNG/JPEG/WebP/MP4",
    "frame_size": "Decoded frame passes the aspect/scale resolution gate",
    "hash_reproducible": "Two independent renders of the same spec are byte-identical",
    "receipt_matches": "Render receipt exists and its SHA-256 matches the artifact",
    "anchor_palette_de2000": f"Primary anchor hex appears in the frame within dE2000 <= {MAX_PALETTE_DE2000:g}",
}


# ------------------------------------------------------------------ colour


def _srgb_to_linear(channel: float) -> float:
    c = channel / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    """sRGB (D65) to CIELAB."""
    r, g, b = (_srgb_to_linear(v) for v in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e2000(
    lab1: tuple[float, float, float],
    lab2: tuple[float, float, float],
    *,
    k_l: float = 1.0,
    k_c: float = 1.0,
    k_h: float = 1.0,
) -> float:
    """CIEDE2000 colour difference (Sharma, Wu, Dalal 2005) with finiteness and positivity guards."""
    for name, val in (("k_l", k_l), ("k_c", k_c), ("k_h", k_h)):
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val <= 0.0:
            raise ValueError(f"{name} must be finite and positive, got {val!r}")
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    for component in (l1, a1, b1, l2, a2, b2):
        if isinstance(component, bool) or not isinstance(component, (int, float)) or not math.isfinite(component):
            raise ValueError(f"Lab inputs must contain only finite numbers, got {component!r}")
    c1 = math.hypot(a1, b1)
    c2 = math.hypot(a2, b2)
    c_bar = (c1 + c2) / 2
    g = 0.5 * (1 - math.sqrt(c_bar**7 / (c_bar**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dl = l2 - l1
    dc = c2p - c1p
    if c1p * c2p == 0:
        dh = 0.0
    elif abs(h2p - h1p) <= 180:
        dh = h2p - h1p
    elif h2p - h1p > 180:
        dh = h2p - h1p - 360
    else:
        dh = h2p - h1p + 360
    d_h = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    l_bar = (l1 + l2) / 2
    cp_bar = (c1p + c2p) / 2
    if c1p * c2p == 0:
        hp_bar = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hp_bar = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hp_bar = (h1p + h2p + 360) / 2
    else:
        hp_bar = (h1p + h2p - 360) / 2
    t = (
        1
        - 0.17 * math.cos(math.radians(hp_bar - 30))
        + 0.24 * math.cos(math.radians(2 * hp_bar))
        + 0.32 * math.cos(math.radians(3 * hp_bar + 6))
        - 0.20 * math.cos(math.radians(4 * hp_bar - 63))
    )
    d_theta = 30 * math.exp(-(((hp_bar - 275) / 25) ** 2))
    r_c = 2 * math.sqrt(cp_bar**7 / (cp_bar**7 + 25**7))
    s_l = 1 + (0.015 * (l_bar - 50) ** 2) / math.sqrt(20 + (l_bar - 50) ** 2)
    s_c = 1 + 0.045 * cp_bar
    s_h = 1 + 0.015 * cp_bar * t
    r_t = -math.sin(math.radians(2 * d_theta)) * r_c
    term_l = dl / (k_l * s_l)
    term_c = dc / (k_c * s_c)
    term_h = d_h / (k_h * s_h)
    return math.sqrt(max(0.0, term_l**2 + term_c**2 + term_h**2 + r_t * term_c * term_h))


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6 or not re.fullmatch(r"[0-9A-Fa-f]{6}", cleaned):
        raise ValueError(f"Invalid 6-digit hex color: {hex_color!r}")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def min_palette_distance(image_path: Path, hex_color: str) -> float:
    """Smallest dE2000 between a hex colour and any cell of a 16x16 thumbnail."""
    target = rgb_to_lab(hex_to_rgb(hex_color))
    return min(delta_e2000(target, rgb_to_lab(cell)) for cell in decode_thumbnail(image_path))


# ------------------------------------------------------------------ structural SSIM


def _gaussian_kernel_1d(win_size: int, sigma: float) -> list[float]:
    radius = win_size // 2
    weights = [math.exp(-0.5 * ((x / sigma) ** 2)) for x in range(-radius, radius + 1)]
    total = sum(weights)
    return [w / total for w in weights]


def _reflect_index(index: int, length: int) -> int:
    if length <= 1:
        return 0
    while index < 0 or index >= length:
        if index < 0:
            index = -index
        if index >= length:
            index = 2 * length - 2 - index
    return index


def _convolve_separable_2d(plane: list[list[float]], kernel: list[float]) -> list[list[float]]:
    height = len(plane)
    width = len(plane[0])
    radius = len(kernel) // 2
    horiz: list[list[float]] = []
    for y in range(height):
        row = plane[y]
        out_row = [0.0] * width
        for x in range(width):
            acc = 0.0
            for k_idx, weight in enumerate(kernel):
                sx = _reflect_index(x + k_idx - radius, width)
                acc += row[sx] * weight
            out_row[x] = acc
        horiz.append(out_row)

    out: list[list[float]] = []
    for y in range(height):
        out_row = [0.0] * width
        for k_idx, weight in enumerate(kernel):
            sy = _reflect_index(y + k_idx - radius, height)
            src_row = horiz[sy]
            for x in range(width):
                out_row[x] += src_row[x] * weight
        out.append(out_row)
    return out


def _normalize_rgb_grid(
    grid: Sequence[Sequence[Sequence[float]]],
) -> tuple[list[list[float]], list[list[float]], list[list[float]]]:
    if not grid:
        raise ValueError("SSIM image grid must not be empty")
    height = len(grid)
    width = len(grid[0])
    if width == 0:
        raise ValueError("SSIM image grid rows must not be empty")
    max_val = 0.0
    min_val = float("inf")
    raw_planes: list[list[list[float]]] = [[], [], []]
    for row in grid:
        if len(row) != width:
            raise ValueError("SSIM image grid must be rectangular")
        r_row: list[float] = []
        g_row: list[float] = []
        b_row: list[float] = []
        for pixel in row:
            if len(pixel) != 3:
                raise ValueError(f"Expected RGB pixel of length 3, got length {len(pixel)}")
            vals: list[float] = []
            for ch in pixel:
                if isinstance(ch, bool) or not isinstance(ch, (int, float)) or not math.isfinite(ch):
                    raise ValueError(f"SSIM pixel values must be finite numbers, got {ch!r}")
                fv = float(ch)
                if fv < min_val:
                    min_val = fv
                if fv > max_val:
                    max_val = fv
                vals.append(fv)
            r_row.append(vals[0])
            g_row.append(vals[1])
            b_row.append(vals[2])
        raw_planes[0].append(r_row)
        raw_planes[1].append(g_row)
        raw_planes[2].append(b_row)

    if min_val < 0.0 or max_val > 255.0:
        raise ValueError(f"SSIM pixel values out of [0, 1] or [0, 255] range: [{min_val}, {max_val}]")
    scale = 255.0 if max_val > 1.0 else 1.0
    if scale != 1.0:
        for ch_idx in range(3):
            raw_planes[ch_idx] = [[v / scale for v in row] for row in raw_planes[ch_idx]]
    return raw_planes[0], raw_planes[1], raw_planes[2]


def structural_ssim(
    grid1: Sequence[Sequence[Sequence[float]]],
    grid2: Sequence[Sequence[Sequence[float]]],
    *,
    win_size: int = 11,
    sigma: float = 1.5,
) -> float:
    """Deterministic Gaussian-windowed Structural SSIM in [-1.0, 1.0] (pure Python stdlib)."""
    if isinstance(win_size, bool) or not isinstance(win_size, int) or win_size < 1:
        raise ValueError(f"win_size must be a positive integer, got {win_size!r}")
    if isinstance(sigma, bool) or not isinstance(sigma, (int, float)) or not math.isfinite(sigma) or sigma <= 0.0:
        raise ValueError(f"sigma must be finite and positive, got {sigma!r}")

    planes1 = _normalize_rgb_grid(grid1)
    planes2 = _normalize_rgb_grid(grid2)
    h1, w1 = len(planes1[0]), len(planes1[0][0])
    h2, w2 = len(planes2[0]), len(planes2[0][0])
    if (h1, w1) != (h2, w2):
        raise ValueError(f"Image dimensions must match for SSIM: {(h1, w1)} vs {(h2, w2)}")

    effective_win = min(win_size, h1, w1)
    if effective_win % 2 == 0:
        effective_win = max(1, effective_win - 1)
    kernel = _gaussian_kernel_1d(effective_win, float(sigma))

    c1 = 0.01**2
    c2 = 0.03**2
    total_pixels = h1 * w1
    channel_scores: list[float] = []

    for x, y in zip(planes1, planes2):
        mu_x = _convolve_separable_2d(x, kernel)
        mu_y = _convolve_separable_2d(y, kernel)
        x_sq = [[v * v for v in row] for row in x]
        y_sq = [[v * v for v in row] for row in y]
        xy = [[a * b for a, b in zip(rx, ry)] for rx, ry in zip(x, y)]

        blur_x_sq = _convolve_separable_2d(x_sq, kernel)
        blur_y_sq = _convolve_separable_2d(y_sq, kernel)
        blur_xy = _convolve_separable_2d(xy, kernel)

        ssim_sum = 0.0
        for r in range(h1):
            mx_r, my_r = mu_x[r], mu_y[r]
            bx2_r, by2_r, bxy_r = blur_x_sq[r], blur_y_sq[r], blur_xy[r]
            for c in range(w1):
                mx = mx_r[c]
                my = my_r[c]
                mx2 = mx * mx
                my2 = my * my
                mxy = mx * my
                sx2 = max(0.0, bx2_r[c] - mx2)
                sy2 = max(0.0, by2_r[c] - my2)
                sxy = bxy_r[c] - mxy
                num = (2.0 * mxy + c1) * (2.0 * sxy + c2)
                den = (mx2 + my2 + c1) * (sx2 + sy2 + c2)
                ssim_sum += num / den
        channel_scores.append(ssim_sum / total_pixels)

    score = sum(channel_scores) / 3.0
    return round(max(-1.0, min(1.0, score)), 6)


def image_structural_ssim(
    path_a: Path,
    path_b: Path,
    *,
    size: int = 32,
    win_size: int = 7,
    sigma: float = 1.5,
) -> float:
    """Decode two images into size x size RGB grids and compute deterministic Gaussian SSIM."""
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValueError(f"size must be a positive integer, got {size!r}")
    cells_a = decode_thumbnail(path_a, size=size)
    cells_b = decode_thumbnail(path_b, size=size)
    grid_a = [cells_a[i * size : (i + 1) * size] for i in range(size)]
    grid_b = [cells_b[i * size : (i + 1) * size] for i in range(size)]
    return structural_ssim(grid_a, grid_b, win_size=win_size, sigma=sigma)


# ------------------------------------------------------------------ payloads


def compile_hell_payload(shot: ShotSpec) -> dict[str, Any]:
    """The naive request: raw brief, storyboard size as-is, no seed, upsampling on."""
    return {
        "prompt": shot.prompt,
        "width": shot.width,
        "height": shot.height,
        "prompt_upsampling": True,
    }


QUOTED_RE = re.compile(r"\"([^\"]+)\"|“([^”]+)”")


def quoted_strings(text: str) -> list[str]:
    return [a or b for a, b in QUOTED_RE.findall(text)]


def _palette_hexes(shot: ShotSpec, storyboard: Storyboard) -> list[str]:
    hexes: list[str] = []
    for ref in shot.character_refs:
        char = storyboard.characters.get(ref)
        if char:
            hexes.extend(char.anchor_hex_palette)
    return hexes


def score_payload(
    shot: ShotSpec,
    storyboard: Storyboard,
    payload: dict[str, Any],
    *,
    expects_reference: bool,
) -> dict[str, str]:
    """Run every spec check on one payload. Values are pass / fail / n/a."""
    prompt = str(payload.get("prompt", ""))
    lowered = prompt.lower()
    checks: dict[str, str] = {}

    checks["schema_valid"] = PASS if not validate_model_payload(shot.model, payload) else FAIL
    if shot.model in SEEDED_MODELS:
        checks["seed_locked"] = PASS if payload.get("seed") == shot.seed else FAIL
    else:
        checks["seed_locked"] = NA

    if shot.model == FluxModel.FLUX_2_PRO:
        checks["upsampling_off"] = (
            PASS if payload.get("disable_pup") is True and "prompt_upsampling" not in payload else FAIL
        )
    elif shot.model in (FluxModel.FLUX_KONTEXT_PRO, FluxModel.FLUX_PRO_1_1_ULTRA):
        checks["upsampling_off"] = PASS if payload.get("prompt_upsampling") is False else FAIL
    else:
        checks["upsampling_off"] = NA

    if shot.model in FLUX2_MODELS:
        width, height = payload.get("width"), payload.get("height")
        ok = (
            isinstance(width, int)
            and not isinstance(width, bool)
            and isinstance(height, int)
            and not isinstance(height, bool)
            and width >= 64
            and height >= 64
            and width % 16 == 0
            and height % 16 == 0
            and resolution_gate(width, height, shot.width, shot.height)[0]
        )
        checks["frame_spec"] = PASS if ok else FAIL
    elif shot.model in (FluxModel.FLUX_3_IMAGE, FluxModel.FLUX_3_IMAGE_KLEIN):
        width, height = payload.get("width"), payload.get("height")
        ok = (
            isinstance(width, int)
            and isinstance(height, int)
            and resolution_gate(width, height, shot.width, shot.height)[0]
        )
        checks["frame_spec"] = PASS if ok else FAIL
    elif shot.model == FluxModel.FLUX_3_VIDEO:
        want = aspect_ratio_string(shot.width, shot.height)
        want_dur = max(FLUX3_VIDEO_MIN_DURATION_SEC, min(FLUX3_VIDEO_MAX_DURATION_SEC, int(round(shot.duration_sec))))
        want_mode = "i2v" if expects_reference else "t2v"
        ok = (
            payload.get("aspect_ratio") == want
            and payload.get("mode") == want_mode
            and payload.get("duration") == want_dur
            and "width" not in payload
            and "height" not in payload
        )
        checks["frame_spec"] = PASS if ok else FAIL
    else:
        want = aspect_ratio_string(shot.width, shot.height)
        ok = payload.get("aspect_ratio") == want and "width" not in payload and "height" not in payload
        checks["frame_spec"] = PASS if ok else FAIL

    hexes = _palette_hexes(shot, storyboard)
    if hexes:
        checks["palette_tokens"] = PASS if all(h.lower() in lowered for h in hexes) else FAIL
    else:
        checks["palette_tokens"] = NA
    checks["camera_directive"] = PASS if shot.camera_rig.lower() in lowered else FAIL
    checks["lighting_directive"] = PASS if shot.lighting_key.lower() in lowered else FAIL
    if expects_reference:
        has_ref = bool(
            payload.get("input_image")
            or payload.get("image_prompt")
            or payload.get("keyframes")
            or payload.get("images")
        )
        checks["continuity_reference"] = PASS if has_ref else FAIL
    else:
        checks["continuity_reference"] = NA
    checks["no_negative_syntax"] = FAIL if has_negative_syntax(prompt) else PASS
    quotes = quoted_strings(shot.prompt)
    if quotes:
        checks["quoted_typography"] = PASS if all(q in prompt for q in quotes) else FAIL
    else:
        checks["quoted_typography"] = NA
    return checks


def _summarise(checks: dict[str, str]) -> dict[str, Any]:
    applicable = [v for v in checks.values() if v != NA]
    passed = sum(1 for v in applicable if v == PASS)
    return {
        "passed": passed,
        "applicable": len(applicable),
        "all_pass": passed == len(applicable),
        "failed": sorted(k for k, v in checks.items() if v == FAIL),
    }


def payload_diff(hell: dict[str, Any], heaven: dict[str, Any]) -> dict[str, Any]:
    """Keys added, removed and changed going from the Hell payload to Heaven."""
    hell_c, heaven_c = canonical_payload(hell), canonical_payload(heaven)
    return {
        "added": sorted(k for k in heaven_c if k not in hell_c),
        "removed": sorted(k for k in hell_c if k not in heaven_c),
        "changed": sorted(k for k in heaven_c if k in hell_c and heaven_c[k] != hell_c[k]),
    }


# ------------------------------------------------------------------ artifacts


def _render_heaven(storyboard: Storyboard, out_dir: Path) -> dict[str, Any]:
    """Offline-fixture render with the same chaining run_bfl_production uses."""
    client = BFLClient(BFLConfig(mock_mode=True), sleep_fn=lambda _d: None)
    previous: dict[str, Path] = {}
    rendered: dict[str, Any] = {}
    for shot in storyboard.shots:
        expects_ref = any(ref in previous for ref in shot.character_refs)
        payload, _ = client.build_payload(shot, storyboard.characters, previous)
        result = client.generate_shot(shot, out_dir, storyboard.characters, previous)
        rendered[shot.shot_id] = {"payload": payload, "result": result, "expects_reference": expects_ref}
        for ref in shot.character_refs:
            previous.setdefault(ref, result.artifact_path)
    return rendered


def score_artifact(
    shot: ShotSpec,
    storyboard: Storyboard,
    first: Any,
    second: Any,
) -> tuple[dict[str, str], dict[str, Any]]:
    path: Path = first.artifact_path
    data = path.read_bytes()
    checks: dict[str, str] = {}
    detail: dict[str, Any] = {"sha256": sha256_hex(data), "bytes": len(data)}

    ext = sniff_media_extension(data)
    checks["format_sniffed"] = PASS if ext else FAIL
    detail["format"] = (ext or "unknown").lstrip(".")
    if ext in (".png", ".jpg"):
        width, height = image_dimensions(path)
        detail["frame"] = f"{width}x{height}"
        detail["repro_ssim"] = round(image_structural_ssim(path, second.artifact_path, size=16, win_size=5), 4)
        checks["frame_size"] = PASS if resolution_gate(width, height, shot.width, shot.height)[0] else FAIL
    else:
        checks["frame_size"] = NA
    checks["hash_reproducible"] = (
        PASS if sha256_hex(second.artifact_path.read_bytes()) == detail["sha256"] else FAIL
    )
    receipt_path = Path(first.metadata.get("receipt_path", ""))
    receipt_ok = False
    if receipt_path.is_file():
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        receipt_ok = receipt.get("artifact", {}).get("sha256") == detail["sha256"]
    checks["receipt_matches"] = PASS if receipt_ok else FAIL

    primary: Optional[str] = None
    if shot.character_refs:
        char = storyboard.characters.get(shot.character_refs[0])
        if char and char.anchor_hex_palette:
            primary = char.anchor_hex_palette[0]
    if primary and ext in (".png", ".jpg"):
        distance = round(min_palette_distance(path, primary), 1)
        detail["anchor_hex"] = primary
        detail["anchor_de2000"] = distance
        checks["anchor_palette_de2000"] = PASS if distance <= MAX_PALETTE_DE2000 else FAIL
    else:
        checks["anchor_palette_de2000"] = NA
    return checks, detail


# ------------------------------------------------------------------ harness


@dataclass(frozen=True)
class ArmTotals:
    passed: int
    applicable: int
    shots_all_pass: int
    shots: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "checks_passed": self.passed,
            "checks_applicable": self.applicable,
            "check_pass_rate": round(self.passed / self.applicable, 4) if self.applicable else 0.0,
            "shots_all_pass": self.shots_all_pass,
            "shots": self.shots,
            "pass_at_1": round(self.shots_all_pass / self.shots, 4) if self.shots else 0.0,
        }


def _totals(summaries: list[dict[str, Any]]) -> ArmTotals:
    return ArmTotals(
        passed=sum(s["passed"] for s in summaries),
        applicable=sum(s["applicable"] for s in summaries),
        shots_all_pass=sum(1 for s in summaries if s["all_pass"]),
        shots=len(summaries),
    )


def evaluate_storyboard(storyboard: Storyboard, max_usd: float = 250.0) -> dict[str, Any]:
    """Score Hell vs Heaven payloads and the Heaven fixture artifacts for one storyboard."""
    errors = validate_storyboard(storyboard)
    if errors:
        raise ValueError("Storyboard validation failed:\n- " + "\n- ".join(errors))
    with tempfile.TemporaryDirectory() as tmp:
        run_a = _render_heaven(storyboard, Path(tmp) / "a")
        run_b = _render_heaven(storyboard, Path(tmp) / "b")
        shots_out: list[dict[str, Any]] = []
        hell_s, heaven_s, artifact_s = [], [], []
        planned = 0.0
        for shot in storyboard.shots:
            rendered = run_a[shot.shot_id]
            heaven_payload = rendered["payload"]
            hell_payload = compile_hell_payload(shot)
            expects_ref = rendered["expects_reference"]
            hell_checks = score_payload(shot, storyboard, hell_payload, expects_reference=expects_ref)
            heaven_checks = score_payload(shot, storyboard, heaven_payload, expects_reference=expects_ref)
            art_checks, art_detail = score_artifact(
                shot, storyboard, rendered["result"], run_b[shot.shot_id]["result"]
            )
            cost = planned_shot_cost_usd(shot, has_reference=expects_ref)
            planned += cost
            hs, vs, as_ = _summarise(hell_checks), _summarise(heaven_checks), _summarise(art_checks)
            hell_s.append(hs)
            heaven_s.append(vs)
            artifact_s.append(as_)
            req_w, req_h = requested_dimensions(shot)
            shots_out.append(
                {
                    "shot_id": shot.shot_id,
                    "model": shot.model.value,
                    "seed": shot.seed,
                    "storyboard_frame": f"{shot.width}x{shot.height}",
                    "requested_frame": (
                        f"{req_w}x{req_h}"
                        if shot.model == FluxModel.FLUX_2_PRO
                        else aspect_ratio_string(shot.width, shot.height)
                    ),
                    "planned_cost_usd": cost,
                    "spec_hash": compute_spec_hash(shot.model, heaven_payload),
                    "hell": {"payload": canonical_payload(hell_payload), "checks": hell_checks, **hs},
                    "heaven": {"payload": canonical_payload(heaven_payload), "checks": heaven_checks, **vs},
                    "payload_diff": payload_diff(hell_payload, heaven_payload),
                    "artifact": {"mode": "offline_fixture", "checks": art_checks, **art_detail, **as_},
                }
            )
    planned = round(planned, 6)
    return {
        "project_title": storyboard.project_title,
        "track": storyboard.track.value,
        "budget": {
            "cap_usd": max_usd,
            "planned_live_usd": planned,
            "planned_share_of_cap": round(planned / max_usd, 4) if max_usd else 0.0,
            "within_cap": planned <= max_usd + 1e-9,
        },
        "arms": {
            "hell": _totals(hell_s).to_dict(),
            "heaven": _totals(heaven_s).to_dict(),
            "heaven_artifacts": _totals(artifact_s).to_dict(),
        },
        "shots": shots_out,
    }


def live_spend_usd(ledger_path: Optional[Path]) -> tuple[float, int]:
    """Sum the latest non-mock rows of a live ledger in exact micro-USD. (0.0, 0) when absent."""
    if ledger_path is None or not ledger_path.is_file():
        return 0.0, 0
    latest: dict[str, dict[str, Any]] = {}
    for line in ledger_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("mocked") or str(row.get("request_id", "")).startswith("mock-"):
            continue
        latest[str(row.get("request_id"))] = row
    total_micro = sum(_entry_micro_usd(r) for r in latest.values())
    ready = sum(1 for r in latest.values() if r.get("status") == "Ready")
    return micro_usd_to_usd(total_micro), ready


def run_eval(
    storyboards: list[Path | Storyboard],
    max_usd: float = 250.0,
    live_ledger: Optional[Path] = None,
) -> dict[str, Any]:
    """Evaluate every storyboard (a JSON path or a Storyboard) into one manifest."""
    loaded = [sb if isinstance(sb, Storyboard) else load_storyboard(Path(sb)) for sb in storyboards]
    tracks = [evaluate_storyboard(sb, max_usd=max_usd) for sb in loaded]
    spent, live_ready = live_spend_usd(live_ledger)
    return {
        "eval_schema_version": EVAL_SCHEMA_VERSION,
        "mode": "live_bfl" if live_ready else "offline_fixture",
        "mode_note": (
            "Payload checks score the exact request bodies. Artifact checks ran on offline "
            "fixtures (solid-colour PNGs), not FLUX output, and no BFL call was made."
            if not live_ready
            else "Artifact checks include frames returned by the BFL API."
        ),
        "live_ledger": {"spent_usd": spent, "ready_shots": live_ready},
        "check_descriptions": CHECK_DESCRIPTIONS,
        "artifact_check_descriptions": ARTIFACT_CHECK_DESCRIPTIONS,
        "tracks": tracks,
    }


def dump_results(results: dict[str, Any], out_json: Path, web_js: Optional[Path] = None) -> None:
    """Write the JSON manifest and, optionally, the same data as a script for web/."""
    text = json.dumps(results, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(text, encoding="utf-8")
    if web_js is not None:
        web_js.parent.mkdir(parents=True, exist_ok=True)
        web_js.write_text(
            "// Generated by `python -m src.cli eval`. Do not edit by hand.\n"
            f"window.FLUXSPEC_EVAL = {text.rstrip()};\n",
            encoding="utf-8",
        )
