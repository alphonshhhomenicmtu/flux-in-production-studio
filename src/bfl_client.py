"""Black Forest Labs (BFL) FLUX API client with deterministic offline mock mode."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import struct
import time
from typing import Any
from urllib import request as urlrequest
import zlib

from src.storyboard import CharacterRef, ShotSpec


@dataclass(frozen=True)
class BFLConfig:
    """Configuration for the BFL FLUX API client."""

    api_key_env: str = "BFL_API_KEY"
    base_url: str = "https://api.bfl.ai"
    poll_interval_sec: float = 2.0
    timeout_sec: float = 180.0
    mock_mode: bool = False


@dataclass(frozen=True)
class GenerationResult:
    """Output artifact and metadata from a single FLUX generation call."""

    shot_id: str
    model: str
    request_id: str
    status: str
    artifact_path: Path
    width: int
    height: int
    seed: int
    mocked: bool
    metadata: dict[str, Any] = field(default_factory=dict)


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (
        int(cleaned[0:2], 16),
        int(cleaned[2:4], 16),
        int(cleaned[4:6], 16),
    )


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    return (
        struct.pack(">I", len(data))
        + chunk
        + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
    )


def write_solid_png(
    path: Path,
    width: int,
    height: int,
    rgb: tuple[int, int, int],
) -> Path:
    """Write a valid 24-bit RGB PNG image using pure Python stdlib."""
    path.parent.mkdir(parents=True, exist_ok=True)
    r, g, b = rgb
    row = bytes([0]) + bytes([r, g, b]) * width
    raw_data = row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw_data, level=6))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png_bytes)
    return path


class BFLClient:
    """Client for Black Forest Labs FLUX API with $0 deterministic offline mock."""

    def __init__(self, config: BFLConfig | None = None) -> None:
        self.config = config or BFLConfig()

    def _resolve_api_key(self) -> str:
        api_key = os.environ.get(self.config.api_key_env, "").strip()
        if not api_key:
            raise RuntimeError(
                f"Missing BFL API key in environment variable '{self.config.api_key_env}'. "
                "Enable mock_mode=True for offline $0 runs."
            )
        return api_key

    def _mock_rgb_for_shot(
        self,
        shot: ShotSpec,
        characters: dict[str, CharacterRef] | None = None,
    ) -> tuple[int, int, int]:
        if characters and shot.character_refs:
            first_char = characters.get(shot.character_refs[0])
            if first_char and first_char.anchor_hex_palette:
                base_r, base_g, base_b = _hex_to_rgb(first_char.anchor_hex_palette[0])
                digest = hashlib.sha256(
                    f"{shot.shot_id}:{shot.seed}".encode("utf-8")
                ).digest()
                # Small deterministic jitter (<= 10) around anchor palette
                return (
                    max(0, min(255, base_r + (digest[0] % 11) - 5)),
                    max(0, min(255, base_g + (digest[1] % 11) - 5)),
                    max(0, min(255, base_b + (digest[2] % 11) - 5)),
                )
        digest = hashlib.sha256(
            f"{shot.shot_id}:{shot.prompt}:{shot.seed}".encode("utf-8")
        ).digest()
        return (digest[0], digest[1], digest[2])

    def generate_shot(
        self,
        shot: ShotSpec,
        out_dir: Path,
        characters: dict[str, CharacterRef] | None = None,
    ) -> GenerationResult:
        """Generate a keyframe (or mock frame) for the given ShotSpec."""
        out_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = out_dir / f"{shot.shot_id}.png"

        if self.config.mock_mode:
            rgb = self._mock_rgb_for_shot(shot, characters=characters)
            write_solid_png(artifact_path, shot.width, shot.height, rgb)
            req_id = hashlib.sha256(
                f"mock:{shot.shot_id}:{shot.seed}:{shot.model.value}".encode("utf-8")
            ).hexdigest()[:16]
            return GenerationResult(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=f"mock-{req_id}",
                status="Ready",
                artifact_path=artifact_path,
                width=shot.width,
                height=shot.height,
                seed=shot.seed,
                mocked=True,
                metadata={
                    "camera_rig": shot.camera_rig,
                    "lighting_key": shot.lighting_key,
                    "mock_rgb": list(rgb),
                },
            )

        return self._generate_live(shot, artifact_path)

    def _generate_live(self, shot: ShotSpec, artifact_path: Path) -> GenerationResult:
        api_key = self._resolve_api_key()
        endpoint = f"{self.config.base_url.rstrip('/')}/v1/{shot.model.value}"
        payload: dict[str, Any] = {
            "prompt": f"{shot.prompt}. Camera: {shot.camera_rig}. Lighting: {shot.lighting_key}.",
            "width": shot.width,
            "height": shot.height,
            "seed": shot.seed,
            "safety_tolerance": 2,
        }
        headers = {
            "x-key": api_key,
            "Content-Type": "application/json",
        }
        req = urlrequest.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urlrequest.urlopen(req, timeout=30) as resp:
            submit_data = json.loads(resp.read().decode("utf-8"))

        polling_url = submit_data.get("polling_url")
        request_id = str(submit_data.get("id", "unknown"))
        if not polling_url:
            raise RuntimeError(f"BFL API did not return polling_url for {shot.shot_id}")

        deadline = time.monotonic() + self.config.timeout_sec
        while time.monotonic() < deadline:
            poll_req = urlrequest.Request(polling_url, headers={"x-key": api_key})
            with urlrequest.urlopen(poll_req, timeout=30) as poll_resp:
                result = json.loads(poll_resp.read().decode("utf-8"))
            status = str(result.get("status", "Pending"))
            if status == "Ready":
                sample_url = result["result"]["sample"]
                with urlrequest.urlopen(sample_url, timeout=60) as img_resp:
                    artifact_path.write_bytes(img_resp.read())
                return GenerationResult(
                    shot_id=shot.shot_id,
                    model=shot.model.value,
                    request_id=request_id,
                    status="Ready",
                    artifact_path=artifact_path,
                    width=shot.width,
                    height=shot.height,
                    seed=shot.seed,
                    mocked=False,
                    metadata={"sample_url": sample_url},
                )
            if status in {"Error", "Failed"}:
                raise RuntimeError(f"BFL generation failed for {shot.shot_id}: {result}")
            time.sleep(self.config.poll_interval_sec)

        raise TimeoutError(
            f"Timed out waiting for BFL generation of shot '{shot.shot_id}'"
        )
