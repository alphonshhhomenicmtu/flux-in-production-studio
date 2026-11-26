"""End-to-end FLUX: In Production storyboard -> generation -> consistency -> assembly pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.assembler import AssemblyPlan, assemble_film
from src.bfl_client import BFLClient, BFLConfig, GenerationResult
from src.consistency import PaletteDriftReport, check_shot_consistency
from src.storyboard import Storyboard, load_storyboard, validate_storyboard


@dataclass(frozen=True)
class PipelineResult:
    """Full execution summary for a FLUX: In Production pipeline run."""

    storyboard: Storyboard
    generation_results: list[GenerationResult]
    consistency_reports: list[PaletteDriftReport]
    assembly_plan: AssemblyPlan
    all_consistency_passed: bool


def run_pipeline(
    storyboard_path: Path,
    out_dir: Path,
    mock_mode: bool = True,
    dry_run_ffmpeg: bool = True,
    max_palette_delta: float = 0.45,
    audio_bed_path: Path | None = None,
) -> PipelineResult:
    """Validate storyboard, generate shots via BFL, check consistency, and build assembly plan."""
    storyboard = load_storyboard(storyboard_path)
    errors = validate_storyboard(storyboard)
    if errors:
        raise ValueError("Storyboard validation failed:\n- " + "\n- ".join(errors))

    client = BFLClient(BFLConfig(mock_mode=mock_mode))
    frames_dir = out_dir / "frames"
    gen_results: list[GenerationResult] = []
    consistency_reports: list[PaletteDriftReport] = []

    for shot in storyboard.shots:
        gen_res = client.generate_shot(
            shot=shot,
            out_dir=frames_dir,
            characters=storyboard.characters,
        )
        gen_results.append(gen_res)

        report = check_shot_consistency(
            image_path=gen_res.artifact_path,
            shot=shot,
            characters=storyboard.characters,
            max_delta=max_palette_delta,
        )
        consistency_reports.append(report)

    assembly_plan = assemble_film(
        storyboard=storyboard,
        gen_results=gen_results,
        consistency_reports=consistency_reports,
        out_dir=out_dir,
        audio_bed_path=audio_bed_path,
        dry_run=dry_run_ffmpeg,
    )

    return PipelineResult(
        storyboard=storyboard,
        generation_results=gen_results,
        consistency_reports=consistency_reports,
        assembly_plan=assembly_plan,
        all_consistency_passed=all(r.passed for r in consistency_reports),
    )
