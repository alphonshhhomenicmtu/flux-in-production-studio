"""Tests for BFL async polling, reference chaining, credit-cap ledger, broadcast QA, and security."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
import re
from urllib import error as urlerror

import pytest

from scripts.run_bfl_production import main as prod_cli_main, run_production
from src.bfl_client import (
    BFLClient,
    BFLConfig,
    BFLSubmitUncertainError,
    CreditCapExceededError,
    CreditCapLedger,
    estimate_shot_cost_usd,
    planned_shot_cost_usd,
    write_solid_png,
)
from src.consistency import inspect_png_metrics
from src.master_qa import (
    BroadcastSpec,
    MP4ProbeResult,
    audit_master,
    generate_contact_sheet,
    parse_ebur128_lufs,
)
from src.storyboard import CharacterRef, FluxModel, ShotSpec


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class _FakeHTTPResponse:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_bfl_async_polling_pending_to_ready_with_exponential_backoff(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BFL_API_KEY", "test-key-ephemeral")
    sample_png = write_solid_png(tmp_path / "sample_src.png", 64, 36, (30, 40, 50)).read_bytes()
    sleep_calls: list[float] = []
    poll_states = iter(
        [
            {"status": "Pending"},
            {"status": "Pending"},
            {"status": "Ready", "result": {"sample": "https://mock.bfl.local/img.png"}},
        ]
    )

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if url.endswith("/v1/flux-2-pro"):
            return _FakeHTTPResponse(
                json.dumps({"id": "req-123", "polling_url": "https://mock.bfl.local/poll/req-123"}).encode()
            )
        if "poll/req-123" in url:
            return _FakeHTTPResponse(json.dumps(next(poll_states)).encode())
        if "img.png" in url:
            return _FakeHTTPResponse(sample_png)
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    client = BFLClient(
        config=BFLConfig(
            mock_mode=False,
            poll_interval_sec=1.0,
            backoff_factor=2.0,
            max_poll_interval_sec=10.0,
            timeout_sec=30.0,
            poll_jitter_ratio=0.0,
        ),
        sleep_fn=sleep_calls.append,
    )
    shot = ShotSpec(shot_id="POLL_01", scene_title="Poll", prompt="Cinema", width=64, height=36, seed=99)
    res = client.generate_shot(shot, tmp_path / "out")
    assert res.status == "Ready"
    assert res.mocked is False
    assert res.request_id == "req-123"
    assert res.seed == 99
    assert res.metadata["polls"] == 3
    assert sleep_calls == [1.0, 2.0]
    assert res.artifact_path.read_bytes() == sample_png


def test_bfl_polling_error_status_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", "test-key-ephemeral")

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "/v1/" in url:
            return _FakeHTTPResponse(
                json.dumps({"id": "req-err", "polling_url": "https://mock.bfl.local/poll/err"}).encode()
            )
        return _FakeHTTPResponse(json.dumps({"status": "Error", "detail": "nsfw"}).encode())

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    client = BFLClient(config=BFLConfig(mock_mode=False, poll_interval_sec=0.01), sleep_fn=lambda _: None)
    shot = ShotSpec(shot_id="ERR_01", scene_title="Err", prompt="Test", width=64, height=36)
    with pytest.raises(RuntimeError, match="BFL generation failed"):
        client.generate_shot(shot, tmp_path)


def test_bfl_polling_timeout_raises(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", "test-key-ephemeral")

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "/v1/" in url:
            return _FakeHTTPResponse(
                json.dumps({"id": "req-to", "polling_url": "https://mock.bfl.local/poll/to"}).encode()
            )
        return _FakeHTTPResponse(json.dumps({"status": "Pending"}).encode())

    ticks = iter([0.0, 0.1, 0.2, 5.0])
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    monkeypatch.setattr("src.bfl_client.time.monotonic", lambda: next(ticks, 10.0))

    client = BFLClient(
        config=BFLConfig(mock_mode=False, poll_interval_sec=0.01, timeout_sec=1.0),
        sleep_fn=lambda _: None,
    )
    shot = ShotSpec(shot_id="TO_01", scene_title="Timeout", prompt="Test", width=64, height=36)
    with pytest.raises(TimeoutError, match="Timed out waiting for BFL generation"):
        client.generate_shot(shot, tmp_path)


def test_bfl_submit_post_is_never_retried_on_network_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", "test-key-ephemeral")
    sample_png = write_solid_png(tmp_path / "retry_src.png", 64, 36, (10, 20, 30)).read_bytes()
    attempts = {"submit": 0}
    sleeps: list[float] = []

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "/v1/" in url:
            attempts["submit"] += 1
            if attempts["submit"] < 2:
                raise urlerror.URLError("transient 503")
            return _FakeHTTPResponse(
                json.dumps({"id": "req-retry", "polling_url": "https://mock.bfl.local/poll/retry"}).encode()
            )
        if "poll/retry" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://mock.bfl.local/ok.png"}}).encode()
            )
        return _FakeHTTPResponse(sample_png)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, poll_interval_sec=0.5, backoff_factor=2.0, max_retries=3),
        sleep_fn=sleeps.append,
    )
    shot = ShotSpec(shot_id="RET_01", scene_title="Retry", prompt="Test", width=64, height=36)
    ledger = CreditCapLedger(ledger_path=tmp_path / "ledger.jsonl", max_usd=5.0)
    client.ledger = ledger
    # A POST that gets no answer may already be billed, so it is never sent twice.
    with pytest.raises(BFLSubmitUncertainError, match="Check the BFL dashboard"):
        client.generate_shot(shot, tmp_path / "out")
    assert attempts["submit"] == 1
    assert sleeps == []
    rows = ledger.entries
    assert [row["status"] for row in rows] == ["SubmitUncertain"]
    assert rows[0]["estimated_cost_usd"] > 0  # the cap still counts the possible charge


def test_credit_cap_ledger_jsonl_persistence_and_cutoff(tmp_path: Path) -> None:
    ledger_path = tmp_path / "credit_ledger.jsonl"
    ledger = CreditCapLedger(ledger_path=ledger_path, max_usd=0.10)
    ledger.record("S1", "flux-2-pro", "req-1", 101, 0.05, mocked=False)
    ledger.record("S2", "flux-kontext-pro", "req-2", 102, 0.04, mocked=False)

    reloaded = CreditCapLedger(ledger_path=ledger_path, max_usd=0.10)
    assert reloaded.total_spent_usd == 0.09
    assert reloaded.remaining_usd == 0.01

    with pytest.raises(CreditCapExceededError, match="Credit cap exceeded"):
        reloaded.assert_within_budget("S3", "flux-2-pro", 0.05)


def test_credit_cap_enforced_by_bfl_client_before_api_call(tmp_path: Path) -> None:
    ledger = CreditCapLedger(ledger_path=tmp_path / "ledger.jsonl", max_usd=0.52)
    client = BFLClient(
        config=BFLConfig(mock_mode=True, charge_mock_budget=True),
        ledger=ledger,
    )
    shot1 = ShotSpec(shot_id="S1", scene_title="Frame", prompt="Run", model=FluxModel.FLUX_2_PRO, width=64, height=36)
    shot2 = ShotSpec(shot_id="S2", scene_title="Video", prompt="Fire", model=FluxModel.FLUX_3_VIDEO, width=64, height=36)

    client.generate_shot(shot1, tmp_path / "frames")
    assert ledger.total_spent_usd == planned_shot_cost_usd(shot1, has_reference=False)
    assert ledger.total_spent_usd == estimate_shot_cost_usd(FluxModel.FLUX_2_PRO, 64, 48)

    with pytest.raises(CreditCapExceededError):
        client.generate_shot(shot2, tmp_path / "frames")
    assert not (tmp_path / "frames" / "S2.png").exists()


def test_credit_cap_negative_budget_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="max_usd must be >= 0"):
        CreditCapLedger(ledger_path=tmp_path / "bad.jsonl", max_usd=-1.0)


def test_character_and_style_reference_chaining_payload(tmp_path: Path) -> None:
    ref_png = write_solid_png(tmp_path / "anchor.png", 32, 32, (40, 50, 60))
    chars = {
        "lead": CharacterRef(
            name="lead",
            description="Charcoal coat runner",
            anchor_hex_palette=["#28323C"],
            reference_image_path=str(ref_png),
        )
    }
    shot = ShotSpec(
        shot_id="CHAIN_01",
        scene_title="Chained",
        prompt="Runner in mist",
        model=FluxModel.FLUX_KONTEXT_PRO,
        seed=555,
        character_refs=["lead"],
    )
    client = BFLClient(BFLConfig(mock_mode=True))
    payload, ref_label = client.build_payload(shot, characters=chars)
    assert payload["seed"] == 555
    assert ref_label == "character:lead"
    assert base64.b64decode(payload["input_image"]) == ref_png.read_bytes()

    # Fallback to previous shot artifact when character has no static reference_image_path
    chars_no_static = {
        "lead": CharacterRef(name="lead", description="Runner", anchor_hex_palette=["#28323C"])
    }
    prev_png = write_solid_png(tmp_path / "prev_bb001.png", 32, 32, (40, 50, 60))
    payload2, ref_label2 = client.build_payload(
        shot, characters=chars_no_static, previous_frames={"lead": prev_png}
    )
    assert ref_label2 == "chained:lead"
    assert base64.b64decode(payload2["input_image"]) == prev_png.read_bytes()


def test_master_qa_passes_valid_broadcast_mp4_and_writes_artifacts(tmp_path: Path) -> None:
    f1 = write_solid_png(tmp_path / "f1.png", 64, 36, (43, 45, 56))
    f2 = write_solid_png(tmp_path / "f2.png", 64, 36, (140, 47, 27))
    manifest_path = tmp_path / "shot_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "shot_id": "S1",
                        "flux_model": "flux-kontext-pro",
                        "seed": 101,
                        "duration_sec": 4.0,
                        "artifact_path": str(f1),
                        "consistency": {"passed": True, "dominant_hex": "#2B2D38"},
                    },
                    {
                        "shot_id": "S2",
                        "flux_model": "flux-2-pro",
                        "seed": 102,
                        "duration_sec": 4.5,
                        "artifact_path": str(f2),
                        "consistency": {"passed": True, "dominant_hex": "#8C2F1B"},
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    fake_probe = lambda _p: MP4ProbeResult(  # noqa: E731
        width=1920,
        height=1080,
        fps=24.0,
        duration_sec=8.5,
        integrated_lufs=-14.2,
        video_codec="h264",
        audio_codec="aac",
        probe_backend="mock",
    )
    report_path = tmp_path / "qa_report.json"
    sheet_path = tmp_path / "contact_sheet.png"
    report = audit_master(
        mp4_path=tmp_path / "master.mp4",
        spec=BroadcastSpec(),
        manifest_path=manifest_path,
        report_out_path=report_path,
        contact_sheet_out_path=sheet_path,
        probe_fn=fake_probe,
    )
    assert report.passed is True
    assert report.resolution_ok is True
    assert report.fps_ok is True
    assert report.duration_ok is True
    assert report.lufs_ok is True
    assert report_path.exists()
    assert sheet_path.exists()
    w, h, _ = inspect_png_metrics(sheet_path)
    assert w > 0 and h > 0


@pytest.mark.parametrize(
    ("override", "expected_flag"),
    [
        ({"width": 1280, "height": 720}, "resolution_ok"),
        ({"fps": 30.0}, "fps_ok"),
        ({"duration_sec": 135.0}, "duration_ok"),
        ({"integrated_lufs": -9.5}, "lufs_ok"),
        ({"integrated_lufs": None}, "lufs_ok"),
    ],
)
def test_master_qa_detects_broadcast_violations(
    tmp_path: Path, override: dict[str, object], expected_flag: str
) -> None:
    base = {
        "width": 1920,
        "height": 1080,
        "fps": 24.0,
        "duration_sec": 13.5,
        "integrated_lufs": -14.0,
        "video_codec": "h264",
        "audio_codec": "aac",
        "probe_backend": "mock",
    }
    base.update(override)
    report = audit_master(
        mp4_path=tmp_path / "bad.mp4",
        spec=BroadcastSpec(),
        probe_fn=lambda _p: MP4ProbeResult(**base),  # type: ignore[arg-type]
    )
    assert report.passed is False
    assert getattr(report, expected_flag) is False
    assert len(report.warnings) >= 1


def test_parse_ebur128_lufs_and_contact_sheet_grid(tmp_path: Path) -> None:
    sample_stderr = (
        "[Parsed_ebur128_0 @ 0x1] Summary:\n"
        "  Integrated loudness:\n"
        "    I:         -14.2 LUFS\n"
        "    Threshold: -24.5 LUFS\n"
    )
    assert parse_ebur128_lufs(sample_stderr) == -14.2
    assert parse_ebur128_lufs("no loudness summary") is None

    frames = [
        write_solid_png(tmp_path / f"s{i}.png", 64, 36, (i * 40, 20, 80))
        for i in range(4)
    ]
    sheet = generate_contact_sheet(frames, tmp_path / "sheet.png", columns=2, thumb_width=160, thumb_height=90)
    w, h, _ = inspect_png_metrics(sheet)
    assert w == 2 * 160 + 3 * 8
    assert h == 2 * 90 + 3 * 8


def test_zero_hardcoded_api_keys_in_source_and_scripts() -> None:
    secret_patterns = [
        re.compile(r"bfl_[A-Za-z0-9]{16,}"),
        re.compile(r"sk-[A-Za-z0-9]{20,}"),
        re.compile(r"AIza[0-9A-Za-z_-]{25,}"),
        re.compile(r"BFL_API_KEY\s*=\s*['\"][^'\"]+['\"]"),
    ]
    for folder in (PROJECT_ROOT / "src", PROJECT_ROOT / "scripts"):
        for py_file in folder.glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for pat in secret_patterns:
                assert not pat.search(content), f"Potential hardcoded secret in {py_file}: {pat.pattern}"


def test_run_bfl_production_e2e_dry_run_and_budget_cutoff(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    out_dir = tmp_path / "prod_run"
    rc = prod_cli_main(
        [
            "--storyboard",
            str(PROJECT_ROOT / "examples/babelsberg_heaven_hell.json"),
            "--out",
            str(out_dir),
            "--max-usd",
            "250.0",
            "--charge-mock-budget",
        ]
    )
    assert rc == 0
    assert (out_dir / "credit_ledger.jsonl").exists()
    assert (out_dir / "contact_sheet.png").exists()
    assert (out_dir / "shot_manifest.json").exists()

    # Budget too low for 3 shots (0.04 + 0.05 + 0.50 = 0.59) must abort cleanly
    with pytest.raises(CreditCapExceededError):
        run_production(
            storyboard_path=PROJECT_ROOT / "examples/babelsberg_heaven_hell.json",
            out_dir=tmp_path / "over_budget",
            max_usd=0.10,
            force_mock=True,
            charge_mock_budget=True,
        )
