"""Unit tests for Checkpoint 2 upgrades: live BFL API contracts, micro-USD ledger,
recursive secret redaction, guarded CIEDE2000 + Gaussian SSIM, and pure-Python comparison grids.

All tests run offline at $0 spend (see tests/conftest.py).
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from src.bfl_client import (
    BFLClient,
    BFLConfig,
    BFLTerminalStatusError,
    CreditCapLedger,
    build_model_payload,
    canonical_payload,
    estimate_shot_cost_usd,
    micro_usd_to_usd,
    planned_shot_cost_usd,
    redact_secrets,
    usd_to_micro_usd,
    validate_model_payload,
    write_solid_png,
)
from src.comparison_grid import ComparisonShot, render_comparison_grid, safe_output_path
from src.consistency import decode_png_rgb, image_dimensions
from src.evaluator import delta_e2000, image_structural_ssim, structural_ssim
from src.storyboard import FluxModel, ShotSpec

TEST_TOKEN = "-".join(("unit", "cp2", "fixture", "9999"))


class _FakeResp:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_FakeResp":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


# ------------------------------------------------------------------ live BFL OpenAPI contracts


def test_flux3_video_t2v_and_i2v_payloads_and_pricing() -> None:
    shot_5s = ShotSpec(
        shot_id="VID_5",
        scene_title="Infernal Fracture",
        prompt="Molten basalt fissures glowing under ash",
        model=FluxModel.FLUX_3_VIDEO,
        duration_sec=5.0,
    )
    t2v = build_model_payload(shot_5s, prompt=shot_5s.prompt, reference_b64=None)
    assert t2v["mode"] == "t2v"
    assert t2v["duration"] == 5 and isinstance(t2v["duration"], int)
    assert t2v["aspect_ratio"] == "16:9"
    assert t2v["resolution"] == "hd"
    assert t2v["generate_audio"] is True
    assert "seed" not in t2v
    assert "input_image" not in t2v
    assert "keyframes" not in t2v
    assert validate_model_payload(FluxModel.FLUX_3_VIDEO, t2v) == []

    i2v = build_model_payload(shot_5s, prompt=shot_5s.prompt, reference_b64="QUJD")
    assert i2v["mode"] == "i2v"
    assert i2v["keyframes"] == "QUJD"
    assert "seed" not in i2v
    assert "input_image" not in i2v
    assert validate_model_payload(FluxModel.FLUX_3_VIDEO, i2v) == []
    assert canonical_payload(i2v)["keyframes"].startswith("sha256:")

    # Verified per-second BFL pricing (bfl.ai/pricing, 2026-12-04).
    assert estimate_shot_cost_usd(FluxModel.FLUX_3_VIDEO, duration_sec=5.0, resolution="hd") == 0.75
    assert estimate_shot_cost_usd(FluxModel.FLUX_3_VIDEO, duration_sec=8.0, resolution="hd") == 1.2
    assert estimate_shot_cost_usd(FluxModel.FLUX_3_VIDEO, duration_sec=6.0, resolution="fhd") == 1.44
    assert estimate_shot_cost_usd(FluxModel.FLUX_3_VIDEO, duration_sec=5.0, draft=True) == 0.3
    assert planned_shot_cost_usd(shot_5s, has_reference=True) == 0.75


def test_flux2_klein_and_flux3_image_contracts_and_pricing() -> None:
    klein_shot = ShotSpec(
        shot_id="K9B",
        scene_title="Draft Sweep",
        prompt="Weathered runner on wet basalt",
        model=FluxModel.FLUX_2_KLEIN_9B,
        width=1024,
        height=1024,
        seed=12,
    )
    klein_payload = build_model_payload(klein_shot, prompt=klein_shot.prompt, reference_b64="QUJD")
    assert validate_model_payload(FluxModel.FLUX_2_KLEIN_9B, klein_payload) == []
    assert "disable_pup" not in klein_payload
    assert "prompt_upsampling" not in klein_payload
    # 1024x1024 = 1.05 MP -> 2 MP billed: $0.015 + $0.002 = $0.017 (+ $0.004 ref = $0.021)
    assert estimate_shot_cost_usd(FluxModel.FLUX_2_KLEIN_9B, 1024, 1024, reference_count=0) == 0.017
    assert estimate_shot_cost_usd(FluxModel.FLUX_2_KLEIN_9B, 1024, 1024, reference_count=1) == 0.021

    f3_shot = ShotSpec(
        shot_id="F3I",
        scene_title="Hero Still",
        prompt="Cathedral clouds parting over basalt bridge",
        model=FluxModel.FLUX_3_IMAGE,
        width=1920,
        height=1080,
    )
    f3_payload = build_model_payload(f3_shot, prompt=f3_shot.prompt, reference_b64="QUJD")
    assert validate_model_payload(FluxModel.FLUX_3_IMAGE, f3_payload) == []
    assert "seed" not in f3_payload
    assert "output_format" not in f3_payload
    assert f3_payload["grounding"] is False
    assert canonical_payload(f3_payload)["images"][0].startswith("sha256:")
    # 1920x1080 = 2,073,600 px <= 2,097,152 (1.5k tier) -> $0.070
    assert estimate_shot_cost_usd(FluxModel.FLUX_3_IMAGE, 1920, 1080) == 0.070

    f3k_shot = ShotSpec(
        shot_id="F3K",
        scene_title="Fast Draft",
        prompt="Fast draft keyframe",
        model=FluxModel.FLUX_3_IMAGE_KLEIN,
        width=1024,
        height=1024,
        seed=99,
    )
    f3k_payload = build_model_payload(f3k_shot, prompt=f3k_shot.prompt, reference_b64="QUJD")
    assert validate_model_payload(FluxModel.FLUX_3_IMAGE_KLEIN, f3k_payload) == []
    assert f3k_payload["seed"] == 99
    assert estimate_shot_cost_usd(FluxModel.FLUX_3_IMAGE_KLEIN, 1024, 1024) == 0.009


def test_polling_accepts_reasoning_and_generating_and_captures_settled_cost(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BFL_API_KEY", TEST_TOKEN)
    sample = write_solid_png(tmp_path / "sample.png", 64, 64, (43, 45, 56)).read_bytes()
    states = iter(
        [
            {"status": "Pending"},
            {"status": "Reasoning"},
            {"status": "Generating"},
            {"status": "Ready", "cost": 6.0, "result": {"sample": "https://x.local/out.png"}},
        ]
    )

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = getattr(req, "full_url", str(req))
        if getattr(req, "data", None):
            return _FakeResp(json.dumps({"id": "job-rg", "polling_url": "https://x.local/poll/rg"}).encode())
        if "/poll/" in url:
            return _FakeResp(json.dumps(next(states)).encode())
        return _FakeResp(sample)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    client = BFLClient(BFLConfig(mock_mode=False, poll_interval_sec=0.01, poll_jitter_ratio=0.0), sleep_fn=lambda _: None)
    res = client.generate_shot(
        ShotSpec(shot_id="RG_01", scene_title="RG", prompt="Runner", width=64, height=64),
        tmp_path / "out",
    )
    assert res.status == "Ready"
    assert res.metadata["polls"] == 4
    assert res.metadata["provider_cost"] == 6.0
    assert res.metadata["settled_cost_credits"] == 6.0


def test_no_card_generated_is_terminal_and_get_credits_reads_balance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BFL_API_KEY", TEST_TOKEN)

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = getattr(req, "full_url", str(req))
        if url.endswith("/v1/credits"):
            return _FakeResp(json.dumps({"credits": 5000.0}).encode())
        if getattr(req, "data", None):
            return _FakeResp(json.dumps({"id": "nc1", "polling_url": "https://x.local/poll/nc1"}).encode())
        return _FakeResp(json.dumps({"status": "No Card Generated"}).encode())

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    client = BFLClient(BFLConfig(mock_mode=False, poll_interval_sec=0.01), sleep_fn=lambda _: None)
    assert client.get_credits() == {"credits": 5000.0, "usd": 50.0}
    with pytest.raises(BFLTerminalStatusError) as exc_info:
        client.generate_shot(ShotSpec(shot_id="NC_01", scene_title="NC", prompt="Test", width=64, height=64), tmp_path)
    assert exc_info.value.status == "No Card Generated"


def test_webhook_url_validation() -> None:
    shot = ShotSpec(shot_id="WH", scene_title="WH", prompt="Cinema frame", width=1920, height=1080)
    payload = build_model_payload(shot, prompt="Cinema frame")
    assert validate_model_payload(FluxModel.FLUX_2_PRO, {**payload, "webhook_url": "https://example.com/hook"}) == []
    bad = validate_model_payload(FluxModel.FLUX_2_PRO, {**payload, "webhook_url": "ftp://bad.local/hook"})
    assert any("webhook_url" in p for p in bad)


# ------------------------------------------------------------------ micro-USD & redaction


def test_micro_usd_exact_accounting_and_input_validation(tmp_path: Path) -> None:
    assert usd_to_micro_usd(0.009) == 9_000
    assert micro_usd_to_usd(34_280_000) == 34.28
    for bad_usd in (True, False, float("inf"), float("nan"), -0.01):
        with pytest.raises((TypeError, ValueError)):
            usd_to_micro_usd(bad_usd)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        micro_usd_to_usd(True)  # type: ignore[arg-type]

    for bad_cap in (True, float("inf"), float("nan"), -1.0):
        with pytest.raises(ValueError):
            CreditCapLedger(tmp_path / "bad.jsonl", max_usd=bad_cap)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        BFLConfig(session_max_usd=float("inf"))
    with pytest.raises(ValueError):
        BFLConfig(session_max_calls=True)  # type: ignore[arg-type]

    # Exact micro-USD accumulation across 500 shots has zero floating-point drift.
    ledger = CreditCapLedger(tmp_path / "exact.jsonl", max_usd=4.50)
    for i in range(500):
        ledger.record(f"S_{i:03d}", "flux-3-image-klein", f"req-{i}", i, 0.009, mocked=True)
    assert ledger.total_spent_micro_usd == 4_500_000
    assert ledger.total_spent_usd == 4.5
    assert ledger.remaining_micro_usd == 0
    assert ledger.can_afford(0.001) is False


def test_redact_secrets_handles_nested_mappings_sets_and_tokens() -> None:
    synthetic_bearer = "Bearer " + "x".join(("unit", "placeholder", "value", "1234"))
    synthetic_prefixed = "_".join(("bfl", "placeholder", "token", "value", "9876"))
    payload = {
        "x-key": TEST_TOKEN,
        "Authorization": synthetic_bearer,
        "nested": [{"note": f"leaked {synthetic_prefixed} inside list"}],
        "bag": {synthetic_bearer, "safe_tag"},
        "frozen": frozenset({f"key={synthetic_prefixed}"}),
    }
    cleaned = redact_secrets(payload, extra_secrets=(TEST_TOKEN,))
    assert cleaned["x-key"] == "[redacted]"
    assert cleaned["Authorization"] == "[redacted]"
    assert synthetic_prefixed not in cleaned["nested"][0]["note"]
    assert all(synthetic_bearer not in item for item in cleaned["bag"])
    assert "safe_tag" in cleaned["bag"]
    assert all(synthetic_prefixed not in item for item in cleaned["frozen"])


# ------------------------------------------------------------------ CIEDE2000 & Gaussian SSIM


def test_delta_e2000_guards_and_structural_ssim_invariants(tmp_path: Path) -> None:
    for bad_k in (0.0, -1.0, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            delta_e2000((50.0, 0.0, 0.0), (50.0, 0.0, 0.0), k_l=bad_k)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        delta_e2000((float("nan"), 0.0, 0.0), (50.0, 0.0, 0.0))

    grid_a = [[((x * 16) % 256, (y * 16) % 256, 80) for x in range(16)] for y in range(16)]
    grid_b = [[((x * 16 + 4) % 256, (y * 16) % 256, 85) for x in range(16)] for y in range(16)]
    grid_inv = [[(255 - p[0], 255 - p[1], 255 - p[2]) for p in row] for row in grid_a]

    assert structural_ssim(grid_a, grid_a, win_size=7, sigma=1.5) == 1.0
    sim_ab = structural_ssim(grid_a, grid_b, win_size=7, sigma=1.5)
    sim_ba = structural_ssim(grid_b, grid_a, win_size=7, sigma=1.5)
    assert sim_ab == sim_ba
    assert 0.5 < sim_ab < 1.0
    assert structural_ssim(grid_a, grid_inv, win_size=7, sigma=1.5) < 0.2

    for bad_win in (0, -3, True):
        with pytest.raises(ValueError):
            structural_ssim(grid_a, grid_a, win_size=bad_win)  # type: ignore[arg-type]
    for bad_sigma in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            structural_ssim(grid_a, grid_a, sigma=bad_sigma)
    bad_grid = [[(float("nan"), 0.0, 0.0)]]
    with pytest.raises(ValueError):
        structural_ssim(bad_grid, bad_grid)

    p1 = write_solid_png(tmp_path / "p1.png", 64, 36, (43, 45, 56))
    p2 = write_solid_png(tmp_path / "p2.png", 64, 36, (220, 120, 40))
    p3 = write_solid_png(tmp_path / "p3.png", 64, 36, (245, 240, 235))
    assert image_structural_ssim(p1, p1) == 1.0
    assert image_structural_ssim(p1, p2) < 0.75
    assert image_structural_ssim(p1, p3) < 0.45


# ------------------------------------------------------------------ comparison grid exporter


def test_comparison_grid_is_deterministic_valid_png_and_guards_paths(tmp_path: Path) -> None:
    assert safe_output_path(tmp_path, "sub/grid.png") == (tmp_path / "sub" / "grid.png").resolve()
    for bad_rel in ("../escape.png", "/etc/passwd", "bad\x00.png", "   "):
        with pytest.raises(ValueError):
            safe_output_path(tmp_path, bad_rel)

    hell_1 = write_solid_png(tmp_path / "hell_1.png", 64, 36, (210, 40, 180))
    heaven_1 = write_solid_png(tmp_path / "heaven_1.png", 64, 36, (43, 45, 56))
    hell_2 = write_solid_png(tmp_path / "hell_2.png", 64, 36, (43, 45, 56))
    heaven_2 = write_solid_png(tmp_path / "heaven_2.png", 64, 36, (45, 47, 58))

    shots = [
        ComparisonShot(
            shot_id="BB_001",
            scene_title="Basalt Causeway",
            baseline_path=hell_1,
            candidate_path=heaven_1,
            anchor_hex_palette=("#2B2D38", "#C87D55"),
            cost_usd=0.04,
            max_delta_e=5.0,
            min_ssim=0.0,
        ),
        ComparisonShot(
            shot_id="BB_002",
            scene_title="Cathedral Clouds",
            baseline_path=hell_2,
            candidate_path=heaven_2,
            anchor_hex_palette=("#2B2D38", "#C87D55"),
            cost_usd=0.105,
            max_delta_e=5.0,
            min_ssim=0.70,
        ),
    ]
    out_a = tmp_path / "grid_a.png"
    out_b = tmp_path / "grid_b.png"
    summary_a = render_comparison_grid(shots, out_a, tile_size=(128, 72))
    summary_b = render_comparison_grid(shots, out_b, tile_size=(128, 72))

    assert out_a.is_file()
    assert out_a.read_bytes() == out_b.read_bytes()
    assert summary_a["sha256"] == summary_b["sha256"]
    assert image_dimensions(out_a) == (summary_a["width"], summary_a["height"])
    w, h, _rows = decode_png_rgb(out_a)
    assert (w, h) == (summary_a["width"], summary_a["height"])
    assert summary_a["shot_count"] == 2
    assert summary_a["pass_count"] == 2
    assert summary_a["rows"][0]["delta_e_improvement"] > 20.0
    assert summary_a["rows"][1]["structural_ssim"] > 0.95
    assert summary_a["rows"][1]["cost_micro_usd"] == 105_000

    with pytest.raises(ValueError):
        ComparisonShot("X", "Bad", hell_1, heaven_1, ("NOT_HEX",))
    with pytest.raises(ValueError):
        ComparisonShot("X", "Bad", hell_1, heaven_1, ("#2B2D38",), cost_usd=float("inf"))
    with pytest.raises(ValueError):
        render_comparison_grid(shots, tmp_path / "bad.png", tile_size=(0, 72))
