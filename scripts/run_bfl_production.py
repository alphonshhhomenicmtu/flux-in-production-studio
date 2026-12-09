#!/usr/bin/env python3
"""Production runner for BFL FLUX API live-swap, credit-cap ledger, and broadcast QA.

Offline mock unless ``--live`` is passed. An exported BFL_API_KEY alone never
turns a run live, and ``--live`` without a key refuses to start.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.assembler import assemble_film
from src.bfl_client import (
    BFLClient,
    BFLConfig,
    CreditCapExceededError,
    CreditCapLedger,
    compute_spec_hash,
    micro_usd_to_usd,
    planned_shot_cost_usd,
    redact_secrets,
    usd_to_micro_usd,
    write_render_receipt,
)
from src.consistency import PaletteDriftReport, check_shot_consistency
from src.continuity_audit import audit_sequence_continuity
from src.editorial_export import export_editorial_bundle
from src.master_qa import BroadcastSpec, audit_master, generate_contact_sheet
from src.storyboard import Storyboard, load_storyboard, validate_storyboard

SMOKE_MAX_USD = 5.0
SMOKE_MAX_SHOTS = 1


class ResubmitBlockedError(RuntimeError):
    """Raised when a shot's previous POST ended SubmitUncertain and --resubmit was not confirmed."""


def estimate_storyboard_cost_micro_usd(storyboard: Storyboard) -> int:
    """Compute exact planned sequence cost in integer micro-USD accounting for character chaining."""
    seen_chars: set[str] = set()
    total_micro = 0
    for shot in storyboard.shots:
        has_ref = any(
            (ref in seen_chars)
            or (
                ref in storyboard.characters
                and bool(storyboard.characters[ref].reference_image_path)
                and Path(str(storyboard.characters[ref].reference_image_path)).is_file()
            )
            for ref in shot.character_refs
        )
        if not has_ref and shot.source_plate_path:
            plate = Path(shot.source_plate_path)
            if plate.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and plate.is_file():
                has_ref = True
        total_micro += usd_to_micro_usd(planned_shot_cost_usd(shot, has_reference=has_ref))
        for ref in shot.character_refs:
            seen_chars.add(ref)
    return total_micro


def run_production(
    storyboard_path: Path,
    out_dir: Path,
    max_usd: float = 250.0,
    ledger_path: Path | None = None,
    force_mock: bool = False,
    charge_mock_budget: bool = False,
    render_mp4: bool = False,
    max_palette_delta: float = 0.45,
    audio_bed_path: Path | None = None,
    live: bool = False,
    max_shots: int | None = None,
    *,
    client: BFLClient | None = None,
    resubmit: Iterable[str] | None = None,
    check_credits: bool = False,
    session_max_usd: float | None = None,
    session_max_calls: int | None = None,
) -> dict[str, object]:
    """Execute storyboard validation, BFL generation with credit cap, consistency, and QA.

    Billed calls happen only with ``live=True`` (and never with ``force_mock``).
    ``max_shots`` keeps the first N shots, for a bounded smoke run.
    When ``live=True``, existing ``Pending`` ledger rows resume via ``poll_accepted_job``
    without issuing a second POST, and ``SubmitUncertain`` rows block until explicitly
    confirmed via ``resubmit``.
    """
    storyboard = load_storyboard(storyboard_path)
    errors = validate_storyboard(storyboard)
    if errors:
        raise ValueError("Storyboard validation failed:\n- " + "\n- ".join(errors))
    if max_shots is not None:
        if max_shots < 1:
            raise ValueError(f"max_shots must be >= 1, got {max_shots}")
        storyboard = Storyboard(
            project_title=storyboard.project_title,
            track=storyboard.track,
            aspect_ratio=storyboard.aspect_ratio,
            target_fps=storyboard.target_fps,
            target_lufs=storyboard.target_lufs,
            characters=storyboard.characters,
            shots=storyboard.shots[:max_shots],
        )

    has_api_key = bool(os.environ.get("BFL_API_KEY", "").strip())
    if live and force_mock:
        raise ValueError("--live and --mock are mutually exclusive")
    if live and not has_api_key and client is None:
        raise RuntimeError("BFL_API_KEY is required with --live. Refusing to fall back to a mock run.")
    mock_mode = not live
    resolved_ledger_path = ledger_path or (out_dir / "credit_ledger.jsonl")
    ledger = CreditCapLedger(
        ledger_path=resolved_ledger_path,
        max_usd=max_usd,
        ignore_mock_rows=live,
    )

    if client is None:
        client = BFLClient(
            config=BFLConfig(
                mock_mode=mock_mode,
                charge_mock_budget=charge_mock_budget,
                timeout_sec=300.0 if live else 180.0,
                session_max_usd=session_max_usd,
                session_max_calls=session_max_calls,
            ),
            ledger=ledger,
        )
    elif client.ledger is None:
        client.ledger = ledger

    planned_cost_micro = estimate_storyboard_cost_micro_usd(storyboard)
    planned_cost_usd = micro_usd_to_usd(planned_cost_micro)
    live_credits_preflight: dict[str, float] | None = None
    if live and check_credits:
        live_credits_preflight = client.get_credits()
        available_micro = usd_to_micro_usd(float(live_credits_preflight.get("usd", 0.0)))
        if available_micro < planned_cost_micro:
            raise CreditCapExceededError(
                f"Live BFL balance (${micro_usd_to_usd(available_micro):.4f}) is below planned "
                f"sequence cost (${planned_cost_usd:.4f}). Aborting before submitting any job."
            )

    frames_dir = out_dir / "frames"
    gen_results = []
    consistency_reports: list[PaletteDriftReport] = []
    previous_frames: dict[str, Path] = {}
    resubmit_ids = set(resubmit or ())
    shot_telemetry: list[dict[str, object]] = []

    for shot in storyboard.shots:
        outcome = "ready"
        latest_live = ledger.latest_live_entry(shot.shot_id) if live else None
        if (
            live
            and latest_live is not None
            and latest_live.get("status") == "Pending"
            and latest_live.get("polling_url")
        ):
            payload, ref_label = client.build_payload(
                shot, characters=storyboard.characters, previous_frames=previous_frames
            )
            spec_hash = str(latest_live.get("spec_hash") or compute_spec_hash(shot.model, payload))
            res = client.poll_accepted_job(
                shot=shot,
                artifact_path=frames_dir / f"{shot.shot_id}.png",
                request_id=str(latest_live["request_id"]),
                polling_url=str(latest_live["polling_url"]),
                estimated_cost_usd=float(latest_live.get("estimated_cost_usd", 0.0)),
                reference_chained_from=ref_label,
                record_ready=True,
                spec_hash=spec_hash,
            )
            receipt_path = write_render_receipt(res, payload)
            res.metadata["receipt_path"] = str(receipt_path)
            outcome = "resumed_pending"
        elif (
            live
            and latest_live is not None
            and latest_live.get("status") == "SubmitUncertain"
            and shot.shot_id not in resubmit_ids
        ):
            raise ResubmitBlockedError(
                f"Shot '{shot.shot_id}' has an unanswered SubmitUncertain POST in the ledger. "
                "Verify the BFL dashboard first, then rerun with --resubmit "
                f"{shot.shot_id} to authorize a new POST."
            )
        else:
            res = client.generate_shot(
                shot=shot,
                out_dir=frames_dir,
                characters=storyboard.characters,
                previous_frames=previous_frames,
            )
            if res.metadata.get("cache_hit"):
                outcome = "cache_hit"

        gen_results.append(res)
        anchor_frame = next(
            (previous_frames[ref] for ref in shot.character_refs if ref in previous_frames),
            None,
        )
        if res.artifact_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            for char_ref in shot.character_refs:
                previous_frames.setdefault(char_ref, res.artifact_path)

        rep = check_shot_consistency(
            image_path=res.artifact_path,
            shot=shot,
            characters=storyboard.characters,
            max_delta=max_palette_delta,
            anchor_image_path=anchor_frame,
        )
        consistency_reports.append(rep)
        shot_telemetry.append(
            {
                "shot_id": shot.shot_id,
                "model": shot.model.value,
                "request_id": res.request_id,
                "outcome": outcome,
                "estimated_cost_usd": res.estimated_cost_usd,
                "spec_hash": res.metadata.get("spec_hash"),
                "consistency_passed": rep.passed,
            }
        )

    assembly_plan = assemble_film(
        storyboard=storyboard,
        gen_results=gen_results,
        consistency_reports=consistency_reports,
        out_dir=out_dir,
        audio_bed_path=audio_bed_path,
        dry_run=not render_mp4,
    )

    contact_sheet = generate_contact_sheet(
        [r.artifact_path for r in gen_results],
        out_dir / "contact_sheet.png",
    )

    frame_map = {r.shot_id: r.artifact_path for r in gen_results}
    continuity_report = audit_sequence_continuity(
        storyboard,
        frame_map,
        out_json=out_dir / "continuity_report.json",
    )
    editorial_bundle = export_editorial_bundle(
        storyboard,
        out_dir / "editorial",
        artifact_paths=frame_map,
        continuity_report=continuity_report,
    )

    qa_report = None
    if render_mp4 and assembly_plan.output_mp4.exists():
        qa = audit_master(
            mp4_path=assembly_plan.output_mp4,
            spec=BroadcastSpec(target_lufs=storyboard.target_lufs),
            manifest_path=assembly_plan.manifest_json,
            report_out_path=out_dir / "qa_report.json",
        )
        qa_report = qa.to_dict()

    client_telemetry = client.telemetry_snapshot()
    telemetry_payload = redact_secrets(
        {
            "project_title": storyboard.project_title,
            "track": storyboard.track.value,
            "mode": "live" if live else "offline_mock",
            "live": live,
            "planned_cost_usd": planned_cost_usd,
            "planned_cost_micro_usd": planned_cost_micro,
            "live_credits_preflight": live_credits_preflight,
            "client_telemetry": client_telemetry,
            "shots": shot_telemetry,
        }
    )
    telemetry_path = out_dir / "run_telemetry.json"
    telemetry_path.write_text(json.dumps(telemetry_payload, indent=2) + "\n", encoding="utf-8")

    return {
        "project_title": storyboard.project_title,
        "track": storyboard.track.value,
        "mock_mode": mock_mode,
        "live": live,
        "shots_generated": len(gen_results),
        "all_consistency_passed": all(r.passed for r in consistency_reports),
        "sequence_continuity_score": continuity_report["summary"]["sequence_score_100"],
        "continuity_report": str(out_dir / "continuity_report.json"),
        "telemetry_json": str(telemetry_path),
        "cache_hits": int(client_telemetry["cache_hits"]),
        "pending_resumes": int(client_telemetry["pending_resumes"]),
        "idempotency_savings_usd": float(client_telemetry["idempotency_savings_usd"]),
        "editorial_edl": editorial_bundle["edl_path"],
        "editorial_otio": editorial_bundle["otio_path"],
        "editorial_shot_sheet_csv": editorial_bundle["shot_sheet_csv_path"],
        "ledger_path": str(resolved_ledger_path),
        "total_spent_usd": ledger.total_spent_usd,
        "remaining_usd": ledger.remaining_usd,
        "max_usd": ledger.max_usd,
        "manifest_json": str(assembly_plan.manifest_json),
        "ffmpeg_script": str(assembly_plan.ffmpeg_script),
        "contact_sheet": str(contact_sheet),
        "executed_ffmpeg": assembly_plan.executed,
        "qa_passed": qa_report["passed"] if qa_report else None,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run FLUX: In Production with BFL live-swap, credit-cap ledger, and QA."
    )
    parser.add_argument("--storyboard", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-usd", type=float, default=250.0)
    parser.add_argument("--ledger", type=Path, default=None)
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Deterministic offline mock mode. This is already the default without --live.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call the BFL API and spend credits. Requires BFL_API_KEY.",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help=f"Bounded smoke run: caps spend at ${SMOKE_MAX_USD:.0f} and the storyboard at {SMOKE_MAX_SHOTS} shot.",
    )
    parser.add_argument("--max-shots", type=int, default=None, help="Only generate the first N shots.")
    parser.add_argument(
        "--charge-mock-budget",
        action="store_true",
        help="Simulate API spend against --max-usd during mock runs.",
    )
    parser.add_argument(
        "--check-credits",
        action="store_true",
        help="Probe GET /v1/credits before --live runs and abort if balance is below planned cost.",
    )
    parser.add_argument(
        "--resubmit",
        action="append",
        default=[],
        metavar="SHOT_ID",
        help="Authorize a new POST for a shot whose prior POST ended SubmitUncertain.",
    )
    parser.add_argument("--session-max-usd", type=float, default=None)
    parser.add_argument("--session-max-calls", type=int, default=None)
    parser.add_argument("--render", action="store_true", help="Render MP4 and run broadcast QA.")
    parser.add_argument("--max-delta", type=float, default=0.45)
    parser.add_argument("--audio", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    max_usd = args.max_usd
    max_shots = args.max_shots
    if args.smoke:
        max_usd = min(max_usd, SMOKE_MAX_USD)
        max_shots = min(max_shots or SMOKE_MAX_SHOTS, SMOKE_MAX_SHOTS)
    try:
        summary = run_production(
            storyboard_path=args.storyboard,
            out_dir=args.out,
            max_usd=max_usd,
            ledger_path=args.ledger,
            force_mock=args.mock,
            charge_mock_budget=args.charge_mock_budget,
            render_mp4=args.render,
            max_palette_delta=args.max_delta,
            audio_bed_path=args.audio,
            live=args.live,
            max_shots=max_shots,
            resubmit=args.resubmit,
            check_credits=args.check_credits,
            session_max_usd=args.session_max_usd,
            session_max_calls=args.session_max_calls,
        )
    except (CreditCapExceededError, ValueError, RuntimeError) as exc:
        message = str(redact_secrets(str(exc)))
        print(message, file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2))
    return 0 if summary["all_consistency_passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
