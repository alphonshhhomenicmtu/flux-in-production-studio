"""Studio editorial handoff exporters: CMX 3600 EDL, OpenTimelineIO (.otio), and Shot-Sheet CSV.

Pure Python stdlib (zero third-party runtime dependencies). Every export is
deterministic (no wall-clock timestamps or temp paths) and uses standard
24fps non-drop-frame SMPTE timecode starting at Reel 1 Hour 1 (01:00:00:00),
ready for DaVinci Resolve, Avid Media Composer, Adobe Premiere Pro, Nuke Studio,
and ShotGrid / producer spreadsheets.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import re
from typing import Any, Optional

from src.bfl_client import (
    BFLClient,
    BFLConfig,
    compute_spec_hash,
    planned_shot_cost_usd,
    redact_secrets,
    usd_to_micro_usd,
)
from src.storyboard import ShotSpec, Storyboard

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def frames_to_smpte_tc(frame_count: int, fps: int = 24, *, start_hour: int = 0) -> str:
    """Convert non-negative integer frame count to SMPTE NDF timecode HH:MM:SS:FF."""
    if isinstance(frame_count, bool) or not isinstance(frame_count, int) or frame_count < 0:
        raise ValueError(f"frame_count must be a non-negative int, got {frame_count!r}")
    if isinstance(fps, bool) or not isinstance(fps, int) or fps <= 0:
        raise ValueError(f"fps must be a positive int, got {fps!r}")
    if isinstance(start_hour, bool) or not isinstance(start_hour, int) or start_hour < 0:
        raise ValueError(f"start_hour must be a non-negative int, got {start_hour!r}")

    total_frames = frame_count + start_hour * 3600 * fps
    ff = total_frames % fps
    total_sec = total_frames // fps
    ss = total_sec % 60
    total_min = total_sec // 60
    mm = total_min % 60
    hh = total_min // 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def _sanitize_edl_title(title: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9 _-]+", "", title).strip().upper()
    return (cleaned or "FLUXSPEC_SEQUENCE")[:64]


def _sanitize_edl_reel(shot_id: str) -> str:
    """CMX 3600 reel names are up to 8 uppercase alphanumeric/underscore characters."""
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "", shot_id).upper()
    return (cleaned or "AX")[:8]


def _csv_safe_text(value: str) -> str:
    """Neutralize spreadsheet formula injection while keeping normal text intact."""
    s = str(value)
    if s and s[0] in _CSV_FORMULA_PREFIXES:
        return "'" + s
    return s


def _shot_editorial_rows(
    storyboard: Storyboard,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> list[dict[str, Any]]:
    """Build normalized, deterministic per-shot editorial metadata."""
    fps = storyboard.target_fps
    client = BFLClient(BFLConfig(mock_mode=True))
    seen_chars: set[str] = set()
    cursor_frames = 0
    rows: list[dict[str, Any]] = []

    for idx, shot in enumerate(storyboard.shots, start=1):
        dur_frames = max(1, round(shot.duration_sec * fps))
        rec_in_tc = frames_to_smpte_tc(cursor_frames, fps, start_hour=start_hour)
        rec_out_tc = frames_to_smpte_tc(cursor_frames + dur_frames, fps, start_hour=start_hour)
        src_in_tc = frames_to_smpte_tc(0, fps, start_hour=0)
        src_out_tc = frames_to_smpte_tc(dur_frames, fps, start_hour=0)

        has_ref = bool(shot.source_plate_path) or any(c in seen_chars for c in shot.character_refs)
        seen_chars.update(shot.character_refs)

        payload, _ = client.build_payload(shot, storyboard.characters)
        spec_hash = compute_spec_hash(shot.model, payload)
        cost_usd = planned_shot_cost_usd(shot, has_reference=has_ref)
        cost_micro = usd_to_micro_usd(cost_usd)

        clip_path = (
            str(artifact_paths[shot.shot_id])
            if artifact_paths and shot.shot_id in artifact_paths
            else f"frames/{shot.shot_id}.{'mp4' if shot.model.value == 'flux-3-video' else 'png'}"
        )
        clip_name = Path(clip_path).name

        anchor_hexes: list[str] = []
        for ref in shot.character_refs:
            char = storyboard.characters.get(ref)
            if char:
                for hx in char.anchor_hex_palette:
                    u = hx.upper()
                    if u not in anchor_hexes:
                        anchor_hexes.append(u)

        cont = (continuity_by_shot or {}).get(shot.shot_id, {})
        sig = cont.get("signal") if isinstance(cont.get("signal"), dict) else {}
        rows.append(
            {
                "event_num": idx,
                "shot_id": shot.shot_id,
                "scene_title": shot.scene_title,
                "reel": _sanitize_edl_reel(shot.shot_id),
                "clip_name": clip_name,
                "clip_path": clip_path,
                "start_frame": cursor_frames,
                "duration_frames": dur_frames,
                "duration_sec": round(shot.duration_sec, 3),
                "fps": fps,
                "src_in_tc": src_in_tc,
                "src_out_tc": src_out_tc,
                "rec_in_tc": rec_in_tc,
                "rec_out_tc": rec_out_tc,
                "model": shot.model.value,
                "seed": shot.seed,
                "resolution": f"{shot.width}x{shot.height}",
                "camera_rig": shot.camera_rig,
                "lighting_key": shot.lighting_key,
                "character_refs": list(shot.character_refs),
                "anchor_hex_palette": anchor_hexes,
                "has_continuity_ref": has_ref,
                "planned_cost_usd": cost_usd,
                "planned_cost_micro_usd": cost_micro,
                "spec_hash": spec_hash,
                "continuity_status": (
                    "PASS"
                    if cont.get("passed") is True
                    else ("DRIFT" if cont.get("passed") is False else "PLANNED")
                ),
                "worst_anchor_de2000": cont.get("worst_anchor_de2000"),
                "bt709_luma": sig.get("mean_luma"),
                "continuity_score": cont.get("continuity_score"),
                "repair_action": cont.get("repair_action", "ok"),
            }
        )
        cursor_frames += dur_frames

    return rows


def render_cmx3600_edl(
    storyboard: Storyboard,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> str:
    """Format a standards-compliant CMX 3600 Edit Decision List string."""
    rows = _shot_editorial_rows(
        storyboard,
        artifact_paths=artifact_paths,
        continuity_by_shot=continuity_by_shot,
        start_hour=start_hour,
    )
    lines = [
        f"TITLE: {_sanitize_edl_title(storyboard.project_title)}",
        "FCM: NON-DROP FRAME",
        "",
    ]
    for row in rows:
        ev = f"{row['event_num']:03d}"
        reel = f"{row['reel']:<8}"
        lines.append(
            f"{ev}  {reel} V     C        "
            f"{row['src_in_tc']} {row['src_out_tc']} {row['rec_in_tc']} {row['rec_out_tc']}"
        )
        lines.append(f"* FROM CLIP NAME: {row['clip_name']}")
        comment_parts = [
            f"SHOT={row['shot_id']}",
            f"MODEL={row['model']}",
            f"SEED={row['seed']}",
            f"SPEC={row['spec_hash'][:12]}",
            f"USD={row['planned_cost_usd']:.3f}",
            f"QC={row['continuity_status']}",
        ]
        if row["worst_anchor_de2000"] is not None:
            comment_parts.append(f"DE2000={float(row['worst_anchor_de2000']):.2f}")
        lines.append("* COMMENT: " + " | ".join(comment_parts))
        loc_color = "RED   " if row["continuity_status"] == "DRIFT" else "GREEN "
        lines.append(f"* LOC: {row['rec_in_tc']} {loc_color} {row['scene_title']} ({row['camera_rig']})")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_cmx3600_edl(
    storyboard: Storyboard,
    out_path: Path,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> Path:
    """Write a CMX 3600 .edl file to disk."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = render_cmx3600_edl(
        storyboard,
        artifact_paths=artifact_paths,
        continuity_by_shot=continuity_by_shot,
        start_hour=start_hour,
    )
    out_path.write_text(text, encoding="utf-8")
    return out_path


def build_otio_timeline(
    storyboard: Storyboard,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> dict[str, Any]:
    """Build an ASWF OpenTimelineIO (Timeline.1) JSON structure with FLUX provenance metadata."""
    fps = float(storyboard.target_fps)
    rows = _shot_editorial_rows(
        storyboard,
        artifact_paths=artifact_paths,
        continuity_by_shot=continuity_by_shot,
        start_hour=start_hour,
    )
    total_frames = sum(r["duration_frames"] for r in rows)
    total_micro_usd = sum(r["planned_cost_micro_usd"] for r in rows)

    video_clips: list[dict[str, Any]] = []
    for row in rows:
        video_clips.append(
            {
                "OTIO_SCHEMA": "Clip.2",
                "name": f"{row['shot_id']} - {row['scene_title']}",
                "source_range": {
                    "OTIO_SCHEMA": "TimeRange.1",
                    "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": fps, "value": 0.0},
                    "duration": {
                        "OTIO_SCHEMA": "RationalTime.1",
                        "rate": fps,
                        "value": float(row["duration_frames"]),
                    },
                },
                "media_references": {
                    "DEFAULT_MEDIA": {
                        "OTIO_SCHEMA": "ExternalReference.1",
                        "name": row["clip_name"],
                        "target_url": row["clip_path"],
                        "available_range": {
                            "OTIO_SCHEMA": "TimeRange.1",
                            "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": fps, "value": 0.0},
                            "duration": {
                                "OTIO_SCHEMA": "RationalTime.1",
                                "rate": fps,
                                "value": float(row["duration_frames"]),
                            },
                        },
                        "metadata": {},
                    }
                },
                "active_media_reference_key": "DEFAULT_MEDIA",
                "markers": [
                    {
                        "OTIO_SCHEMA": "Marker.2",
                        "name": f"FluxSpec {row['continuity_status']}",
                        "color": "GREEN" if row["continuity_status"] != "DRIFT" else "RED",
                        "marked_range": {
                            "OTIO_SCHEMA": "TimeRange.1",
                            "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": fps, "value": 0.0},
                            "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": fps, "value": 1.0},
                        },
                        "metadata": {
                            "spec_hash": row["spec_hash"],
                            "repair_action": row["repair_action"],
                        },
                    }
                ],
                "metadata": {
                    "fluxspec": {
                        "shot_id": row["shot_id"],
                        "model": row["model"],
                        "seed": row["seed"],
                        "resolution": row["resolution"],
                        "camera_rig": row["camera_rig"],
                        "lighting_key": row["lighting_key"],
                        "character_refs": row["character_refs"],
                        "anchor_hex_palette": row["anchor_hex_palette"],
                        "has_continuity_ref": row["has_continuity_ref"],
                        "planned_cost_usd": row["planned_cost_usd"],
                        "planned_cost_micro_usd": row["planned_cost_micro_usd"],
                        "spec_hash": row["spec_hash"],
                        "continuity_status": row["continuity_status"],
                        "worst_anchor_de2000": row["worst_anchor_de2000"],
                        "bt709_luma": row["bt709_luma"],
                        "continuity_score": row["continuity_score"],
                        "repair_action": row["repair_action"],
                    }
                },
            }
        )

    audio_track = {
        "OTIO_SCHEMA": "Track.1",
        "name": "A1 - EBU R128 Master Bed",
        "kind": "Audio",
        "children": [
            {
                "OTIO_SCHEMA": "Clip.2",
                "name": f"Stereo Master Bed ({storyboard.target_lufs:.1f} LUFS)",
                "source_range": {
                    "OTIO_SCHEMA": "TimeRange.1",
                    "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": fps, "value": 0.0},
                    "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": fps, "value": float(total_frames)},
                },
                "media_references": {
                    "DEFAULT_MEDIA": {
                        "OTIO_SCHEMA": "ExternalReference.1",
                        "name": "master_1080p24.mp4",
                        "target_url": "master_1080p24.mp4",
                        "metadata": {},
                    }
                },
                "active_media_reference_key": "DEFAULT_MEDIA",
                "metadata": {"ebu_r128_target_lufs": storyboard.target_lufs, "true_peak_dbtp": -1.5},
            }
        ],
        "metadata": {},
    }

    return redact_secrets(
        {
            "OTIO_SCHEMA": "Timeline.1",
            "name": storyboard.project_title,
            "global_start_time": {
                "OTIO_SCHEMA": "RationalTime.1",
                "rate": fps,
                "value": float(start_hour * 3600 * storyboard.target_fps),
            },
            "tracks": {
                "OTIO_SCHEMA": "Stack.1",
                "name": "tracks",
                "children": [
                    {
                        "OTIO_SCHEMA": "Track.1",
                        "name": "V1 - FLUX Sequence",
                        "kind": "Video",
                        "children": video_clips,
                        "metadata": {},
                    },
                    audio_track,
                ],
                "metadata": {},
            },
            "metadata": {
                "fluxspec": {
                    "track": storyboard.track.value,
                    "aspect_ratio": storyboard.aspect_ratio,
                    "target_fps": storyboard.target_fps,
                    "target_lufs": storyboard.target_lufs,
                    "shot_count": len(rows),
                    "total_frames": total_frames,
                    "total_duration_sec": storyboard.total_duration_sec,
                    "planned_total_usd": round(total_micro_usd / 1_000_000, 6),
                    "planned_total_micro_usd": total_micro_usd,
                }
            },
        }
    )


def export_otio_timeline(
    storyboard: Storyboard,
    out_path: Path,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> Path:
    """Write an OpenTimelineIO (.otio) file to disk."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = build_otio_timeline(
        storyboard,
        artifact_paths=artifact_paths,
        continuity_by_shot=continuity_by_shot,
        start_hour=start_hour,
    )
    out_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return out_path


def render_shot_sheet_csv(
    storyboard: Storyboard,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> str:
    """Render an RFC-4180 producer shot sheet CSV with formula-injection neutralization."""
    rows = _shot_editorial_rows(
        storyboard,
        artifact_paths=artifact_paths,
        continuity_by_shot=continuity_by_shot,
        start_hour=start_hour,
    )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(
        [
            "Event",
            "Shot ID",
            "Scene Title",
            "Start TC",
            "End TC",
            "Duration (s)",
            "Frames",
            "FLUX Model",
            "Seed",
            "Resolution",
            "Planned USD",
            "Spec Hash",
            "Camera Rig",
            "Lighting Key",
            "Characters",
            "Anchor Hex Palette",
            "Continuity Status",
            "Worst dE2000",
            "Repair Action",
            "Clip File",
        ]
    )
    for row in rows:
        de_str = "" if row["worst_anchor_de2000"] is None else f"{float(row['worst_anchor_de2000']):.2f}"
        writer.writerow(
            [
                f"{row['event_num']:03d}",
                _csv_safe_text(row["shot_id"]),
                _csv_safe_text(row["scene_title"]),
                row["rec_in_tc"],
                row["rec_out_tc"],
                f"{row['duration_sec']:.2f}",
                row["duration_frames"],
                row["model"],
                row["seed"],
                row["resolution"],
                f"{row['planned_cost_usd']:.3f}",
                row["spec_hash"][:16],
                _csv_safe_text(row["camera_rig"]),
                _csv_safe_text(row["lighting_key"]),
                _csv_safe_text("; ".join(row["character_refs"])),
                _csv_safe_text(" ".join(row["anchor_hex_palette"])),
                row["continuity_status"],
                de_str,
                row["repair_action"],
                _csv_safe_text(row["clip_name"]),
            ]
        )
    return buf.getvalue()


def export_shot_sheet_csv(
    storyboard: Storyboard,
    out_path: Path,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_by_shot: Optional[dict[str, dict[str, Any]]] = None,
    start_hour: int = 1,
) -> Path:
    """Write an RFC-4180 producer shot-sheet CSV file (CRLF line endings) to disk."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    csv_text = render_shot_sheet_csv(
        storyboard,
        artifact_paths=artifact_paths,
        continuity_by_shot=continuity_by_shot,
        start_hour=start_hour,
    )
    out_path.write_bytes(csv_text.encode("utf-8"))
    return out_path


def export_editorial_bundle(
    storyboard: Storyboard,
    out_dir: Path,
    *,
    artifact_paths: Optional[dict[str, Path]] = None,
    continuity_report: Optional[dict[str, Any]] = None,
    stem: Optional[str] = None,
    start_hour: int = 1,
) -> dict[str, Any]:
    """Export synchronized CMX 3600 EDL, OpenTimelineIO .otio, and Shot-Sheet CSV."""
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9_-]+", "_", (stem or storyboard.track.value).lower()).strip("_") or "sequence"
    cont_map: dict[str, dict[str, Any]] = {}
    if continuity_report and isinstance(continuity_report.get("shots"), list):
        for s in continuity_report["shots"]:
            if isinstance(s, dict) and "shot_id" in s:
                cont_map[str(s["shot_id"])] = s

    edl_path = export_cmx3600_edl(
        storyboard,
        out_dir / f"{slug}.edl",
        artifact_paths=artifact_paths,
        continuity_by_shot=cont_map,
        start_hour=start_hour,
    )
    otio_path = export_otio_timeline(
        storyboard,
        out_dir / f"{slug}.otio",
        artifact_paths=artifact_paths,
        continuity_by_shot=cont_map,
        start_hour=start_hour,
    )
    csv_path = export_shot_sheet_csv(
        storyboard,
        out_dir / f"{slug}_shot_sheet.csv",
        artifact_paths=artifact_paths,
        continuity_by_shot=cont_map,
        start_hour=start_hour,
    )
    return {
        "project_title": storyboard.project_title,
        "track": storyboard.track.value,
        "shot_count": len(storyboard.shots),
        "fps": storyboard.target_fps,
        "edl_path": str(edl_path),
        "otio_path": str(otio_path),
        "shot_sheet_csv_path": str(csv_path),
    }
