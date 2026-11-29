#!/usr/bin/env python3
"""Nov 30 RTL Störtebeker credit runner.

Dry-run unless ``--live`` and ``BFL_API_KEY`` are both present.
The ledger cap is hard-capped at $250. The key is never printed.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import wave
from typing import Iterable, Mapping, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.bfl_client import (
    BFLClient,
    BFLConfig,
    BFLSubmitUncertainError,
    CreditCapExceededError,
    CreditCapLedger,
    GenerationResult,
    _latest_rows,
    planned_shot_cost_usd,
)
from src.consistency import check_shot_consistency
from src.storyboard import (
    CharacterRef,
    FluxModel,
    ShotSpec,
    Storyboard,
    TrackType,
    validate_storyboard,
)

HARD_CREDIT_CAP_USD = 250.0
TEMPLATE_PATH = PROJECT_ROOT / "docs" / "RTL_WORKFLOW_NOTE_TEMPLATE.md"
CHARACTER_ID = "klaus_stortebeker"

# 1 anchor + 4 Kontext/FLUX.2 stills + 1 FLUX video. Holds sum to 36s (inside 30–60s).
RTL_SHOTS: tuple[tuple[str, str, FluxModel, float, int, str, str], ...] = (
    (
        "RTL_ANCHOR",
        "character_anchor",
        FluxModel.FLUX_2_PRO,
        4.0,
        301,
        "Character anchor sheet",
        "Full-length character anchor of Klaus Stortebeker, 1400 North Sea privateer, salt-stained wool coat, weathered jaw, iron belt, three-quarter view on a grey cyc, costume and face locked for a series trailer",
    ),
    (
        "RTL_K01",
        "cinema_still",
        FluxModel.FLUX_KONTEXT_PRO,
        6.0,
        311,
        "North Sea gale",
        "Klaus Stortebeker grips the oak helm of a Hanseatic cog in a North Sea gale, sea spray frozen in lantern light, same face and wool coat as the anchor",
    ),
    (
        "RTL_F02",
        "cinema_still",
        FluxModel.FLUX_2_PRO,
        6.0,
        312,
        "Equal silver",
        "Klaus Stortebeker divides captured silver coins equally among the Likedeeler on a rain-slicked timber deck, same face and iron belt as the anchor",
    ),
    (
        "RTL_K03",
        "cinema_still",
        FluxModel.FLUX_KONTEXT_PRO,
        6.0,
        313,
        "Hamburg gate",
        "Klaus Stortebeker walks the Hamburg gate at dusk with the crew behind him, same coat and jaw as the anchor, RTL series trailer framing",
    ),
    (
        "RTL_F04",
        "cinema_still",
        FluxModel.FLUX_2_PRO,
        6.0,
        314,
        "Verdict yard",
        "Klaus Stortebeker stands in the Hamburg verdict yard at first light, hands open, same face and salt-stained coat as the anchor",
    ),
    (
        "RTL_VID",
        "flux_video",
        FluxModel.FLUX_3_VIDEO,
        8.0,
        321,
        "Helm push",
        "Short FLUX video: camera pushes from the cog's bow toward Klaus Stortebeker on the helm as the gale breaks, same identity as the anchor, no dialogue",
    ),
)


def build_rtl_storyboard() -> Storyboard:
    """Locked RTL package: one anchor, four cinema stills, one video shot."""
    character = CharacterRef(
        name=CHARACTER_ID,
        description="1400 North Sea privateer captain in a salt-stained wool coat, weathered jaw, iron belt",
        anchor_hex_palette=["#1E2B38", "#8C6D46"],
    )
    shots = [
        ShotSpec(
            shot_id=shot_id,
            scene_title=title,
            prompt=prompt,
            model=model,
            duration_sec=duration,
            width=1920,
            height=1080,
            fps=24,
            seed=seed,
            camera_rig="40mm anamorphic, locked horizon",
            lighting_key="storm-blue moonlight and warm oil lantern",
            character_refs=[CHARACTER_ID],
        )
        for shot_id, _role, model, duration, seed, title, prompt in RTL_SHOTS
    ]
    return Storyboard(
        project_title="Störtebeker: Equal Sharers",
        track=TrackType.RTL,
        aspect_ratio="16:9",
        target_fps=24,
        target_lufs=-14.2,
        characters={CHARACTER_ID: character},
        shots=shots,
    )


def shot_role(shot_id: str) -> str:
    for spec in RTL_SHOTS:
        if spec[0] == shot_id:
            return spec[1]
    return "unknown"


def package_cost_usd(storyboard: Storyboard) -> float:
    """Planned spend. Every shot after the anchor chains the anchor as a reference."""
    anchor_id = storyboard.shots[0].shot_id if storyboard.shots else None
    return round(
        sum(
            planned_shot_cost_usd(shot, has_reference=shot.shot_id != anchor_id)
            for shot in storyboard.shots
        ),
        6,
    )


def assert_hard_cap(max_usd: float) -> float:
    if max_usd < 0:
        raise ValueError(f"max_usd must be >= 0, got {max_usd}")
    if max_usd > HARD_CREDIT_CAP_USD + 1e-9:
        raise ValueError(
            f"max_usd ${max_usd:.2f} exceeds the hard ${HARD_CREDIT_CAP_USD:.0f} credit ledger cap"
        )
    return max_usd


def prompt_diff(anchor_prompt: str, shot_prompt: str) -> str:
    """Words in the shot prompt that are not already in the anchor prompt."""
    anchor_words = set(anchor_prompt.split())
    added = [word for word in shot_prompt.split() if word not in anchor_words]
    return " ".join(added)


def _is_mp4(path: Path) -> bool:
    if not path.is_file():
        return False
    return b"ftyp" in path.read_bytes()[:16]


def live_ledger_path(out_dir: Path) -> Path:
    """Spend file for billed calls. Dry-run rows never belong here."""
    return out_dir / "credit_ledger.jsonl"


def dry_run_ledger_path(out_dir: Path) -> Path:
    """Explicit dry-run ledger. A live run does not read or append this file."""
    return out_dir / "credit_ledger.dry-run.jsonl"


ARTIFACT_EXTENSIONS = (".png", ".jpg", ".webp", ".mp4")
FALLBACK_REQUEST_ID = "fallback-ffmpeg_push_in"


def shot_artifact_path(frames_dir: Path, shot_id: str) -> Path:
    """Base path handed to the client. It renames the file to the sniffed extension."""
    return frames_dir / f"{shot_id}.png"


def artifact_is_valid(path: Path) -> bool:
    """A finished sample is a PNG, JPEG, WebP or MP4, judged by magic bytes, not name."""
    if not path.is_file() or path.stat().st_size < 32:
        return False
    head = path.read_bytes()[:16]
    if head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff"):
        return True
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return True
    return b"ftyp" in head


def find_shot_artifact(frames_dir: Path, shot_id: str) -> Optional[Path]:
    """The billed sample for a shot under any extension BFL may have sent."""
    for extension in ARTIFACT_EXTENSIONS:
        candidate = frames_dir / f"{shot_id}{extension}"
        if artifact_is_valid(candidate):
            return candidate
    return None


def render_push_in(
    still: Path,
    out_mp4: Path,
    duration_sec: float,
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
) -> bool:
    """Render a slow ffmpeg zoompan push-in from a still. False when ffmpeg is missing or fails."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None or not still.is_file():
        return False
    frames = max(1, int(round(duration_sec * fps)))
    vf = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2},"
        f"zoompan=z='min(zoom+0.0012,1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={width}x{height}:fps={fps},setsar=1"
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run(
            [
                ffmpeg, "-y", "-v", "error", "-loop", "1", "-i", str(still),
                "-vf", vf, "-frames:v", str(frames), "-t", f"{duration_sec:.3f}",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), str(out_mp4),
            ],
            capture_output=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and artifact_is_valid(out_mp4)


class LiveCreditLedger(CreditCapLedger):
    """Live cap ignores mocked or mock- request rows left in an older file."""

    @property
    def total_spent_usd(self) -> float:
        rows = _latest_rows(self._entries, skip_mock=True)
        return round(sum(float(entry.get("estimated_cost_usd", 0.0)) for entry in rows), 6)


def latest_live_entry(ledger: CreditCapLedger, shot_id: str) -> dict | None:
    """Last non-mock ledger row for a shot, if one exists."""
    found = None
    for entry in ledger.entries:
        if entry.get("shot_id") != shot_id:
            continue
        request_id = str(entry.get("request_id", ""))
        if entry.get("mocked") is not False or request_id.startswith("mock-"):
            continue
        found = entry
    return found


def resume_live_result(
    ledger: CreditCapLedger,
    shot: ShotSpec,
    frames_dir: Path,
) -> GenerationResult | None:
    """Return a prior billed shot when its artifact is still valid. Does not record."""
    path = find_shot_artifact(frames_dir, shot.shot_id)
    if path is None:
        return None
    ready = [
        entry
        for entry in ledger.entries
        if entry.get("shot_id") == shot.shot_id
        and entry.get("mocked") is False
        and entry.get("status") == "Ready"
        and not str(entry.get("request_id", "")).startswith("mock-")
    ]
    if not ready:
        return None
    entry = ready[-1]
    return GenerationResult(
        shot_id=shot.shot_id,
        model=str(entry.get("model", shot.model.value)),
        request_id=str(entry["request_id"]),
        status="Ready",
        artifact_path=path,
        width=shot.width,
        height=shot.height,
        seed=int(entry.get("seed", shot.seed)),
        mocked=False,
        estimated_cost_usd=float(entry.get("estimated_cost_usd", 0.0)),
        reference_chained_from=CHARACTER_ID if shot.shot_id != "RTL_ANCHOR" else None,
    )


def write_program_bed(path: Path, duration_sec: float, sample_rate: int = 48000) -> Path:
    """Write a seeded stereo programme bed. Silence cannot be normalized to -14.2 LUFS."""
    frame_count = int(round(duration_sec * sample_rate))
    if frame_count < 1:
        raise ValueError(f"programme bed duration must be positive, got {duration_sec}")
    path.parent.mkdir(parents=True, exist_ok=True)
    seed = 0xF11C14
    pcm = bytearray()
    for index in range(frame_count):
        seed = (1664525 * seed + 1013904223) & 0xFFFFFFFF
        noise = ((seed >> 8) & 0xFFFF) / 32768.0 - 1.0
        t = index / sample_rate
        envelope = 0.65 + 0.35 * math.sin(2.0 * math.pi * 0.2 * t)
        sample = envelope * (
            0.14 * math.sin(2.0 * math.pi * 98.0 * t)
            + 0.07 * math.sin(2.0 * math.pi * 147.0 * t)
            + 0.05 * noise
        )
        sample = max(-1.0, min(1.0, sample))
        packed = struct.pack("<h", int(sample * 32767))
        pcm += packed + packed
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)
    return path


def write_cinema_script(
    storyboard: Storyboard,
    results: list[GenerationResult],
    script_path: Path,
    output_mp4: Path,
) -> str:
    """Write a 1080p24 ffmpeg cut. Stills are held. A real mp4 sample is concatenated.

    Shots with no result (failed) are left out of the cut instead of aborting it.
    """
    by_id = {result.shot_id: result for result in results}
    included = [shot for shot in storyboard.shots if shot.shot_id in by_id]
    if not included:
        raise RuntimeError("No finished shots to cut")
    script_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "ffmpeg -y \\",
    ]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    for index, shot in enumerate(included):
        artifact = by_id[shot.shot_id].artifact_path
        if _is_mp4(artifact):
            lines.append(
                f"  -t {shot.duration_sec:.3f} -i {shlex.quote(str(artifact))} \\"
            )
        else:
            lines.append(
                f"  -loop 1 -t {shot.duration_sec:.3f} -i {shlex.quote(str(artifact))} \\"
            )
        filter_parts.append(
            f"[{index}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24[v{index}]"
        )
        concat_inputs.append(f"[v{index}]")
    audio_index = len(included)
    duration = round(sum(shot.duration_sec for shot in included), 3)
    bed_path = write_program_bed(script_path.parent / "program_bed.wav", duration)
    lines.append(f"  -t {duration:.3f} -i {shlex.quote(str(bed_path))} \\")
    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={len(included)}:v=1:a=0[vout]"
    )
    filter_parts.append(
        f"[{audio_index}:a]aformat=channel_layouts=stereo:sample_rates=48000,"
        f"loudnorm=I={storyboard.target_lufs:.1f}:TP=-1.5:LRA=11,aresample=48000[aout]"
    )
    filter_complex = ";".join(filter_parts)
    lines.append(f"  -filter_complex {shlex.quote(filter_complex)} \\")
    lines.append("  -map '[vout]' -map '[aout]' \\")
    lines.append("  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -r 24 \\")
    lines.append("  -c:a aac -b:a 192k -movflags +faststart \\")
    lines.append(f"  {shlex.quote(str(output_mp4))}")
    body = "\n".join(lines) + "\n"
    temporary = script_path.with_name(script_path.name + ".tmp")
    temporary.write_text(body, encoding="utf-8")
    temporary.chmod(0o755)
    temporary.replace(script_path)
    return body


def render_workflow_note(
    template: str,
    *,
    mode: str,
    out_dir: Path,
    max_usd: float,
    estimated_cost_usd: float,
    total_spent_usd: float,
    storyboard: Storyboard,
    results: list[GenerationResult],
    ffmpeg_script: Path,
    ffmpeg_body: str,
    shot_status: Optional[Mapping[str, dict]] = None,
) -> str:
    by_id = {result.shot_id: result for result in results}
    shot_status = shot_status or {}
    anchor = storyboard.shots[0]
    anchor_result = by_id[anchor.shot_id]
    rows = []
    diffs = []
    for shot in storyboard.shots:
        info = shot_status.get(shot.shot_id, {})
        result = by_id.get(shot.shot_id)
        if result is None:
            rows.append(
                f"- {shot.shot_id} ({shot_role(shot.shot_id)}): model `{shot.model.value}`, "
                f"seed {shot.seed}, FAILED: {info.get('error', 'unknown error')}"
            )
            continue
        extras = ""
        if info.get("anchor_drift") is not None:
            extras += f", anchor drift {info['anchor_drift']:.3f}"
        if info.get("fallback"):
            extras += f", fallback `{info['fallback']}` (not a FLUX video sample)"
        rows.append(
            f"- {shot.shot_id} ({shot_role(shot.shot_id)}): model `{shot.model.value}`, "
            f"seed {shot.seed}, request_id `{result.request_id}`, "
            f"reference `{result.reference_chained_from or 'none'}`, file `{result.artifact_path}`"
            f"{extras}"
        )
        if shot.shot_id != anchor.shot_id:
            diffs.append(f"- {shot.shot_id}: {prompt_diff(anchor.prompt, shot.prompt)}")
    replacements = {
        "mode": mode,
        "out_dir": str(out_dir),
        "max_usd": f"{max_usd:.2f}",
        "estimated_cost_usd": f"{estimated_cost_usd:.4f}",
        "total_spent_usd": f"{total_spent_usd:.4f}",
        "anchor_shot_id": anchor.shot_id,
        "anchor_model": anchor.model.value,
        "anchor_seed": str(anchor.seed),
        "anchor_request_id": anchor_result.request_id,
        "anchor_path": str(anchor_result.artifact_path),
        "reference_image": str(anchor_result.artifact_path),
        "shot_table": "\n".join(rows),
        "prompt_diffs": "\n".join(diffs),
        "ffmpeg_command": ffmpeg_body.strip(),
        "ffmpeg_script": str(ffmpeg_script),
    }
    note = template
    for key, value in replacements.items():
        note = note.replace("{{" + key + "}}", value)
    if "{{" in note:
        raise RuntimeError("Workflow note template has an unfilled placeholder")
    return note


def _redact(text: str, secret: str) -> str:
    if len(secret) < 6:
        return text
    return text.replace(secret, "[redacted]")


class ResubmitBlockedError(RuntimeError):
    """A shot's last POST got no answer. Posting again could bill it twice."""


def _video_fallback(shot: ShotSpec, anchor_frame: Path, frames_dir: Path) -> Optional[GenerationResult]:
    """Stand-in for a failed FLUX video shot: an ffmpeg push-in on the anchor, or a held anchor.

    Labelled in the manifest as a fallback, never as a FLUX video sample. The file
    name is not one resume treats as a billed sample, so a later run still tries BFL.
    """
    out_mp4 = frames_dir / f"{shot.shot_id}.fallback.mp4"
    if render_push_in(anchor_frame, out_mp4, shot.duration_sec, fps=shot.fps, width=shot.width, height=shot.height):
        path, label = out_mp4, "ffmpeg_push_in"
    elif anchor_frame.is_file():
        path, label = anchor_frame, "anchor_hold"
    else:
        return None
    return GenerationResult(
        shot_id=shot.shot_id,
        model=shot.model.value,
        request_id=FALLBACK_REQUEST_ID if label == "ffmpeg_push_in" else "fallback-anchor_hold",
        status="Fallback",
        artifact_path=path,
        width=shot.width,
        height=shot.height,
        seed=shot.seed,
        mocked=False,
        estimated_cost_usd=0.0,
        reference_chained_from=CHARACTER_ID,
        metadata={"fallback": label},
    )


def run_rtl_credits(
    out_dir: Path,
    *,
    live: bool = False,
    max_usd: float = HARD_CREDIT_CAP_USD,
    env: Mapping[str, str] | None = None,
    client: BFLClient | None = None,
    template_path: Path = TEMPLATE_PATH,
    resubmit: Optional[Iterable[str]] = None,
) -> dict[str, object]:
    """Generate the RTL package and write manifest, ledger, note, and ffmpeg script."""
    cap = assert_hard_cap(max_usd)
    source_env = env if env is not None else os.environ
    api_key = str(source_env.get("BFL_API_KEY", "")).strip()
    if live and not api_key and client is None:
        raise RuntimeError(
            "BFL_API_KEY is required with --live. Refusing to fall back to a mock spend."
        )
    # A present key must not flip a dry-run into a billed call.
    mock_mode = not live

    storyboard = build_rtl_storyboard()
    errors = validate_storyboard(storyboard)
    if errors:
        raise ValueError("RTL storyboard failed validation:\n- " + "\n- ".join(errors))
    estimated = package_cost_usd(storyboard)
    if estimated > cap + 1e-9:
        raise CreditCapExceededError(
            f"RTL package estimate ${estimated:.4f} exceeds max_usd ${cap:.4f}"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    live_ledger = LiveCreditLedger(ledger_path=live_ledger_path(out_dir), max_usd=cap)
    spend_ledger: CreditCapLedger = (
        live_ledger
        if live
        else CreditCapLedger(ledger_path=dry_run_ledger_path(out_dir), max_usd=cap)
    )
    if client is None:
        client = BFLClient(
            config=BFLConfig(mock_mode=mock_mode, charge_mock_budget=mock_mode),
            ledger=spend_ledger,
        )
    elif client.ledger is None:
        client.ledger = spend_ledger

    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    resubmit_ids = set(resubmit or ())
    anchor_id = storyboard.shots[0].shot_id
    results: list[GenerationResult] = []
    shot_status: dict[str, dict] = {}
    previous_frames: dict[str, Path] = {}
    for shot in storyboard.shots:
        role = shot_role(shot.shot_id)
        status: dict = {"status": "ready"}
        try:
            resumed = resume_live_result(live_ledger, shot, frames_dir)
            pending = latest_live_entry(live_ledger, shot.shot_id)
            if resumed is not None:
                result = resumed
                status["resumed"] = True
            elif pending is not None and pending.get("status") == "Pending" and pending.get("polling_url"):
                result = client.poll_accepted_job(
                    shot=shot,
                    artifact_path=shot_artifact_path(frames_dir, shot.shot_id),
                    request_id=str(pending["request_id"]),
                    polling_url=str(pending["polling_url"]),
                    estimated_cost_usd=float(pending.get("estimated_cost_usd", 0.0)),
                    reference_chained_from=None if shot.shot_id == anchor_id else CHARACTER_ID,
                )
            elif (
                pending is not None
                and pending.get("status") == "SubmitUncertain"
                and shot.shot_id not in resubmit_ids
            ):
                raise ResubmitBlockedError(
                    f"Shot '{shot.shot_id}' has an unanswered POST in the ledger. It may be billed. "
                    f"Check the BFL dashboard, then rerun with --resubmit {shot.shot_id}."
                )
            else:
                result = client.generate_shot(
                    shot=shot,
                    out_dir=frames_dir,
                    characters=storyboard.characters,
                    previous_frames=previous_frames,
                )
        except (CreditCapExceededError, BFLSubmitUncertainError):
            # Out of budget, or the network is down mid-POST: stop spending now.
            raise
        except Exception as exc:  # noqa: BLE001 - one bad shot must not lose the paid ones
            if shot.shot_id == anchor_id:
                # Every later shot chains the anchor. Without it they would be wasted spend.
                raise
            error = _redact(f"{type(exc).__name__}: {exc}", api_key)[:400]
            fallback = None
            if role == "flux_video" and anchor_id in previous_frames:
                fallback = _video_fallback(shot, previous_frames[anchor_id], frames_dir)
            if fallback is None:
                shot_status[shot.shot_id] = {"status": "failed", "error": error}
                continue
            result = fallback
            status = {
                "status": "fallback",
                "fallback": result.metadata["fallback"],
                "fallback_reason": error,
            }
        results.append(result)
        shot_status[shot.shot_id] = status
        if shot.shot_id == anchor_id:
            previous_frames.setdefault(CHARACTER_ID, result.artifact_path)
            previous_frames.setdefault(anchor_id, result.artifact_path)

    # Continuity guard: every still is compared with the anchor frame it chains from.
    anchor_frame = previous_frames.get(anchor_id)
    by_id = {result.shot_id: result for result in results}
    for shot in storyboard.shots:
        result = by_id.get(shot.shot_id)
        if result is None or _is_mp4(result.artifact_path):
            continue
        try:
            report = check_shot_consistency(
                image_path=result.artifact_path,
                shot=shot,
                characters=storyboard.characters,
                anchor_image_path=anchor_frame if shot.shot_id != anchor_id else None,
            )
        except Exception as exc:  # noqa: BLE001 - QA must not hide a paid frame
            shot_status[shot.shot_id]["consistency"] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
            continue
        shot_status[shot.shot_id]["consistency"] = report.to_dict()
        shot_status[shot.shot_id]["anchor_drift"] = report.anchor_drift

    output_mp4 = out_dir / "master_1080p24.mp4"
    ffmpeg_script = out_dir / "render_rtl_1080p24.sh"
    ffmpeg_body = write_cinema_script(storyboard, results, ffmpeg_script, output_mp4)

    shots_payload = []
    for shot in storyboard.shots:
        result = by_id.get(shot.shot_id)
        info = shot_status.get(shot.shot_id, {"status": "failed"})
        row: dict[str, object] = {
            "shot_id": shot.shot_id,
            "role": shot_role(shot.shot_id),
            "scene_title": shot.scene_title,
            "flux_model": shot.model.value,
            "seed": shot.seed,
            "duration_sec": shot.duration_sec,
            "resolution": f"{shot.width}x{shot.height}",
            "fps": shot.fps,
            "prompt": shot.prompt,
            "prompt_diff_from_anchor": prompt_diff(storyboard.shots[0].prompt, shot.prompt),
            "status": info["status"],
            "request_id": result.request_id if result else None,
            "mocked": result.mocked if result else None,
            "estimated_cost_usd": result.estimated_cost_usd if result else None,
            "reference_chained_from": result.reference_chained_from if result else None,
            "artifact_path": str(result.artifact_path) if result else None,
        }
        for key in ("error", "fallback", "fallback_reason", "consistency", "resumed"):
            if key in info:
                row[key] = info[key]
        shots_payload.append(row)
    failed_shots = [row["shot_id"] for row in shots_payload if row["status"] == "failed"]
    consistency_rows = [
        row["consistency"]
        for row in shots_payload
        if isinstance(row.get("consistency"), dict) and "passed" in row["consistency"]
    ]
    all_consistency_passed = bool(consistency_rows) and all(
        bool(item["passed"]) for item in consistency_rows
    )
    cut_duration = round(sum(shot.duration_sec for shot in storyboard.shots if shot.shot_id in by_id), 3)
    manifest = {
        "project_title": storyboard.project_title,
        "track": storyboard.track.value,
        "mode": "live" if live else "dry-run",
        "placement": "linear TV / RTL+ / vertical drama",
        "hard_credit_cap_usd": HARD_CREDIT_CAP_USD,
        "max_usd": cap,
        "estimated_package_usd": estimated,
        "total_spent_usd": spend_ledger.total_spent_usd,
        "target_fps": 24,
        "resolution": "1920x1080",
        "total_duration_sec": cut_duration,
        "planned_duration_sec": storyboard.total_duration_sec,
        "failed_shots": failed_shots,
        "all_consistency_passed": all_consistency_passed,
        "anchor_count": sum(1 for row in shots_payload if row["role"] == "character_anchor"),
        "cinema_still_count": sum(1 for row in shots_payload if row["role"] == "cinema_still"),
        "video_count": sum(1 for row in shots_payload if row["role"] == "flux_video"),
        "shots": shots_payload,
    }
    manifest_path = out_dir / "shot_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (out_dir / "rtl_storyboard.json").write_text(
        json.dumps(
            {
                "project_title": storyboard.project_title,
                "track": storyboard.track.value,
                "shots": [
                    {
                        "shot_id": shot.shot_id,
                        "model": shot.model.value,
                        "seed": shot.seed,
                        "prompt": shot.prompt,
                    }
                    for shot in storyboard.shots
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    template = template_path.read_text(encoding="utf-8")
    note = render_workflow_note(
        template,
        mode="live" if live else "dry-run",
        out_dir=out_dir,
        max_usd=cap,
        estimated_cost_usd=estimated,
        total_spent_usd=spend_ledger.total_spent_usd,
        storyboard=storyboard,
        results=results,
        ffmpeg_script=ffmpeg_script,
        ffmpeg_body=ffmpeg_body,
        shot_status=shot_status,
    )
    note_path = out_dir / "RTL_WORKFLOW_NOTE.md"
    note_path.write_text(note, encoding="utf-8")

    summary: dict[str, object] = {
        "mode": manifest["mode"],
        "mock_mode": mock_mode,
        "shots": len(results),
        "anchor_count": manifest["anchor_count"],
        "cinema_still_count": manifest["cinema_still_count"],
        "video_count": manifest["video_count"],
        "request_ids": [row["request_id"] for row in shots_payload],
        "estimated_package_usd": estimated,
        "total_spent_usd": spend_ledger.total_spent_usd,
        "max_usd": cap,
        "manifest": str(manifest_path),
        "workflow_note": str(note_path),
        "ffmpeg_script": str(ffmpeg_script),
        "total_duration_sec": cut_duration,
        "failed_shots": failed_shots,
        "all_consistency_passed": all_consistency_passed,
    }
    if api_key:
        encoded = json.dumps(summary)
        if api_key in encoded:
            raise RuntimeError("Refusing to return a summary that contains BFL_API_KEY")
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="RTL Störtebeker Nov 30 FLUX credit runner. Dry-run unless --live and BFL_API_KEY."
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call the BFL API. Requires BFL_API_KEY. Omitted runs stay dry-run.",
    )
    parser.add_argument("--max-usd", type=float, default=HARD_CREDIT_CAP_USD)
    parser.add_argument(
        "--template",
        type=Path,
        default=TEMPLATE_PATH,
        help="One-page workflow note template.",
    )
    parser.add_argument(
        "--resubmit",
        action="append",
        default=[],
        metavar="SHOT_ID",
        help="Allow a new POST for a shot whose last POST got no answer (check the BFL dashboard first).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = run_rtl_credits(
            out_dir=args.out,
            live=args.live,
            max_usd=args.max_usd,
            template_path=args.template,
            resubmit=args.resubmit,
        )
    except (CreditCapExceededError, ValueError, RuntimeError, OSError) as exc:
        secret = os.environ.get("BFL_API_KEY", "").strip()
        message = _redact(str(exc), secret)
        print(message, file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    return 3 if summary.get("failed_shots") else 0


if __name__ == "__main__":
    sys.exit(main())
