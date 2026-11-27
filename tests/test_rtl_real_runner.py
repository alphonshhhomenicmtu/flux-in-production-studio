"""Offline tests for the Nov 30 RTL credit runner. No network and no API key."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_real_rtl_credits import (
    HARD_CREDIT_CAP_USD,
    assert_hard_cap,
    build_rtl_storyboard,
    main as rtl_main,
    package_cost_usd,
    run_rtl_credits,
    shot_role,
)
from src.bfl_client import CreditCapExceededError, urlrequest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_package_shape_is_anchor_four_stills_and_one_video() -> None:
    board = build_rtl_storyboard()
    roles = [shot_role(shot.shot_id) for shot in board.shots]
    assert roles == [
        "character_anchor",
        "cinema_still",
        "cinema_still",
        "cinema_still",
        "cinema_still",
        "flux_video",
    ]
    models = [shot.model.value for shot in board.shots]
    assert models[0] == "flux-2-pro"
    assert models[1:5] == [
        "flux-kontext-pro",
        "flux-2-pro",
        "flux-kontext-pro",
        "flux-2-pro",
    ]
    assert models[5] == "flux-3-video"
    assert all(shot.width == 1920 and shot.height == 1080 and shot.fps == 24 for shot in board.shots)
    assert 30.0 <= board.total_duration_sec <= 60.0
    assert package_cost_usd(board) < HARD_CREDIT_CAP_USD


def test_hard_cap_rejects_anything_above_250() -> None:
    assert assert_hard_cap(250) == 250
    with pytest.raises(ValueError, match="hard"):
        assert_hard_cap(250.01)
    with pytest.raises(ValueError, match="hard"):
        assert_hard_cap(300)


def test_dry_run_ignores_api_key_and_never_opens_the_network(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BFL_API_KEY", "bfl_test_key_should_not_leak_anywhere")

    def explode(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("dry-run opened the network")

    monkeypatch.setattr(urlrequest, "urlopen", explode)
    summary = run_rtl_credits(tmp_path / "dry", live=False, env={"BFL_API_KEY": "bfl_test_key_should_not_leak_anywhere"})
    manifest = json.loads(Path(str(summary["manifest"])).read_text(encoding="utf-8"))
    assert summary["mode"] == "dry-run"
    assert manifest["anchor_count"] == 1
    assert manifest["cinema_still_count"] == 4
    assert manifest["video_count"] == 1
    assert len(manifest["shots"]) == 6
    assert all(shot["request_id"].startswith("mock-") for shot in manifest["shots"])
    assert all(shot["mocked"] is True for shot in manifest["shots"])
    note = Path(str(summary["workflow_note"])).read_text(encoding="utf-8")
    script = Path(str(summary["ffmpeg_script"])).read_text(encoding="utf-8")
    assert "1920:1080" in script
    assert "fps=24" in script
    assert "-r 24" in script
    assert "libx264" in script
    assert "yuv420p" in script
    assert "bfl_test_key_should_not_leak_anywhere" not in note
    assert "bfl_test_key_should_not_leak_anywhere" not in script
    assert "bfl_test_key_should_not_leak_anywhere" not in json.dumps(manifest)
    for shot in manifest["shots"]:
        assert shot["request_id"] in note
    assert "render_rtl_1080p24.sh" in note
    assert manifest["max_usd"] == 250.0
    assert (tmp_path / "dry" / "credit_ledger.jsonl").exists()


def test_live_without_key_refuses_mock_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="BFL_API_KEY"):
        run_rtl_credits(tmp_path / "live", live=True, env={})


def test_cli_dry_run_and_over_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    out_dir = tmp_path / "cli"
    assert rtl_main(["--out", str(out_dir)]) == 0
    assert (out_dir / "RTL_WORKFLOW_NOTE.md").exists()
    assert rtl_main(["--out", str(tmp_path / "too-high"), "--max-usd", "300"]) == 2
    with pytest.raises(CreditCapExceededError):
        run_rtl_credits(tmp_path / "tight", live=False, max_usd=0.10, env={})


def test_template_file_is_one_page_and_has_the_required_fields() -> None:
    text = (PROJECT_ROOT / "docs" / "RTL_WORKFLOW_NOTE_TEMPLATE.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 40
    for token in ("{{anchor_model}}", "{{anchor_seed}}", "{{reference_image}}", "{{prompt_diffs}}", "{{ffmpeg_command}}"):
        assert token in text
