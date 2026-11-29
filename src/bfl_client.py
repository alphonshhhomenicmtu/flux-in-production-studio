"""Black Forest Labs (BFL) FLUX API client with async polling, reference chaining, credit-cap ledger, and offline mock mode."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import time
from typing import Any, Callable, Optional
from urllib import error as urlerror
from urllib import request as urlrequest
import zlib

from src.storyboard import CharacterRef, FluxModel, ShotSpec


# Flat per-call estimates. VERIFY against docs.bfl.ai pricing before a billed run.
MODEL_COST_USD: dict[str, float] = {
    FluxModel.FLUX_PRO_1_1_ULTRA.value: 0.06,
    FluxModel.FLUX_KONTEXT_PRO.value: 0.04,
    FluxModel.FLUX_2_PRO.value: 0.05,
    FluxModel.FLUX_3_VIDEO.value: 0.50,
}

# FLUX.2 [pro] is billed per megapixel, and reference images add to the bill.
# These rates are a conservative (high) estimate. VERIFY on docs.bfl.ai.
FLUX2_FIRST_MP_USD = 0.03
FLUX2_EXTRA_MP_USD = 0.015

# Statuses that mean "still working". Anything else that is not Ready is terminal,
# including "Request Moderated", "Content Moderated", "Task not found" and "Error".
IN_PROGRESS_STATUSES = frozenset({"Pending", "Queued", "Processing"})

# Models that send their output as a still image and accept output_format.
STILL_MODELS = frozenset(
    {FluxModel.FLUX_2_PRO, FluxModel.FLUX_KONTEXT_PRO, FluxModel.FLUX_PRO_1_1_ULTRA}
)

# FLUX.2 width and height must be multiples of 16 (1080 is not).
FLUX2_DIMENSION_MULTIPLE = 16


class BFLAPIError(RuntimeError):
    """The BFL API answered with an HTTP error. The body is kept, with the key redacted."""

    def __init__(self, message: str, status_code: Optional[int] = None, body: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class BFLSubmitUncertainError(RuntimeError):
    """The submit POST got no usable answer. The job may be accepted and billed."""


class BFLTerminalStatusError(RuntimeError):
    """Polling returned a terminal non-Ready status (moderated, not found, error)."""

    def __init__(self, message: str, status: str) -> None:
        super().__init__(message)
        self.status = status


class SampleDownloadError(RuntimeError):
    """The job is Ready but the signed sample URL could not be downloaded."""


def sniff_media_extension(data: bytes) -> Optional[str]:
    """Return the real file extension for a downloaded sample, from its magic bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return ".mp4"
    return None


def round_up_to_multiple(value: int, multiple: int = FLUX2_DIMENSION_MULTIPLE) -> int:
    """Round a pixel dimension up to the next multiple (1080 -> 1088)."""
    if value <= 0:
        raise ValueError(f"dimension must be positive, got {value}")
    return int(math.ceil(value / multiple) * multiple)


def aspect_ratio_string(width: int, height: int) -> str:
    """Reduce width x height to the "W:H" string Kontext and Ultra expect."""
    divisor = math.gcd(int(width), int(height)) or 1
    return f"{int(width) // divisor}:{int(height) // divisor}"


def requested_dimensions(shot: ShotSpec) -> tuple[int, int]:
    """Pixel size actually sent to BFL for a shot (FLUX.2 rounds to multiples of 16)."""
    if shot.model == FluxModel.FLUX_2_PRO:
        return round_up_to_multiple(shot.width), round_up_to_multiple(shot.height)
    return shot.width, shot.height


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


def estimate_shot_cost_usd(
    model: FluxModel | str,
    width: Optional[int] = None,
    height: Optional[int] = None,
    reference_count: int = 0,
) -> float:
    """Return estimated USD cost for a single BFL FLUX API generation call.

    Without dimensions this is the flat table. With dimensions, FLUX.2 [pro] is
    priced per started output megapixel plus the same rate per reference image,
    each reference assumed to be the size of the output (the chained anchor is).
    """
    key = model.value if isinstance(model, FluxModel) else str(model)
    if key == FluxModel.FLUX_2_PRO.value and width and height:
        megapixels = max(1, math.ceil(width * height / 1_000_000))
        cost = FLUX2_FIRST_MP_USD + FLUX2_EXTRA_MP_USD * (megapixels - 1)
        cost += FLUX2_EXTRA_MP_USD * megapixels * max(0, int(reference_count))
        return round(cost, 6)
    return MODEL_COST_USD.get(key, 0.05)


def planned_shot_cost_usd(shot: ShotSpec, has_reference: bool) -> float:
    """Cost estimate the client books for one shot, from the payload it will send."""
    width, height = requested_dimensions(shot)
    return estimate_shot_cost_usd(
        shot.model, width, height, reference_count=1 if has_reference else 0
    )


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
        **extra: Any,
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
        for key, value in extra.items():
            if value is not None and key not in entry:
                entry[key] = value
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


def build_model_payload(
    shot: ShotSpec,
    *,
    prompt: str,
    reference_b64: Optional[str] = None,
    output_format: str = "png",
) -> dict[str, Any]:
    """Build the request body for one model. Each endpoint has its own schema.

    - flux-2-pro: width/height in multiples of 16, reference as input_image.
    - flux-kontext-pro: aspect_ratio (no width/height), reference as input_image.
    - flux-pro-1.1-ultra: aspect_ratio + raw, reference as image_prompt.
    - flux-3-video: aspect_ratio + duration, anchor as input_image (VERIFY name and schema).

    Still models ask for PNG explicitly, because BFL's default output is JPEG.
    """
    base: dict[str, Any] = {"prompt": prompt, "seed": shot.seed, "safety_tolerance": 2}
    aspect = aspect_ratio_string(shot.width, shot.height)
    if shot.model == FluxModel.FLUX_2_PRO:
        width, height = requested_dimensions(shot)
        payload = {**base, "width": width, "height": height, "output_format": output_format}
        if reference_b64:
            payload["input_image"] = reference_b64
        return payload
    if shot.model == FluxModel.FLUX_KONTEXT_PRO:
        payload = {
            **base,
            "aspect_ratio": aspect,
            "output_format": output_format,
            "prompt_upsampling": False,
        }
        if reference_b64:
            payload["input_image"] = reference_b64
        return payload
    if shot.model == FluxModel.FLUX_PRO_1_1_ULTRA:
        payload = {**base, "aspect_ratio": aspect, "raw": False, "output_format": output_format}
        if reference_b64:
            payload["image_prompt"] = reference_b64
            payload["image_prompt_strength"] = 0.35
        return payload
    if shot.model == FluxModel.FLUX_3_VIDEO:
        payload = {**base, "aspect_ratio": aspect, "duration": shot.duration_sec}
        if reference_b64:
            payload["input_image"] = reference_b64
        return payload
    raise ValueError(f"No payload schema for model {shot.model!r}")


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

        ref_path, ref_label = self._resolve_reference_image(
            shot, characters=characters, previous_frames=previous_frames
        )
        reference_b64 = (
            base64.b64encode(ref_path.read_bytes()).decode("ascii")
            if ref_path is not None
            else None
        )
        payload = build_model_payload(
            shot, prompt=". ".join(prompt_parts) + ".", reference_b64=reference_b64
        )
        return payload, (ref_label if reference_b64 is not None else None)


    def generate_shot(
        self,
        shot: ShotSpec,
        out_dir: Path,
        characters: dict[str, CharacterRef] | None = None,
        previous_frames: dict[str, Path] | None = None,
    ) -> GenerationResult:
        """Generate a keyframe (or mock frame) for the given ShotSpec.

        The live path saves the sample under its real extension (.png, .jpg,
        .webp or .mp4), so the returned artifact_path may not end in .png.
        """
        out_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = out_dir / f"{shot.shot_id}.png"

        payload, ref_label = self.build_payload(
            shot, characters=characters, previous_frames=previous_frames
        )
        estimated_cost = (
            planned_shot_cost_usd(shot, has_reference=ref_label is not None)
            if (not self.config.mock_mode or self.config.charge_mock_budget)
            else 0.0
        )
        if self.ledger is not None:
            self.ledger.assert_within_budget(shot.shot_id, shot.model.value, estimated_cost)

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
                provider_cost=result.metadata.get("provider_cost"),
            )
        return result

    # ------------------------------------------------------------------ HTTP

    def _redact(self, text: str) -> str:
        secret = os.environ.get(self.config.api_key_env, "").strip()
        if len(secret) >= 6:
            text = text.replace(secret, "[redacted]")
        return text

    def _http_error_body(self, exc: urlerror.HTTPError) -> str:
        try:
            raw = exc.read() or b""
        except Exception:  # noqa: BLE001 - a broken error body must not hide the status
            raw = b""
        return self._redact(raw.decode("utf-8", errors="replace"))[:2000]

    def _retry_after_sec(self, exc: urlerror.HTTPError, fallback: float) -> float:
        header = None
        if exc.headers is not None:
            header = exc.headers.get("Retry-After")
        try:
            value = float(header) if header is not None else fallback
        except (TypeError, ValueError):
            value = fallback
        return max(0.0, min(value, self.config.max_poll_interval_sec * 4))

    def _request_json_with_retry(self, req: urlrequest.Request, timeout: float = 30.0) -> dict[str, Any]:
        """GET with retries. Safe to repeat because it never creates a job.

        4xx other than 429 is final and raised with the response body. 429 honours
        Retry-After. 5xx, network errors and bad JSON are retried with backoff.
        """
        last_err: Exception | None = None
        delay = max(0.05, self.config.poll_interval_sec)
        attempts = max(1, self.config.max_retries)
        for attempt in range(attempts):
            wait = delay
            try:
                with urlrequest.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urlerror.HTTPError as exc:
                body = self._http_error_body(exc)
                if 400 <= exc.code < 500 and exc.code != 429:
                    raise BFLAPIError(
                        f"BFL API returned HTTP {exc.code} for {req.full_url}: {body}",
                        status_code=exc.code,
                        body=body,
                    ) from None
                if exc.code == 429:
                    wait = self._retry_after_sec(exc, delay)
                last_err = BFLAPIError(f"HTTP {exc.code}: {body}", status_code=exc.code, body=body)
            except (urlerror.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                last_err = exc
            if attempt + 1 >= attempts:
                break
            self._sleep(wait)
            delay = min(self.config.max_poll_interval_sec, delay * self.config.backoff_factor)
        raise RuntimeError(f"BFL API request failed after retries: {last_err}") from last_err

    def _submit_once(self, req: urlrequest.Request, shot_id: str) -> dict[str, Any]:
        """POST a generation job exactly once.

        A POST that times out may already be accepted and billed, so it is never
        repeated. The only retry is HTTP 429, where BFL has refused the job.
        """
        attempts = max(1, self.config.max_retries)
        delay = max(0.05, self.config.poll_interval_sec)
        for attempt in range(attempts):
            try:
                with urlrequest.urlopen(req, timeout=30.0) as resp:
                    raw = resp.read()
            except urlerror.HTTPError as exc:
                body = self._http_error_body(exc)
                if exc.code == 429 and attempt + 1 < attempts:
                    self._sleep(self._retry_after_sec(exc, delay))
                    delay = min(self.config.max_poll_interval_sec, delay * self.config.backoff_factor)
                    continue
                hint = " (out of credits)" if exc.code == 402 else ""
                raise BFLAPIError(
                    f"BFL submit for shot '{shot_id}' was rejected with HTTP {exc.code}{hint}: {body}",
                    status_code=exc.code,
                    body=body,
                ) from None
            except (urlerror.URLError, TimeoutError, OSError) as exc:
                raise BFLSubmitUncertainError(
                    f"BFL submit for shot '{shot_id}' got no response ({self._redact(str(exc))}). "
                    "The job may already be accepted and billed. Check the BFL dashboard before "
                    "rerunning. This client will not POST it again on its own."
                ) from None
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise BFLSubmitUncertainError(
                    f"BFL submit for shot '{shot_id}' returned a body that is not JSON. "
                    "The job may already be accepted and billed. Check the BFL dashboard."
                ) from None
        raise BFLAPIError(f"BFL submit for shot '{shot_id}' stayed rate-limited (HTTP 429)", 429)

    def _download_sample(self, sample_url: str, shot_id: str) -> bytes:
        """Fetch the signed sample with 2 retries. 403/404/410 means it expired."""
        attempts = 3
        delay = max(0.05, self.config.poll_interval_sec)
        last_err: Exception | None = None
        for attempt in range(attempts):
            try:
                with urlrequest.urlopen(sample_url, timeout=60) as img_resp:
                    return img_resp.read()
            except urlerror.HTTPError as exc:
                if exc.code in (403, 404, 410):
                    raise SampleDownloadError(
                        f"sample_expired: the signed sample URL for shot '{shot_id}' returned "
                        f"HTTP {exc.code}. The ledger row stays Pending, so the next run polls "
                        "the same job for a fresh URL instead of paying again."
                    ) from None
                last_err = exc
            except (urlerror.URLError, TimeoutError, OSError) as exc:
                last_err = exc
            if attempt + 1 < attempts:
                self._sleep(delay)
                delay = min(self.config.max_poll_interval_sec, delay * self.config.backoff_factor)
        raise SampleDownloadError(
            f"sample download failed for shot '{shot_id}' after {attempts} tries: {last_err}. "
            "The ledger row stays Pending, so the next run polls the same job."
        )

    # ------------------------------------------------------------------ live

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
        try:
            submit_data = self._submit_once(submit_req, shot.shot_id)
        except BFLSubmitUncertainError:
            if self.ledger is not None:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
                self.ledger.record(
                    shot_id=shot.shot_id,
                    model=shot.model.value,
                    request_id=f"uncertain-{shot.shot_id}-{stamp}",
                    seed=shot.seed,
                    estimated_cost_usd=estimated_cost_usd,
                    mocked=False,
                    status="SubmitUncertain",
                )
            raise

        polling_url = submit_data.get("polling_url")
        request_id = str(submit_data.get("id", "unknown"))
        provider_cost = submit_data.get("cost")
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
                provider_cost=provider_cost,
            )
        result = self.poll_accepted_job(
            shot=shot,
            artifact_path=artifact_path,
            request_id=request_id,
            polling_url=str(polling_url),
            estimated_cost_usd=estimated_cost_usd,
            reference_chained_from=reference_chained_from,
            record_ready=False,
        )
        if provider_cost is not None:
            result.metadata["provider_cost"] = provider_cost
        return result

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
                data = self._download_sample(sample_url, shot.shot_id)
                extension = sniff_media_extension(data)
                if extension is None:
                    raise SampleDownloadError(
                        f"sample for shot '{shot.shot_id}' is not PNG, JPEG, WebP or MP4 "
                        f"(first bytes {data[:8]!r}). The ledger row stays Pending."
                    )
                final_path = artifact_path.with_suffix(extension)
                temporary = final_path.with_name(final_path.name + ".part")
                temporary.write_bytes(data)
                temporary.replace(final_path)
                generated = GenerationResult(
                    shot_id=shot.shot_id,
                    model=shot.model.value,
                    request_id=request_id,
                    status="Ready",
                    artifact_path=final_path,
                    width=shot.width,
                    height=shot.height,
                    seed=shot.seed,
                    mocked=False,
                    estimated_cost_usd=estimated_cost_usd,
                    reference_chained_from=reference_chained_from,
                    metadata={
                        "sample_url": sample_url,
                        "polls": polls,
                        "format": extension.lstrip("."),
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
            if status not in IN_PROGRESS_STATUSES:
                if self.ledger is not None:
                    self.ledger.record(
                        shot_id=shot.shot_id,
                        model=shot.model.value,
                        request_id=request_id,
                        seed=shot.seed,
                        estimated_cost_usd=estimated_cost_usd,
                        mocked=False,
                        status=status,
                        polling_url=polling_url,
                    )
                detail = self._redact(json.dumps(result)[:1000])
                raise BFLTerminalStatusError(
                    f"BFL generation failed for {shot.shot_id}: status={status!r} {detail}",
                    status=status,
                )
            self._sleep(poll_delay)
            poll_delay = min(
                self.config.max_poll_interval_sec,
                poll_delay * self.config.backoff_factor,
            )

        raise TimeoutError(
            f"Timed out waiting for BFL generation of shot '{shot.shot_id}'"
        )
