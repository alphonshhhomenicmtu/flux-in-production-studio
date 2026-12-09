"""Regression tests for live BFL API multimodal fixes and web live-proof assets.

Runs 100% offline ($0 spend, network blocked by tests/conftest.py).
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest

from scripts.run_bfl_production import run_production
from src.assembler import build_ffmpeg_command
from src.bfl_client import BFLClient, BFLConfig, CreditCapLedger, GenerationResult, write_solid_png
from src.consistency import image_dimensions
from src.master_qa import generate_contact_sheet
from src.storyboard import CharacterRef, FluxModel, ShotSpec, Storyboard, TrackType, load_storyboard

ROOT = Path(__file__).resolve().parent.parent
FINAL_8SHOT_PATH = ROOT / "examples" / "babelsberg_final_8shot.json"


def test_image_dimensions_probes_mp4_via_ffprobe_and_fails_closed_on_corrupt_mp4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real flux-3-video .mp4 clips probe via ffprobe; corrupt .mp4 fails closed with ValueError."""
    mp4 = tmp_path / "BB_003B.mp4"
    mp4.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00")

    monkeypatch.setattr("src.consistency.shutil.which", lambda name: "/usr/bin/ffprobe" if name == "ffprobe" else None)

    class _OkProc:
        returncode = 0
        stdout = "1280x704\n"

    monkeypatch.setattr("src.consistency.subprocess.run", lambda *a, **kw: _OkProc())
    assert image_dimensions(mp4) == (1280, 704)

    class _FailProc:
        returncode = 1
        stdout = ""

    monkeypatch.setattr("src.consistency.subprocess.run", lambda *a, **kw: _FailProc())
    with pytest.raises(ValueError, match="Unsupported image format"):
        image_dimensions(mp4)


def test_assembler_uses_stream_loop_for_mp4_and_loop_for_png_with_yuv420p_setpts(
    tmp_path: Path,
) -> None:
    """Mixed PNG + flux-3-video MP4 assembly uses -stream_loop for MP4 and normalizes PTS/pix_fmt."""
    sb = Storyboard(
        project_title="Mixed Multimodal Assembly",
        track=TrackType.BABELSBERG,
        aspect_ratio="16:9",
        target_fps=24,
        target_lufs=-14.2,
        characters={"lead": CharacterRef(name="lead", description="Runner", anchor_hex_palette=["#2B2D38"])},
        shots=[
            ShotSpec(
                shot_id="S1",
                scene_title="Still Plate",
                prompt="Still frame",
                model=FluxModel.FLUX_KONTEXT_PRO,
                duration_sec=6.0,
                character_refs=["lead"],
            ),
            ShotSpec(
                shot_id="S2",
                scene_title="Motion Video",
                prompt="Video clip",
                model=FluxModel.FLUX_3_VIDEO,
                duration_sec=8.0,
                character_refs=["lead"],
            ),
        ],
    )
    still = tmp_path / "S1.png"
    clip = tmp_path / "S2.mp4"
    cmd = build_ffmpeg_command(sb, [still, clip], tmp_path / "master.mp4")
    cmd_str = " ".join(cmd)

    # Still uses -loop 1 -framerate 24; video uses -stream_loop -1 without -framerate before -i.
    assert f"-loop 1 -t 6.000 -framerate 24 -i {still}" in cmd_str
    assert f"-stream_loop -1 -t 8.000 -i {clip}" in cmd_str
    assert "format=yuv420p,setpts=PTS-STARTPTS[v0]" in cmd_str
    assert "format=yuv420p,setpts=PTS-STARTPTS[v1]" in cmd_str


def test_contact_sheet_ffmpeg_fallback_single_frame_and_mixed_mp4_trim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """1-shot smoke fallback avoids xstack=inputs=1; multi-shot fallback trims mixed MP4 inputs."""
    recorded: list[list[str]] = []
    monkeypatch.setattr("src.master_qa.shutil.which", lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None)

    def _fake_run(cmd: list[str], **kwargs: Any) -> Any:
        recorded.append(cmd)
        Path(cmd[-1]).write_bytes(b"\x89PNG\r\n\x1a\n")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr("src.master_qa.subprocess.run", _fake_run)

    # Non-unfiltered / non-PNG input forces FFmpeg fallback path cleanly.
    clip_a = tmp_path / "BB_001.jpg"
    clip_b = tmp_path / "BB_003B.mp4"
    clip_a.write_bytes(b"\xff\xd8\xff\xe0fakejpg")
    clip_b.write_bytes(b"\x00\x00\x00\x18ftypmp42")

    out_single = tmp_path / "single.png"
    generate_contact_sheet([clip_a], out_single)
    single_fc = recorded[0][recorded[0].index("-filter_complex") + 1]
    assert "xstack" not in single_fc
    assert "trim=end_frame=1,setpts=PTS-STARTPTS" in single_fc

    out_multi = tmp_path / "multi.png"
    generate_contact_sheet([clip_a, clip_b], out_multi)
    multi_fc = recorded[1][recorded[1].index("-filter_complex") + 1]
    assert "xstack=inputs=2" in multi_fc
    assert multi_fc.count("trim=end_frame=1,setpts=PTS-STARTPTS") == 2


def test_run_production_chains_only_image_extensions_not_mp4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An MP4 artifact from flux-3-video must never be chained into previous_frames as an image ref."""
    sb_doc = {
        "project_title": "MP4 Reference Guard",
        "track": "studio_babelsberg",
        "aspect_ratio": "16:9",
        "target_fps": 24,
        "target_lufs": -14.2,
        "characters": {
            "guardian": {
                "description": "Volcanic guardian",
                "anchor_hex_palette": ["#8C2F1B"],
            }
        },
        "shots": [
            {
                "shot_id": "V1",
                "scene_title": "Video First",
                "prompt": "Guardian rises from volcanic ash",
                "model": "flux-3-video",
                "duration_sec": 5.0,
                "width": 1920,
                "height": 1080,
                "fps": 24,
                "seed": 11,
                "camera_rig": "28mm dolly",
                "lighting_key": "molten underlight",
                "character_refs": ["guardian"],
            },
            {
                "shot_id": "I2",
                "scene_title": "Still Second",
                "prompt": "Guardian confronts runner",
                "model": "flux-kontext-pro",
                "duration_sec": 5.0,
                "width": 1920,
                "height": 1080,
                "fps": 24,
                "seed": 12,
                "camera_rig": "35mm tracking",
                "lighting_key": "molten underlight",
                "character_refs": ["guardian"],
            },
        ],
    }
    sb_path = tmp_path / "sb.json"
    sb_path.write_text(json.dumps(sb_doc), encoding="utf-8")

    seen_prev_maps: list[dict[str, Path]] = []

    class _FakeClient(BFLClient):
        def generate_shot(
            self,
            shot: ShotSpec,
            out_dir: Path,
            characters: dict[str, CharacterRef] | None = None,
            previous_frames: dict[str, Path] | None = None,
        ) -> GenerationResult:
            seen_prev_maps.append(dict(previous_frames or {}))
            out_dir.mkdir(parents=True, exist_ok=True)
            if shot.model == FluxModel.FLUX_3_VIDEO:
                path = out_dir / f"{shot.shot_id}.mp4"
                path.write_bytes(b"\x00\x00\x00\x18ftypisom")
            else:
                path = write_solid_png(out_dir / f"{shot.shot_id}.png", 1280, 720, (140, 47, 27))
            return GenerationResult(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=f"req-{shot.shot_id}",
                status="Ready",
                artifact_path=path,
                width=1280,
                height=720,
                seed=shot.seed,
                mocked=True,
                estimated_cost_usd=0.0,
                metadata={"spec_hash": f"hash-{shot.shot_id}"},
            )

    monkeypatch.setattr("src.consistency._ffprobe_video_dimensions", lambda _p: (1280, 704))
    monkeypatch.setattr("src.consistency.decode_thumbnail", lambda _p, size=16: [(140, 47, 27)] * (size * size))
    monkeypatch.setattr("src.continuity_audit.decode_thumbnail", lambda _p, size=32: [(140, 47, 27)] * (size * size))
    monkeypatch.setattr("src.evaluator.decode_thumbnail", lambda _p, size=16: [(140, 47, 27)] * (size * size))
    monkeypatch.setattr("scripts.run_bfl_production.generate_contact_sheet", lambda _paths, out: out)

    out_dir = tmp_path / "out"
    ledger = CreditCapLedger(out_dir / "credit_ledger.jsonl", max_usd=10.0)
    client = _FakeClient(config=BFLConfig(mock_mode=True), ledger=ledger)
    summary = run_production(sb_path, out_dir, max_usd=10.0, force_mock=True, client=client)

    assert summary["shots_generated"] == 2
    assert seen_prev_maps[0] == {}
    # Shot 2 MUST NOT receive V1.mp4 in previous_frames.
    assert seen_prev_maps[1] == {}


def test_web_live_bfl_proof_bundle_secret_free_and_all_thumbnails_valid() -> None:
    """Verify web/live-bfl-proof.js, live thumbnails, contact sheet, and PDF deck integrity."""
    proof_js_path = ROOT / "web" / "live-bfl-proof.js"
    raw_js = proof_js_path.read_text(encoding="utf-8")

    # Zero secrets, zero em-dashes, zero polling_url tokens.
    assert "\u2014" not in raw_js
    for forbidden in ("BFL_API_KEY", "x-key", "polling_url", "api.us7.bfl.ai", "api.isr.bfl.ai"):
        assert forbidden not in raw_js, f"Forbidden token {forbidden} in live-bfl-proof.js"

    node_bin = shutil.which("node")
    assert node_bin is not None
    proc = subprocess.run(
        [
            node_bin,
            "-e",
            "const fs=require('fs'), vm=require('vm'); "
            "const sb={window:{}}; sb.window=sb; "
            "vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'), sb); "
            "console.log(JSON.stringify(sb.window.FLUXSPEC_LIVE_BFL));",
            str(proof_js_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    rec = data["credits_reconciliation"]
    assert rec["starting_credits"] == 15000.0
    assert rec["total_settled_credits"] == 730.0
    assert rec["remaining_credits"] == 14270.0
    assert rec["starting_credits"] - rec["total_settled_credits"] == rec["remaining_credits"]
    assert rec["total_settled_usd"] <= rec["hard_cap_usd"]

    assert len(data["shots"]) == 8
    assert data["sequence_audit"]["video_shots_rendered"] == 8
    assert data["sequence_audit"]["sequence_score_100"] == 96.5
    assert data["cinema_cut_qa"]["passed"] is True
    assert data["cinema_cut_qa"]["fps"] == 24.0
    assert data["idempotency_rerun"]["cache_hits"] == 8
    assert data["idempotency_rerun"]["submits_attempted"] == 0
    assert data["primary_repair"]["passed_after"] is True
    assert data["primary_repair"]["after_de2000"] < data["primary_repair"]["before_de2000"]

    for shot in data["shots"]:
        thumb_rel = shot["thumb_url"].lstrip("./")
        thumb_path = ROOT / "web" / thumb_rel
        assert thumb_path.is_file(), f"Missing thumbnail {thumb_path}"
        w, h = image_dimensions(thumb_path)
        assert w >= 640 and h >= 360

    for key in ("before_thumb_url", "after_thumb_url"):
        rp = ROOT / "web" / data["primary_repair"][key].lstrip("./")
        assert rp.is_file(), f"Missing repair thumbnail {rp}"
        w, h = image_dimensions(rp)
        assert w >= 640 and h >= 360

    sheet_path = ROOT / "web" / "babelsberg-continuity-contact-sheet.png"
    assert image_dimensions(sheet_path) == (1920, 1080)

    poster_path = ROOT / "web" / "threshold-poster-1080p.png"
    assert poster_path.is_file()
    assert image_dimensions(poster_path) == (1920, 1080)

    docs_pdf = ROOT / "docs" / "flux-production-deck.pdf"
    web_pdf = ROOT / "web" / "flux-production-deck.pdf"
    assert docs_pdf.read_bytes()[:5] == b"%PDF-"
    assert docs_pdf.read_bytes() == web_pdf.read_bytes()


def test_web_live_bfl_mode_renders_gallery_and_repair_in_node_vm() -> None:
    """When web/live-bfl-proof.js is loaded, browser workbench boots into LIVE BFL API VERIFIED mode."""
    node_bin = shutil.which("node")
    assert node_bin is not None

    smoke_js = r"""
const fs = require("fs");
const vm = require("vm");
const html = fs.readFileSync(process.argv[1], "utf8");
const evalData = fs.readFileSync(process.argv[2], "utf8");
const liveProof = fs.readFileSync(process.argv[3], "utf8");
const appCode = fs.readFileSync(process.argv[4], "utf8");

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
    style: {},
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
vm.runInNewContext(evalData + "\n" + liveProof + "\n" + appCode, sandbox);

if (!elements["mode-badge"].textContent.includes("LIVE BFL API VERIFIED") || !elements["mode-badge"].textContent.includes("8/8 FULL-MOTION")) {
  throw new Error("Mode badge did not switch to 8/8 FULL-MOTION LIVE BFL API VERIFIED: " + elements["mode-badge"].textContent);
}
if (!elements["live-gallery-grid"].innerHTML.includes("6bbaa07f") || !elements["live-gallery-grid"].innerHTML.includes("e4640099")) {
  throw new Error("Live gallery missing real 8/8 FLUX 3 Video request IDs");
}
if (!elements["reliability-before-after"].innerHTML.includes("BB_001_repair_after.jpg") || !elements["reliability-before-after"].innerHTML.includes("3.51")) {
  throw new Error("Reliability Before/After panel missing real BB_001 Kontext repair proof");
}
if (!elements["lufs-pill"].textContent.includes("LIVE 47.8s -13.9 LUFS PASS")) {
  throw new Error("LUFS pill did not show live 8/8 cinema cut master: " + elements["lufs-pill"].textContent);
}
console.log("WEB_LIVE_BFL_MODE_OK");
"""
    proc = subprocess.run(
        [
            node_bin,
            "-e",
            smoke_js,
            str(ROOT / "web" / "index.html"),
            str(ROOT / "web" / "eval-data.js"),
            str(ROOT / "web" / "live-bfl-proof.js"),
            str(ROOT / "web" / "app.js"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"Live web VM test failed: {proc.stderr}\n{proc.stdout}"
    assert "WEB_LIVE_BFL_MODE_OK" in proc.stdout


def test_cp3_final_submission_pack_has_all_17_fields_de_ai_and_zero_internal_ids() -> None:
    """Verify CP3_FINAL_SUBMISSION_READY_DEC10.md maps all 17 Encode CP3 fields cleanly."""
    cp3_path = ROOT / "CP3_FINAL_SUBMISSION_READY_DEC10.md"
    text = cp3_path.read_text(encoding="utf-8")
    assert "\u2014" not in text and "\u2013" not in text
    for forbidden in ("ENC-002", "agent-earn", "t21", "revolutionary", "game-changer", "seamless", "delve"):
        assert forbidden.lower() not in text.lower(), f"Forbidden token {forbidden} in CP3 pack"
    for idx in range(1, 18):
        assert f"### Field {idx}:" in text, f"Missing Field {idx} in CP3 pack"
    for req_token in (
        "threshold-poster-1080p.png",
        "fluxspec_threshold_cinema_cut_1080p24.mp4",
        "14,270.0",
        "6bbaa07f",
        "e4640099",
        "96.5/100",
        "-13.9 LUFS",
    ):
        assert req_token in text, f"Missing live proof token {req_token} in CP3 pack"

