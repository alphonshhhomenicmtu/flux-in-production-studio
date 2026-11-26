"""Unit and integration tests for the FLUX: In Production pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.assembler import build_ffmpeg_command
from src.bfl_client import BFLClient, BFLConfig, write_solid_png
from src.cli import main as cli_main
from src.consistency import check_shot_consistency, inspect_png_metrics
from src.pipeline import run_pipeline
from src.storyboard import (
    CharacterRef,
    FluxModel,
    ShotSpec,
    Storyboard,
    TrackType,
    load_storyboard,
    validate_storyboard,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_example_storyboards_validate() -> None:
    for rel in ("examples/babelsberg_heaven_hell.json", "examples/rtl_stortebeker.json"):
        sb = load_storyboard(PROJECT_ROOT / rel)
        errors = validate_storyboard(sb)
        assert errors == [], f"Unexpected validation errors in {rel}: {errors}"
        assert sb.target_fps == 24
        assert sb.total_duration_sec <= 120.0


def test_storyboard_validation_catches_errors() -> None:
    bad_sb = Storyboard(
        project_title="Invalid Test",
        track=TrackType.BABELSBERG,
        target_fps=30,
        characters={
            "hero": CharacterRef(
                name="hero",
                description="Lead",
                anchor_hex_palette=["NOT_HEX"],
            )
        },
        shots=[
            ShotSpec(
                shot_id="S1",
                scene_title="Too long",
                prompt="Run",
                duration_sec=130.0,
                fps=24,
                character_refs=["missing_char"],
            ),
            ShotSpec(
                shot_id="S1",
                scene_title="Dup",
                prompt="",
                duration_sec=2.0,
                fps=24,
            ),
        ],
    )
    errors = validate_storyboard(bad_sb)
    joined = "\n".join(errors)
    assert "target_fps must be 24" in joined
    assert "exceeds 120s" in joined
    assert "invalid hex color" in joined
    assert "duplicate shot_id" in joined
    assert "unknown character 'missing_char'" in joined
    assert "prompt must not be empty" in joined


def test_bfl_mock_client_is_deterministic_and_zero_cost(tmp_path: Path) -> None:
    shot = ShotSpec(
        shot_id="MOCK_01",
        scene_title="Deterministic frame",
        prompt="Runner in mist",
        model=FluxModel.FLUX_2_PRO,
        width=64,
        height=36,
        seed=777,
        character_refs=["runner"],
    )
    chars = {
        "runner": CharacterRef(
            name="runner",
            description="Runner",
            anchor_hex_palette=["#2B2D38"],
        )
    }
    client = BFLClient(BFLConfig(mock_mode=True))
    res1 = client.generate_shot(shot, tmp_path / "run1", characters=chars)
    res2 = client.generate_shot(shot, tmp_path / "run2", characters=chars)

    assert res1.mocked is True
    assert res1.request_id == res2.request_id
    assert res1.artifact_path.read_bytes() == res2.artifact_path.read_bytes()

    w, h, _rgb = inspect_png_metrics(res1.artifact_path)
    assert (w, h) == (64, 36)


def test_bfl_live_mode_requires_api_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    shot = ShotSpec(shot_id="LIVE_01", scene_title="Live", prompt="Test", width=64, height=36)
    client = BFLClient(BFLConfig(mock_mode=False))
    with pytest.raises(RuntimeError, match="Missing BFL API key"):
        client.generate_shot(shot, tmp_path)


def test_consistency_checker_detects_drift_and_resolution_mismatch(tmp_path: Path) -> None:
    chars = {
        "lead": CharacterRef(
            name="lead",
            description="Dark slate coat",
            anchor_hex_palette=["#102030"],
        )
    }
    shot = ShotSpec(
        shot_id="C_01",
        scene_title="Check",
        prompt="Slate coat",
        width=128,
        height=72,
        character_refs=["lead"],
    )

    good_png = write_solid_png(tmp_path / "good.png", 128, 72, (16, 32, 48))
    good_report = check_shot_consistency(good_png, shot, chars, max_delta=0.15)
    assert good_report.passed is True
    assert good_report.max_palette_delta == 0.0

    bad_color_png = write_solid_png(tmp_path / "drift.png", 128, 72, (255, 240, 220))
    drift_report = check_shot_consistency(bad_color_png, shot, chars, max_delta=0.20)
    assert drift_report.passed is False
    assert any("palette drift" in w for w in drift_report.warnings)

    bad_res_png = write_solid_png(tmp_path / "bad_res.png", 64, 36, (16, 32, 48))
    res_report = check_shot_consistency(bad_res_png, shot, chars, max_delta=0.20)
    assert res_report.passed is False
    assert res_report.resolution_ok is False


def test_end_to_end_pipeline_and_ffmpeg_plan(tmp_path: Path) -> None:
    out_dir = tmp_path / "dist"
    result = run_pipeline(
        storyboard_path=PROJECT_ROOT / "examples/babelsberg_heaven_hell.json",
        out_dir=out_dir,
        mock_mode=True,
        dry_run_ffmpeg=True,
    )
    assert result.all_consistency_passed is True
    assert len(result.generation_results) == 3
    assert result.assembly_plan.manifest_json.exists()
    assert result.assembly_plan.ffmpeg_script.exists()

    manifest = json.loads(result.assembly_plan.manifest_json.read_text(encoding="utf-8"))
    assert manifest["track"] == "studio_babelsberg"
    assert manifest["target_fps"] == 24
    assert manifest["target_lufs"] == -14.0
    assert manifest["all_consistency_passed"] is True
    assert len(manifest["shots"]) == 3

    cmd = build_ffmpeg_command(
        storyboard=result.storyboard,
        frame_paths=[r.artifact_path for r in result.generation_results],
        output_mp4=out_dir / "out.mp4",
    )
    cmd_str = " ".join(cmd)
    assert "scale=1920:1080" in cmd_str
    assert "fps=24" in cmd_str
    assert "yuv420p" in cmd_str
    assert "loudnorm=I=-14.0:TP=-1.5:LRA=11" in cmd_str


def test_cli_validate_and_run(tmp_path: Path) -> None:
    sb_path = PROJECT_ROOT / "examples/rtl_stortebeker.json"
    assert cli_main(["validate", "--storyboard", str(sb_path)]) == 0
    out_dir = tmp_path / "cli_out"
    assert cli_main(["run", "--storyboard", str(sb_path), "--out", str(out_dir), "--mock"]) == 0
    assert (out_dir / "shot_manifest.json").exists()
    assert (out_dir / "render_master.sh").exists()
