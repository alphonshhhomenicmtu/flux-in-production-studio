#!/usr/bin/env python3
"""Nov 30 RTL Störtebeker credit runner.

Dry-run unless ``--live`` and ``BFL_API_KEY`` are both present.
The ledger cap is hard-capped at $250. The key is never printed.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import sys
from typing import Mapping

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.bfl_client import (
    BFLClient,
    BFLConfig,
    CreditCapExceededError,
    CreditCapLedger,
    GenerationResult,
    estimate_shot_cost_usd,
)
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
        target_lufs=-14.0,
        characters={CHARACTER_ID: character},
        shots=shots,
    )


def shot_role(shot_id: str) -> str:
    for spec in RTL_SHOTS:
        if spec[0] == shot_id:
            return spec[1]
    return "unknown"


def package_cost_usd(storyboard: Storyboard) -> float:
    return round(sum(estimate_shot_cost_usd(shot.model) for shot in storyboard.shots), 6)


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


def write_cinema_script(
    storyboard: Storyboard,
    results: list[GenerationResult],
    script_path: Path,
    output_mp4: Path,
) -> str:
    """Write a 1080p24 ffmpeg cut. Stills are held. A real mp4 sample is concatenated."""
    by_id = {result.shot_id: result for result in results}
    script_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "ffmpeg -y \\",
    ]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []
    for index, shot in enumerate(storyboard.shots):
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
    audio_index = len(storyboard.shots)
    duration = storyboard.total_duration_sec
    lines.append(
        f"  -f lavfi -t {duration:.3f} -i anullsrc=channel_layout=stereo:sample_rate=48000 \\"
    )
    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={len(storyboard.shots)}:v=1:a=0[vout]"
    )
    filter_parts.append(
        f"[{audio_index}:a]aformat=channel_layouts=stereo:sample_rates=48000,"
        f"loudnorm=I={storyboard.target_lufs:.1f}:TP=-1.5:LRA=11[aout]"
    )
    filter_complex = ";".join(filter_parts)
    lines.append(f"  -filter_complex {shlex.quote(filter_complex)} \\")
    lines.append("  -map '[vout]' -map '[aout]' \\")
    lines.append("  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -r 24 \\")
    lines.append("  -c:a aac -b:a 192k -movflags +faststart \\")
    lines.append(f"  {shlex.quote(str(output_mp4))}")
    body = "\n".join(lines) + "\n"
    script_path.write_text(body, encoding="utf-8")
    script_path.chmod(0o755)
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
) -> str:
    by_id = {result.shot_id: result for result in results}
    anchor = storyboard.shots[0]
    anchor_result = by_id[anchor.shot_id]
    rows = []
    diffs = []
    for shot in storyboard.shots:
        result = by_id[shot.shot_id]
        rows.append(
            f"- {shot.shot_id} ({shot_role(shot.shot_id)}): model `{shot.model.value}`, "
            f"seed {shot.seed}, request_id `{result.request_id}`, "
            f"reference `{result.reference_chained_from or 'none'}`, file `{result.artifact_path}`"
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


def run_rtl_credits(
    out_dir: Path,
    *,
    live: bool = False,
    max_usd: float = HARD_CREDIT_CAP_USD,
    env: Mapping[str, str] | None = None,
    client: BFLClient | None = None,
    template_path: Path = TEMPLATE_PATH,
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
    ledger = CreditCapLedger(ledger_path=out_dir / "credit_ledger.jsonl", max_usd=cap)
    if client is None:
        client = BFLClient(
            config=BFLConfig(mock_mode=mock_mode, charge_mock_budget=mock_mode),
            ledger=ledger,
        )
    elif client.ledger is None:
        client.ledger = ledger

    frames_dir = out_dir / "frames"
    results: list[GenerationResult] = []
    previous_frames: dict[str, Path] = {}
    for shot in storyboard.shots:
        result = client.generate_shot(
            shot=shot,
            out_dir=frames_dir,
            characters=storyboard.characters,
            previous_frames=previous_frames,
        )
        results.append(result)
        previous_frames.setdefault(CHARACTER_ID, result.artifact_path)

    output_mp4 = out_dir / "master_1080p24.mp4"
    ffmpeg_script = out_dir / "render_rtl_1080p24.sh"
    ffmpeg_body = write_cinema_script(storyboard, results, ffmpeg_script, output_mp4)

    shots_payload = []
    for shot, result in zip(storyboard.shots, results):
        shots_payload.append(
            {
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
                "request_id": result.request_id,
                "mocked": result.mocked,
                "estimated_cost_usd": result.estimated_cost_usd,
                "reference_chained_from": result.reference_chained_from,
                "artifact_path": str(result.artifact_path),
            }
        )
    manifest = {
        "project_title": storyboard.project_title,
        "track": storyboard.track.value,
        "mode": "live" if live else "dry-run",
        "placement": "linear TV / RTL+ / vertical drama",
        "hard_credit_cap_usd": HARD_CREDIT_CAP_USD,
        "max_usd": cap,
        "estimated_package_usd": estimated,
        "total_spent_usd": ledger.total_spent_usd,
        "target_fps": 24,
        "resolution": "1920x1080",
        "total_duration_sec": storyboard.total_duration_sec,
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
        total_spent_usd=ledger.total_spent_usd,
        storyboard=storyboard,
        results=results,
        ffmpeg_script=ffmpeg_script,
        ffmpeg_body=ffmpeg_body,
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
        "total_spent_usd": ledger.total_spent_usd,
        "max_usd": cap,
        "manifest": str(manifest_path),
        "workflow_note": str(note_path),
        "ffmpeg_script": str(ffmpeg_script),
        "total_duration_sec": storyboard.total_duration_sec,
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        summary = run_rtl_credits(
            out_dir=args.out,
            live=args.live,
            max_usd=args.max_usd,
            template_path=args.template,
        )
    except (CreditCapExceededError, ValueError, RuntimeError) as exc:
        secret = os.environ.get("BFL_API_KEY", "").strip()
        message = _redact(str(exc), secret)
        print(message, file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
