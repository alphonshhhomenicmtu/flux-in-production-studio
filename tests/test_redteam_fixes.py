"""Regression tests for the Nov 29 pre-credit red-team fixes (P0-1..P0-5, P1-6..P1-9)."""

from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
from urllib import error as urlerror
from urllib import request as urlrequest
import zlib

import pytest

from scripts.run_bfl_production import main as prod_cli_main, run_production
from scripts.run_real_rtl_credits import (
    artifact_is_valid,
    build_rtl_storyboard,
    find_shot_artifact,
    main as rtl_main,
    package_cost_usd,
    run_rtl_credits,
)
from src.bfl_client import (
    BFLAPIError,
    BFLClient,
    BFLConfig,
    BFLTerminalStatusError,
    CreditCapLedger,
    SampleDownloadError,
    aspect_ratio_string,
    build_model_payload,
    estimate_shot_cost_usd,
    round_up_to_multiple,
    sniff_media_extension,
    write_solid_png,
)
from src.consistency import (
    anchor_drift,
    check_shot_consistency,
    decode_png_rgb,
    image_dimensions,
    inspect_png_metrics,
    resolution_gate,
)
from src.storyboard import CharacterRef, FluxModel, ShotSpec


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "test-key-ephemeral-abcdef"
HAS_FFMPEG = shutil.which("ffmpeg") is not None


class _Resp:
    def __init__(self, body: bytes) -> None:
        self._buf = io.BytesIO(body)

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def _http_error(url: str, code: int, body: bytes = b"", headers: dict | None = None) -> urlerror.HTTPError:
    from email.message import Message

    msg = Message()
    for key, value in (headers or {}).items():
        msg[key] = value
    return urlerror.HTTPError(url, code, f"HTTP {code}", msg, io.BytesIO(body))


def _url(req: object) -> str:
    return req.full_url if hasattr(req, "full_url") else str(req)  # type: ignore[attr-defined]


def _client(**overrides: object) -> BFLClient:
    config = dict(mock_mode=False, poll_interval_sec=0.01, max_retries=3, timeout_sec=5.0)
    config.update(overrides)
    return BFLClient(config=BFLConfig(**config), sleep_fn=lambda _d: None)  # type: ignore[arg-type]


def _jpeg_bytes(tmp_path: Path, width: int = 64, height: int = 36) -> bytes:
    """A real JPEG when ffmpeg exists, otherwise a minimal SOF0-bearing stub."""
    if HAS_FFMPEG:
        out = tmp_path / "sample_src.jpg"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                "-i", f"color=c=0x1E2B38:s={width}x{height}", "-frames:v", "1", str(out),
            ],
            check=True,
            capture_output=True,
        )
        return out.read_bytes()
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, height, width, 1) + b"\x01\x11\x00"
    return b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9 + sof + b"\x00" * 64 + b"\xff\xd9"


# ---------------------------------------------------------------- conftest guard


def test_conftest_strips_key_and_blocks_real_network() -> None:
    assert "BFL_API_KEY" not in os.environ
    with pytest.raises(AssertionError, match="Blocked a real network call"):
        urlrequest.urlopen("https://api.bfl.ai/v1/flux-2-pro")


# ---------------------------------------------------------------- P0-1 output format


def test_still_payloads_request_png_and_sniffer_detects_real_format(tmp_path: Path) -> None:
    for model in (FluxModel.FLUX_2_PRO, FluxModel.FLUX_KONTEXT_PRO, FluxModel.FLUX_PRO_1_1_ULTRA):
        shot = ShotSpec(shot_id="S", scene_title="S", prompt="p", model=model)
        assert build_model_payload(shot, prompt="p")["output_format"] == "png"
    png = write_solid_png(tmp_path / "a.png", 8, 8, (1, 2, 3)).read_bytes()
    assert sniff_media_extension(png) == ".png"
    assert sniff_media_extension(b"\xff\xd8\xff\xe0" + b"\x00" * 40) == ".jpg"
    assert sniff_media_extension(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == ".webp"
    assert sniff_media_extension(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 20) == ".mp4"
    assert sniff_media_extension(b"<html>expired</html>") is None


def test_jpeg_sample_is_saved_as_jpg_and_counts_as_valid(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    jpeg = _jpeg_bytes(tmp_path)

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if url.endswith("/v1/flux-2-pro"):
            return _Resp(json.dumps({"id": "j1", "polling_url": "https://x.local/poll/j1"}).encode())
        if "/poll/" in url:
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        return _Resp(jpeg)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    shot = ShotSpec(shot_id="JPG_01", scene_title="J", prompt="p", width=64, height=36)
    res = _client().generate_shot(shot, tmp_path / "frames")
    assert res.artifact_path.name == "JPG_01.jpg"
    assert res.metadata["format"] == "jpg"
    assert artifact_is_valid(res.artifact_path)
    assert find_shot_artifact(tmp_path / "frames", "JPG_01") == res.artifact_path
    assert image_dimensions(res.artifact_path) == (64, 36)


def test_jpeg_live_run_resumes_with_zero_new_posts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    jpeg = _jpeg_bytes(tmp_path)
    posts: list[int] = []

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        data = getattr(req, "data", None)
        if data:
            body = json.loads(data.decode())
            seed = int(body.get("seed", 321))
            posts.append(seed)
            return _Resp(json.dumps({"id": f"job-{seed}", "polling_url": f"https://x.local/poll/{seed}"}).encode())
        if "/poll/" in url:
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        return _Resp(jpeg)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    out = tmp_path / "jpeg-live"
    first = run_rtl_credits(out, live=True, client=_client(), env={})
    assert first["failed_shots"] == []
    assert len(posts) == 6
    assert (out / "frames" / "RTL_ANCHOR.jpg").is_file()

    second = run_rtl_credits(out, live=True, client=_client(), env={})
    assert len(posts) == 6, "a JPEG sample must not trigger a second billed POST on resume"
    assert second["request_ids"] == first["request_ids"]
    assert second["total_spent_usd"] == first["total_spent_usd"]


# ---------------------------------------------------------------- P0-2 per-model schema


def test_per_model_payload_schemas() -> None:
    ref = base64.b64encode(b"anchor").decode()

    flux2 = build_model_payload(
        ShotSpec(shot_id="F", scene_title="F", prompt="p", model=FluxModel.FLUX_2_PRO), prompt="p", reference_b64=ref
    )
    assert (flux2["width"], flux2["height"]) == (1920, 1088)
    assert flux2["width"] % 16 == 0 and flux2["height"] % 16 == 0
    assert flux2["input_image"] == ref
    assert "aspect_ratio" not in flux2

    kontext = build_model_payload(
        ShotSpec(shot_id="K", scene_title="K", prompt="p", model=FluxModel.FLUX_KONTEXT_PRO), prompt="p", reference_b64=ref
    )
    assert kontext["aspect_ratio"] == "16:9"
    assert "width" not in kontext and "height" not in kontext
    assert kontext["input_image"] == ref

    ultra = build_model_payload(
        ShotSpec(shot_id="U", scene_title="U", prompt="p", model=FluxModel.FLUX_PRO_1_1_ULTRA), prompt="p", reference_b64=ref
    )
    assert ultra["aspect_ratio"] == "16:9"
    assert ultra["image_prompt"] == ref
    assert "input_image" not in ultra and "width" not in ultra
    assert ultra["raw"] is False

    video = build_model_payload(
        ShotSpec(shot_id="V", scene_title="V", prompt="p", model=FluxModel.FLUX_3_VIDEO, duration_sec=8.0),
        prompt="p",
        reference_b64=ref,
    )
    assert video["mode"] == "i2v"
    assert video["keyframes"] == ref, "the video shot must carry the anchor identity in keyframes"
    assert video["duration"] == 8 and isinstance(video["duration"], int)
    assert video["resolution"] == "hd"
    assert "input_image" not in video
    assert "seed" not in video
    assert "output_format" not in video


def test_dimension_helpers() -> None:
    assert round_up_to_multiple(1080) == 1088
    assert round_up_to_multiple(1920) == 1920
    assert aspect_ratio_string(1920, 1080) == "16:9"
    assert aspect_ratio_string(1080, 1920) == "9:16"


def test_resolution_gate_accepts_real_flux_sizes_and_rejects_wrong_frames() -> None:
    assert resolution_gate(1920, 1080, 1920, 1080)[0] is True
    assert resolution_gate(1920, 1088, 1920, 1080)[0] is True  # FLUX.2 multiple of 16
    assert resolution_gate(1392, 752, 1920, 1080)[0] is True  # Kontext ~1 MP 16:9
    assert resolution_gate(1024, 1024, 1920, 1080)[0] is False  # default 1:1
    assert resolution_gate(640, 360, 1920, 1080)[0] is False  # 3x upscale


def test_kontext_and_flux2_frames_pass_consistency_resolution(tmp_path: Path) -> None:
    shot = ShotSpec(shot_id="R", scene_title="R", prompt="p", character_refs=[])
    flux2 = write_solid_png(tmp_path / "f2.png", 1920, 1088, (30, 40, 50))
    report = check_shot_consistency(flux2, shot, {})
    assert report.resolution_ok, report.warnings
    square = write_solid_png(tmp_path / "sq.png", 512, 512, (30, 40, 50))
    assert check_shot_consistency(square, shot, {}).resolution_ok is False


# ---------------------------------------------------------------- P0-3 statuses & HTTP


@pytest.mark.parametrize("status", ["Content Moderated", "Request Moderated", "Task not found", "Error"])
def test_terminal_statuses_fail_fast_and_are_ledgered(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: str
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    polls = {"n": 0}

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "m1", "polling_url": "https://x.local/poll/m1"}).encode())
        polls["n"] += 1
        return _Resp(json.dumps({"status": status}).encode())

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    ledger = CreditCapLedger(ledger_path=tmp_path / "l.jsonl", max_usd=5.0)
    client = _client()
    client.ledger = ledger
    shot = ShotSpec(shot_id="MOD_01", scene_title="M", prompt="p", width=64, height=36)
    with pytest.raises(BFLTerminalStatusError, match="BFL generation failed") as info:
        client.generate_shot(shot, tmp_path)
    assert info.value.status == status
    assert polls["n"] == 1, "a terminal status must not be polled until timeout"
    assert [row["status"] for row in ledger.entries] == ["Pending", status]


@pytest.mark.parametrize("code", [402, 403, 422])
def test_submit_4xx_is_not_retried_and_keeps_redacted_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, code: int
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    calls = {"n": 0}

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        body = json.dumps({"detail": f"bad request for key {FAKE_KEY}"}).encode()
        raise _http_error(_url(req), code, body)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    ledger = CreditCapLedger(ledger_path=tmp_path / "l.jsonl", max_usd=5.0)
    client = _client()
    client.ledger = ledger
    shot = ShotSpec(shot_id="REJ_01", scene_title="R", prompt="p", width=64, height=36)
    with pytest.raises(BFLAPIError) as info:
        client.generate_shot(shot, tmp_path)
    assert calls["n"] == 1
    assert info.value.status_code == code
    assert "bad request" in str(info.value)
    assert FAKE_KEY not in str(info.value)
    assert "[redacted]" in str(info.value)
    assert ledger.entries == []  # BFL refused the job, nothing was billed


def test_submit_429_honours_retry_after_then_succeeds(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    sample = write_solid_png(tmp_path / "s.png", 64, 36, (5, 6, 7)).read_bytes()
    posts = {"n": 0}
    sleeps: list[float] = []

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if getattr(req, "data", None):
            posts["n"] += 1
            if posts["n"] == 1:
                raise _http_error(url, 429, b"slow down", {"Retry-After": "3"})
            return _Resp(json.dumps({"id": "r1", "polling_url": "https://x.local/poll/r1"}).encode())
        if "/poll/" in url:
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        return _Resp(sample)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    client = BFLClient(
        config=BFLConfig(mock_mode=False, poll_interval_sec=0.01, max_retries=3),
        sleep_fn=sleeps.append,
    )
    res = client.generate_shot(ShotSpec(shot_id="RL", scene_title="R", prompt="p", width=64, height=36), tmp_path)
    assert res.request_id == "r1"
    assert posts["n"] == 2
    assert sleeps[0] == 3.0


def test_poll_get_retries_transient_errors_but_not_4xx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    sample = write_solid_png(tmp_path / "s.png", 64, 36, (5, 6, 7)).read_bytes()
    polls = {"n": 0}

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "g1", "polling_url": "https://x.local/poll/g1"}).encode())
        if "/poll/" in url:
            polls["n"] += 1
            if polls["n"] == 1:
                raise urlerror.URLError("transient reset")
            if polls["n"] == 2:
                raise _http_error(url, 503, b"busy")
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        return _Resp(sample)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    res = _client().generate_shot(ShotSpec(shot_id="GR", scene_title="G", prompt="p", width=64, height=36), tmp_path)
    assert res.status == "Ready"
    assert polls["n"] == 3

    def not_found(req, timeout=30):  # type: ignore[no-untyped-def]
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "g2", "polling_url": "https://x.local/poll/g2"}).encode())
        polls["n"] += 1
        raise _http_error(_url(req), 404, b"no such task")

    polls["n"] = 0
    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", not_found)
    with pytest.raises(BFLAPIError, match="HTTP 404"):
        _client().generate_shot(ShotSpec(shot_id="NF", scene_title="N", prompt="p", width=64, height=36), tmp_path)
    assert polls["n"] == 1


# ---------------------------------------------------------------- P0-4 explicit --live


def test_production_runner_stays_mock_when_a_key_is_exported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)  # urlopen is still blocked by conftest
    summary = run_production(
        storyboard_path=PROJECT_ROOT / "examples/babelsberg_heaven_hell.json",
        out_dir=tmp_path / "prod",
    )
    assert summary["mock_mode"] is True
    assert summary["live"] is False
    assert summary["total_spent_usd"] == 0.0


def test_production_runner_live_requires_key_and_smoke_caps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    board = str(PROJECT_ROOT / "examples/babelsberg_heaven_hell.json")
    assert prod_cli_main(["--storyboard", board, "--out", str(tmp_path / "nokey"), "--live"]) == 2
    with pytest.raises(RuntimeError, match="BFL_API_KEY is required with --live"):
        run_production(storyboard_path=Path(board), out_dir=tmp_path / "nokey2", live=True)

    out = tmp_path / "smoke"
    assert prod_cli_main(["--storyboard", board, "--out", str(out), "--smoke", "--charge-mock-budget"]) == 0
    rows = [json.loads(line) for line in (out / "credit_ledger.jsonl").read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["max_usd"] == 5.0


# ---------------------------------------------------------------- P0-5 per-shot isolation


class _FailingVideoClient:
    """Billed stills succeed; the video endpoint answers 404 like an unknown model."""

    def __init__(self, fail_anchor: bool = False) -> None:
        self.ledger = None
        self.calls: list[str] = []
        self.fail_anchor = fail_anchor

    def generate_shot(self, shot, out_dir, characters=None, previous_frames=None):  # type: ignore[no-untyped-def]
        from src.bfl_client import GenerationResult

        self.calls.append(shot.shot_id)
        if self.fail_anchor and shot.shot_id == "RTL_ANCHOR":
            raise BFLAPIError("HTTP 422 on anchor", 422)
        if shot.model == FluxModel.FLUX_3_VIDEO:
            raise BFLAPIError("BFL submit was rejected with HTTP 404: Not Found", 404)
        path = write_solid_png(out_dir / f"{shot.shot_id}.png", 192, 108, (30, 43, 56))
        self.ledger.record(shot.shot_id, shot.model.value, f"req-{shot.shot_id}", shot.seed, 0.05, mocked=False)
        return GenerationResult(
            shot_id=shot.shot_id, model=shot.model.value, request_id=f"req-{shot.shot_id}", status="Ready",
            artifact_path=path, width=shot.width, height=shot.height, seed=shot.seed, mocked=False,
            estimated_cost_usd=0.05,
        )


def test_video_404_falls_back_to_labelled_push_in_and_keeps_paid_stills(tmp_path: Path) -> None:
    out = tmp_path / "video-fallback"
    summary = run_rtl_credits(out, live=True, client=_FailingVideoClient(), env={})
    manifest = json.loads((out / "shot_manifest.json").read_text())
    vid = next(row for row in manifest["shots"] if row["shot_id"] == "RTL_VID")
    assert vid["status"] == "fallback"
    assert vid["fallback"] == ("ffmpeg_push_in" if HAS_FFMPEG else "anchor_hold")
    assert "404" in vid["fallback_reason"]
    assert vid["estimated_cost_usd"] == 0.0
    assert summary["failed_shots"] == []
    assert summary["shots"] == 6
    assert (out / "render_rtl_1080p24.sh").is_file()
    note = (out / "RTL_WORKFLOW_NOTE.md").read_text()
    assert "not a FLUX video sample" in note
    if HAS_FFMPEG:
        fallback = out / "frames" / "RTL_VID.fallback.mp4"
        assert artifact_is_valid(fallback)
        # The fallback file is never mistaken for a billed sample on resume.
        assert find_shot_artifact(out / "frames", "RTL_VID") is None


def test_anchor_failure_still_aborts_before_spending_on_chained_shots(tmp_path: Path) -> None:
    client = _FailingVideoClient(fail_anchor=True)
    with pytest.raises(BFLAPIError, match="anchor"):
        run_rtl_credits(tmp_path / "anchor-fail", live=True, client=client, env={})
    assert client.calls == ["RTL_ANCHOR"]
    assert rtl_main  # CLI entry point stays importable


def test_unanswered_post_blocks_a_second_post_until_resubmit(tmp_path: Path) -> None:
    out = tmp_path / "uncertain"
    out.mkdir()
    ledger = CreditCapLedger(ledger_path=out / "credit_ledger.jsonl", max_usd=250.0)
    ledger.record("RTL_K01", "flux-kontext-pro", "uncertain-RTL_K01-x", 311, 0.04, mocked=False, status="SubmitUncertain")

    class _Recorder(_FailingVideoClient):
        pass

    first = _Recorder()
    summary = run_rtl_credits(out, live=True, client=first, env={})
    assert "RTL_K01" not in first.calls
    assert "RTL_K01" in summary["failed_shots"]
    manifest = json.loads((out / "shot_manifest.json").read_text())
    k01 = next(row for row in manifest["shots"] if row["shot_id"] == "RTL_K01")
    assert "--resubmit RTL_K01" in k01["error"]

    second = _Recorder()
    summary = run_rtl_credits(out, live=True, client=second, env={}, resubmit=["RTL_K01"])
    assert second.calls == ["RTL_K01", "RTL_VID"]
    assert summary["failed_shots"] == []


# ---------------------------------------------------------------- P1-6 decoded pixels


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _write_filtered_png(path: Path, pixels: list[list[tuple[int, int, int]]]) -> Path:
    """Encode an RGB PNG cycling filters None/Sub/Up/Average/Paeth, as real encoders do."""
    height, width = len(pixels), len(pixels[0])
    prev = bytearray(width * 3)
    raw = bytearray()
    for y, row in enumerate(pixels):
        line = bytearray(c for px in row for c in px)
        ftype = y % 5
        enc = bytearray(len(line))
        for i, x in enumerate(line):
            left = line[i - 3] if i >= 3 else 0
            up = prev[i]
            ul = prev[i - 3] if i >= 3 else 0
            pred = (0, left, up, (left + up) >> 1, _paeth(left, up, ul))[ftype]
            enc[i] = (x - pred) & 0xFF
        raw += bytes([ftype]) + enc
        prev = line

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))
    return path


def test_png_decoder_undoes_row_filters(tmp_path: Path) -> None:
    width, height = 32, 20
    pixels = [[((x * 8) % 256, (y * 12) % 256, 200) for x in range(width)] for y in range(height)]
    path = _write_filtered_png(tmp_path / "filtered.png", pixels)
    w, h, rows = decode_png_rgb(path)
    assert (w, h) == (width, height)
    assert rows == pixels

    expected = tuple(round(sum(px[c] for row in pixels for px in row) / (width * height)) for c in range(3))
    _w, _h, mean_rgb = inspect_png_metrics(path)
    assert all(abs(mean_rgb[c] - expected[c]) <= 3 for c in range(3)), (mean_rgb, expected)


def test_anchor_drift_is_low_for_same_look_and_high_for_a_different_frame(tmp_path: Path) -> None:
    anchor = write_solid_png(tmp_path / "anchor.png", 64, 36, (30, 43, 56))
    close = write_solid_png(tmp_path / "close.png", 64, 36, (33, 45, 52))
    far = write_solid_png(tmp_path / "far.png", 64, 36, (240, 230, 210))
    assert anchor_drift(anchor, anchor) == 0.0
    assert anchor_drift(anchor, close) < 0.05
    assert anchor_drift(anchor, far) > 0.5

    shot = ShotSpec(shot_id="D", scene_title="D", prompt="p", width=64, height=36, character_refs=["c"])
    chars = {"c": CharacterRef(name="c", description="d", anchor_hex_palette=["#1E2B38", "#F0E6D2"])}
    report = check_shot_consistency(far, shot, chars, anchor_image_path=anchor)
    assert report.passed is False
    assert any("Anchor drift" in w for w in report.warnings)


# ---------------------------------------------------------------- P1-7 RTL consistency


def test_rtl_dry_run_records_per_shot_anchor_drift(tmp_path: Path) -> None:
    out = tmp_path / "rtl-qa"
    summary = run_rtl_credits(out, live=False, env={})
    manifest = json.loads((out / "shot_manifest.json").read_text())
    stills = [row for row in manifest["shots"] if row["role"] == "cinema_still"]
    assert stills and all(row["consistency"]["anchor_drift"] is not None for row in stills)
    anchor = next(row for row in manifest["shots"] if row["role"] == "character_anchor")
    assert anchor["consistency"]["anchor_drift"] is None
    assert summary["all_consistency_passed"] is True
    assert "anchor drift" in (out / "RTL_WORKFLOW_NOTE.md").read_text()


# ---------------------------------------------------------------- P1-8 cost model


def test_flux2_cost_is_per_megapixel_and_reference_aware(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert estimate_shot_cost_usd(FluxModel.FLUX_2_PRO) == 0.05  # flat table unchanged
    no_ref = estimate_shot_cost_usd(FluxModel.FLUX_2_PRO, 1920, 1088)
    with_ref = estimate_shot_cost_usd(FluxModel.FLUX_2_PRO, 1920, 1088, reference_count=1)
    assert no_ref == 0.06
    assert with_ref > no_ref
    board = build_rtl_storyboard()
    assert package_cost_usd(board) <= 5.0  # fits the Nov 30 smoke cap

    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    sample = write_solid_png(tmp_path / "s.png", 64, 36, (5, 6, 7)).read_bytes()

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "c1", "polling_url": "https://x.local/poll/c1", "cost": 4.5}).encode())
        if "/poll/" in url:
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        return _Resp(sample)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    ledger = CreditCapLedger(ledger_path=tmp_path / "l.jsonl", max_usd=5.0)
    client = _client()
    client.ledger = ledger
    client.generate_shot(ShotSpec(shot_id="C", scene_title="C", prompt="p", width=64, height=36), tmp_path)
    assert all(row["provider_cost"] == 4.5 for row in ledger.entries)


# ---------------------------------------------------------------- P1-9 sample download


def test_expired_sample_keeps_pending_row_and_transient_sample_error_is_retried(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BFL_API_KEY", FAKE_KEY)
    sample = write_solid_png(tmp_path / "s.png", 64, 36, (5, 6, 7)).read_bytes()
    downloads = {"n": 0, "mode": "expired"}

    def fake_urlopen(req, timeout=30):  # type: ignore[no-untyped-def]
        url = _url(req)
        if getattr(req, "data", None):
            return _Resp(json.dumps({"id": "e1", "polling_url": "https://x.local/poll/e1"}).encode())
        if "/poll/" in url:
            return _Resp(json.dumps({"status": "Ready", "result": {"sample": "https://x.local/s"}}).encode())
        downloads["n"] += 1
        if downloads["mode"] == "expired":
            raise _http_error(url, 403, b"signature expired")
        if downloads["n"] == 1:
            raise urlerror.URLError("reset")
        return _Resp(sample)

    monkeypatch.setattr("src.bfl_client.urlrequest.urlopen", fake_urlopen)
    ledger = CreditCapLedger(ledger_path=tmp_path / "l.jsonl", max_usd=5.0)
    client = _client()
    client.ledger = ledger
    shot = ShotSpec(shot_id="EXP", scene_title="E", prompt="p", width=64, height=36)
    with pytest.raises(SampleDownloadError, match="sample_expired"):
        client.generate_shot(shot, tmp_path / "f")
    assert [row["status"] for row in ledger.entries] == ["Pending"]

    downloads.update(n=0, mode="flaky")
    res = client.poll_accepted_job(
        shot=shot,
        artifact_path=tmp_path / "f" / "EXP.png",
        request_id="e1",
        polling_url="https://x.local/poll/e1",
        estimated_cost_usd=0.03,
    )
    assert res.status == "Ready"
    assert downloads["n"] == 2
    assert [row["status"] for row in ledger.entries] == ["Pending", "Ready"]
