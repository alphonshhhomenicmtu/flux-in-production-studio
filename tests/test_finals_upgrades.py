"""Adversarial, concurrency, crash-recovery, telemetry, and Web UI tests for Finals upgrades."""

from __future__ import annotations

import email.message
import io
import json
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any
from urllib import error as urlerror

import pytest

from scripts.run_bfl_production import (
    ResubmitBlockedError,
    estimate_storyboard_cost_micro_usd,
    main as prod_cli_main,
    run_production,
)
from src.bfl_client import (
    BFLAPIError,
    BFLClient,
    BFLConfig,
    BFLSubmitUncertainError,
    CreditCapExceededError,
    CreditCapLedger,
    SessionCapExceededError,
    write_solid_png,
)
from src.storyboard import FluxModel, ShotSpec, load_storyboard

ROOT = Path(__file__).resolve().parent.parent
FINAL_8SHOT_PATH = ROOT / "examples" / "babelsberg_final_8shot.json"
FAKE_KEY = "-".join(("unit", "finals", "fixture", "0002"))


class _FakeHTTPResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _http_error(url: str, code: int, body: str, headers: dict[str, str] | None = None) -> urlerror.HTTPError:
    msg = email.message.Message()
    for key, value in (headers or {}).items():
        msg[key] = value
    return urlerror.HTTPError(url, code, f"HTTP {code}", msg, io.BytesIO(body.encode("utf-8")))


def _sample_png_bytes(tmp_path: Path, name: str = "sample.png", rgb: tuple[int, int, int] = (27, 36, 50)) -> bytes:
    path = write_solid_png(tmp_path / name, 64, 64, rgb)
    return path.read_bytes()


def _kontext_shot(shot_id: str, seed: int) -> ShotSpec:
    return ShotSpec(
        shot_id=shot_id,
        scene_title=f"Scene {shot_id}",
        prompt=f"Deterministic studio frame {shot_id}",
        model=FluxModel.FLUX_KONTEXT_PRO,
        duration_sec=4.0,
        width=1920,
        height=1080,
        fps=24,
        seed=seed,
        camera_rig="50mm anamorphic",
        lighting_key="cool studio moonlight",
    )


def _klein3_shot(shot_id: str, seed: int) -> ShotSpec:
    return ShotSpec(
        shot_id=shot_id,
        scene_title=f"Klein {shot_id}",
        prompt=f"Fast pre-vis plate {shot_id}",
        model=FluxModel.FLUX_3_IMAGE_KLEIN,
        duration_sec=4.0,
        width=1920,
        height=1080,
        fps=24,
        seed=seed,
        camera_rig="35mm spherical",
        lighting_key="warm key light",
    )


def test_concurrent_distinct_shots_never_overshoot_ledger_cap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """10 threads racing distinct $0.04 shots against a $0.10 cap must admit exactly 2 and block 8."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    png_bytes = _sample_png_bytes(tmp_path)
    lock = threading.Lock()
    state = {"posts": 0}
    in_flight_barrier = threading.Barrier(2)

    def fake_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            with lock:
                state["posts"] += 1
                req_num = state["posts"]
            try:
                in_flight_barrier.wait(timeout=1.0)
            except threading.BrokenBarrierError:
                pass
            time.sleep(0.02)
            body = {
                "id": f"req-conc-{req_num}",
                "polling_url": f"https://api.bfl.ai/v1/get_result?id=req-conc-{req_num}",
                "cost": 4,
            }
            return _FakeHTTPResponse(json.dumps(body).encode("utf-8"))
        if "get_result" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/s.png"}}).encode("utf-8")
            )
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    ledger = CreditCapLedger(ledger_path=tmp_path / "credit_ledger.jsonl", max_usd=0.10)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, max_submits_per_minute=600.0, submit_burst=20),
        ledger=ledger,
        sleep_fn=lambda _d: None,
    )

    start_gate = threading.Barrier(10)
    successes: list[str] = []
    cap_errors: list[str] = []
    unexpected: list[Exception] = []
    res_lock = threading.Lock()

    def worker(idx: int) -> None:
        shot = _kontext_shot(f"CONC_{idx:02d}", seed=100 + idx)
        start_gate.wait()
        try:
            res = client.generate_shot(shot, tmp_path / f"w{idx}")
            with res_lock:
                successes.append(res.shot_id)
        except CreditCapExceededError as exc:
            with res_lock:
                cap_errors.append(str(exc))
        except Exception as exc:  # pragma: no cover - defensive capture
            with res_lock:
                unexpected.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not unexpected
    assert len(successes) == 2
    assert len(cap_errors) == 8
    assert state["posts"] == 2
    assert ledger.total_spent_micro_usd == 80_000
    assert ledger.reserved_micro_usd == 0
    assert ledger.remaining_micro_usd == 20_000

    # Verify JSONL file has zero torn lines across threads.
    raw_lines = [ln for ln in ledger.ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(raw_lines) == 4  # 2 Pending + 2 Ready
    for line in raw_lines:
        parsed = json.loads(line)
        assert parsed["estimated_cost_micro_usd"] == 40_000


def test_concurrent_session_cap_exact_integer_micro_usd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Session USD cap enforces exact integer micro-USD without float drift across threads."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    png_bytes = _sample_png_bytes(tmp_path)
    lock = threading.Lock()
    state = {"posts": 0}

    def fake_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            with lock:
                state["posts"] += 1
                num = state["posts"]
            return _FakeHTTPResponse(
                json.dumps(
                    {"id": f"sess-{num}", "polling_url": f"https://api.bfl.ai/v1/get_result?id=sess-{num}"}
                ).encode("utf-8")
            )
        if "get_result" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/k.png"}}).encode("utf-8")
            )
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)

    # 1.92MP flux-3-image-klein costs $0.011 (11,000 uUSD). Cap at $0.033 allows exactly 3 calls.
    client = BFLClient(
        config=BFLConfig(mock_mode=False, session_max_usd=0.033, max_submits_per_minute=600.0, submit_burst=10),
        ledger=CreditCapLedger(tmp_path / "sess.jsonl", max_usd=50.0),
        sleep_fn=lambda _d: None,
    )
    gate = threading.Barrier(6)
    ok_ids: list[str] = []
    blocked: list[str] = []
    out_lock = threading.Lock()

    def worker(idx: int) -> None:
        gate.wait()
        try:
            r = client.generate_shot(_klein3_shot(f"KL_{idx}", seed=200 + idx), tmp_path / f"k{idx}")
            with out_lock:
                ok_ids.append(r.shot_id)
        except SessionCapExceededError as exc:
            with out_lock:
                blocked.append(str(exc))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(ok_ids) == 3
    assert len(blocked) == 3
    assert state["posts"] == 3
    assert client.session_calls == 3
    assert client.session_spent_micro_usd == 33_000
    assert client.session_spent_usd == pytest.approx(0.033)


def test_session_and_ledger_rollback_on_http_402_422_but_hold_on_submit_uncertain(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Explicit HTTP 4xx rejections release budget reservations; SubmitUncertain retains hold."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    ledger = CreditCapLedger(tmp_path / "rb.jsonl", max_usd=0.08)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, session_max_usd=0.08, session_max_calls=2),
        ledger=ledger,
        sleep_fn=lambda _d: None,
    )

    def reject_402(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        raise _http_error(req.full_url, 402, f'{{"detail":"Insufficient credits for {FAKE_KEY}"}}')

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", reject_402)
    with pytest.raises(BFLAPIError) as exc_info:
        client.generate_shot(_kontext_shot("R_402", seed=1), tmp_path / "r1")
    assert exc_info.value.status_code == 402
    assert FAKE_KEY not in str(exc_info.value)
    assert client.session_calls == 0
    assert client.session_spent_micro_usd == 0
    assert ledger.reserved_micro_usd == 0
    assert ledger.total_spent_micro_usd == 0

    def timeout_post(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        raise TimeoutError(f"read timed out with {FAKE_KEY}")

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", timeout_post)
    with pytest.raises(BFLSubmitUncertainError) as unc_info:
        client.generate_shot(_kontext_shot("R_UNC", seed=2), tmp_path / "r2")
    assert FAKE_KEY not in str(unc_info.value)
    assert client.session_calls == 1
    assert client.session_spent_micro_usd == 40_000
    assert ledger.reserved_micro_usd == 0
    assert ledger.total_spent_micro_usd == 40_000
    snap = client.telemetry_snapshot()
    assert snap["api_errors"] == 1
    assert snap["submit_uncertain"] == 1


def test_telemetry_tracks_429_5xx_network_retries_cache_savings_and_resumes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Telemetry accurately counts 429 Retry-After, 5xx poll retries, download retries, cache hits, and resumes."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    png_bytes = _sample_png_bytes(tmp_path)
    counts = {"post": 0, "poll": 0, "sample": 0}
    sleeps: list[float] = []

    def flaky_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            counts["post"] += 1
            if counts["post"] == 1:
                raise _http_error(url, 429, "rate limited", {"Retry-After": "1.5"})
            return _FakeHTTPResponse(
                json.dumps(
                    {"id": "job-retry-1", "polling_url": "https://api.bfl.ai/v1/get_result?id=job-retry-1"}
                ).encode("utf-8")
            )
        if "get_result" in url:
            counts["poll"] += 1
            if counts["poll"] == 1:
                raise _http_error(url, 503, "upstream busy")
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/retry.png"}}).encode("utf-8")
            )
        counts["sample"] += 1
        if counts["sample"] == 1:
            raise TimeoutError("transient CDN drop")
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", flaky_urlopen)
    ledger = CreditCapLedger(tmp_path / "tel.jsonl", max_usd=5.0)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, poll_interval_sec=0.2, max_retries=3),
        ledger=ledger,
        sleep_fn=sleeps.append,
    )

    shot = _kontext_shot("TEL_01", seed=42)
    first = client.generate_shot(shot, tmp_path / "run1")
    second = client.generate_shot(shot, tmp_path / "run2")
    assert second.metadata["cache_hit"] is True
    assert second.metadata["idempotency_savings_micro_usd"] == 40_000
    assert first.request_id == second.request_id

    # Also exercise Pending resume telemetry via poll_accepted_job(..., record_ready=True).
    resumed = client.poll_accepted_job(
        shot=_kontext_shot("TEL_02", seed=43),
        artifact_path=tmp_path / "run2" / "TEL_02.png",
        request_id="job-pending-99",
        polling_url="https://api.bfl.ai/v1/get_result?id=job-pending-99",
        estimated_cost_usd=0.04,
        record_ready=True,
    )
    assert resumed.metadata["resumed_pending"] is True

    snap = client.telemetry_snapshot()
    assert snap["submits_attempted"] == 2
    assert snap["submits_succeeded"] == 1
    assert snap["retries_429"] == 1
    assert snap["retries_5xx"] == 1
    assert snap["retries_network"] == 1
    assert snap["cache_hits"] == 1
    assert snap["idempotency_savings_micro_usd"] == 40_000
    assert snap["idempotency_savings_usd"] == pytest.approx(0.04)
    assert snap["pending_resumes"] == 1
    assert snap["retry_sleep_sec"] >= 1.5
    assert snap["ledger"]["total_spent_micro_usd"] == 80_000


def test_live_ledger_ignores_prior_mock_rows_in_same_file(tmp_path: Path) -> None:
    """CreditCapLedger(ignore_mock_rows=True) isolates real live cap from prior mock dry-run entries."""
    ledger_path = tmp_path / "credit_ledger.jsonl"
    dry_ledger = CreditCapLedger(ledger_path=ledger_path, max_usd=250.0)
    dry_ledger.record("MOCK_1", "flux-3-video", "mock-aaa", 1, 100.0, mocked=True)
    dry_ledger.record("MOCK_2", "flux-3-video", "mock-bbb", 2, 100.0, mocked=True)
    assert dry_ledger.total_spent_micro_usd == 200_000_000

    live_ledger = CreditCapLedger(ledger_path=ledger_path, max_usd=1.0, ignore_mock_rows=True)
    assert live_ledger.total_spent_micro_usd == 0
    assert live_ledger.remaining_micro_usd == 1_000_000
    assert live_ledger.can_afford(0.50) is True

    live_ledger.record("LIVE_1", "flux-kontext-pro", "req-live-1", 7, 0.04, mocked=False)
    assert live_ledger.total_spent_micro_usd == 40_000
    assert live_ledger.remaining_micro_usd == 960_000


def test_run_production_live_resumes_pending_polling_url_with_zero_extra_posts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Crash-safe live run_production resumes a Pending polling_url with 0 new POSTs and writes receipt + telemetry."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    out_dir = tmp_path / "resume_out"
    out_dir.mkdir(parents=True)
    png_bytes = _sample_png_bytes(tmp_path, rgb=(27, 36, 50))
    posts = {"count": 0}

    # Pre-seed an interrupted live Pending row for BB_001.
    seed_ledger = CreditCapLedger(out_dir / "credit_ledger.jsonl", max_usd=50.0, ignore_mock_rows=True)
    seed_ledger.record(
        shot_id="BB_001",
        model="flux-kontext-pro",
        request_id="req-pending-bb001",
        seed=4201,
        estimated_cost_usd=0.04,
        mocked=False,
        status="Pending",
        polling_url="https://api.bfl.ai/v1/get_result?id=req-pending-bb001",
    )

    def fake_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            posts["count"] += 1
            raise AssertionError("Must not POST when Pending polling_url exists")
        if "get_result" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/bb001.png"}}).encode("utf-8")
            )
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    summary = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=out_dir,
        max_usd=50.0,
        live=True,
        max_shots=1,
    )

    assert posts["count"] == 0
    assert summary["pending_resumes"] == 1
    assert summary["total_spent_usd"] == pytest.approx(0.04)
    assert (out_dir / "frames" / "BB_001.png.receipt.json").is_file()
    telemetry = json.loads(Path(str(summary["telemetry_json"])).read_text(encoding="utf-8"))
    assert telemetry["shots"][0]["outcome"] == "resumed_pending"
    assert telemetry["client_telemetry"]["pending_resumes"] == 1
    assert FAKE_KEY not in json.dumps(telemetry)


def test_run_production_live_blocks_submit_uncertain_until_resubmit_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """SubmitUncertain blocks automatic re-POST in run_production until explicitly unlocked via resubmit."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    out_dir = tmp_path / "uncertain_out"
    out_dir.mkdir(parents=True)
    png_bytes = _sample_png_bytes(tmp_path, rgb=(27, 36, 50))
    posts = {"count": 0}

    seed_ledger = CreditCapLedger(out_dir / "credit_ledger.jsonl", max_usd=50.0, ignore_mock_rows=True)
    seed_ledger.record(
        shot_id="BB_001",
        model="flux-kontext-pro",
        request_id="uncertain-BB_001-20261209",
        seed=4201,
        estimated_cost_usd=0.04,
        mocked=False,
        status="SubmitUncertain",
    )

    def fake_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            posts["count"] += 1
            return _FakeHTTPResponse(
                json.dumps(
                    {"id": "req-resub-1", "polling_url": "https://api.bfl.ai/v1/get_result?id=req-resub-1"}
                ).encode("utf-8")
            )
        if "get_result" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/bb001.png"}}).encode("utf-8")
            )
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)

    with pytest.raises(ResubmitBlockedError, match="--resubmit BB_001"):
        run_production(storyboard_path=FINAL_8SHOT_PATH, out_dir=out_dir, max_usd=50.0, live=True, max_shots=1)
    assert posts["count"] == 0

    # Explicit operator confirmation via resubmit=["BB_001"] unlocks a fresh POST.
    summary = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=out_dir,
        max_usd=50.0,
        live=True,
        max_shots=1,
        resubmit=["BB_001"],
    )
    assert posts["count"] == 1
    assert summary["shots_generated"] == 1


def test_run_production_check_credits_blocks_insufficient_balance_and_passes_sufficient(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """--check-credits probes GET /v1/credits and aborts before any POST when balance is too low."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    png_bytes = _sample_png_bytes(tmp_path, rgb=(27, 36, 50))
    state = {"credits": 1.0, "posts": 0}

    def fake_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if url.endswith("/v1/credits"):
            return _FakeHTTPResponse(json.dumps({"credits": state["credits"]}).encode("utf-8"))
        if method == "POST":
            state["posts"] += 1
            return _FakeHTTPResponse(
                json.dumps(
                    {"id": "req-cred-1", "polling_url": "https://api.bfl.ai/v1/get_result?id=req-cred-1"}
                ).encode("utf-8")
            )
        if "get_result" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/c.png"}}).encode("utf-8")
            )
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)

    # 1 credit ($0.01) is below $0.04 for BB_001 -> must fail pre-flight with 0 POSTs.
    with pytest.raises(CreditCapExceededError, match="below planned sequence cost"):
        run_production(
            storyboard_path=FINAL_8SHOT_PATH,
            out_dir=tmp_path / "low_bal",
            max_usd=50.0,
            live=True,
            max_shots=1,
            check_credits=True,
        )
    assert state["posts"] == 0

    # 15,000 credits ($150.00) passes pre-flight and records live_credits_preflight in telemetry.
    state["credits"] = 15000.0
    summary = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=tmp_path / "ok_bal",
        max_usd=150.0,
        live=True,
        max_shots=1,
        check_credits=True,
    )
    assert state["posts"] == 1
    telemetry = json.loads(Path(str(summary["telemetry_json"])).read_text(encoding="utf-8"))
    assert telemetry["live_credits_preflight"] == {"credits": 15000.0, "usd": 150.0}


def test_run_production_second_run_hits_cache_and_redacts_secrets_in_telemetry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Second identical 8-shot pass hits 8/8 spec_hash cache at $0 extra spend with 2,691,000 uUSD saved."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    out_dir = tmp_path / "idemp_8shot"
    sb = load_storyboard(FINAL_8SHOT_PATH)
    assert estimate_storyboard_cost_micro_usd(sb) == 2_691_000

    first = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=out_dir,
        max_usd=150.0,
        force_mock=True,
        charge_mock_budget=True,
    )
    assert first["cache_hits"] == 0
    assert first["total_spent_usd"] == pytest.approx(2.691)

    second = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=out_dir,
        max_usd=150.0,
        force_mock=True,
        charge_mock_budget=True,
    )
    assert second["cache_hits"] == 8
    assert second["idempotency_savings_usd"] == pytest.approx(2.691)
    assert second["total_spent_usd"] == pytest.approx(2.691)

    telemetry_text = Path(str(second["telemetry_json"])).read_text(encoding="utf-8")
    assert FAKE_KEY not in telemetry_text
    telemetry = json.loads(telemetry_text)
    assert telemetry["planned_cost_micro_usd"] == 2_691_000
    assert all(row["outcome"] == "cache_hit" for row in telemetry["shots"])

    # CLI flags --check-credits and --resubmit parse cleanly in mock mode too.
    rc = prod_cli_main(
        [
            "--storyboard",
            str(FINAL_8SHOT_PATH),
            "--out",
            str(out_dir),
            "--max-usd",
            "150.0",
            "--charge-mock-budget",
            "--resubmit",
            "BB_004",
        ]
    )
    assert rc == 0


def test_web_reliability_before_after_and_fault_simulator() -> None:
    """Verify #card-reliability Before/After CIEDE2000 comparison and 3-scenario telemetry simulator in Node."""
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    assert "\u2014" not in html and "&mdash;" not in html
    assert "\u2014" not in js
    assert "BFL_API_KEY" not in js and "x-key" not in js

    for dom_id in (
        "card-reliability",
        "reliability-before-after",
        "reliability-telemetry",
        "reliability-pill",
        "btn-rel-repair",
        "btn-rel-cache",
        "btn-rel-fault",
    ):
        assert f'id="{dom_id}"' in html, f"Missing DOM id {dom_id}"

    node_bin = shutil.which("node")
    assert node_bin is not None, "node required for web reliability runtime test"

    smoke_js = r"""
const fs = require("fs");
const vm = require("vm");
const html = fs.readFileSync(process.argv[1], "utf8");
const evalData = fs.readFileSync(process.argv[2], "utf8");
const appCode = fs.readFileSync(process.argv[3], "utf8");

function makeEl(id) {
  const listeners = {};
  const classes = new Set();
  return {
    id,
    innerHTML: "",
    textContent: "",
    value: "0",
    dataset: {},
    className: "",
    classList: {
      toggle(c, force) { if (force) classes.add(c); else classes.delete(c); },
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      contains(c) { return classes.has(c); }
    },
    addEventListener(ev, fn) { (listeners[ev] = listeners[ev] || []).push(fn); },
    click() { if (this.onclick) this.onclick(); (listeners.click || []).forEach(fn => fn()); },
    querySelectorAll() { return []; },
    querySelector() { return null; }
  };
}
const ids = [...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]);
const elements = Object.fromEntries(ids.map(id => [id, makeEl(id)]));
elements["btn-sim-cap-breach"] = makeEl("btn-sim-cap-breach");

const document = {
  getElementById(id) { return elements[id] || null; },
  createElement(tag) { return makeEl(tag); },
  querySelectorAll() { return []; }
};
const sandbox = {
  window: {},
  document,
  console,
  navigator: { clipboard: { writeText: async () => {} } },
  Blob: class Blob { constructor(parts) { this.parts = parts; } },
  URL: { createObjectURL: () => "blob:mock", revokeObjectURL: () => {} },
  setTimeout,
  clearTimeout
};
sandbox.window = sandbox;
vm.runInNewContext(evalData + "\n" + appCode, sandbox);

// Switch to 8-shot Final Cut track and verify Before/After CIEDE2000 & 1-shot Kontext repair savings.
elements["btn-babelsberg-final"].click();
const baHtml = elements["reliability-before-after"].innerHTML;
if (!baHtml.includes("BEFORE: Unchecked Drift on BB_004") || !baHtml.includes("98.5% saved") || !baHtml.includes("Repro SSIM: 1.000")) {
  throw new Error("Before/After CIEDE2000 panel missing expected repair metrics");
}
const repairHtml = elements["reliability-telemetry"].innerHTML;
if (!repairHtml.includes("7 / 8") || !repairHtml.includes("2,651,000 uUSD") || !repairHtml.includes("REPAIRED_READY")) {
  throw new Error("Default 1-shot repair telemetry missing expected savings");
}

// Switch to 100% SHA-256 cache hit scenario.
elements["btn-rel-cache"].click();
const cacheHtml = elements["reliability-telemetry"].innerHTML;
if (!cacheHtml.includes("8 / 8") || !cacheHtml.includes("2,691,000 uUSD") || !cacheHtml.includes("CACHE_HIT")) {
  throw new Error("SHA-256 re-run cache telemetry missing expected values");
}

// Switch to Fault-Recovery & Concurrency stress scenario.
elements["btn-rel-fault"].click();
const faultHtml = elements["reliability-telemetry"].innerHTML;
for (const token of ["429 -&gt; READY", "RESUMED_PENDING", "CAP_RESERVED", "SUBMIT_UNCERTAIN", "--resubmit BB_004"]) {
  if (!faultHtml.includes(token)) {
    throw new Error("Fault-recovery telemetry missing token: " + token);
  }
}

// Reset walkthrough returns reliability panel to repair mode cleanly.
elements["btn-walkthrough-reset"].click();
if (!elements["reliability-telemetry"].innerHTML.includes("REPAIRED_READY")) {
  throw new Error("Walkthrough reset did not restore default repair reliability view");
}
console.log("WEB_RELIABILITY_OK");
"""
    proc = subprocess.run(
        [
            node_bin,
            "-e",
            smoke_js,
            str(ROOT / "web" / "index.html"),
            str(ROOT / "web" / "eval-data.js"),
            str(ROOT / "web" / "app.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Web reliability smoke failed: {proc.stderr}\n{proc.stdout}"
    assert "WEB_RELIABILITY_OK" in proc.stdout


def test_missing_polling_url_and_missing_api_key_release_all_reservations(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Missing API key or malformed POST response without polling_url must release session + ledger reservations."""
    monkeypatch.delenv("BFL_API_KEY", raising=False)
    ledger = CreditCapLedger(tmp_path / "rel.jsonl", max_usd=0.08)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, session_max_usd=0.08, session_max_calls=1),
        ledger=ledger,
        sleep_fn=lambda _d: None,
    )

    with pytest.raises(RuntimeError, match="Missing BFL API key"):
        client.generate_shot(_kontext_shot("NOKEY", seed=1), tmp_path / "nk")
    assert ledger.reserved_micro_usd == 0
    assert ledger.total_spent_micro_usd == 0
    assert client.session_calls == 0
    assert client.session_spent_micro_usd == 0

    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    monkeypatch.setattr(
        "src.bfl_client.urlrequest.urlopen",
        lambda _req, timeout=30.0: _FakeHTTPResponse(b'{"id":"req-nopoll"}'),
    )
    with pytest.raises(RuntimeError, match="did not return polling_url"):
        client.generate_shot(_kontext_shot("NOPOLL", seed=2), tmp_path / "np")
    assert ledger.reserved_micro_usd == 0
    assert ledger.total_spent_micro_usd == 0
    assert client.session_calls == 0
    assert client.session_spent_micro_usd == 0


def test_submit_429_exhaustion_rolls_back_reservation_and_counts_retries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Exhausting HTTP 429 retries must roll back both ledger and session budget while recording retry telemetry."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    sleeps: list[float] = []

    def always_429(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        raise _http_error(req.full_url, 429, "slow down", {"Retry-After": "0.5"})

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", always_429)
    ledger = CreditCapLedger(tmp_path / "rl.jsonl", max_usd=0.04)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, max_retries=3, session_max_usd=0.04, session_max_calls=1),
        ledger=ledger,
        sleep_fn=sleeps.append,
    )
    with pytest.raises(BFLAPIError) as exc_info:
        client.generate_shot(_kontext_shot("RL_01", seed=9), tmp_path / "rl")
    assert exc_info.value.status_code == 429
    assert ledger.reserved_micro_usd == 0
    assert ledger.total_spent_micro_usd == 0
    assert client.session_calls == 0
    assert client.session_spent_micro_usd == 0
    snap = client.telemetry_snapshot()
    assert snap["submits_attempted"] == 3
    assert snap["retries_429"] == 2
    assert snap["api_errors"] == 1
    assert snap["retry_sleep_sec"] == pytest.approx(1.0)


def test_terminal_status_records_telemetry_and_keeps_session_charge(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Terminal moderation status increments terminal_errors and preserves ledger/session accounting."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)

    def moderated_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            return _FakeHTTPResponse(
                json.dumps(
                    {"id": "req-mod-1", "polling_url": "https://api.bfl.ai/v1/get_result?id=req-mod-1"}
                ).encode("utf-8")
            )
        return _FakeHTTPResponse(json.dumps({"status": "Content Moderated"}).encode("utf-8"))

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", moderated_urlopen)
    ledger = CreditCapLedger(tmp_path / "mod.jsonl", max_usd=1.0)
    client = BFLClient(config=BFLConfig(mock_mode=False), ledger=ledger, sleep_fn=lambda _d: None)

    from src.bfl_client import BFLTerminalStatusError

    with pytest.raises(BFLTerminalStatusError, match="Content Moderated"):
        client.generate_shot(_kontext_shot("MOD_01", seed=11), tmp_path / "mod")
    snap = client.telemetry_snapshot()
    assert snap["terminal_errors"] == 1
    assert snap["submits_succeeded"] == 1
    assert client.session_calls == 1
    assert client.session_spent_micro_usd == 40_000
    assert ledger.reserved_micro_usd == 0
    assert ledger.total_spent_micro_usd == 40_000


def test_run_production_live_ignores_prior_mock_rows_in_shared_out_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Switching a directory from mock dry-run to --live must not let mock spend eat into live max_usd."""
    out_dir = tmp_path / "shared_dir"
    # First run offline mock with charge_mock_budget=True ($2.691 mock spend written to credit_ledger.jsonl).
    mock_summary = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=out_dir,
        max_usd=150.0,
        force_mock=True,
        charge_mock_budget=True,
    )
    assert mock_summary["total_spent_usd"] == pytest.approx(2.691)

    # Now run --live in the SAME out_dir under a tight $0.05 live cap for 1 shot ($0.04).
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    png_bytes = _sample_png_bytes(tmp_path, rgb=(27, 36, 50))

    def fake_urlopen(req: Any, timeout: float = 30.0) -> _FakeHTTPResponse:
        url = req.full_url if hasattr(req, "full_url") else str(req)
        method = req.get_method() if hasattr(req, "get_method") else "GET"
        if method == "POST":
            return _FakeHTTPResponse(
                json.dumps(
                    {"id": "req-live-iso-1", "polling_url": "https://api.bfl.ai/v1/get_result?id=req-live-iso-1"}
                ).encode("utf-8")
            )
        if "get_result" in url:
            return _FakeHTTPResponse(
                json.dumps({"status": "Ready", "result": {"sample": "https://cdn.bfl.ai/live1.png"}}).encode("utf-8")
            )
        return _FakeHTTPResponse(png_bytes)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    live_summary = run_production(
        storyboard_path=FINAL_8SHOT_PATH,
        out_dir=out_dir,
        max_usd=0.05,
        live=True,
        max_shots=1,
    )
    assert live_summary["live"] is True
    assert live_summary["total_spent_usd"] == pytest.approx(0.04)
    assert live_summary["remaining_usd"] == pytest.approx(0.01)


def test_cli_session_caps_and_secret_redaction_on_stderr(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CLI --session-max-calls stops cleanly with exit code 2 and never leaks BFL_API_KEY on stderr."""
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    rc = prod_cli_main(
        [
            "--storyboard",
            str(FINAL_8SHOT_PATH),
            "--out",
            str(tmp_path / "sess_cli"),
            "--max-usd",
            "150.0",
            "--session-max-calls",
            "1",
            "--charge-mock-budget",
        ]
    )
    assert rc == 2
    captured = capsys.readouterr()
    assert "Session call cap reached" in captured.err
    assert FAKE_KEY not in captured.err

