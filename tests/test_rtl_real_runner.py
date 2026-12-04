"""Offline tests for the Nov 30 RTL credit runner. No network and no API key."""

from __future__ import annotations

import io
import json
from pathlib import Path
from urllib import error as urlerror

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
from src.bfl_client import BFLClient, BFLConfig, CreditCapExceededError, urlrequest, write_solid_png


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
    assert (tmp_path / "dry" / "credit_ledger.dry-run.jsonl").exists()
    assert not (tmp_path / "dry" / "credit_ledger.jsonl").exists()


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


class _StopClient:
    """Records a billed row, then fails on a named later shot."""

    def __init__(self, fail_on: str | None = None) -> None:
        self.fail_on = fail_on
        self.calls: list[str] = []
        self.ledger = None

    def generate_shot(self, shot, out_dir, characters=None, previous_frames=None):
        from src.bfl_client import GenerationResult, write_solid_png

        self.calls.append(shot.shot_id)
        if shot.shot_id == self.fail_on:
            raise RuntimeError(f"fail {shot.shot_id}")
        path = out_dir / f"{shot.shot_id}.png"
        write_solid_png(path, 8, 8, (12, 24, 36))
        request_id = f"req-{shot.shot_id}"
        if self.ledger is not None:
            self.ledger.record(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=request_id,
                seed=shot.seed,
                estimated_cost_usd=0.05,
                mocked=False,
                status="Ready",
            )
        return GenerationResult(
            shot_id=shot.shot_id,
            model=shot.model.value,
            request_id=request_id,
            status="Ready",
            artifact_path=path,
            width=shot.width,
            height=shot.height,
            seed=shot.seed,
            mocked=False,
            estimated_cost_usd=0.05,
        )


def test_resume_skips_completed_live_shots_and_does_not_rebill(tmp_path: Path) -> None:
    out = tmp_path / "resume"
    first = _StopClient(fail_on="RTL_K01")
    first_summary = run_rtl_credits(out, live=True, client=first, env={})
    # One failed still no longer throws away the shots already paid for.
    assert first.calls == ["RTL_ANCHOR", "RTL_K01", "RTL_F02", "RTL_K03", "RTL_F04", "RTL_VID"]
    assert first_summary["failed_shots"] == ["RTL_K01"]
    assert (out / "render_rtl_1080p24.sh").is_file()
    manifest = json.loads((out / "shot_manifest.json").read_text(encoding="utf-8"))
    k01 = next(row for row in manifest["shots"] if row["shot_id"] == "RTL_K01")
    assert k01["status"] == "failed"
    assert "fail RTL_K01" in k01["error"]
    assert "FAILED" in (out / "RTL_WORKFLOW_NOTE.md").read_text(encoding="utf-8")
    ledger_path = out / "credit_ledger.jsonl"
    first_rows = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
    assert "RTL_K01" not in [row["shot_id"] for row in first_rows]
    assert len(first_rows) == 5
    assert first_rows[0]["mocked"] is False

    second = _StopClient()
    summary = run_rtl_credits(out, live=True, client=second, env={})
    assert second.calls == ["RTL_K01"]
    assert summary["shots"] == 6
    assert summary["failed_shots"] == []
    assert (out / "render_rtl_1080p24.sh").is_file()
    rows = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
    assert [row["shot_id"] for row in rows].count("RTL_ANCHOR") == 1
    assert len(rows) == 6
    assert all(row["mocked"] is False for row in rows)
    assert not (out / "credit_ledger.dry-run.jsonl").exists()


class _BytesResponse:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_BytesResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_pending_job_resume_polls_the_accepted_id_without_a_second_post(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A crash after BFL accepts the job must poll that id on the next --live run."""
    monkeypatch.setenv("BFL_API_KEY", "test-key-ephemeral")
    sample = write_solid_png(tmp_path / "sample.png", 8, 8, (9, 18, 27)).read_bytes()
    posts: list[int] = []
    allow_ready = {"on": False}

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = req.full_url if hasattr(req, "full_url") else str(req)
        data = getattr(req, "data", None)
        if data:
            body = json.loads(data.decode("utf-8"))
            seed = int(body.get("seed", 321))
            posts.append(seed)
            payload = {
                "id": f"job-{seed}",
                "polling_url": f"https://mock.bfl.local/poll/{seed}",
            }
            return _BytesResponse(json.dumps(payload).encode("utf-8"))
        if "/poll/" in url:
            if not allow_ready["on"]:
                raise urlerror.URLError("crash before download")
            return _BytesResponse(
                json.dumps(
                    {
                        "status": "Ready",
                        "result": {"sample": "https://mock.bfl.local/sample.png"},
                    }
                ).encode("utf-8")
            )
        if str(url).endswith("sample.png"):
            return _BytesResponse(sample)
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)

    def make_client() -> BFLClient:
        return BFLClient(
            config=BFLConfig(
                mock_mode=False,
                poll_interval_sec=0.01,
                max_retries=2,
                timeout_sec=2.0,
            ),
            sleep_fn=lambda _delay: None,
        )

    out = tmp_path / "pending-resume"
    with pytest.raises(RuntimeError, match="failed after retries"):
        run_rtl_credits(out, live=True, client=make_client(), env={})

    ledger_path = out / "credit_ledger.jsonl"
    crashed = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
    assert len(crashed) == 1
    assert crashed[0]["shot_id"] == "RTL_ANCHOR"
    assert crashed[0]["status"] == "Pending"
    assert crashed[0]["request_id"] == "job-301"
    assert crashed[0]["seed"] == 301
    assert crashed[0]["polling_url"] == "https://mock.bfl.local/poll/301"
    assert crashed[0]["mocked"] is False
    assert posts == [301]
    assert not (out / "frames" / "RTL_ANCHOR.png").exists()
    assert not (out / "render_rtl_1080p24.sh").exists()

    allow_ready["on"] = True
    summary = run_rtl_credits(out, live=True, client=make_client(), env={})
    assert posts.count(301) == 1
    assert posts == [301, 311, 312, 313, 314, 321]
    assert summary["request_ids"][0] == "job-301"
    assert summary["total_spent_usd"] == summary["estimated_package_usd"]
    rows = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
    anchor_rows = [row for row in rows if row["request_id"] == "job-301"]
    assert [row["status"] for row in anchor_rows] == ["Pending", "Ready"]
    assert anchor_rows[1]["polling_url"] == "https://mock.bfl.local/poll/301"
    assert (out / "frames" / "RTL_ANCHOR.png").read_bytes() == sample
    assert (out / "render_rtl_1080p24.sh").is_file()


def test_dry_run_ledger_is_not_the_live_spend_file(tmp_path: Path) -> None:
    out = tmp_path / "ledgers"
    run_rtl_credits(out, live=False, env={})
    dry_path = out / "credit_ledger.dry-run.jsonl"
    dry_text = dry_path.read_text(encoding="utf-8")
    assert '"mocked": true' in dry_text
    assert "mock-" in dry_text
    assert not (out / "credit_ledger.jsonl").exists()
    snapshot = dry_text

    client = _StopClient()
    run_rtl_credits(out, live=True, client=client, env={})
    assert client.calls[0] == "RTL_ANCHOR"
    assert len(client.calls) == 6
    assert dry_path.read_text(encoding="utf-8") == snapshot
    live_rows = [
        json.loads(line)
        for line in (out / "credit_ledger.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(live_rows) == 6
    assert all(row["mocked"] is False for row in live_rows)
    assert all(not str(row["request_id"]).startswith("mock-") for row in live_rows)


def test_program_bed_loudnorm_hits_broadcast_spec(tmp_path: Path) -> None:
    import shutil
    import subprocess

    from src.master_qa import BroadcastSpec, audit_master

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg and ffprobe are required to probe the stitched master")

    out = tmp_path / "bed"
    summary = run_rtl_credits(out, live=False, env={})
    script = Path(str(summary["ffmpeg_script"])).read_text(encoding="utf-8")
    assert "anullsrc" not in script
    assert "loudnorm=I=-14.2:TP=-1.5:LRA=11" in script
    assert (out / "program_bed.wav").is_file()
    assert (out / "program_bed.wav").stat().st_size > 100_000
    subprocess.run(["bash", str(out / "render_rtl_1080p24.sh")], check=True, capture_output=True)
    report = audit_master(out / "master_1080p24.mp4", spec=BroadcastSpec())
    assert report.lufs_ok, report.warnings
    assert report.probe.integrated_lufs is not None
    assert abs(report.probe.integrated_lufs - (-14.2)) <= 1.0


def test_template_file_is_one_page_and_has_the_required_fields() -> None:
    text = (PROJECT_ROOT / "docs" / "RTL_WORKFLOW_NOTE_TEMPLATE.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 40
    for token in ("{{anchor_model}}", "{{anchor_seed}}", "{{reference_image}}", "{{prompt_diffs}}", "{{ffmpeg_command}}"):
        assert token in text
