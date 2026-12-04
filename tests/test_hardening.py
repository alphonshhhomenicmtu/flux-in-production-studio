"""Regression tests for the pre-flight validator, retry policy, poll timeout,
token bucket, session caps, spec-hash idempotency, render receipts and the
Heaven-vs-Hell evaluator. Nothing here reaches the network (see conftest.py).
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import random
import threading
import time
from urllib import error as urlerror

import pytest

from src.bfl_client import (
    BFLAPIError,
    BFLClient,
    BFLConfig,
    BFLRequestValidationError,
    CreditCapExceededError,
    CreditCapLedger,
    SessionCapExceededError,
    TokenBucket,
    build_model_payload,
    compute_spec_hash,
    has_negative_syntax,
    strip_negative_syntax,
    validate_model_payload,
    write_solid_png,
)
from src.evaluator import (
    compile_hell_payload,
    delta_e2000,
    dump_results,
    rgb_to_lab,
    run_eval,
    score_payload,
)
from src.storyboard import FluxModel, ShotSpec, load_storyboard

ROOT = Path(__file__).resolve().parents[1]
FAKE_KEY = "-".join(("unit", "fixture", "token", "0001"))
EXAMPLES = [ROOT / "examples" / "babelsberg_heaven_hell.json", ROOT / "examples" / "rtl_stortebeker.json"]


class _Resp:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def _url(req: object) -> str:
    return getattr(req, "full_url", str(req))


def _http_error(url: str, code: int, body: bytes = b"") -> urlerror.HTTPError:
    return urlerror.HTTPError(url, code, "err", {}, io.BytesIO(body))  # type: ignore[arg-type]


class FakeClock:
    """Monotonic clock that only moves when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _shot(**overrides: object) -> ShotSpec:
    base = dict(shot_id="H_01", scene_title="H", prompt="Lighthouse at dusk", width=64, height=36, seed=7)
    base.update(overrides)
    return ShotSpec(**base)  # type: ignore[arg-type]


class FakeBFL:
    """Fake BFL endpoint: counts POSTs and polls, returns a PNG sample."""

    def __init__(self, sample: bytes, poll_statuses: list[dict] | None = None) -> None:
        self.sample = sample
        self.posts = 0
        self.polls = 0
        self.poll_statuses = poll_statuses
        self.lock = threading.Lock()

    def __call__(self, req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if getattr(req, "data", None):
            with self.lock:
                self.posts += 1
                n = self.posts
            time.sleep(0.01)
            return _Resp(json.dumps({"id": f"job-{n}", "polling_url": f"https://x.local/poll/job-{n}"}).encode())
        if "/poll/" in url:
            self.polls += 1
            if self.poll_statuses:
                return _Resp(json.dumps(self.poll_statuses.pop(0)).encode())
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/sample"}}).encode())
        return _Resp(self.sample)


@pytest.fixture()
def sample_png(tmp_path: Path) -> bytes:
    return write_solid_png(tmp_path / "src.png", 64, 36, (20, 30, 40)).read_bytes()


# ------------------------------------------------------------------ validation


def test_validator_accepts_every_compiled_example_payload() -> None:
    for path in EXAMPLES:
        sb = load_storyboard(path)
        client = BFLClient(BFLConfig(mock_mode=True))
        for shot in sb.shots:
            payload, _ = client.build_payload(shot, sb.characters)
            assert validate_model_payload(shot.model, payload) == [], shot.shot_id


@pytest.mark.parametrize(
    ("model", "mutate", "needle"),
    [
        (FluxModel.FLUX_2_PRO, {"seed": -1}, "seed"),
        (FluxModel.FLUX_2_PRO, {"seed": 2**32}, "seed"),
        (FluxModel.FLUX_2_PRO, {"seed": True}, "seed"),
        (FluxModel.FLUX_2_PRO, {"safety_tolerance": 7}, "safety_tolerance"),
        (FluxModel.FLUX_2_PRO, {"safety_tolerance": 6}, "safety_tolerance"),
        (FluxModel.FLUX_2_PRO, {"disable_pup": False}, "disable_pup"),
        (FluxModel.FLUX_2_PRO, {"prompt_upsampling": True}, "disable_pup"),
        (FluxModel.FLUX_KONTEXT_PRO, {"prompt_upsampling": True}, "prompt_upsampling"),
        (FluxModel.FLUX_2_PRO, {"height": 1080}, "multiple of 16"),
        (FluxModel.FLUX_2_PRO, {"height": 48}, ">= 64"),
        (FluxModel.FLUX_2_PRO, {"width": 4096, "height": 4096}, "MP limit"),
        (FluxModel.FLUX_2_PRO, {"prompt": "   "}, "prompt"),
        (FluxModel.FLUX_2_PRO, {"prompt": "x" * 9000}, "limit"),
        (FluxModel.FLUX_2_PRO, {"prompt": "castle --no fog"}, "negative"),
        (FluxModel.FLUX_2_PRO, {"output_format": "gif"}, "output_format"),
        (FluxModel.FLUX_KONTEXT_PRO, {"width": 1920}, "aspect_ratio, not width"),
        (FluxModel.FLUX_KONTEXT_PRO, {"aspect_ratio": "8:1"}, "outside"),
        (FluxModel.FLUX_KONTEXT_PRO, {"aspect_ratio": "wide"}, "W:H"),
        (FluxModel.FLUX_3_VIDEO, {"seed": 42}, "does not accept 'seed'"),
        (FluxModel.FLUX_3_VIDEO, {"input_image": "QUJD"}, "keyframes"),
        (FluxModel.FLUX_3_VIDEO, {"duration": 3}, "duration"),
        (FluxModel.FLUX_3_VIDEO, {"safety_tolerance": 5}, "safety_tolerance"),
    ],
)
def test_validator_rejects_bad_parameters(model: FluxModel, mutate: dict, needle: str) -> None:
    shot = _shot(model=model, width=1920, height=1080)
    payload = build_model_payload(shot, prompt="Lighthouse at dusk")
    payload.update(mutate)
    problems = validate_model_payload(model, payload)
    assert any(needle in p for p in problems), problems


def test_invalid_payload_fails_before_any_network_or_ledger_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    ledger = CreditCapLedger(tmp_path / "ledger.jsonl", max_usd=5.0)
    client = BFLClient(BFLConfig(mock_mode=False), ledger=ledger)
    # conftest's urlopen guard would raise LiveNetworkBlockedError if anything were sent.
    with pytest.raises(BFLRequestValidationError, match="seed"):
        client.generate_shot(_shot(seed=-5), tmp_path / "out")
    assert ledger.entries == []
    assert client.session_calls == 0


def test_negative_prompt_syntax_is_stripped_before_compiling() -> None:
    raw = "Neon alley in rain --ar 16:9 --no people, cars"
    assert has_negative_syntax(raw)
    assert strip_negative_syntax(raw) == "Neon alley in rain"
    assert strip_negative_syntax("Harbour at dawn. Negative prompt: blur, watermark.") == "Harbour at dawn."
    assert strip_negative_syntax("sci-fi blood-red sky") == "sci-fi blood-red sky"
    payload, _ = BFLClient(BFLConfig(mock_mode=True)).build_payload(_shot(prompt=raw))
    assert "--" not in payload["prompt"]
    assert not has_negative_syntax(payload["prompt"])


def test_every_still_model_locks_prompt_upsampling_off() -> None:
    flux2 = build_model_payload(_shot(model=FluxModel.FLUX_2_PRO, width=1920, height=1080), prompt="p")
    assert flux2["disable_pup"] is True
    assert "prompt_upsampling" not in flux2
    for model in (FluxModel.FLUX_KONTEXT_PRO, FluxModel.FLUX_PRO_1_1_ULTRA):
        payload = build_model_payload(_shot(model=model, width=1920, height=1080), prompt="p")
        assert payload["prompt_upsampling"] is False, model


# ------------------------------------------------------------------ retry policy


def test_http_500_on_poll_fails_fast_without_retry(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    calls = {"poll": 0}

    def fake(req, timeout=30):  # type: ignore[no-untyped-def]
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "e1", "polling_url": "https://x.local/poll/e1"}).encode())
        calls["poll"] += 1
        raise _http_error(_url(req), 500, b"internal " + FAKE_KEY.encode())

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    client = BFLClient(BFLConfig(mock_mode=False, max_retries=3), sleep_fn=lambda _d: None)
    with pytest.raises(BFLAPIError, match="HTTP 500") as info:
        client.generate_shot(_shot(), tmp_path)
    assert calls["poll"] == 1
    assert FAKE_KEY not in str(info.value)


@pytest.mark.parametrize("code", [502, 503, 504])
def test_gateway_errors_are_retried_with_full_jitter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes, code: int
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    calls = {"poll": 0}

    def fake(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "g", "polling_url": "https://x.local/poll/g"}).encode())
        if "/poll/" in url:
            calls["poll"] += 1
            if calls["poll"] < 3:
                raise _http_error(url, code, b"busy")
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        return _Resp(sample_png)

    sleeps: list[float] = []
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    client = BFLClient(
        BFLConfig(mock_mode=False, poll_interval_sec=1.0, backoff_factor=2.0, max_retries=3),
        sleep_fn=sleeps.append,
        rng=random.Random(1234),
    )
    res = client.generate_shot(_shot(), tmp_path)
    assert res.status == "Ready"
    assert calls["poll"] == 3
    # Full jitter: each wait is uniform in [0, delay] with delay 1.0 then 2.0.
    assert len(sleeps) == 2
    assert 0.0 <= sleeps[0] <= 1.0 and 0.0 <= sleeps[1] <= 2.0
    assert sleeps != [1.0, 2.0]


def test_poll_interval_jitter_stays_within_ratio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png, poll_statuses=[{"status": "Pending"}] * 4 + [{"status": "Ready", "result": {"sample": "https://x.local/s"}}])
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    sleeps: list[float] = []
    client = BFLClient(
        BFLConfig(mock_mode=False, poll_interval_sec=1.0, backoff_factor=2.0, max_poll_interval_sec=4.0, poll_jitter_ratio=0.25),
        sleep_fn=sleeps.append,
        rng=random.Random(7),
    )
    client.generate_shot(_shot(), tmp_path)
    for got, base in zip(sleeps, [1.0, 2.0, 4.0, 4.0]):
        assert base * 0.75 <= got <= base * 1.25


# ------------------------------------------------------------------ poll timeout


def test_poll_timeout_is_a_hard_wall_clock_bound(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png, poll_statuses=[{"status": "Pending"}] * 1000)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    clock = FakeClock()
    ledger = CreditCapLedger(tmp_path / "ledger.jsonl", max_usd=5.0)
    client = BFLClient(
        BFLConfig(mock_mode=False, poll_interval_sec=2.0, backoff_factor=2.0, max_poll_interval_sec=16.0, timeout_sec=60.0),
        ledger=ledger,
        sleep_fn=clock.sleep,
        clock_fn=clock,
        rng=random.Random(0),
    )
    start = clock.now
    with pytest.raises(TimeoutError, match="ledger row stays Pending"):
        client.generate_shot(_shot(), tmp_path / "out")
    assert clock.now - start <= 60.0 + 1e-6  # never sleeps past the deadline
    assert fake.posts == 1
    assert 3 <= fake.polls <= 10
    assert ledger.entries[-1]["status"] == "Pending"
    assert ledger.entries[-1]["polling_url"] == "https://x.local/poll/job-1"


# ------------------------------------------------------------------ rate limiting


def test_token_bucket_spaces_out_requests_after_the_burst() -> None:
    clock = FakeClock()
    bucket = TokenBucket(rate_per_sec=0.5, capacity=2, clock=clock, sleep=clock.sleep)
    assert bucket.acquire() == 0.0
    assert bucket.acquire() == 0.0
    assert bucket.acquire() == pytest.approx(2.0)
    clock.now += 10.0  # refill to capacity, not beyond
    assert bucket.acquire() == 0.0
    assert bucket.acquire() == 0.0
    assert bucket.acquire() == pytest.approx(2.0)


def test_submits_go_through_the_token_bucket(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    clock = FakeClock()
    client = BFLClient(
        BFLConfig(mock_mode=False, max_submits_per_minute=6.0, submit_burst=1, poll_jitter_ratio=0.0),
        sleep_fn=clock.sleep,
        clock_fn=clock,
    )
    for i in range(3):
        client.generate_shot(_shot(shot_id=f"TB_{i}", seed=i), tmp_path)
    assert fake.posts == 3
    assert clock.sleeps.count(pytest.approx(10.0)) == 2  # 6/min = one every 10 s


# ------------------------------------------------------------------ session caps


def test_session_call_cap_blocks_the_next_submit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    client = BFLClient(BFLConfig(mock_mode=False, session_max_calls=1), sleep_fn=lambda _d: None)
    client.generate_shot(_shot(shot_id="S1", seed=1), tmp_path)
    with pytest.raises(SessionCapExceededError, match="1 of 1"):
        client.generate_shot(_shot(shot_id="S2", seed=2), tmp_path)
    assert fake.posts == 1


def test_session_usd_cap_is_separate_from_the_ledger_cap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    ledger = CreditCapLedger(tmp_path / "l.jsonl", max_usd=250.0)
    client = BFLClient(BFLConfig(mock_mode=False, session_max_usd=0.05), ledger=ledger, sleep_fn=lambda _d: None)
    client.generate_shot(_shot(shot_id="U1", seed=1), tmp_path)  # flux-2-pro, ~$0.03
    with pytest.raises(SessionCapExceededError, match="Session USD cap"):
        client.generate_shot(_shot(shot_id="U2", seed=2), tmp_path)
    assert fake.posts == 1
    assert ledger.remaining_usd > 249.0


def test_ledger_cap_still_blocks_before_the_post(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    ledger = CreditCapLedger(tmp_path / "l.jsonl", max_usd=0.01)
    client = BFLClient(BFLConfig(mock_mode=False), ledger=ledger)
    with pytest.raises(CreditCapExceededError):
        client.generate_shot(_shot(), tmp_path)
    assert client.session_calls == 0


# ------------------------------------------------------------------ idempotency


def test_same_spec_is_served_from_cache_without_a_second_post(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    ledger = CreditCapLedger(tmp_path / "l.jsonl", max_usd=5.0)
    client = BFLClient(BFLConfig(mock_mode=False), ledger=ledger, sleep_fn=lambda _d: None)
    first = client.generate_shot(_shot(), tmp_path / "a")
    spent = ledger.total_spent_usd
    second = client.generate_shot(_shot(), tmp_path / "b")
    assert fake.posts == 1
    assert second.metadata["cache_hit"] is True
    assert second.request_id == first.request_id
    assert second.artifact_path.read_bytes() == first.artifact_path.read_bytes()
    assert ledger.total_spent_usd == spent

    # A new client on the same ledger (a restarted process) also hits the cache.
    BFLClient(BFLConfig(mock_mode=False), ledger=CreditCapLedger(tmp_path / "l.jsonl", max_usd=5.0)).generate_shot(
        _shot(), tmp_path / "c"
    )
    assert fake.posts == 1

    # Any change to the spec is a new spec hash and a new job.
    client.generate_shot(_shot(seed=8), tmp_path / "d")
    assert fake.posts == 2


def test_tampered_cached_artifact_is_not_served(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    ledger = CreditCapLedger(tmp_path / "l.jsonl", max_usd=5.0)
    client = BFLClient(BFLConfig(mock_mode=False), ledger=ledger, sleep_fn=lambda _d: None)
    first = client.generate_shot(_shot(), tmp_path / "a")
    first.artifact_path.write_bytes(b"corrupt")
    second = client.generate_shot(_shot(), tmp_path / "a")
    assert "cache_hit" not in second.metadata
    assert fake.posts == 2


def test_concurrent_double_submit_of_one_spec_posts_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    ledger = CreditCapLedger(tmp_path / "l.jsonl", max_usd=5.0)
    client = BFLClient(BFLConfig(mock_mode=False), ledger=ledger, sleep_fn=lambda _d: None)
    results: list = []
    threads = [
        threading.Thread(target=lambda d=d: results.append(client.generate_shot(_shot(), tmp_path / d)))
        for d in ("x", "y")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fake.posts == 1
    assert len(results) == 2
    assert sum(1 for r in results if r.metadata.get("cache_hit")) == 1


def test_spec_hash_ignores_key_order_and_hashes_reference_images() -> None:
    a = {"prompt": "p", "seed": 1, "input_image": "QUJD"}
    b = {"input_image": "QUJD", "seed": 1, "prompt": "p"}
    assert compute_spec_hash(FluxModel.FLUX_2_PRO, a) == compute_spec_hash("flux-2-pro", b)
    assert compute_spec_hash(FluxModel.FLUX_2_PRO, a) != compute_spec_hash(
        FluxModel.FLUX_2_PRO, {**a, "input_image": "QUJE"}
    )
    assert compute_spec_hash(FluxModel.FLUX_2_PRO, a) != compute_spec_hash(FluxModel.FLUX_KONTEXT_PRO, a)


# ------------------------------------------------------------------ receipts


def test_receipt_records_the_request_without_secrets_or_signed_urls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, sample_png: bytes
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    fake = FakeBFL(sample_png)
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake)
    ref = write_solid_png(tmp_path / "ref.png", 32, 18, (1, 2, 3))
    shot = _shot(source_plate_path=str(ref))
    res = BFLClient(BFLConfig(mock_mode=False), sleep_fn=lambda _d: None).generate_shot(shot, tmp_path / "out")
    receipt_path = Path(res.metadata["receipt_path"])
    text = receipt_path.read_text(encoding="utf-8")
    receipt = json.loads(text)
    assert receipt["mode"] == "live_bfl"
    assert receipt["request_id"] == "job-1"
    assert receipt["seed"] == 7
    assert receipt["disable_pup"] is True
    assert receipt["prompt_upsampling_disabled"] is True
    assert receipt["artifact"]["sha256"] == res.metadata["artifact_sha256"]
    assert receipt["spec_hash"] == res.metadata["spec_hash"]
    assert receipt["reference_sha256"]["input_image"].startswith("sha256:")
    assert FAKE_KEY not in text
    assert "x.local/sample" not in text  # the expiring signed URL is not kept
    assert len(text) < 4000  # no base64 blobs


def test_mock_receipt_is_labelled_offline_fixture(tmp_path: Path) -> None:
    res = BFLClient(BFLConfig(mock_mode=True)).generate_shot(_shot(), tmp_path)
    receipt = json.loads(Path(res.metadata["receipt_path"]).read_text(encoding="utf-8"))
    assert receipt["mode"] == "offline_fixture"
    assert receipt["estimated_cost_usd"] == 0.0


# ------------------------------------------------------------------ evaluator


def test_ciede2000_matches_published_reference_pairs() -> None:
    # Sharma, Wu & Dalal (2005) test data, pairs 1, 7 and 17.
    assert delta_e2000((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485)) == pytest.approx(2.0425, abs=1e-4)
    assert delta_e2000((50.0, 0.0, 0.0), (50.0, -1.0, 2.0)) == pytest.approx(2.3669, abs=1e-4)
    assert delta_e2000((50.0, 2.5, 0.0), (73.0, 25.0, -18.0)) == pytest.approx(27.1492, abs=1e-4)
    assert delta_e2000(rgb_to_lab((30, 40, 50)), rgb_to_lab((30, 40, 50))) == 0.0


def test_hell_payload_fails_the_spec_checks_heaven_passes() -> None:
    sb = load_storyboard(EXAMPLES[0])
    shot = sb.shots[1]  # flux-2-pro, chains from BB_001
    hell = score_payload(shot, sb, compile_hell_payload(shot), expects_reference=True)
    for check in ("seed_locked", "upsampling_off", "frame_spec", "palette_tokens", "camera_directive", "continuity_reference"):
        assert hell[check] == "fail", check


def test_eval_heaven_beats_hell_on_every_example() -> None:
    results = run_eval(EXAMPLES)
    assert results["mode"] == "offline_fixture"
    for track in results["tracks"]:
        arms = track["arms"]
        assert arms["heaven"]["pass_at_1"] == 1.0
        assert arms["hell"]["pass_at_1"] == 0.0
        assert arms["heaven"]["check_pass_rate"] > arms["hell"]["check_pass_rate"]
        assert track["budget"]["within_cap"] is True
        for shot in track["shots"]:
            assert shot["artifact"]["checks"]["hash_reproducible"] == "pass"
            assert shot["artifact"]["checks"]["receipt_matches"] == "pass"


def test_eval_flags_a_fixture_outside_the_palette_threshold() -> None:
    # RTL_001's fixture is jittered to dE2000 5.9 from #1E2B38; the harness must say so.
    track = next(t for t in run_eval(EXAMPLES)["tracks"] if t["track"] == "rtl_stortebeker")
    rtl_001 = next(s for s in track["shots"] if s["shot_id"] == "RTL_001")
    assert rtl_001["artifact"]["anchor_de2000"] > 5.0
    assert rtl_001["artifact"]["checks"]["anchor_palette_de2000"] == "fail"


def test_committed_eval_results_and_web_data_are_current(tmp_path: Path) -> None:
    out_json, out_js = tmp_path / "results.json", tmp_path / "eval-data.js"
    from scripts.run_real_rtl_credits import build_rtl_storyboard

    dump_results(run_eval([EXAMPLES[0], build_rtl_storyboard()]), out_json, out_js)
    assert (ROOT / "evals" / "results.json").read_text(encoding="utf-8") == out_json.read_text(encoding="utf-8"), (
        "evals/results.json is stale. Rerun: uv run python -m src.cli eval "
        "--storyboard examples/babelsberg_heaven_hell.json --rtl-package "
        "--out evals/results.json --web-out web/eval-data.js"
    )
    assert (ROOT / "web" / "eval-data.js").read_text(encoding="utf-8") == out_js.read_text(encoding="utf-8")
