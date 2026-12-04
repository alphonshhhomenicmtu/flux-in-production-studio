"""Storyboard schema and validation for FLUX: In Production."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path
import re
from typing import Any


HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class FluxModel(str, Enum):
    """Supported Black Forest Labs FLUX API model endpoints (verified against api.bfl.ai/openapi.json)."""

    FLUX_PRO_1_1_ULTRA = "flux-pro-1.1-ultra"
    FLUX_KONTEXT_PRO = "flux-kontext-pro"
    FLUX_2_PRO = "flux-2-pro"
    FLUX_2_KLEIN_9B = "flux-2-klein-9b"
    FLUX_3_IMAGE = "flux-3-image"
    FLUX_3_IMAGE_KLEIN = "flux-3-image-klein"
    FLUX_3_VIDEO = "flux-3-video"


class TrackType(str, Enum):
    """Official Encode Club x BFL studio tracks."""

    BABELSBERG = "studio_babelsberg"
    RTL = "rtl_stortebeker"
    NURA = "nura_studios"


@dataclass(frozen=True)
class CharacterRef:
    """Character or world visual anchor used to enforce shot-to-shot continuity."""

    name: str
    description: str
    anchor_hex_palette: list[str] = field(default_factory=list)
    reference_image_path: str | None = None


@dataclass(frozen=True)
class ShotSpec:
    """Single shot specification in a multi-shot film storyboard."""

    shot_id: str
    scene_title: str
    prompt: str
    model: FluxModel = FluxModel.FLUX_2_PRO
    duration_sec: float = 4.0
    width: int = 1920
    height: int = 1080
    fps: int = 24
    seed: int = 42
    camera_rig: str = "35mm anamorphic, locked horizon"
    lighting_key: str = "natural overcast key"
    character_refs: list[str] = field(default_factory=list)
    source_plate_path: str | None = None


@dataclass(frozen=True)
class Storyboard:
    """Top-level multi-shot storyboard for a FLUX: In Production entry."""

    project_title: str
    track: TrackType
    aspect_ratio: str = "16:9"
    target_fps: int = 24
    target_lufs: float = -14.0
    characters: dict[str, CharacterRef] = field(default_factory=dict)
    shots: list[ShotSpec] = field(default_factory=list)

    @property
    def total_duration_sec(self) -> float:
        """Return total runtime across all shots in seconds."""
        return round(sum(s.duration_sec for s in self.shots), 3)


def _parse_character(name: str, raw: dict[str, Any]) -> CharacterRef:
    return CharacterRef(
        name=name,
        description=str(raw["description"]),
        anchor_hex_palette=[str(c) for c in raw.get("anchor_hex_palette", [])],
        reference_image_path=raw.get("reference_image_path"),
    )


def _parse_shot(raw: dict[str, Any]) -> ShotSpec:
    return ShotSpec(
        shot_id=str(raw["shot_id"]),
        scene_title=str(raw["scene_title"]),
        prompt=str(raw["prompt"]),
        model=FluxModel(raw.get("model", FluxModel.FLUX_2_PRO.value)),
        duration_sec=float(raw.get("duration_sec", 4.0)),
        width=int(raw.get("width", 1920)),
        height=int(raw.get("height", 1080)),
        fps=int(raw.get("fps", 24)),
        seed=int(raw.get("seed", 42)),
        camera_rig=str(raw.get("camera_rig", "35mm anamorphic, locked horizon")),
        lighting_key=str(raw.get("lighting_key", "natural overcast key")),
        character_refs=[str(c) for c in raw.get("character_refs", [])],
        source_plate_path=raw.get("source_plate_path"),
    )


def load_storyboard(path: Path) -> Storyboard:
    """Load a storyboard JSON file into a typed Storyboard instance."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    characters = {
        name: _parse_character(name, cfg)
        for name, cfg in data.get("characters", {}).items()
    }
    shots = [_parse_shot(item) for item in data.get("shots", [])]
    return Storyboard(
        project_title=str(data["project_title"]),
        track=TrackType(data["track"]),
        aspect_ratio=str(data.get("aspect_ratio", "16:9")),
        target_fps=int(data.get("target_fps", 24)),
        target_lufs=float(data.get("target_lufs", -14.0)),
        characters=characters,
        shots=shots,
    )


def validate_storyboard(sb: Storyboard) -> list[str]:
    """Validate storyboard constraints and return a list of error strings."""
    errors: list[str] = []
    if not sb.project_title.strip():
        errors.append("project_title must not be empty")
    if not sb.shots:
        errors.append("storyboard must contain at least one shot")
    if sb.target_fps != 24:
        errors.append(f"target_fps must be 24 for cinema assembly, got {sb.target_fps}")
    if sb.total_duration_sec > 120.0:
        errors.append(
            f"total_duration_sec ({sb.total_duration_sec}s) exceeds 120s studio brief limit"
        )

    for char_name, char in sb.characters.items():
        for hex_code in char.anchor_hex_palette:
            if not HEX_COLOR_RE.match(hex_code):
                errors.append(
                    f"character '{char_name}' has invalid hex color '{hex_code}'"
                )

    seen_ids: set[str] = set()
    for shot in sb.shots:
        if shot.shot_id in seen_ids:
            errors.append(f"duplicate shot_id '{shot.shot_id}'")
        seen_ids.add(shot.shot_id)
        if not shot.prompt.strip():
            errors.append(f"shot '{shot.shot_id}' prompt must not be empty")
        if shot.duration_sec <= 0:
            errors.append(f"shot '{shot.shot_id}' duration_sec must be > 0")
        if shot.width <= 0 or shot.height <= 0:
            errors.append(f"shot '{shot.shot_id}' dimensions must be positive")
        if shot.fps != sb.target_fps:
            errors.append(
                f"shot '{shot.shot_id}' fps ({shot.fps}) does not match target_fps ({sb.target_fps})"
            )
        for ref in shot.character_refs:
            if ref not in sb.characters:
                errors.append(
                    f"shot '{shot.shot_id}' references unknown character '{ref}'"
                )
    return errors
