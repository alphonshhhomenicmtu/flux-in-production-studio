"""CLI entrypoint for the FLUX: In Production studio pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from src.pipeline import run_pipeline
from src.storyboard import load_storyboard, validate_storyboard


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flux-pipeline",
        description="FLUX: In Production — storyboard validation, BFL generation, consistency guard, and 1080p/24fps assembly.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a storyboard JSON file.")
    p_val.add_argument("--storyboard", type=Path, required=True)

    p_run = sub.add_parser("run", help="Run the full storyboard-to-assembly pipeline.")
    p_run.add_argument("--storyboard", type=Path, required=True)
    p_run.add_argument("--out", type=Path, required=True)
    p_run.add_argument(
        "--mock",
        action="store_true",
        help="Use deterministic offline mock mode ($0 spend).",
    )
    p_run.add_argument(
        "--render",
        action="store_true",
        help="Execute ffmpeg render instead of dry-run script export.",
    )
    p_run.add_argument("--max-delta", type=float, default=0.45)
    p_run.add_argument("--audio", type=Path, default=None)

    p_eval = sub.add_parser(
        "eval",
        help="Score naive (Hell) vs compiled (Heaven) payloads and fixture renders. $0, no network.",
    )
    p_eval.add_argument("--storyboard", type=Path, action="append", default=[])
    p_eval.add_argument(
        "--rtl-package",
        action="store_true",
        help="Also score the locked 6-shot RTL credit package from scripts/run_real_rtl_credits.py.",
    )
    p_eval.add_argument("--out", type=Path, default=Path("evals/results.json"))
    p_eval.add_argument("--web-out", type=Path, default=None, help="Also write the data as a web/ script.")
    p_eval.add_argument("--max-usd", type=float, default=250.0)
    p_eval.add_argument("--live-ledger", type=Path, default=None)

    p_cont = sub.add_parser(
        "audit-continuity",
        help="Run quantitative shot-to-shot continuity, exposure drift, and BFL repair-routing audit.",
    )
    p_cont.add_argument("--storyboard", type=Path, required=True)
    p_cont.add_argument("--frames-dir", type=Path, required=True)
    p_cont.add_argument("--out", type=Path, default=None, help="Optional continuity_report.json path.")
    p_cont.add_argument("--max-de2000", type=float, default=5.0)
    p_cont.add_argument("--max-luma-delta", type=float, default=22.0)

    p_ed = sub.add_parser(
        "export-editorial",
        help="Export studio-standard CMX 3600 EDL, OpenTimelineIO (.otio), and Shot-Sheet CSV.",
    )
    p_ed.add_argument("--storyboard", type=Path, required=True)
    p_ed.add_argument("--out-dir", type=Path, required=True)
    p_ed.add_argument("--continuity-report", type=Path, default=None)
    p_ed.add_argument("--stem", type=str, default=None)
    p_ed.add_argument("--start-hour", type=int, default=1)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        sb = load_storyboard(args.storyboard)
        errors = validate_storyboard(sb)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            return 1
        print(
            json.dumps(
                {
                    "valid": True,
                    "project_title": sb.project_title,
                    "track": sb.track.value,
                    "shots": len(sb.shots),
                    "total_duration_sec": sb.total_duration_sec,
                },
                indent=2,
            )
        )
        return 0

    if args.command == "run":
        result = run_pipeline(
            storyboard_path=args.storyboard,
            out_dir=args.out,
            mock_mode=args.mock,
            dry_run_ffmpeg=not args.render,
            max_palette_delta=args.max_delta,
            audio_bed_path=args.audio,
        )
        summary = {
            "project_title": result.storyboard.project_title,
            "track": result.storyboard.track.value,
            "shots_generated": len(result.generation_results),
            "all_consistency_passed": result.all_consistency_passed,
            "manifest_json": str(result.assembly_plan.manifest_json),
            "ffmpeg_script": str(result.assembly_plan.ffmpeg_script),
            "executed_ffmpeg": result.assembly_plan.executed,
        }
        print(json.dumps(summary, indent=2))
        return 0 if result.all_consistency_passed else 2

    if args.command == "eval":
        from src.evaluator import dump_results, run_eval

        sources: list = list(args.storyboard)
        if args.rtl_package:
            from scripts.run_real_rtl_credits import build_rtl_storyboard

            sources.append(build_rtl_storyboard())
        if not sources:
            parser.error("eval needs --storyboard and/or --rtl-package")
        results = run_eval(sources, max_usd=args.max_usd, live_ledger=args.live_ledger)
        dump_results(results, args.out, args.web_out)
        summary = {
            "mode": results["mode"],
            "out": str(args.out),
            "tracks": {
                t["track"]: {
                    "hell_pass_at_1": t["arms"]["hell"]["pass_at_1"],
                    "heaven_pass_at_1": t["arms"]["heaven"]["pass_at_1"],
                    "hell_checks": f"{t['arms']['hell']['checks_passed']}/{t['arms']['hell']['checks_applicable']}",
                    "heaven_checks": f"{t['arms']['heaven']['checks_passed']}/{t['arms']['heaven']['checks_applicable']}",
                    "artifact_checks": f"{t['arms']['heaven_artifacts']['checks_passed']}/{t['arms']['heaven_artifacts']['checks_applicable']}",
                    "planned_live_usd": t["budget"]["planned_live_usd"],
                }
                for t in results["tracks"]
            },
        }
        print(json.dumps(summary, indent=2))
        # The exit code gates on the compiled payloads. Artifact checks are
        # reported, not gated: in offline mode they run on fixtures.
        heaven_ok = all(t["arms"]["heaven"]["pass_at_1"] == 1.0 for t in results["tracks"])
        return 0 if heaven_ok else 2

    if args.command == "audit-continuity":
        from src.continuity_audit import audit_sequence_continuity

        sb = load_storyboard(args.storyboard)
        errors = validate_storyboard(sb)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            return 1
        frame_map: dict[str, Path] = {}
        for shot in sb.shots:
            hit = None
            for ext in (".png", ".jpg", ".jpeg", ".webp", ".mp4"):
                cand = args.frames_dir / f"{shot.shot_id}{ext}"
                if cand.is_file():
                    hit = cand
                    break
            if hit is None:
                print(json.dumps({"error": f"Missing rendered frame for {shot.shot_id} in {args.frames_dir}"}))
                return 1
            frame_map[shot.shot_id] = hit
        report = audit_sequence_continuity(
            sb,
            frame_map,
            out_json=args.out,
            max_de2000=args.max_de2000,
            max_luma_delta=args.max_luma_delta,
        )
        print(json.dumps(report["summary"], indent=2))
        return 0 if report["summary"]["all_passed"] else 2

    if args.command == "export-editorial":
        from src.editorial_export import export_editorial_bundle

        sb = load_storyboard(args.storyboard)
        errors = validate_storyboard(sb)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            return 1
        cont_rep = None
        if args.continuity_report is not None and args.continuity_report.is_file():
            cont_rep = json.loads(args.continuity_report.read_text(encoding="utf-8"))
        bundle = export_editorial_bundle(
            sb,
            args.out_dir,
            continuity_report=cont_rep,
            stem=args.stem,
            start_hour=args.start_hour,
        )
        print(json.dumps(bundle, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
