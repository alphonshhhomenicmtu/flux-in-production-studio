"""Tests for Final Submission upgrades: quantitative sequence continuity audit,
CMX 3600 EDL / OpenTimelineIO / Shot-Sheet CSV editorial exports, 8-shot Studio
Babelsberg Final Cut manifest, CLI subcommands, and Web Studio QC Workbench integrity.

All tests run 100% offline at $0 spend (see tests/conftest.py).
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts.run_bfl_production import run_production
from src.bfl_client import BFLClient, BFLConfig, validate_model_payload, write_solid_png
from src.cli import main as cli_main
from src.continuity_audit import (
    analyze_frame_signal,
    audit_sequence_continuity,
    bhattacharyya_histogram_similarity,
    classify_lighting_register,
    compare_shot_pair,
)
from src.editorial_export import (
    build_otio_timeline,
    export_cmx3600_edl,
    export_editorial_bundle,
    export_otio_timeline,
    export_shot_sheet_csv,
    frames_to_smpte_tc,
    render_shot_sheet_csv,
)
from src.evaluator import run_eval
from src.storyboard import (
    CharacterRef,
    FluxModel,
    ShotSpec,
    Storyboard,
    TrackType,
    load_storyboard,
    validate_storyboard,
)

ROOT = Path(__file__).resolve().parents[1]
FINAL_8SHOT_PATH = ROOT / "examples" / "babelsberg_final_8shot.json"


def _write_split_png(path: Path, w: int, h: int, left_rgb: tuple[int, int, int], right_rgb: tuple[int, int, int]) -> Path:
    """Write a two-tone PNG (pure Python) for non-flat contrast/SSIM tests."""
    import struct
    import zlib
    from src.bfl_client import _png_chunk

    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray()
    half = w // 2
    left_b = bytes(left_rgb) * half
    right_b = bytes(right_rgb) * (w - half)
    for _y in range(h):
        raw.append(0)
        raw.extend(left_b)
        raw.extend(right_b)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + _png_chunk(b"IEND", b"")
    path.write_bytes(data)
    return path


# ------------------------------------------------------------------ continuity audit


def test_classify_lighting_register_and_frame_signal_metrics(tmp_path: Path) -> None:
    assert classify_lighting_register("warm volumetric zenith backlight") == "heaven_zenith"
    assert classify_lighting_register("high-contrast molten orange underlight") == "hell_molten"
    assert classify_lighting_register("dual-lighting mirror split") == "threshold_split"
    assert classify_lighting_register("storm-blue moonlight and warm oil lantern") == "storm_night"
    assert classify_lighting_register("cool overcast shaft breaking through high clouds") == "overcast_day"
    assert classify_lighting_register("flat studio key") == "neutral"

    warm_img = write_solid_png(tmp_path / "warm.png", 64, 36, (217, 123, 41))
    cool_img = write_solid_png(tmp_path / "cool.png", 64, 36, (30, 43, 56))
    split_img = _write_split_png(tmp_path / "split.png", 64, 36, (20, 20, 20), (240, 240, 240))

    sig_w, _ = analyze_frame_signal(warm_img, grid_size=16)
    sig_c, _ = analyze_frame_signal(cool_img, grid_size=16)
    sig_s, _ = analyze_frame_signal(split_img, grid_size=16)

    assert sig_w.dominant_hex == "#D97B29"
    assert sig_w.warmth_index > 0.5
    assert sig_c.warmth_index < 0.0
    assert sig_s.contrast_p90_p10 > 0.8
    for ch in sig_w.histogram:
        assert sum(ch) == pytest.approx(1.0, abs=1e-6)

    assert bhattacharyya_histogram_similarity(sig_w.histogram, sig_w.histogram) == 1.0
    assert bhattacharyya_histogram_similarity(sig_w.histogram, sig_c.histogram) == 0.0


def test_compare_shot_pair_distinguishes_intentional_register_shift_vs_exposure_drift(tmp_path: Path) -> None:
    dark_img = write_solid_png(tmp_path / "dark.png", 64, 36, (43, 45, 56))
    bright_img = write_solid_png(tmp_path / "bright.png", 64, 36, (220, 222, 230))
    molten_img = write_solid_png(tmp_path / "molten.png", 64, 36, (140, 47, 27))

    shot_a = ShotSpec(
        shot_id="S1",
        scene_title="Overcast Entry",
        prompt="Runner entering",
        lighting_key="cool overcast shaft",
        character_refs=["runner_lead"],
    )
    shot_b_same_reg = ShotSpec(
        shot_id="S2",
        scene_title="Overcast Follow",
        prompt="Runner continuing",
        lighting_key="cool overcast daylight",
        character_refs=["runner_lead"],
    )
    shot_c_hell = ShotSpec(
        shot_id="S3",
        scene_title="Infernal Shift",
        prompt="Molten floor cracks",
        lighting_key="high-contrast molten orange underlight",
        character_refs=["runner_lead"],
    )

    # Same register + huge luminance jump -> flagged and routed to flux-kontext-pro
    drift = compare_shot_pair(shot_a, dark_img, shot_b_same_reg, bright_img, grid_size=16)
    assert drift.intentional_register_shift is False
    assert drift.luminance_delta_l > 22.0
    assert drift.passed is False
    assert drift.recommended_bfl_model == "flux-kontext-pro"
    assert drift.repair_action in ("kontext_color_regrade", "kontext_subject_relock")

    # Intentional register cut (overcast -> molten hell) -> allowed cleanly
    intentional = compare_shot_pair(shot_a, dark_img, shot_c_hell, molten_img, grid_size=16)
    assert intentional.intentional_register_shift is True
    assert intentional.passed is True
    assert intentional.repair_action == "ok"


def test_audit_sequence_continuity_catches_bad_resolution_and_palette_drift_and_is_deterministic(
    tmp_path: Path,
) -> None:
    sb = Storyboard(
        project_title="Continuity Unit Test",
        track=TrackType.BABELSBERG,
        characters={"lead": CharacterRef(name="lead", description="Lead", anchor_hex_palette=["#2B2D38"])},
        shots=[
            ShotSpec(
                shot_id="U1",
                scene_title="Anchor",
                prompt="Lead standing",
                width=1920,
                height=1080,
                lighting_key="cool overcast",
                character_refs=["lead"],
            ),
            ShotSpec(
                shot_id="U2",
                scene_title="Off-Palette & Square",
                prompt="Lead walking",
                width=1920,
                height=1080,
                lighting_key="cool overcast",
                character_refs=["lead"],
            ),
        ],
    )
    f1 = write_solid_png(tmp_path / "U1.png", 1920, 1080, (43, 45, 56))
    f2 = write_solid_png(tmp_path / "U2.png", 512, 512, (240, 20, 200))

    r1 = audit_sequence_continuity(sb, {"U1": f1, "U2": f2}, out_json=tmp_path / "rep1.json", grid_size=16)
    r2 = audit_sequence_continuity(sb, {"U1": f1, "U2": f2}, out_json=tmp_path / "rep2.json", grid_size=16)
    assert (tmp_path / "rep1.json").read_text(encoding="utf-8") == (tmp_path / "rep2.json").read_text(encoding="utf-8")

    assert r1["summary"]["all_passed"] is False
    assert r1["summary"]["repair_queue_count"] >= 1
    u1_row, u2_row = r1["shots"]
    assert u1_row["passed"] is True
    assert u2_row["passed"] is False
    assert u2_row["resolution_ok"] is False
    assert u2_row["repair_action"] == "rerender_resolution"
    assert u2_row["recommended_bfl_model"] == "flux-2-pro"
    assert u2_row["worst_anchor_de2000"] > 5.0


# ------------------------------------------------------------------ editorial exports


def test_frames_to_smpte_tc_and_validation() -> None:
    assert frames_to_smpte_tc(0, 24) == "00:00:00:00"
    assert frames_to_smpte_tc(24, 24) == "00:00:01:00"
    assert frames_to_smpte_tc(25, 24) == "00:00:01:01"
    assert frames_to_smpte_tc(1392, 24, start_hour=1) == "01:00:58:00"
    with pytest.raises(ValueError):
        frames_to_smpte_tc(-1, 24)
    with pytest.raises(ValueError):
        frames_to_smpte_tc(True, 24)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        frames_to_smpte_tc(10, 0)


def test_editorial_bundle_exports_valid_edl_otio_and_injection_safe_csv(tmp_path: Path) -> None:
    sb = load_storyboard(FINAL_8SHOT_PATH)
    bundle = export_editorial_bundle(sb, tmp_path / "editorial", stem="babelsberg_final_8shot")

    edl_path = Path(bundle["edl_path"])
    otio_path = Path(bundle["otio_path"])
    csv_path = Path(bundle["shot_sheet_csv_path"])
    assert edl_path.is_file() and otio_path.is_file() and csv_path.is_file()

    # Verify CMX 3600 EDL structure & final timecode (58.0s @ 24fps = 01:00:58:00)
    edl_text = edl_path.read_text(encoding="utf-8")
    assert "TITLE: THRESHOLD HEAVEN OR HELL FINAL 8-SHOT CUT" in edl_text
    assert "FCM: NON-DROP FRAME" in edl_text
    assert "001  BB_001   V     C        00:00:00:00 00:00:06:00 01:00:00:00 01:00:06:00" in edl_text
    assert "008  BB_006   V     C        00:00:00:00 00:00:08:00 01:00:50:00 01:00:58:00" in edl_text
    assert "MODEL=flux-3-video" in edl_text
    assert "MODEL=flux-2-klein-9b" in edl_text

    # Verify ASWF OpenTimelineIO schema
    otio = json.loads(otio_path.read_text(encoding="utf-8"))
    assert otio["OTIO_SCHEMA"] == "Timeline.1"
    assert otio["global_start_time"]["rate"] == 24.0
    assert otio["metadata"]["fluxspec"]["shot_count"] == 8
    assert otio["metadata"]["fluxspec"]["total_frames"] == 1392
    v_track, a_track = otio["tracks"]["children"]
    assert v_track["kind"] == "Video" and len(v_track["children"]) == 8
    assert a_track["kind"] == "Audio"
    assert v_track["children"][0]["metadata"]["fluxspec"]["model"] == "flux-kontext-pro"
    assert len(v_track["children"][0]["metadata"]["fluxspec"]["spec_hash"]) == 64

    # Verify RFC-4180 CSV + formula-injection neutralization
    rows = list(csv.DictReader(io.StringIO(csv_path.read_text(encoding="utf-8"))))
    assert len(rows) == 8
    assert rows[0]["Start TC"] == "01:00:00:00"
    assert rows[-1]["End TC"] == "01:00:58:00"

    inject_sb = Storyboard(
        project_title="Formula Test",
        track=TrackType.BABELSBERG,
        shots=[
            ShotSpec(
                shot_id="=SUM(A1:A9)",
                scene_title="+cmd|' /C calc'!A0",
                prompt="Test prompt",
                camera_rig="@macro",
                lighting_key="-10EV shadow",
            )
        ],
    )
    safe_csv = render_shot_sheet_csv(inject_sb)
    parsed = list(csv.DictReader(io.StringIO(safe_csv)))
    assert parsed[0]["Shot ID"].startswith("'=SUM")
    assert parsed[0]["Scene Title"].startswith("'+cmd")
    assert parsed[0]["Camera Rig"].startswith("'@macro")
    assert parsed[0]["Lighting Key"].startswith("'-10EV")


# ------------------------------------------------------------------ 8-shot final cut, CLI & web integrity


def test_babelsberg_final_8shot_passes_validation_eval_and_production_runner(tmp_path: Path) -> None:
    sb = load_storyboard(FINAL_8SHOT_PATH)
    assert validate_storyboard(sb) == []
    assert len(sb.shots) == 8
    assert sb.total_duration_sec == 58.0

    # All 6 BFL endpoints exercised and valid against OpenAPI schema
    models_used = {s.model.value for s in sb.shots}
    assert models_used == {
        "flux-kontext-pro",
        "flux-2-klein-9b",
        "flux-3-image",
        "flux-3-video",
        "flux-2-pro",
        "flux-3-image-klein",
    }
    client = BFLClient(BFLConfig(mock_mode=True))
    for shot in sb.shots:
        payload, _ = client.build_payload(shot, sb.characters)
        assert validate_model_payload(shot.model, payload) == [], shot.shot_id

    # Heaven vs Hell eval must hit 100% Heaven vs 0% Hell on the full 8-shot final cut
    eval_res = run_eval([FINAL_8SHOT_PATH])
    track_res = eval_res["tracks"][0]
    assert track_res["arms"]["heaven"]["pass_at_1"] == 1.0
    assert track_res["arms"]["hell"]["pass_at_1"] == 0.0

    # End-to-end offline production runner emits continuity_report.json + editorial bundle
    out_dir = tmp_path / "prod_8shot"
    summary = run_production(FINAL_8SHOT_PATH, out_dir, max_usd=150.0, force_mock=True, render_mp4=False)
    assert summary["shots_generated"] == 8
    assert summary["total_spent_usd"] == 0.0
    assert Path(str(summary["continuity_report"])).is_file()
    assert Path(str(summary["editorial_edl"])).is_file()
    assert Path(str(summary["editorial_otio"])).is_file()
    assert Path(str(summary["editorial_shot_sheet_csv"])).is_file()

    # CLI subcommands: audit-continuity & export-editorial
    rc_ed = cli_main(
        [
            "export-editorial",
            "--storyboard",
            str(FINAL_8SHOT_PATH),
            "--out-dir",
            str(tmp_path / "cli_ed"),
            "--continuity-report",
            str(summary["continuity_report"]),
        ]
    )
    assert rc_ed == 0
    edl_with_qc = (tmp_path / "cli_ed" / "studio_babelsberg.edl").read_text(encoding="utf-8")
    otio_with_qc = json.loads((tmp_path / "cli_ed" / "studio_babelsberg.otio").read_text(encoding="utf-8"))
    # Passing shots emit GREEN markers; drift shots emit RED markers in both EDL and OTIO
    assert "* LOC: 01:00:00:00 GREEN " in edl_with_qc
    assert "* LOC: 01:00:19:00 RED   " in edl_with_qc
    clip_markers = [c["markers"][0]["color"] for c in otio_with_qc["tracks"]["children"][0]["children"]]
    assert clip_markers[0] == "GREEN"
    assert clip_markers[3] == "RED"

    rc_cont = cli_main(
        [
            "audit-continuity",
            "--storyboard",
            str(FINAL_8SHOT_PATH),
            "--frames-dir",
            str(out_dir / "frames"),
            "--out",
            str(tmp_path / "cli_cont.json"),
        ]
    )
    assert rc_cont in (0, 2)
    assert json.loads((tmp_path / "cli_cont.json").read_text(encoding="utf-8"))["summary"]["shots_audited"] == 8


def test_web_studio_qc_workbench_ids_syntax_and_zero_secrets() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    # Every new workbench / editorial export / simulator DOM ID exists in web/index.html
    for dom_id in (
        "btn-babelsberg-final",
        "budget-simulator",
        "qc-filmstrip",
        "qc-shot-a",
        "qc-shot-b",
        "qc-diff-panel",
        "qc-verdict-pill",
        "btn-view-json",
        "btn-view-edl",
        "btn-view-otio",
        "btn-view-csv",
        "btn-download-edl",
        "btn-download-otio",
        "btn-download-csv",
    ):
        assert f'id="{dom_id}"' in html, f"Missing DOM id {dom_id} in web/index.html"

    for static_id in (
        "btn-babelsberg-final",
        "budget-simulator",
        "qc-filmstrip",
        "qc-shot-a",
        "qc-shot-b",
        "qc-diff-panel",
        "qc-verdict-pill",
        "btn-view-${fmt}",
        "btn-download-edl",
        "btn-download-otio",
        "btn-download-csv",
    ):
        assert static_id in js, f"Missing JS binding for {static_id} in web/app.js"

    # Never embed API keys in static web bundle
    assert "BFL_API_KEY" not in js
    assert "x-key" not in js

    # Validate JS syntax and headless runtime execution with node when available
    node_bin = shutil.which("node")
    if node_bin:
        proc = subprocess.run([node_bin, "--check", str(ROOT / "web" / "app.js")], capture_output=True, text=True)
        assert proc.returncode == 0, f"web/app.js syntax error: {proc.stderr}"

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
    min: "0",
    max: "100",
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

// Switch to 8-shot final cut and test EDL / OTIO / CSV views + QC panel
elements["btn-babelsberg-final"].click();
if (!elements["qc-diff-panel"].innerHTML.includes("CIEDE2000")) {
  throw new Error("QC diff panel missing CIEDE2000 output");
}
if (!elements["budget-simulator"].innerHTML.includes("$150")) {
  throw new Error("Budget simulator missing $150 cap readout");
}
elements["btn-view-edl"].click();
if (!elements["json-viewer"].textContent.includes("01:00:58:00")) {
  throw new Error("EDL preview missing 01:00:58:00 end TC");
}
elements["btn-view-otio"].click();
if (!elements["json-viewer"].textContent.includes('"OTIO_SCHEMA": "Timeline.1"')) {
  throw new Error("OTIO preview missing Timeline.1 schema");
}
elements["btn-view-csv"].click();
if (!elements["json-viewer"].textContent.includes("BB_006")) {
  throw new Error("CSV preview missing BB_006 row");
}
console.log("WEB_RUNTIME_SMOKE_OK");
"""
        run_proc = subprocess.run(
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
        assert run_proc.returncode == 0, f"Web runtime smoke failed: {run_proc.stderr}\n{run_proc.stdout}"
        assert "WEB_RUNTIME_SMOKE_OK" in run_proc.stdout


# ------------------------------------------------------------------ Dec 07 final-cut polish regressions


def test_threshold_split_register_precedes_molten_and_bt709_luma_delta_emitted(tmp_path: Path) -> None:
    """BB_003A combines 'mirror split' with 'molten amber' and must map to threshold_split."""
    assert classify_lighting_register("dual-lighting mirror split between warm zenith and molten amber") == "threshold_split"
    sb = load_storyboard(FINAL_8SHOT_PATH)
    bb003a = next(s for s in sb.shots if s.shot_id == "BB_003A")
    assert classify_lighting_register(bb003a.lighting_key) == "threshold_split"

    dark_img = write_solid_png(tmp_path / "dark.png", 64, 36, (43, 45, 56))
    bright_img = write_solid_png(tmp_path / "bright.png", 64, 36, (217, 123, 41))
    shot_a = ShotSpec(shot_id="A", scene_title="Dark", prompt="p", lighting_key="cool overcast")
    shot_b = ShotSpec(shot_id="B", scene_title="Warm", prompt="p", lighting_key="warm zenith")
    pair = compare_shot_pair(shot_a, dark_img, shot_b, bright_img, grid_size=16)
    assert pair.bt709_luma_delta > 0.35
    assert pair.to_dict()["bt709_luma_delta"] == pair.bt709_luma_delta


def test_cli_audit_continuity_discovers_mp4_video_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI audit-continuity must discover .mp4 artifacts for flux-3-video shots."""
    sb_doc = {
        "project_title": "MP4 Discovery Test",
        "track": "studio_babelsberg",
        "aspect_ratio": "16:9",
        "target_fps": 24,
        "target_lufs": -14.2,
        "characters": {
            "lead": {
                "description": "Lead runner",
                "anchor_hex_palette": ["#2B2D38"],
            }
        },
        "shots": [
            {
                "shot_id": "VID_01",
                "scene_title": "Video Take",
                "prompt": "Molten hall push-in",
                "model": "flux-3-video",
                "duration_sec": 5.0,
                "width": 1920,
                "height": 1080,
                "fps": 24,
                "seed": 105,
                "camera_rig": "28mm low-angle dolly",
                "lighting_key": "high-contrast molten orange underlight",
                "character_refs": ["lead"],
            }
        ],
    }
    sb_path = tmp_path / "sb.json"
    sb_path.write_text(json.dumps(sb_doc), encoding="utf-8")
    frames_dir = tmp_path / "frames"
    frames_dir.mkdir()
    mp4_path = frames_dir / "VID_01.mp4"
    mp4_path.write_bytes(b"\x00\x00\x00\x18ftypmp42")

    # Decode fake MP4 to locked anchor RGB without invoking external ffmpeg binary
    monkeypatch.setattr(
        "src.continuity_audit.decode_thumbnail",
        lambda _p, size=32: [(43, 45, 56)] * (size * size),
    )
    monkeypatch.setattr(
        "src.evaluator.decode_thumbnail",
        lambda _p, size=32: [(43, 45, 56)] * (size * size),
    )

    out_json = tmp_path / "mp4_cont.json"
    rc = cli_main(
        [
            "audit-continuity",
            "--storyboard",
            str(sb_path),
            "--frames-dir",
            str(frames_dir),
            "--out",
            str(out_json),
        ]
    )
    assert rc == 0
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    assert rep["summary"]["shots_audited"] == 1
    assert rep["shots"][0]["shot_id"] == "VID_01"
    assert rep["shots"][0]["passed"] is True


def test_editorial_csv_uses_rfc4180_crlf_and_otio_includes_bt709_luma(tmp_path: Path) -> None:
    sb = load_storyboard(FINAL_8SHOT_PATH)
    csv_text = render_shot_sheet_csv(sb)
    assert "\r\n" in csv_text
    assert "\n" not in csv_text.replace("\r\n", "")

    csv_path = export_shot_sheet_csv(sb, tmp_path / "sheet.csv")
    raw_bytes = csv_path.read_bytes()
    assert b"\r\n" in raw_bytes
    assert b"\n" not in raw_bytes.replace(b"\r\n", b"")

    cont_map = {"BB_001": {"passed": True, "worst_anchor_de2000": 0.42, "continuity_score": 99.5, "signal": {"mean_luma": 0.1812}}}
    otio = build_otio_timeline(sb, continuity_by_shot=cont_map)
    first_clip_meta = otio["tracks"]["children"][0]["children"][0]["metadata"]["fluxspec"]
    assert first_clip_meta["bt709_luma"] == pytest.approx(0.1812)


def test_web_studio_judge_walkthrough_drift_sim_cap_breach_and_otio_markers() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    # Zero em-dashes in user-facing UI HTML/JS copy
    assert "\u2014" not in html and "&mdash;" not in html
    assert "\u2014" not in js

    for dom_id in (
        "judge-walkthrough",
        "btn-walkthrough-start",
        "btn-walkthrough-prev",
        "btn-walkthrough-next",
        "btn-walkthrough-reset",
        "wt-step-0",
        "wt-step-4",
        "walkthrough-body",
        "btn-sim-drift",
        "qc-delta-table",
        "export-summary",
    ):
        assert f'id="{dom_id}"' in html, f"Missing DOM id {dom_id}"

    node_bin = shutil.which("node")
    assert node_bin is not None, "node required for web workbench runtime test"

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
// Include dynamically created button inside budget-simulator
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

// 1. Step through all 5 walkthrough stages
elements["btn-walkthrough-start"].click();
if (!elements["walkthrough-body"].innerHTML.includes("Step 1 of 5")) {
  throw new Error("Walkthrough step 1 failed");
}
for (let i = 0; i < 4; i++) elements["btn-walkthrough-next"].click();
if (!elements["walkthrough-body"].innerHTML.includes("Step 5 of 5")) {
  throw new Error("Walkthrough step 5 failed");
}

// 2. Verify side-by-side continuity delta table & THRESHOLD SPLIT register on BB_003A
const deltaHtml = elements["qc-delta-table"].innerHTML;
if (!deltaHtml.includes("THRESHOLD · SPLIT") || !deltaHtml.includes("BT.709") || !deltaHtml.includes("CIELAB dE2000")) {
  throw new Error("Continuity delta table missing expected badges");
}

// 3. Simulate BB_004 drift gate -> verify RED markers in both EDL and OTIO -> reset
elements["btn-sim-drift"].click();
elements["btn-view-edl"].click();
if (!elements["json-viewer"].textContent.includes("RED   ")) {
  throw new Error("EDL missing RED marker during simulated drift");
}
elements["btn-view-otio"].click();
const otioDrift = JSON.parse(elements["json-viewer"].textContent);
const clips = otioDrift.tracks.children[0].children;
if (clips[5].markers[0].color !== "RED" || clips[0].markers[0].color !== "GREEN") {
  throw new Error("OTIO Marker.2 colors did not reflect simulated drift");
}
elements["btn-sim-drift"].click();
elements["btn-view-otio"].click();
const otioClean = JSON.parse(elements["json-viewer"].textContent);
if (otioClean.tracks.children[0].children[5].markers[0].color !== "GREEN") {
  throw new Error("OTIO Marker.2 did not reset to GREEN");
}

// 4. Verify integer micro-USD cap breach local block & RFC-4180 CSV CRLF
elements["btn-sim-cap-breach"].click();
if (!elements["budget-simulator"].innerHTML.includes("DISPATCH BLOCKED LOCALLY (0 HTTP CALLS)")) {
  throw new Error("Cap breach local block message missing");
}
elements["btn-sim-cap-breach"].click();

elements["btn-view-csv"].click();
if (!elements["json-viewer"].textContent.includes("\r\n")) {
  throw new Error("Browser CSV export missing RFC-4180 CRLF line endings");
}
console.log("WEB_FINAL_POLISH_OK");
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
    assert proc.returncode == 0, f"Web polish smoke failed: {proc.stderr}\n{proc.stdout}"
    assert "WEB_FINAL_POLISH_OK" in proc.stdout


def test_readme_and_final_submission_copy_de_ai_and_zero_internal_ids() -> None:
    banned_terms = (
        "revolutionary",
        "game-changer",
        "seamless",
        "delve",
        "unleash",
        "cutting-edge",
        "paradigm",
        "transformative",
        "synergy",
        "holistic",
        "supercharge",
        "world-class",
        "best-in-class",
        "empower",
    )
    internal_tokens = ("ENC-002", "agent-earn", "t21")

    for doc_name in ("README.md", "FINAL_SUBMISSION_COPY_DEC11.md"):
        text = (ROOT / doc_name).read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Em-dash found in {doc_name}"
        lower = text.lower()
        for term in banned_terms:
            assert term not in lower, f"Banned cliché '{term}' found in {doc_name}"
        for tok in internal_tokens:
            assert tok not in text, f"Internal token '{tok}' leaked into {doc_name}"
        assert "github.com/alphonshhhomenicmtu/flux-in-production-studio" in text
        assert "alphonshhhomenicmtu.github.io/flux-in-production-studio" in text
        assert (
            "youtube.com/watch?v=Rdq-wseP55E" in text
            or "youtube.com/watch?v=ravl_6X0nKE" in text
        )

