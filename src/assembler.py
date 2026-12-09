"""1080p/24fps FFmpeg cinema assembler, -14 LUFS normalizer, and shot manifest exporter."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess

from src.bfl_client import GenerationResult
from src.consistency import PaletteDriftReport
from src.storyboard import Storyboard


@dataclass(frozen=True)
class AssemblyPlan:
    """Plan and outputs for final cinema master assembly."""

    output_mp4: Path
    manifest_json: Path
    ffmpeg_script: Path
    ffmpeg_command: list[str]
    total_duration_sec: float
    shot_count: int
    fps: int
    resolution: str
    target_lufs: float
    executed: bool


def build_ffmpeg_command(
    storyboard: Storyboard,
    frame_paths: list[Path],
    output_mp4: Path,
    audio_bed_path: Path | None = None,
) -> list[str]:
    """Construct an FFmpeg command for 1920x1080 @ 24fps H.264 with -14 LUFS audio."""
    if len(frame_paths) != len(storyboard.shots):
        raise ValueError("frame_paths length must match storyboard.shots length")

    cmd: list[str] = ["ffmpeg", "-y"]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    video_exts = {".mp4", ".mov", ".mkv", ".webm"}
    for idx, (shot, frame_path) in enumerate(zip(storyboard.shots, frame_paths)):
        if frame_path.suffix.lower() in video_exts:
            cmd.extend(
                [
                    "-stream_loop",
                    "-1",
                    "-t",
                    f"{shot.duration_sec:.3f}",
                    "-i",
                    str(frame_path),
                ]
            )
        else:
            cmd.extend(
                [
                    "-loop",
                    "1",
                    "-t",
                    f"{shot.duration_sec:.3f}",
                    "-framerate",
                    str(storyboard.target_fps),
                    "-i",
                    str(frame_path),
                ]
            )
        filter_parts.append(
            f"[{idx}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={storyboard.target_fps},"
            f"format=yuv420p,setpts=PTS-STARTPTS[v{idx}]"
        )
        concat_inputs.append(f"[v{idx}]")

    video_concat = f"{''.join(concat_inputs)}concat=n={len(frame_paths)}:v=1:a=0[vout]"
    filter_parts.append(video_concat)

    audio_idx = len(frame_paths)
    if audio_bed_path is not None:
        cmd.extend(["-i", str(audio_bed_path)])
    else:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-t",
                f"{storyboard.total_duration_sec:.3f}",
                "-i",
                "anoisesrc=color=pink:amplitude=0.05:sample_rate=48000",
            ]
        )

    lufs = storyboard.target_lufs
    filter_parts.append(
        f"[{audio_idx}:a]aformat=channel_layouts=stereo:sample_rates=48000,"
        f"loudnorm=I={lufs:.1f}:TP=-1.5:LRA=11,aresample=48000[aout]"
    )

    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(storyboard.target_fps),
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )
    return cmd


def export_shot_manifest(
    storyboard: Storyboard,
    gen_results: list[GenerationResult],
    consistency_reports: list[PaletteDriftReport],
    output_path: Path,
) -> Path:
    """Export reproducible shot manifest JSON for Encode Club / BFL workflow verification."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    gen_by_id = {r.shot_id: r for r in gen_results}
    rep_by_id = {r.shot_id: r for r in consistency_reports}

    shots_payload = []
    for shot in storyboard.shots:
        gen = gen_by_id.get(shot.shot_id)
        rep = rep_by_id.get(shot.shot_id)
        shots_payload.append(
            {
                "shot_id": shot.shot_id,
                "scene_title": shot.scene_title,
                "flux_model": shot.model.value,
                "seed": shot.seed,
                "duration_sec": shot.duration_sec,
                "resolution": f"{shot.width}x{shot.height}",
                "fps": shot.fps,
                "camera_rig": shot.camera_rig,
                "lighting_key": shot.lighting_key,
                "character_refs": shot.character_refs,
                "source_plate_path": shot.source_plate_path,
                "request_id": gen.request_id if gen else None,
                "mocked": gen.mocked if gen else None,
                "artifact_path": str(gen.artifact_path) if gen else None,
                "consistency": {
                    "passed": rep.passed if rep else None,
                    "dominant_hex": rep.dominant_hex if rep else None,
                    "max_palette_delta": rep.max_palette_delta if rep else None,
                    "warnings": rep.warnings if rep else [],
                },
            }
        )

    manifest = {
        "project_title": storyboard.project_title,
        "track": storyboard.track.value,
        "aspect_ratio": storyboard.aspect_ratio,
        "target_fps": storyboard.target_fps,
        "target_lufs": storyboard.target_lufs,
        "total_duration_sec": storyboard.total_duration_sec,
        "shot_count": len(storyboard.shots),
        "all_consistency_passed": all(r.passed for r in consistency_reports),
        "shots": shots_payload,
    }
    output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return output_path


def assemble_film(
    storyboard: Storyboard,
    gen_results: list[GenerationResult],
    consistency_reports: list[PaletteDriftReport],
    out_dir: Path,
    audio_bed_path: Path | None = None,
    dry_run: bool = True,
) -> AssemblyPlan:
    """Export shot manifest, write FFmpeg render script, and optionally render MP4."""
    out_dir.mkdir(parents=True, exist_ok=True)
    output_mp4 = out_dir / "master_1080p24.mp4"
    manifest_json = out_dir / "shot_manifest.json"
    ffmpeg_script = out_dir / "render_master.sh"

    export_shot_manifest(storyboard, gen_results, consistency_reports, manifest_json)

    frame_paths = [r.artifact_path for r in gen_results]
    cmd = build_ffmpeg_command(
        storyboard=storyboard,
        frame_paths=frame_paths,
        output_mp4=output_mp4,
        audio_bed_path=audio_bed_path,
    )
    script_body = "#!/usr/bin/env bash\nset -euo pipefail\n" + " ".join(
        f'"{arg}"' if " " in arg or ";" in arg else arg for arg in cmd
    ) + "\n"
    ffmpeg_script.write_text(script_body, encoding="utf-8")

    executed = False
    if not dry_run:
        if shutil.which("ffmpeg") is None:
            raise RuntimeError(
                "ffmpeg executable not found in PATH. Install ffmpeg or run with dry_run=True."
            )
        subprocess.run(cmd, check=True)
        executed = True

    return AssemblyPlan(
        output_mp4=output_mp4,
        manifest_json=manifest_json,
        ffmpeg_script=ffmpeg_script,
        ffmpeg_command=cmd,
        total_duration_sec=storyboard.total_duration_sec,
        shot_count=len(storyboard.shots),
        fps=storyboard.target_fps,
        resolution="1920x1080",
        target_lufs=storyboard.target_lufs,
        executed=executed,
    )
