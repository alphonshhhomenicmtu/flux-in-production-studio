"""Black Forest Labs (BFL) FLUX API client with async polling, reference chaining, credit-cap ledger, and offline mock mode."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import struct
import time
from typing import Any, Callable
from urllib import error as urlerror
from urllib import request as urlrequest
import zlib

from src.storyboard import CharacterRef, FluxModel, ShotSpec


MODEL_COST_USD: dict[str, float] = {
    FluxModel.FLUX_PRO_1_1_ULTRA.value: 0.06,
    FluxModel.FLUX_KONTEXT_PRO.value: 0.04,
    FluxModel.FLUX_2_PRO.value: 0.05,
    FluxModel.FLUX_3_VIDEO.value: 0.50,
}


def _latest_rows(entries: list[dict[str, Any]], *, skip_mock: bool = False) -> list[dict[str, Any]]:
    """Keep the latest row for each request id."""
    latest: dict[str, dict[str, Any]] = {}
    anonymous: list[dict[str, Any]] = []
    for entry in entries:
        request_id = str(entry.get("request_id", ""))
        if skip_mock and (entry.get("mocked") or request_id.startswith("mock-")):
            continue
        if not request_id:
            anonymous.append(entry)
            continue
        latest[request_id] = entry
    return anonymous + list(latest.values())


def estimate_shot_cost_usd(model: FluxModel | str) -> float:
    """Return estimated USD cost for a single BFL FLUX API generation call."""
    key = model.value if isinstance(model, FluxModel) else str(model)
    return MODEL_COST_USD.get(key, 0.05)


class CreditCapExceededError(RuntimeError):
    """Raised when a BFL generation call would exceed the configured USD credit cap."""


@dataclass
class CreditCapLedger:
    """Append-only JSONL cost ledger enforcing a hard USD budget cap."""

    ledger_path: Path
    max_usd: float = 250.0
    _entries: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.max_usd < 0:
            raise ValueError(f"max_usd must be >= 0, got {self.max_usd}")
        if self.ledger_path.exists():
            for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped:
                    self._entries.append(json.loads(stripped))

    @property
    def entries(self) -> list[dict[str, Any]]:
        """Return a shallow copy of recorded ledger entries."""
        return list(self._entries)

    @property
    def total_spent_usd(self) -> float:
        """Return cumulative recorded spend in USD.

        A Pending row and the later Ready row share one request id. The latest
        row is the spend for that id so a resume does not count the job twice.
        """
        return round(sum(float(e.get("estimated_cost_usd", 0.0)) for e in _latest_rows(self._entries)), 6)

    @property
    def remaining_usd(self) -> float:
        """Return remaining budget in USD."""
        return round(max(0.0, self.max_usd - self.total_spent_usd), 6)

    def can_afford(self, estimated_cost_usd: float) -> bool:
        """Return True if adding estimated_cost_usd stays within max_usd."""
        return (self.total_spent_usd + estimated_cost_usd) <= (self.max_usd + 1e-9)

    def assert_within_budget(self, shot_id: str, model: str, estimated_cost_usd: float) -> None:
        """Raise CreditCapExceededError if the planned call would exceed max_usd."""
        if not self.can_afford(estimated_cost_usd):
            projected = round(self.total_spent_usd + estimated_cost_usd, 4)
            raise CreditCapExceededError(
                f"Credit cap exceeded for shot '{shot_id}' ({model}): "
                f"spent=${self.total_spent_usd:.4f} + call=${estimated_cost_usd:.4f} = "
                f"${projected:.4f} > max_usd=${self.max_usd:.4f}"
            )

    def record(
        self,
        shot_id: str,
        model: str,
        request_id: str,
        seed: int,
        estimated_cost_usd: float,
        mocked: bool,
        status: str = "Ready",
        polling_url: str | None = None,
    ) -> dict[str, Any]:
        """Append a generation cost entry to the JSONL ledger."""
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        request_key = str(request_id)
        prior_cost = 0.0
        for previous in reversed(self._entries):
            if str(previous.get("request_id", "")) == request_key:
                prior_cost = float(previous.get("estimated_cost_usd", 0.0))
                break
        cumulative = round(self.total_spent_usd - prior_cost + float(estimated_cost_usd), 6)
        entry = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "shot_id": shot_id,
            "model": model,
            "request_id": request_id,
            "seed": seed,
            "estimated_cost_usd": round(estimated_cost_usd, 6),
            "cumulative_usd": cumulative,
            "max_usd": self.max_usd,
            "mocked": mocked,
            "status": status,
        }
        if polling_url:
            entry["polling_url"] = polling_url
        self._entries.append(entry)
        with self.ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        return entry


@dataclass(frozen=True)
class BFLConfig:
    """Configuration for the BFL FLUX API client."""

    api_key_env: str = "BFL_API_KEY"
    base_url: str = "https://api.bfl.ai"
    poll_interval_sec: float = 2.0
    max_poll_interval_sec: float = 16.0
    backoff_factor: float = 1.5
    timeout_sec: float = 180.0
    max_retries: int = 3
    mock_mode: bool = False
    charge_mock_budget: bool = False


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
    estimated_cost_usd: float = 0.0
    reference_chained_from: str | None = None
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
    """Client for Black Forest Labs FLUX API with $0 deterministic offline mock and credit cap."""

    def __init__(
        self,
        config: BFLConfig | None = None,
        ledger: CreditCapLedger | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.config = config or BFLConfig()
        self.ledger = ledger
        self._sleep = sleep_fn or time.sleep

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

    def _resolve_reference_image(
        self,
        shot: ShotSpec,
        characters: dict[str, CharacterRef] | None = None,
        previous_frames: dict[str, Path] | None = None,
    ) -> tuple[Path | None, str | None]:
        """Resolve a local reference image for character/style chaining."""
        if characters:
            for ref_name in shot.character_refs:
                char = characters.get(ref_name)
                if char and char.reference_image_path:
                    ref_path = Path(char.reference_image_path)
                    if ref_path.exists() and ref_path.is_file():
                        return ref_path, f"character:{ref_name}"
        if previous_frames:
            for ref_name in shot.character_refs:
                if ref_name in previous_frames and previous_frames[ref_name].exists():
                    return previous_frames[ref_name], f"chained:{ref_name}"
        if shot.source_plate_path:
            plate = Path(shot.source_plate_path)
            if plate.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and plate.exists():
                return plate, f"plate:{plate.name}"
        return None, None

    def build_payload(
        self,
        shot: ShotSpec,
        characters: dict[str, CharacterRef] | None = None,
        previous_frames: dict[str, Path] | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        """Build BFL REST payload with seed locking and optional Kontext/Pro reference chaining."""
        anchor_notes: list[str] = []
        if characters:
            for ref_name in shot.character_refs:
                char = characters.get(ref_name)
                if char:
                    palette = ", ".join(char.anchor_hex_palette)
                    anchor_notes.append(f"{char.name}: {char.description} [{palette}]")

        prompt_parts = [
            shot.prompt,
            f"Camera: {shot.camera_rig}",
            f"Lighting: {shot.lighting_key}",
        ]
        if anchor_notes:
            prompt_parts.append("Continuity anchors: " + "; ".join(anchor_notes))

        payload: dict[str, Any] = {
            "prompt": ". ".join(prompt_parts) + ".",
            "width": shot.width,
            "height": shot.height,
            "seed": shot.seed,
            "safety_tolerance": 2,
        }

        ref_path, ref_label = self._resolve_reference_image(
            shot, characters=characters, previous_frames=previous_frames
        )
        if ref_path is not None and shot.model in {
            FluxModel.FLUX_KONTEXT_PRO,
            FluxModel.FLUX_2_PRO,
            FluxModel.FLUX_PRO_1_1_ULTRA,
        }:
            encoded = base64.b64encode(ref_path.read_bytes()).decode("ascii")
            payload["input_image"] = encoded

        return payload, ref_label

    def generate_shot(
        self,
        shot: ShotSpec,
        out_dir: Path,
        characters: dict[str, CharacterRef] | None = None,
        previous_frames: dict[str, Path] | None = None,
    ) -> GenerationResult:
        """Generate a keyframe (or mock frame) for the given ShotSpec."""
        out_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = out_dir / f"{shot.shot_id}.png"

        estimated_cost = (
            estimate_shot_cost_usd(shot.model)
            if (not self.config.mock_mode or self.config.charge_mock_budget)
            else 0.0
        )
        if self.ledger is not None:
            self.ledger.assert_within_budget(shot.shot_id, shot.model.value, estimated_cost)

        payload, ref_label = self.build_payload(
            shot, characters=characters, previous_frames=previous_frames
        )

        if self.config.mock_mode:
            rgb = self._mock_rgb_for_shot(shot, characters=characters)
            write_solid_png(artifact_path, shot.width, shot.height, rgb)
            req_id = hashlib.sha256(
                f"mock:{shot.shot_id}:{shot.seed}:{shot.model.value}:{ref_label or ''}".encode(
                    "utf-8"
                )
            ).hexdigest()[:16]
            request_id = f"mock-{req_id}"
            if self.ledger is not None:
                self.ledger.record(
                    shot_id=shot.shot_id,
                    model=shot.model.value,
                    request_id=request_id,
                    seed=shot.seed,
                    estimated_cost_usd=estimated_cost,
                    mocked=True,
                    status="Ready",
                )
            return GenerationResult(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=request_id,
                status="Ready",
                artifact_path=artifact_path,
                width=shot.width,
                height=shot.height,
                seed=shot.seed,
                mocked=True,
                estimated_cost_usd=estimated_cost,
                reference_chained_from=ref_label,
                metadata={
                    "camera_rig": shot.camera_rig,
                    "lighting_key": shot.lighting_key,
                    "mock_rgb": list(rgb),
                    "reference_chained_from": ref_label,
                },
            )

        result = self._generate_live(
            shot=shot,
            artifact_path=artifact_path,
            payload=payload,
            estimated_cost_usd=estimated_cost,
            reference_chained_from=ref_label,
        )
        if self.ledger is not None:
            self.ledger.record(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=result.request_id,
                seed=shot.seed,
                estimated_cost_usd=estimated_cost,
                mocked=False,
                status=result.status,
            )
        return result

    def _request_json_with_retry(self, req: urlrequest.Request, timeout: float = 30.0) -> dict[str, Any]:
        last_err: Exception | None = None
        delay = max(0.05, self.config.poll_interval_sec)
        for attempt in range(max(1, self.config.max_retries)):
            try:
                with urlrequest.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except (urlerror.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_err = exc
                if attempt + 1 >= self.config.max_retries:
                    break
                self._sleep(delay)
                delay = min(self.config.max_poll_interval_sec, delay * self.config.backoff_factor)
        raise RuntimeError(f"BFL API request failed after retries: {last_err}") from last_err

    def _generate_live(
        self,
        shot: ShotSpec,
        artifact_path: Path,
        payload: dict[str, Any],
        estimated_cost_usd: float,
        reference_chained_from: str | None,
    ) -> GenerationResult:
        api_key = self._resolve_api_key()
        endpoint = f"{self.config.base_url.rstrip('/')}/v1/{shot.model.value}"
        headers = {
            "x-key": api_key,
            "Content-Type": "application/json",
        }
        submit_req = urlrequest.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        submit_data = self._request_json_with_retry(submit_req, timeout=30.0)

        polling_url = submit_data.get("polling_url")
        request_id = str(submit_data.get("id", "unknown"))
        if not polling_url:
            raise RuntimeError(f"BFL API did not return polling_url for {shot.shot_id}")
        # The provider has accepted the job. Persist the id before download so a
        # crash here can poll this request instead of posting a second one.
        if self.ledger is not None:
            self.ledger.record(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=request_id,
                seed=shot.seed,
                estimated_cost_usd=estimated_cost_usd,
                mocked=False,
                status="Pending",
                polling_url=str(polling_url),
            )
        return self.poll_accepted_job(
            shot=shot,
            artifact_path=artifact_path,
            request_id=request_id,
            polling_url=str(polling_url),
            estimated_cost_usd=estimated_cost_usd,
            reference_chained_from=reference_chained_from,
            record_ready=False,
        )

    def poll_accepted_job(
        self,
        shot: ShotSpec,
        artifact_path: Path,
        request_id: str,
        polling_url: str,
        estimated_cost_usd: float,
        reference_chained_from: str | None = None,
        *,
        record_ready: bool = True,
    ) -> GenerationResult:
        """Poll an already accepted job and download its sample. Does not POST."""
        api_key = self._resolve_api_key()
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.config.timeout_sec
        poll_delay = max(0.01, self.config.poll_interval_sec)
        polls = 0
        while time.monotonic() < deadline:
            polls += 1
            poll_req = urlrequest.Request(polling_url, headers={"x-key": api_key})
            result = self._request_json_with_retry(poll_req, timeout=30.0)
            status = str(result.get("status", "Pending"))
            if status == "Ready":
                sample_url = result["result"]["sample"]
                with urlrequest.urlopen(sample_url, timeout=60) as img_resp:
                    artifact_path.write_bytes(img_resp.read())
                generated = GenerationResult(
                    shot_id=shot.shot_id,
                    model=shot.model.value,
                    request_id=request_id,
                    status="Ready",
                    artifact_path=artifact_path,
                    width=shot.width,
                    height=shot.height,
                    seed=shot.seed,
                    mocked=False,
                    estimated_cost_usd=estimated_cost_usd,
                    reference_chained_from=reference_chained_from,
                    metadata={
                        "sample_url": sample_url,
                        "polls": polls,
                        "reference_chained_from": reference_chained_from,
                        "resumed_pending": record_ready,
                    },
                )
                if record_ready and self.ledger is not None:
                    self.ledger.record(
                        shot_id=shot.shot_id,
                        model=shot.model.value,
                        request_id=request_id,
                        seed=shot.seed,
                        estimated_cost_usd=estimated_cost_usd,
                        mocked=False,
                        status="Ready",
                        polling_url=polling_url,
                    )
                return generated
            if status in {"Error", "Failed"}:
                raise RuntimeError(f"BFL generation failed for {shot.shot_id}: {result}")
            self._sleep(poll_delay)
            poll_delay = min(
                self.config.max_poll_interval_sec,
                poll_delay * self.config.backoff_factor,
            )

        raise TimeoutError(
            f"Timed out waiting for BFL generation of shot '{shot.shot_id}'"
        )
