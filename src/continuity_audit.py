"""Quantitative shot-to-shot visual continuity, exposure drift, and BFL repair routing.

Pure Python stdlib (zero third-party runtime dependencies). Decodes real image
pixels via ``src.consistency.decode_thumbnail`` and computes:
  - Per-frame CIELAB mean lightness/chroma, BT.709 luminance, exposure contrast,
    highlight/shadow clipping ratios, warmth index, and 16-bin RGB histograms.
  - Pairwise cut metrics: center-crop subject SSIM, full-frame Gaussian SSIM,
    Bhattacharyya color histogram similarity, CIELAB luminance delta (dL*),
    warmth shift, and Sharma (2005) CIEDE2000 anchor palette drift.
  - Intentional lighting-register shift awareness (e.g., Babelsberg Heaven warm
    zenith -> Hell molten underlight) and actionable BFL repair recommendations
    (``flux-kontext-pro`` color regrade / subject relock vs. ``flux-2-pro``).
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any, Optional, Sequence

from src.bfl_client import redact_secrets
from src.consistency import decode_thumbnail, image_dimensions, resolution_gate
from src.evaluator import (
    MAX_PALETTE_DE2000,
    delta_e2000,
    hex_to_rgb,
    min_palette_distance,
    rgb_to_lab,
    structural_ssim,
)
from src.storyboard import CharacterRef, ShotSpec, Storyboard

ANALYSIS_GRID_SIZE = 32
HIST_BINS = 16
DEFAULT_MAX_DE2000 = MAX_PALETTE_DE2000
DEFAULT_MAX_LUMA_DELTA = 22.0
DEFAULT_MIN_SUBJECT_SSIM = 0.55
DEFAULT_MIN_HIST_SIM = 0.65

_LIGHTING_REGISTERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("threshold_split", ("split", "mirror", "bifurcation", "dual-lighting", "purgatory", "threshold")),
    ("hell_molten", ("molten", "infernal", "ember", "volcanic", "lava", "hell", "crimson", "fire")),
    ("heaven_zenith", ("zenith", "sunlit", "heaven", "baroque", "cirrus", "golden", "god-ray", "cathedral")),
    ("storm_night", ("storm", "moonlight", "lantern", "dusk", "night", "gale")),
    ("overcast_day", ("overcast", "first light", "daylight", "dawn", "cool")),
)


def classify_lighting_register(lighting_key: str) -> str:
    """Classify a shot's lighting_key into a coarse cinematic register."""
    lower = (lighting_key or "").lower()
    for register, keywords in _LIGHTING_REGISTERS:
        if any(kw in lower for kw in keywords):
            return register
    return "neutral"


def _bt709_luma(rgb: tuple[int, int, int]) -> float:
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0


def _rgb_histogram(cells: Sequence[tuple[int, int, int]], bins: int = HIST_BINS) -> list[list[float]]:
    n = max(1, len(cells))
    hists = [[0] * bins for _ in range(3)]
    for r, g, b in cells:
        hists[0][min(bins - 1, (r * bins) // 256)] += 1
        hists[1][min(bins - 1, (g * bins) // 256)] += 1
        hists[2][min(bins - 1, (b * bins) // 256)] += 1
    return [[c / n for c in ch] for ch in hists]


def bhattacharyya_histogram_similarity(
    hist_a: Sequence[Sequence[float]], hist_b: Sequence[Sequence[float]]
) -> float:
    """Mean RGB Bhattacharyya coefficient in [0.0, 1.0] (1.0 = identical color distribution)."""
    if len(hist_a) != 3 or len(hist_b) != 3:
        raise ValueError("Expected 3-channel RGB histograms")
    channel_scores: list[float] = []
    for ch_a, ch_b in zip(hist_a, hist_b):
        if len(ch_a) != len(ch_b) or not ch_a:
            raise ValueError("Histogram bin counts must match and be non-empty")
        bc = sum(math.sqrt(max(0.0, a) * max(0.0, b)) for a, b in zip(ch_a, ch_b))
        channel_scores.append(min(1.0, max(0.0, bc)))
    return round(sum(channel_scores) / 3.0, 4)


def _cells_to_grid(cells: Sequence[tuple[int, int, int]], size: int) -> list[list[tuple[int, int, int]]]:
    return [list(cells[r * size : (r + 1) * size]) for r in range(size)]


def _center_crop_grid(
    grid: Sequence[Sequence[tuple[int, int, int]]],
) -> list[list[tuple[int, int, int]]]:
    h = len(grid)
    w = len(grid[0])
    y0, y1 = h // 4, max(h // 4 + 1, (3 * h) // 4)
    x0, x1 = w // 4, max(w // 4 + 1, (3 * w) // 4)
    return [list(row[x0:x1]) for row in grid[y0:y1]]


@dataclass(frozen=True)
class FrameSignalMetrics:
    """Decoded pixel exposure, color temperature, and histogram telemetry for one frame."""

    width: int
    height: int
    mean_rgb: tuple[int, int, int]
    dominant_hex: str
    mean_lab: tuple[float, float, float]
    mean_luma: float
    contrast_p90_p10: float
    luma_std: float
    highlight_clip_ratio: float
    shadow_crush_ratio: float
    warmth_index: float
    histogram: tuple[tuple[float, ...], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "mean_rgb": list(self.mean_rgb),
            "dominant_hex": self.dominant_hex,
            "mean_lab": [round(v, 3) for v in self.mean_lab],
            "mean_luma": self.mean_luma,
            "contrast_p90_p10": self.contrast_p90_p10,
            "luma_std": self.luma_std,
            "highlight_clip_ratio": self.highlight_clip_ratio,
            "shadow_crush_ratio": self.shadow_crush_ratio,
            "warmth_index": self.warmth_index,
        }


def analyze_frame_signal(
    image_path: Path,
    *,
    grid_size: int = ANALYSIS_GRID_SIZE,
    fallback_size: Optional[tuple[int, int]] = None,
) -> tuple[FrameSignalMetrics, list[list[tuple[int, int, int]]]]:
    """Decode an image (or first frame of an MP4 via ffmpeg) and compute exposure/color metrics."""
    try:
        width, height = image_dimensions(image_path)
    except ValueError:
        if fallback_size is not None:
            width, height = fallback_size
        else:
            raise
    cells = decode_thumbnail(image_path, size=grid_size)
    n = max(1, len(cells))

    mean_rgb = (
        round(sum(c[0] for c in cells) / n),
        round(sum(c[1] for c in cells) / n),
        round(sum(c[2] for c in cells) / n),
    )
    dominant_hex = f"#{mean_rgb[0]:02X}{mean_rgb[1]:02X}{mean_rgb[2]:02X}"
    mean_lab = rgb_to_lab(mean_rgb)

    lumas = sorted(_bt709_luma(c) for c in cells)
    mean_luma = sum(lumas) / n
    var_luma = sum((v - mean_luma) ** 2 for v in lumas) / n
    p10 = lumas[min(n - 1, int(0.10 * (n - 1)))]
    p90 = lumas[min(n - 1, int(0.90 * (n - 1)))]
    highlight_clip = sum(1 for v in lumas if v >= 0.96) / n
    shadow_crush = sum(1 for v in lumas if v <= 0.04) / n
    warmth = sum((c[0] - c[2]) / 255.0 for c in cells) / n
    hist = _rgb_histogram(cells)

    metrics = FrameSignalMetrics(
        width=width,
        height=height,
        mean_rgb=mean_rgb,
        dominant_hex=dominant_hex,
        mean_lab=mean_lab,
        mean_luma=round(mean_luma, 4),
        contrast_p90_p10=round(p90 - p10, 4),
        luma_std=round(math.sqrt(var_luma), 4),
        highlight_clip_ratio=round(highlight_clip, 4),
        shadow_crush_ratio=round(shadow_crush, 4),
        warmth_index=round(warmth, 4),
        histogram=tuple(tuple(ch) for ch in hist),
    )
    return metrics, _cells_to_grid(cells, grid_size)


@dataclass(frozen=True)
class CutContinuityMetrics:
    """Quantitative continuity comparison between two shots (adjacent cut or anchor link)."""

    from_shot_id: str
    to_shot_id: str
    relation: str
    shared_characters: tuple[str, ...]
    from_register: str
    to_register: str
    intentional_register_shift: bool
    frame_ssim: float
    subject_ssim: float
    color_hist_similarity: float
    luminance_delta_l: float
    bt709_luma_delta: float
    warmth_delta: float
    mean_lab_de2000: float
    passed: bool
    warnings: tuple[str, ...]
    repair_action: str
    recommended_bfl_model: Optional[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_shot_id": self.from_shot_id,
            "to_shot_id": self.to_shot_id,
            "relation": self.relation,
            "shared_characters": list(self.shared_characters),
            "from_register": self.from_register,
            "to_register": self.to_register,
            "intentional_register_shift": self.intentional_register_shift,
            "frame_ssim": self.frame_ssim,
            "subject_ssim": self.subject_ssim,
            "color_hist_similarity": self.color_hist_similarity,
            "luminance_delta_l": self.luminance_delta_l,
            "bt709_luma_delta": self.bt709_luma_delta,
            "warmth_delta": self.warmth_delta,
            "mean_lab_de2000": self.mean_lab_de2000,
            "passed": self.passed,
            "warnings": list(self.warnings),
            "repair_action": self.repair_action,
            "recommended_bfl_model": self.recommended_bfl_model,
        }


def compare_shot_pair(
    shot_a: ShotSpec,
    path_a: Path,
    shot_b: ShotSpec,
    path_b: Path,
    *,
    relation: str = "adjacent_cut",
    max_luma_delta: float = DEFAULT_MAX_LUMA_DELTA,
    min_subject_ssim: float = DEFAULT_MIN_SUBJECT_SSIM,
    min_hist_sim: float = DEFAULT_MIN_HIST_SIM,
    grid_size: int = ANALYSIS_GRID_SIZE,
) -> CutContinuityMetrics:
    """Compare two shots for structural subject stability, color histogram, and exposure drift."""
    sig_a, grid_a = analyze_frame_signal(path_a, grid_size=grid_size, fallback_size=(shot_a.width, shot_a.height))
    sig_b, grid_b = analyze_frame_signal(path_b, grid_size=grid_size, fallback_size=(shot_b.width, shot_b.height))

    frame_ssim = round(structural_ssim(grid_a, grid_b, win_size=7), 4)
    subject_ssim = round(structural_ssim(_center_crop_grid(grid_a), _center_crop_grid(grid_b), win_size=5), 4)
    hist_sim = bhattacharyya_histogram_similarity(sig_a.histogram, sig_b.histogram)
    luma_delta = round(abs(sig_b.mean_lab[0] - sig_a.mean_lab[0]), 3)
    bt709_delta = round(sig_b.mean_luma - sig_a.mean_luma, 4)
    warmth_delta = round(sig_b.warmth_index - sig_a.warmth_index, 4)
    lab_de = round(delta_e2000(sig_a.mean_lab, sig_b.mean_lab), 3)

    shared = tuple(ref for ref in shot_b.character_refs if ref in set(shot_a.character_refs))
    reg_a = classify_lighting_register(shot_a.lighting_key)
    reg_b = classify_lighting_register(shot_b.lighting_key)
    intentional_shift = reg_a != reg_b

    warnings: list[str] = []
    repair_action = "ok"
    rec_model: Optional[str] = None

    if not intentional_shift and luma_delta > max_luma_delta:
        warnings.append(
            f"Unexpected exposure jump dL*={luma_delta:.1f} > {max_luma_delta:.1f} within '{reg_b}' register"
        )
        repair_action = "kontext_color_regrade"
        rec_model = "flux-kontext-pro"

    if shared and not intentional_shift and subject_ssim < min_subject_ssim and hist_sim < min_hist_sim:
        warnings.append(
            f"Shared character {list(shared)} drift: subject_ssim={subject_ssim:.3f} (<{min_subject_ssim:.2f}) "
            f"and color_hist={hist_sim:.3f} (<{min_hist_sim:.2f})"
        )
        repair_action = "kontext_subject_relock"
        rec_model = "flux-kontext-pro"

    return CutContinuityMetrics(
        from_shot_id=shot_a.shot_id,
        to_shot_id=shot_b.shot_id,
        relation=relation,
        shared_characters=shared,
        from_register=reg_a,
        to_register=reg_b,
        intentional_register_shift=intentional_shift,
        frame_ssim=frame_ssim,
        subject_ssim=subject_ssim,
        color_hist_similarity=hist_sim,
        luminance_delta_l=luma_delta,
        bt709_luma_delta=bt709_delta,
        warmth_delta=warmth_delta,
        mean_lab_de2000=lab_de,
        passed=len(warnings) == 0,
        warnings=tuple(warnings),
        repair_action=repair_action,
        recommended_bfl_model=rec_model,
    )


def _shot_anchor_palette_de2000(
    image_path: Path, shot: ShotSpec, characters: dict[str, CharacterRef]
) -> dict[str, dict[str, Any]]:
    """Compute smallest Sharma CIEDE2000 against each referenced character's locked hex palette."""
    out: dict[str, dict[str, Any]] = {}
    for ref_name in shot.character_refs:
        char = characters.get(ref_name)
        if not char or not char.anchor_hex_palette:
            continue
        best_hex = char.anchor_hex_palette[0]
        best_de = float("inf")
        for hx in char.anchor_hex_palette:
            de = min_palette_distance(image_path, hx)
            if de < best_de:
                best_de = de
                best_hex = hx
        out[ref_name] = {
            "best_anchor_hex": best_hex.upper(),
            "best_de2000": round(best_de, 3),
            "within_threshold": best_de <= DEFAULT_MAX_DE2000,
        }
    return out


def audit_sequence_continuity(
    storyboard: Storyboard,
    frame_paths: dict[str, Path],
    *,
    out_json: Optional[Path] = None,
    max_de2000: float = DEFAULT_MAX_DE2000,
    max_luma_delta: float = DEFAULT_MAX_LUMA_DELTA,
    min_subject_ssim: float = DEFAULT_MIN_SUBJECT_SSIM,
    min_hist_sim: float = DEFAULT_MIN_HIST_SIM,
    grid_size: int = ANALYSIS_GRID_SIZE,
) -> dict[str, Any]:
    """Run full sequence continuity audit across shots, adjacent cuts, and character anchors.

    Produces deterministic, timestamp-free JSON suitable for CI regression gating
    and Studio Babelsberg colorist / VFX review.
    """
    missing = [s.shot_id for s in storyboard.shots if s.shot_id not in frame_paths]
    if missing:
        raise ValueError(f"Missing frame paths for storyboard shots: {missing}")

    shot_reports: list[dict[str, Any]] = []
    repair_queue: list[dict[str, Any]] = []
    first_seen_char: dict[str, tuple[ShotSpec, Path]] = {}
    anchor_links: list[dict[str, Any]] = []

    for shot in storyboard.shots:
        img_path = frame_paths[shot.shot_id]
        sig, _ = analyze_frame_signal(img_path, grid_size=grid_size, fallback_size=(shot.width, shot.height))
        res_ok, upscale, res_reason = resolution_gate(sig.width, sig.height, shot.width, shot.height)
        char_pal = _shot_anchor_palette_de2000(img_path, shot, storyboard.characters)

        warnings: list[str] = []
        repair_action = "ok"
        rec_model: Optional[str] = None
        if not res_ok:
            warnings.append(res_reason)
            repair_action = "rerender_resolution"
            rec_model = "flux-2-pro"

        worst_de = 0.0
        for char_name, c_info in char_pal.items():
            de_val = float(c_info["best_de2000"])
            worst_de = max(worst_de, de_val)
            if de_val > max_de2000:
                warnings.append(
                    f"Character '{char_name}' anchor {c_info['best_anchor_hex']} dE2000={de_val:.2f} > {max_de2000:.1f}"
                )
                if repair_action == "ok":
                    repair_action = "kontext_color_regrade"
                    rec_model = "flux-kontext-pro"

        if sig.highlight_clip_ratio > 0.25:
            warnings.append(f"Highlight clipping {sig.highlight_clip_ratio:.1%} > 25%")
        if sig.shadow_crush_ratio > 0.65:
            warnings.append(f"Shadow crush {sig.shadow_crush_ratio:.1%} > 65%")

        shot_passed = len(warnings) == 0
        # Score in [0, 100]: starts at 100, penalizes resolution miss, dE2000 excess, clipping.
        score = 100.0
        if not res_ok:
            score -= 35.0
        if worst_de > max_de2000:
            score -= min(40.0, (worst_de - max_de2000) * 3.0)
        elif worst_de > 0.0:
            score -= min(8.0, worst_de * 1.2)
        if sig.highlight_clip_ratio > 0.25:
            score -= 10.0
        score = round(max(0.0, min(100.0, score)), 1)

        shot_entry = {
            "shot_id": shot.shot_id,
            "scene_title": shot.scene_title,
            "model": shot.model.value,
            "lighting_register": classify_lighting_register(shot.lighting_key),
            "resolution_ok": res_ok,
            "upscale_factor": upscale,
            "signal": sig.to_dict(),
            "character_palette_de2000": char_pal,
            "worst_anchor_de2000": round(worst_de, 3),
            "continuity_score": score,
            "passed": shot_passed,
            "warnings": warnings,
            "repair_action": repair_action,
            "recommended_bfl_model": rec_model,
        }
        shot_reports.append(shot_entry)
        if not shot_passed:
            repair_queue.append(
                {
                    "shot_id": shot.shot_id,
                    "repair_action": repair_action,
                    "recommended_bfl_model": rec_model,
                    "reasons": list(warnings),
                }
            )

        # Shared-character anchor comparison for shots after first appearance
        for ref in shot.character_refs:
            if ref in first_seen_char:
                anchor_shot, anchor_path = first_seen_char[ref]
                link = compare_shot_pair(
                    anchor_shot,
                    anchor_path,
                    shot,
                    img_path,
                    relation=f"character_anchor:{ref}",
                    max_luma_delta=max_luma_delta,
                    min_subject_ssim=min_subject_ssim,
                    min_hist_sim=min_hist_sim,
                    grid_size=grid_size,
                )
                anchor_links.append(link.to_dict())
            else:
                first_seen_char[ref] = (shot, img_path)

    adjacent_cuts: list[dict[str, Any]] = []
    for shot_a, shot_b in zip(storyboard.shots, storyboard.shots[1:]):
        cut = compare_shot_pair(
            shot_a,
            frame_paths[shot_a.shot_id],
            shot_b,
            frame_paths[shot_b.shot_id],
            relation="adjacent_cut",
            max_luma_delta=max_luma_delta,
            min_subject_ssim=min_subject_ssim,
            min_hist_sim=min_hist_sim,
            grid_size=grid_size,
        )
        cut_dict = cut.to_dict()
        adjacent_cuts.append(cut_dict)
        if not cut.passed:
            repair_queue.append(
                {
                    "shot_id": shot_b.shot_id,
                    "repair_action": cut.repair_action,
                    "recommended_bfl_model": cut.recommended_bfl_model,
                    "reasons": list(cut.warnings),
                }
            )

    mean_shot_score = (
        round(sum(s["continuity_score"] for s in shot_reports) / len(shot_reports), 1)
        if shot_reports
        else 0.0
    )
    cut_pass_rate = (
        round(sum(1 for c in adjacent_cuts if c["passed"]) / len(adjacent_cuts), 4)
        if adjacent_cuts
        else 1.0
    )
    all_passed = (
        all(s["passed"] for s in shot_reports)
        and all(c["passed"] for c in adjacent_cuts)
        and all(a["passed"] for a in anchor_links)
    )

    report: dict[str, Any] = redact_secrets(
        {
            "schema_version": 1,
            "project_title": storyboard.project_title,
            "track": storyboard.track.value,
            "thresholds": {
                "max_de2000": max_de2000,
                "max_luma_delta": max_luma_delta,
                "min_subject_ssim": min_subject_ssim,
                "min_hist_sim": min_hist_sim,
            },
            "summary": {
                "shots_audited": len(shot_reports),
                "adjacent_cuts_audited": len(adjacent_cuts),
                "character_anchor_links": len(anchor_links),
                "sequence_score_100": mean_shot_score,
                "adjacent_cut_pass_rate": cut_pass_rate,
                "repair_queue_count": len(repair_queue),
                "all_passed": all_passed,
            },
            "shots": shot_reports,
            "adjacent_cuts": adjacent_cuts,
            "character_anchor_links": anchor_links,
            "repair_queue": repair_queue,
        }
    )

    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    return report
