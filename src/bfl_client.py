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
import random
import re
import struct
import threading
import time
from typing import Any, Callable, Mapping, Optional, Sequence
from urllib import error as urlerror
from urllib import request as urlrequest
import zlib

from src.storyboard import CharacterRef, FluxModel, ShotSpec


# Exact integer micro-USD scaling (1 USD = 1,000,000 micro-USD; 1 BFL credit = $0.01 = 10,000 micro-USD).
MICRO_USD_PER_USD = 1_000_000

# Flat fallback per-call estimates (verified against bfl.ai/pricing on 2026-12-04).
# FLUX.2, FLUX 3 Image, and FLUX 3 Video use dimension/tier/duration pricing when supplied.
MODEL_COST_USD: dict[str, float] = {
    FluxModel.FLUX_PRO_1_1_ULTRA.value: 0.06,
    FluxModel.FLUX_KONTEXT_PRO.value: 0.04,
    FluxModel.FLUX_2_PRO.value: 0.05,
    FluxModel.FLUX_2_KLEIN_9B.value: 0.015,
    FluxModel.FLUX_3_IMAGE.value: 0.048,
    FluxModel.FLUX_3_IMAGE_KLEIN.value: 0.009,
    FluxModel.FLUX_3_VIDEO.value: 0.75,  # 5s minimum clip @ $0.15/s HD (t2v/i2v)
}

# Verified FLUX.2 per-megapixel rates (bfl.ai/pricing, 2026-12-04):
# - FLUX.2 [pro]:      $0.030 first MP, $0.015 each additional MP, $0.015/MP per reference image.
# - FLUX.2 [klein] 9B: $0.015 first MP, $0.002 each additional MP, $0.002/MP per reference image.
FLUX2_FIRST_MP_USD = 0.03
FLUX2_EXTRA_MP_USD = 0.015
FLUX2_KLEIN_9B_FIRST_MP_USD = 0.015
FLUX2_KLEIN_9B_EXTRA_MP_USD = 0.002

# Verified FLUX 3 Image equal-area resolution tiers (bfl.ai/pricing, 2026-12-04).
# Requests with width/height are billed at the smallest tier with at least as many pixels.
FLUX3_IMAGE_TIER_PIXELS: tuple[tuple[str, int], ...] = (
    ("768sq", 768 * 768),
    ("1k", 1_048_576),
    ("1.5k", 2_097_152),
    ("2k", 4_194_304),
    ("4k", 16_822_272),
)
FLUX3_IMAGE_TIER_USD: dict[str, dict[str, float]] = {
    FluxModel.FLUX_3_IMAGE.value: {
        "768sq": 0.041,
        "1k": 0.048,
        "1.5k": 0.070,
        "2k": 0.100,
        "4k": 0.607,
    },
    FluxModel.FLUX_3_IMAGE_KLEIN.value: {
        "768sq": 0.008,
        "1k": 0.009,
        "1.5k": 0.011,
        "2k": 0.014,
        "4k": 0.036,
    },
}

# Verified FLUX 3 Video per-second rates (bfl.ai/pricing, 2026-12-04).
FLUX3_VIDEO_USD_PER_SEC: dict[str, float] = {
    "draft": 0.06,
    "hd": 0.15,
    "fhd": 0.24,
    "qhd": 0.28,
    "uhd": 0.41,
}
FLUX3_VIDEO_MIN_DURATION_SEC = 5
FLUX3_VIDEO_MAX_DURATION_SEC = 20
FLUX3_VIDEO_ASPECT_RATIOS = frozenset({"21:9", "2:1", "16:9", "4:3", "1:1", "3:4", "9:16", "9:21"})
FLUX3_VIDEO_RESOLUTIONS = frozenset({"hd", "fhd", "qhd", "uhd"})

# Statuses that mean "still working" (verified against /v1/get_result StatusResponse enum).
# Anything else that is not Ready is terminal, including "Request Moderated",
# "Content Moderated", "No Card Generated", "Task not found", and "Error".
IN_PROGRESS_STATUSES = frozenset({"Pending", "Queued", "Processing", "Reasoning", "Generating"})

# Still image models vs models accepting output_format (flux-3-image omits output_format).
STILL_MODELS = frozenset(
    {
        FluxModel.FLUX_2_PRO,
        FluxModel.FLUX_2_KLEIN_9B,
        FluxModel.FLUX_KONTEXT_PRO,
        FluxModel.FLUX_PRO_1_1_ULTRA,
        FluxModel.FLUX_3_IMAGE,
        FluxModel.FLUX_3_IMAGE_KLEIN,
    }
)
OUTPUT_FORMAT_MODELS = frozenset(
    {
        FluxModel.FLUX_2_PRO,
        FluxModel.FLUX_2_KLEIN_9B,
        FluxModel.FLUX_KONTEXT_PRO,
        FluxModel.FLUX_PRO_1_1_ULTRA,
        FluxModel.FLUX_3_IMAGE_KLEIN,
    }
)
SEEDED_MODELS = frozenset(
    {
        FluxModel.FLUX_2_PRO,
        FluxModel.FLUX_2_KLEIN_9B,
        FluxModel.FLUX_KONTEXT_PRO,
        FluxModel.FLUX_PRO_1_1_ULTRA,
        FluxModel.FLUX_3_IMAGE_KLEIN,
    }
)
FLUX2_MODELS = frozenset({FluxModel.FLUX_2_PRO, FluxModel.FLUX_2_KLEIN_9B})

# FLUX.2 width and height must be multiples of 16, minimum 64 px, max 4 MP (OpenAPI Flux2Inputs).
FLUX2_DIMENSION_MULTIPLE = 16
FLUX2_MIN_DIMENSION = 64
FLUX2_MAX_MEGAPIXELS = 4.0

# HTTP statuses worth retrying. Everything else in 4xx/5xx fails fast, because a
# repeat would get the same answer (400/401/402/403/422) or hide a server bug (500).
RETRYABLE_HTTP_STATUSES = frozenset({429, 502, 503, 504})

# Seeds are sent as unsigned 32-bit integers.
MAX_SEED = 2**32 - 1
SAFETY_TOLERANCE_RANGE = (0, 6)
# Verified per-generation moderation ceilings (docs.bfl.ml/api_integration/errors.md, 2026-12-04).
SAFETY_TOLERANCE_LIMITS: dict[str, tuple[int, int]] = {
    FluxModel.FLUX_3_VIDEO.value: (0, 4),
    FluxModel.FLUX_3_IMAGE.value: (0, 4),
    FluxModel.FLUX_3_IMAGE_KLEIN.value: (0, 4),
    FluxModel.FLUX_2_PRO.value: (0, 5),
    FluxModel.FLUX_2_KLEIN_9B.value: (0, 5),
    FluxModel.FLUX_KONTEXT_PRO.value: (0, 6),
    FluxModel.FLUX_PRO_1_1_ULTRA.value: (0, 6),
}
MAX_PROMPT_CHARS = 8000
# Verified widest and tallest aspect ratios (api.bfl.ai/openapi.json, 2026-12-04: 9:21 to 21:9).
ASPECT_LIMITS: dict[str, tuple[float, float]] = {
    "flux-kontext-pro": (9 / 21, 21 / 9),
    "flux-pro-1.1-ultra": (9 / 21, 21 / 9),
    "flux-3-video": (9 / 21, 21 / 9),
}

# Sensitive key/value patterns for recursive secret redaction before logging/receipt export.
_SENSITIVE_KEY_RE = re.compile(
    r"(api[_-]?key|secret|token|password|passwd|authorization|x-key|bearer|cookie|credential)",
    re.IGNORECASE,
)
_SECRET_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"Bearer\s+[A-Za-z0-9._\-+/=]{8,}", re.IGNORECASE),
    re.compile(r"(?<![A-Za-z0-9])(?:bfl|sk|pk|ghp|gho)[_-][A-Za-z0-9_\-]{12,}"),
    re.compile(r"(?<![A-Za-z0-9])AIza[A-Za-z0-9_\-]{12,}"),
    re.compile(r"(?:api[_-]?key|x-key)\s*[:=]\s*['\"]?[A-Za-z0-9._\-+/=]{8,}['\"]?", re.IGNORECASE),
)

# Midjourney / Stable Diffusion syntax that FLUX ignores or misreads. FLUX has no
# negative prompt, so "--no fog" reads as a request for fog.
_NEGATIVE_SYNTAX_RE = re.compile(
    r"(?:\s|^)--(?:no|neg|ar|v|style|stylize|chaos|q|seed)\b.*?(?=\s--|$)"
    r"|negative[ _]prompt\s*:[^.]*\.?",
    re.IGNORECASE,
)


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


class BFLRequestValidationError(ValueError):
    """A payload failed pre-flight validation. Nothing was sent and nothing was billed."""


class SessionCapExceededError(RuntimeError):
    """This client instance hit its per-session call or USD cap."""


def strip_negative_syntax(prompt: str) -> str:
    """Remove Midjourney/SD flags and "negative prompt:" clauses FLUX cannot use."""
    cleaned = _NEGATIVE_SYNTAX_RE.sub(" ", prompt)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def has_negative_syntax(prompt: str) -> bool:
    """True when the prompt still carries negative-prompt or MJ flag syntax."""
    return bool(_NEGATIVE_SYNTAX_RE.search(prompt))


def sha256_hex(data: bytes) -> str:
    """Hex SHA-256 of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def usd_to_micro_usd(amount_usd: float) -> int:
    """Convert a finite non-negative USD float to exact integer micro-USD."""
    if isinstance(amount_usd, bool) or not isinstance(amount_usd, (int, float)):
        raise TypeError(f"USD amount must be numeric, got {type(amount_usd).__name__}")
    if not math.isfinite(amount_usd) or amount_usd < 0.0:
        raise ValueError(f"USD amount must be finite and non-negative, got {amount_usd!r}")
    return int(round(amount_usd * MICRO_USD_PER_USD))


def micro_usd_to_usd(amount_micro_usd: int) -> float:
    """Convert integer micro-USD back to a standard USD float rounded to 6 decimals."""
    if isinstance(amount_micro_usd, bool) or not isinstance(amount_micro_usd, int):
        raise TypeError(f"micro-USD amount must be int, got {type(amount_micro_usd).__name__}")
    return round(amount_micro_usd / MICRO_USD_PER_USD, 6)


def redact_secrets(payload: Any, extra_secrets: Sequence[str] = ()) -> Any:
    """Recursively redact API keys, tokens, and authorization headers from any object.

    Handles dicts/Mappings, lists, tuples, sets, frozensets, and strings.
    """
    env_key = os.environ.get("BFL_API_KEY", "").strip()
    literals = [s for s in (*extra_secrets, env_key) if isinstance(s, str) and len(s) >= 6]

    def _scrub(obj: Any) -> Any:
        if isinstance(obj, Mapping):
            sanitized: dict[str, Any] = {}
            for key, value in obj.items():
                key_str = str(key)
                if _SENSITIVE_KEY_RE.search(key_str):
                    sanitized[key_str] = "[redacted]"
                else:
                    sanitized[key_str] = _scrub(value)
            return sanitized
        if isinstance(obj, list):
            return [_scrub(item) for item in obj]
        if isinstance(obj, tuple):
            return tuple(_scrub(item) for item in obj)
        if isinstance(obj, set):
            return {_scrub(item) for item in obj}
        if isinstance(obj, frozenset):
            return frozenset(_scrub(item) for item in obj)
        if isinstance(obj, str):
            redacted = obj
            for secret in literals:
                redacted = redacted.replace(secret, "[redacted]")
            for pattern in _SECRET_VALUE_PATTERNS:
                redacted = pattern.sub("[redacted]", redacted)
            return redacted
        return obj

    return _scrub(payload)


_IMAGE_FIELDS = ("input_image", "image_prompt", "keyframes", "images")


def _hash_image_value(value: Any) -> Any:
    if isinstance(value, str):
        return "sha256:" + sha256_hex(value.encode("utf-8"))
    if isinstance(value, (list, tuple)):
        hashed: list[Any] = []
        for item in value:
            if isinstance(item, str):
                hashed.append("sha256:" + sha256_hex(item.encode("utf-8")))
            elif isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[1], str):
                hashed.append([item[0], "sha256:" + sha256_hex(item[1].encode("utf-8"))])
            else:
                hashed.append(item)
        return hashed
    return value


def canonical_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Payload with base64 reference images replaced by their SHA-256.

    Safe to log, store in receipts and diff in the UI: no multi-megabyte blobs.
    """
    out: dict[str, Any] = {}
    for key in sorted(payload):
        value = payload[key]
        if key in _IMAGE_FIELDS and value is not None:
            out[key] = _hash_image_value(value)
        else:
            out[key] = value
    return out


def compute_spec_hash(model: FluxModel | str, payload: dict[str, Any]) -> str:
    """sha256(model + normalized payload + reference image hashes).

    Two calls with the same spec hash would ask BFL for the same image, so the
    client serves the first result instead of paying twice.
    """
    key = model.value if isinstance(model, FluxModel) else str(model)
    body = json.dumps({"model": key, "payload": canonical_payload(payload)}, sort_keys=True)
    return sha256_hex(body.encode("utf-8"))


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_model_payload(model: FluxModel, payload: dict[str, Any]) -> list[str]:
    """Pre-flight checks against verified BFL OpenAPI schemas. Returns a list of problems (empty = OK)."""
    problems: list[str] = []
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        problems.append("prompt must be a non-empty string")
    elif len(prompt) > MAX_PROMPT_CHARS:
        problems.append(f"prompt is {len(prompt)} chars, over the {MAX_PROMPT_CHARS} limit")
    elif has_negative_syntax(prompt):
        problems.append("prompt carries negative-prompt or --flag syntax that FLUX does not support")

    if model in SEEDED_MODELS:
        seed = payload.get("seed")
        if not _is_int(seed) or not 0 <= seed <= MAX_SEED:
            problems.append(f"seed must be an integer in [0, {MAX_SEED}], got {seed!r}")
    elif "seed" in payload:
        problems.append(f"{model.value} does not accept 'seed' (OpenAPI additionalProperties: false)")

    tolerance = payload.get("safety_tolerance")
    low, high = SAFETY_TOLERANCE_LIMITS.get(model.value, SAFETY_TOLERANCE_RANGE)
    if not _is_int(tolerance) or not low <= tolerance <= high:
        problems.append(f"safety_tolerance must be an integer in [{low}, {high}], got {tolerance!r}")

    if model == FluxModel.FLUX_2_PRO:
        if payload.get("disable_pup") is not True:
            problems.append("disable_pup must be true on flux-2-pro to prevent prompt rewriting")
        if "prompt_upsampling" in payload:
            problems.append("flux-2-pro uses disable_pup=true, not prompt_upsampling")
    elif model in (FluxModel.FLUX_KONTEXT_PRO, FluxModel.FLUX_PRO_1_1_ULTRA):
        if payload.get("prompt_upsampling", False) is not False:
            problems.append("prompt_upsampling must be false; upsampling rewrites the prompt and breaks determinism")
    elif payload.get("prompt_upsampling") is not None:
        problems.append(f"{model.value} does not support prompt_upsampling")

    if model in FLUX2_MODELS:
        width, height = payload.get("width"), payload.get("height")
        for name, value in (("width", width), ("height", height)):
            if not _is_int(value) or value < FLUX2_MIN_DIMENSION:
                problems.append(f"{name} must be an integer >= {FLUX2_MIN_DIMENSION}, got {value!r}")
            elif value % FLUX2_DIMENSION_MULTIPLE:
                problems.append(f"{name}={value} is not a multiple of {FLUX2_DIMENSION_MULTIPLE}")
        if _is_int(width) and _is_int(height) and width * height > FLUX2_MAX_MEGAPIXELS * 1_000_000:
            problems.append(f"{width}x{height} is over the {FLUX2_MAX_MEGAPIXELS:g} MP limit")
    elif model in (FluxModel.FLUX_3_IMAGE, FluxModel.FLUX_3_IMAGE_KLEIN):
        min_dim = 256 if model == FluxModel.FLUX_3_IMAGE else 64
        width, height = payload.get("width"), payload.get("height")
        if width is not None or height is not None:
            for name, value in (("width", width), ("height", height)):
                if not _is_int(value) or not min_dim <= value <= 6256:
                    problems.append(f"{name} must be an integer in [{min_dim}, 6256], got {value!r}")
            if _is_int(width) and _is_int(height):
                max_px = 4_194_304 if (model == FluxModel.FLUX_3_IMAGE and payload.get("images")) else 16_822_272
                if width * height > max_px:
                    problems.append(f"{width}x{height} exceeds {model.value} pixel limit ({max_px})")
        if model == FluxModel.FLUX_3_IMAGE and "output_format" in payload:
            problems.append("flux-3-image does not accept output_format")
    elif model == FluxModel.FLUX_3_VIDEO:
        if "width" in payload or "height" in payload:
            problems.append(f"{model.value} takes aspect_ratio + resolution, not width/height")
        if "input_image" in payload:
            problems.append("flux-3-video uses keyframes (with mode='i2v'), not input_image")
        mode = payload.get("mode")
        if mode not in ("t2v", "i2v", "v2v", "draft_enhance"):
            problems.append(f"flux-3-video requires mode in ('t2v', 'i2v', 'v2v', 'draft_enhance'), got {mode!r}")
        if mode == "i2v" and not payload.get("keyframes"):
            problems.append("flux-3-video mode='i2v' requires non-empty keyframes")
        aspect = str(payload.get("aspect_ratio", "auto"))
        if aspect != "auto" and aspect not in FLUX3_VIDEO_ASPECT_RATIOS:
            problems.append(f"aspect_ratio {aspect!r} is outside what {model.value} accepts")
        duration = payload.get("duration", "auto")
        max_dur = 15 if mode == "v2v" else FLUX3_VIDEO_MAX_DURATION_SEC
        if duration != "auto":
            if not _is_int(duration) or not FLUX3_VIDEO_MIN_DURATION_SEC <= duration <= max_dur:
                problems.append(
                    f"duration must be 'auto' or integer in [{FLUX3_VIDEO_MIN_DURATION_SEC}, {max_dur}], got {duration!r}"
                )
        resolution = payload.get("resolution", "hd")
        if resolution not in FLUX3_VIDEO_RESOLUTIONS:
            problems.append(f"resolution must be one of {sorted(FLUX3_VIDEO_RESOLUTIONS)}, got {resolution!r}")
        if payload.get("draft") is True and resolution != "hd":
            problems.append("flux-3-video draft mode only renders at resolution='hd'")
    else:
        if "width" in payload or "height" in payload:
            problems.append(f"{model.value} takes aspect_ratio, not width/height")
        aspect = str(payload.get("aspect_ratio", ""))
        match = re.fullmatch(r"(\d+):(\d+)", aspect)
        if not match or int(match.group(2)) == 0:
            problems.append(f"aspect_ratio must look like 'W:H', got {aspect!r}")
        else:
            ratio = int(match.group(1)) / int(match.group(2))
            lo, hi = ASPECT_LIMITS.get(model.value, (0.0, float("inf")))
            if not lo - 1e-9 <= ratio <= hi + 1e-9:
                problems.append(f"aspect_ratio {aspect} is outside what {model.value} accepts")

    if model in OUTPUT_FORMAT_MODELS:
        allowed_formats = ("png", "jpeg") if model == FluxModel.FLUX_3_IMAGE_KLEIN else ("png", "jpeg", "webp")
        if payload.get("output_format") not in allowed_formats:
            problems.append(
                f"output_format must be one of {allowed_formats}, got {payload.get('output_format')!r}"
            )

    webhook_url = payload.get("webhook_url")
    if webhook_url is not None:
        if (
            not isinstance(webhook_url, str)
            or len(webhook_url) > 2083
            or not webhook_url.startswith(("https://", "http://"))
        ):
            problems.append("webhook_url must be a valid http(s) URI <= 2083 chars")
    return problems


class TokenBucket:
    """Bounds outbound submits: `capacity` back-to-back, then `rate_per_sec`."""

    def __init__(
        self,
        rate_per_sec: float,
        capacity: int,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        if rate_per_sec <= 0 or capacity < 1:
            raise ValueError("rate_per_sec must be > 0 and capacity >= 1")
        self.rate = float(rate_per_sec)
        self.capacity = float(capacity)
        self._tokens = float(capacity)
        self._clock = clock
        self._sleep = sleep
        self._last = clock()
        self._lock = threading.Lock()

    def acquire(self) -> float:
        """Take one token, sleeping until one is available. Returns seconds waited."""
        with self._lock:
            now = self._clock()
            self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.rate)
            self._last = now
            waited = 0.0
            if self._tokens < 1.0:
                waited = (1.0 - self._tokens) / self.rate
                self._sleep(waited)
                self._tokens = 1.0
                self._last = self._clock()
            self._tokens -= 1.0
            return waited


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
    """Reduce width x height to the "W:H" string Kontext, Ultra, and FLUX 3 Video expect."""
    divisor = math.gcd(int(width), int(height)) or 1
    return f"{int(width) // divisor}:{int(height) // divisor}"


def requested_dimensions(shot: ShotSpec) -> tuple[int, int]:
    """Pixel size actually sent to BFL for a shot (FLUX.2 rounds to multiples of 16, min 64)."""
    if shot.model in FLUX2_MODELS:
        return (
            max(FLUX2_MIN_DIMENSION, round_up_to_multiple(shot.width)),
            max(FLUX2_MIN_DIMENSION, round_up_to_multiple(shot.height)),
        )
    if shot.model == FluxModel.FLUX_3_IMAGE:
        return max(256, shot.width), max(256, shot.height)
    if shot.model == FluxModel.FLUX_3_IMAGE_KLEIN:
        return max(64, shot.width), max(64, shot.height)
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


def _flux3_image_tier(width: int, height: int) -> str:
    pixels = int(width) * int(height)
    for tier, limit in FLUX3_IMAGE_TIER_PIXELS:
        if pixels <= limit:
            return tier
    return "4k"


def estimate_shot_cost_usd(
    model: FluxModel | str,
    width: Optional[int] = None,
    height: Optional[int] = None,
    reference_count: int = 0,
    duration_sec: Optional[float] = None,
    resolution: str = "hd",
    draft: bool = False,
) -> float:
    """Return estimated USD cost for a single BFL FLUX API generation call.

    Verified against bfl.ai/pricing (2026-12-04):
    - FLUX.2 [pro] / [klein] 9B: first MP + additional MP + per-MP reference charge.
    - FLUX 3 Image / Image Klein: equal-area resolution tier (768sq/1k/1.5k/2k/4k).
    - FLUX 3 Video: per-second rate by resolution (hd $0.15/s, fhd $0.24/s, draft $0.06/s).
    - FLUX.1 Kontext [pro] ($0.04) and FLUX1.1 [pro] Ultra ($0.06): flat per image.
    """
    key = model.value if isinstance(model, FluxModel) else str(model)
    if key == FluxModel.FLUX_2_PRO.value and width and height:
        megapixels = max(1, math.ceil(width * height / 1_000_000))
        cost = FLUX2_FIRST_MP_USD + FLUX2_EXTRA_MP_USD * (megapixels - 1)
        cost += FLUX2_EXTRA_MP_USD * megapixels * max(0, int(reference_count))
        return round(cost, 6)
    if key == FluxModel.FLUX_2_KLEIN_9B.value and width and height:
        megapixels = max(1, math.ceil(width * height / 1_000_000))
        cost = FLUX2_KLEIN_9B_FIRST_MP_USD + FLUX2_KLEIN_9B_EXTRA_MP_USD * (megapixels - 1)
        cost += FLUX2_KLEIN_9B_EXTRA_MP_USD * megapixels * max(0, int(reference_count))
        return round(cost, 6)
    if key in FLUX3_IMAGE_TIER_USD and width and height:
        tier = _flux3_image_tier(width, height)
        return FLUX3_IMAGE_TIER_USD[key][tier]
    if key == FluxModel.FLUX_3_VIDEO.value and duration_sec is not None:
        seconds = max(FLUX3_VIDEO_MIN_DURATION_SEC, min(FLUX3_VIDEO_MAX_DURATION_SEC, int(round(duration_sec))))
        rate = FLUX3_VIDEO_USD_PER_SEC["draft"] if draft else FLUX3_VIDEO_USD_PER_SEC.get(resolution, 0.15)
        return round(seconds * rate, 6)
    return MODEL_COST_USD.get(key, 0.05)


def planned_shot_cost_usd(shot: ShotSpec, has_reference: bool) -> float:
    """Cost estimate the client books for one shot, from the payload it will send."""
    width, height = requested_dimensions(shot)
    return estimate_shot_cost_usd(
        shot.model,
        width,
        height,
        reference_count=1 if has_reference else 0,
        duration_sec=shot.duration_sec if shot.model == FluxModel.FLUX_3_VIDEO else None,
    )


class CreditCapExceededError(RuntimeError):
    """Raised when a BFL generation call would exceed the configured USD credit cap."""


def _entry_micro_usd(entry: Mapping[str, Any]) -> int:
    raw_micro = entry.get("estimated_cost_micro_usd")
    if isinstance(raw_micro, int) and not isinstance(raw_micro, bool) and raw_micro >= 0:
        return raw_micro
    return usd_to_micro_usd(float(entry.get("estimated_cost_usd", 0.0)))


@dataclass
class CreditCapLedger:
    """Thread-safe append-only JSONL cost ledger enforcing a hard USD cap in exact micro-USD."""

    ledger_path: Path
    max_usd: float = 250.0
    ignore_mock_rows: bool = False
    _entries: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _max_micro_usd: int = field(default=0, init=False, repr=False)
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _reservations_micro_usd: dict[str, int] = field(default_factory=dict, init=False, repr=False)
    _reservation_seq: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if isinstance(self.max_usd, bool) or not isinstance(self.max_usd, (int, float)) or not math.isfinite(self.max_usd):
            raise ValueError(f"max_usd must be a finite number >= 0, got {self.max_usd!r}")
        if self.max_usd < 0:
            raise ValueError(f"max_usd must be >= 0, got {self.max_usd}")
        self._max_micro_usd = usd_to_micro_usd(self.max_usd)
        if self.ledger_path.exists():
            for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped:
                    self._entries.append(json.loads(stripped))

    @property
    def entries(self) -> list[dict[str, Any]]:
        """Return a shallow copy of recorded ledger entries."""
        with self._lock:
            return list(self._entries)

    @property
    def max_micro_usd(self) -> int:
        """Hard budget cap in exact integer micro-USD."""
        return self._max_micro_usd

    @property
    def total_spent_micro_usd(self) -> int:
        """Cumulative recorded spend in exact integer micro-USD (deduplicated by request_id)."""
        with self._lock:
            return sum(
                _entry_micro_usd(e)
                for e in _latest_rows(self._entries, skip_mock=self.ignore_mock_rows)
            )

    @property
    def reserved_micro_usd(self) -> int:
        """In-flight pre-dispatch budget reservations in exact integer micro-USD."""
        with self._lock:
            return sum(self._reservations_micro_usd.values())

    @property
    def committed_micro_usd(self) -> int:
        """Total recorded spend plus in-flight pre-dispatch reservations in exact micro-USD."""
        with self._lock:
            return self.total_spent_micro_usd + self.reserved_micro_usd

    @property
    def remaining_micro_usd(self) -> int:
        """Remaining budget in exact integer micro-USD (accounts for in-flight reservations)."""
        with self._lock:
            return max(0, self._max_micro_usd - self.committed_micro_usd)

    @property
    def total_spent_usd(self) -> float:
        """Return cumulative recorded spend in USD.

        A Pending row and the later Ready row share one request id. The latest
        row is the spend for that id so a resume does not count the job twice.
        """
        return micro_usd_to_usd(self.total_spent_micro_usd)

    @property
    def remaining_usd(self) -> float:
        """Return remaining budget in USD."""
        return micro_usd_to_usd(self.remaining_micro_usd)

    def can_afford(self, estimated_cost_usd: float) -> bool:
        """Return True if adding estimated_cost_usd stays within max_usd (exact micro-USD)."""
        call_micro = usd_to_micro_usd(estimated_cost_usd)
        with self._lock:
            return (self.committed_micro_usd + call_micro) <= self._max_micro_usd

    def assert_within_budget(self, shot_id: str, model: str, estimated_cost_usd: float) -> None:
        """Raise CreditCapExceededError if the planned call would exceed max_usd."""
        call_micro = usd_to_micro_usd(estimated_cost_usd)
        with self._lock:
            committed = self.committed_micro_usd
            if (committed + call_micro) > self._max_micro_usd:
                projected = micro_usd_to_usd(committed + call_micro)
                raise CreditCapExceededError(
                    f"Credit cap exceeded for shot '{shot_id}' ({model}): "
                    f"committed=${micro_usd_to_usd(committed):.4f} + call=${estimated_cost_usd:.4f} = "
                    f"${projected:.4f} > max_usd=${self.max_usd:.4f}"
                )

    def reserve_budget(self, shot_id: str, model: str, estimated_cost_usd: float) -> str:
        """Atomically check and reserve budget before dispatching a request across threads."""
        call_micro = usd_to_micro_usd(estimated_cost_usd)
        with self._lock:
            self.assert_within_budget(shot_id, model, estimated_cost_usd)
            self._reservation_seq += 1
            token = f"rsv-{self._reservation_seq}"
            self._reservations_micro_usd[token] = call_micro
            return token

    def release_reservation(self, token: str | None) -> None:
        """Release an unused in-flight budget reservation (idempotent no-op if unknown)."""
        if token is None:
            return
        with self._lock:
            self._reservations_micro_usd.pop(token, None)

    def latest_live_entry(self, shot_id: str) -> dict[str, Any] | None:
        """Return the latest non-mock ledger row for a shot, if one exists."""
        with self._lock:
            found: dict[str, Any] | None = None
            for entry in self._entries:
                if entry.get("shot_id") != shot_id:
                    continue
                request_id = str(entry.get("request_id", ""))
                if entry.get("mocked") is not False or request_id.startswith("mock-"):
                    continue
                found = dict(entry)
            return found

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
        reservation_token: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        """Append a secret-redacted generation cost entry to the JSONL ledger atomically."""
        request_key = str(request_id)
        call_micro = usd_to_micro_usd(estimated_cost_usd)
        with self._lock:
            if reservation_token is not None:
                self._reservations_micro_usd.pop(reservation_token, None)
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            skip_this_row = self.ignore_mock_rows and (mocked or request_key.startswith("mock-"))
            if skip_this_row:
                cumulative_micro = self.total_spent_micro_usd
            else:
                prior_micro = 0
                for previous in reversed(self._entries):
                    prev_req = str(previous.get("request_id", ""))
                    if self.ignore_mock_rows and (previous.get("mocked") or prev_req.startswith("mock-")):
                        continue
                    if prev_req == request_key:
                        prior_micro = _entry_micro_usd(previous)
                        break
                cumulative_micro = max(0, self.total_spent_micro_usd - prior_micro + call_micro)
            entry: dict[str, Any] = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "shot_id": shot_id,
                "model": model,
                "request_id": request_id,
                "seed": seed,
                "estimated_cost_usd": micro_usd_to_usd(call_micro),
                "estimated_cost_micro_usd": call_micro,
                "cumulative_usd": micro_usd_to_usd(cumulative_micro),
                "cumulative_micro_usd": cumulative_micro,
                "max_usd": self.max_usd,
                "mocked": mocked,
                "status": status,
            }
            if polling_url:
                entry["polling_url"] = polling_url
            for key, value in extra.items():
                if value is not None and key not in entry:
                    entry[key] = redact_secrets(value)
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
    # Poll delay is multiplied by a random factor in [1 - r, 1 + r] so parallel
    # runs do not poll in lockstep. 0 disables jitter.
    poll_jitter_ratio: float = 0.2
    # Token bucket on submit POSTs (BFL allows up to 24 concurrent active tasks).
    max_submits_per_minute: float = 24.0
    submit_burst: int = 4
    # Per-session caps for this client instance, on top of the ledger's global cap.
    session_max_usd: Optional[float] = None
    session_max_calls: Optional[int] = None
    # Serve a cached Ready result when the same spec hash was already rendered.
    idempotent: bool = True

    def __post_init__(self) -> None:
        if self.session_max_usd is not None:
            usd_to_micro_usd(self.session_max_usd)
        if self.session_max_calls is not None and (
            isinstance(self.session_max_calls, bool)
            or not isinstance(self.session_max_calls, int)
            or self.session_max_calls < 0
        ):
            raise ValueError(f"session_max_calls must be a non-negative int, got {self.session_max_calls!r}")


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


RECEIPT_SCHEMA_VERSION = 1


def write_render_receipt(
    result: "GenerationResult",
    payload: dict[str, Any],
    *,
    latency_ms: Optional[int] = None,
) -> Path:
    """Write ``<artifact>.receipt.json``: what was asked, what came back, what it cost.

    The receipt holds the compiled prompt and the payload with reference images
    replaced by their SHA-256, never the API key or the expiring signed sample URL.
    """
    canonical = canonical_payload(payload)
    data = result.artifact_path.read_bytes()
    upsampling_disabled: Optional[bool]
    if "disable_pup" in payload:
        upsampling_disabled = bool(payload.get("disable_pup") is True)
    elif "prompt_upsampling" in payload:
        upsampling_disabled = bool(payload.get("prompt_upsampling") is False)
    else:
        upsampling_disabled = None
    receipt = redact_secrets(
        {
            "receipt_version": RECEIPT_SCHEMA_VERSION,
            "shot_id": result.shot_id,
            "model": result.model,
            "mode": "offline_fixture" if result.mocked else "live_bfl",
            "request_id": result.request_id,
            "seed": result.seed,
            "spec_hash": compute_spec_hash(result.model, payload),
            "compiled_prompt": payload.get("prompt", ""),
            "disable_pup": payload.get("disable_pup"),
            "prompt_upsampling": payload.get("prompt_upsampling"),
            "prompt_upsampling_disabled": upsampling_disabled,
            "payload": canonical,
            "reference_sha256": {k: canonical[k] for k in _IMAGE_FIELDS if k in canonical},
            "reference_chained_from": result.reference_chained_from,
            "artifact": {
                "file": result.artifact_path.name,
                "format": (sniff_media_extension(data) or "").lstrip("."),
                "bytes": len(data),
                "sha256": sha256_hex(data),
            },
            "estimated_cost_usd": result.estimated_cost_usd,
            "estimated_cost_micro_usd": usd_to_micro_usd(result.estimated_cost_usd),
            "provider_cost": result.metadata.get("provider_cost"),
            "latency_ms": latency_ms,
        }
    )
    path = result.artifact_path.with_name(result.artifact_path.name + ".receipt.json")
    path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def build_model_payload(
    shot: ShotSpec,
    *,
    prompt: str,
    reference_b64: Optional[str] = None,
    output_format: str = "png",
    safety_tolerance: int = 2,
) -> dict[str, Any]:
    """Build the OpenAPI-compliant request body for one BFL model (verified 2026-12-04).

    - flux-2-pro: width/height multiples of 16 (>= 64), disable_pup=true, reference as input_image.
    - flux-2-klein-9b: width/height multiples of 16 (>= 64), reference as input_image (no upsampling).
    - flux-kontext-pro: aspect_ratio (9:21..21:9), prompt_upsampling=false, reference as input_image.
    - flux-pro-1.1-ultra: aspect_ratio + raw, prompt_upsampling=false, reference as image_prompt.
    - flux-3-image: width/height [256..6256], grounding=false, reference list in images (no seed).
    - flux-3-image-klein: width/height [64..6256], seed, output_format, reference list in images.
    - flux-3-video: mode ('i2v' with keyframes, else 't2v'), aspect_ratio, integer duration [5..20],
      resolution='hd', generate_audio=true, safety_tolerance [0..4] (additionalProperties: false, no seed).

    Still models that support output_format request PNG explicitly (BFL defaults to JPEG).
    """
    base_seeded: dict[str, Any] = {"prompt": prompt, "seed": shot.seed, "safety_tolerance": safety_tolerance}
    aspect = aspect_ratio_string(shot.width, shot.height)
    if shot.model == FluxModel.FLUX_2_PRO:
        width, height = requested_dimensions(shot)
        payload: dict[str, Any] = {
            **base_seeded,
            "width": width,
            "height": height,
            "output_format": output_format,
            "disable_pup": True,
        }
        if reference_b64:
            payload["input_image"] = reference_b64
        return payload
    if shot.model == FluxModel.FLUX_2_KLEIN_9B:
        width, height = requested_dimensions(shot)
        payload = {
            **base_seeded,
            "width": width,
            "height": height,
            "output_format": output_format,
        }
        if reference_b64:
            payload["input_image"] = reference_b64
        return payload
    if shot.model == FluxModel.FLUX_KONTEXT_PRO:
        payload = {
            **base_seeded,
            "aspect_ratio": aspect,
            "output_format": output_format,
            "prompt_upsampling": False,
        }
        if reference_b64:
            payload["input_image"] = reference_b64
        return payload
    if shot.model == FluxModel.FLUX_PRO_1_1_ULTRA:
        payload = {
            **base_seeded,
            "aspect_ratio": aspect,
            "raw": False,
            "output_format": output_format,
            "prompt_upsampling": False,
        }
        if reference_b64:
            payload["image_prompt"] = reference_b64
            payload["image_prompt_strength"] = 0.35
        return payload
    if shot.model == FluxModel.FLUX_3_IMAGE:
        width, height = requested_dimensions(shot)
        payload = {
            "prompt": prompt,
            "width": width,
            "height": height,
            "safety_tolerance": min(safety_tolerance, 4),
            "grounding": False,
        }
        if reference_b64:
            payload["images"] = [reference_b64]
        return payload
    if shot.model == FluxModel.FLUX_3_IMAGE_KLEIN:
        width, height = requested_dimensions(shot)
        payload = {
            **base_seeded,
            "width": width,
            "height": height,
            "safety_tolerance": min(safety_tolerance, 4),
            "output_format": output_format if output_format in ("png", "jpeg") else "png",
        }
        if reference_b64:
            payload["images"] = [reference_b64]
        return payload
    if shot.model == FluxModel.FLUX_3_VIDEO:
        duration_int = max(
            FLUX3_VIDEO_MIN_DURATION_SEC,
            min(FLUX3_VIDEO_MAX_DURATION_SEC, int(round(shot.duration_sec))),
        )
        video_aspect = aspect if aspect in FLUX3_VIDEO_ASPECT_RATIOS else "auto"
        payload = {
            "mode": "i2v" if reference_b64 else "t2v",
            "prompt": prompt,
            "aspect_ratio": video_aspect,
            "duration": duration_int,
            "resolution": "hd",
            "generate_audio": True,
            "safety_tolerance": min(safety_tolerance, 4),
        }
        if reference_b64:
            payload["keyframes"] = reference_b64
        return payload
    raise ValueError(f"No payload schema for model {shot.model!r}")


class BFLClient:
    """Client for Black Forest Labs FLUX API with $0 deterministic offline mock and credit cap."""

    def __init__(
        self,
        config: BFLConfig | None = None,
        ledger: CreditCapLedger | None = None,
        sleep_fn: Callable[[float], None] | None = None,
        clock_fn: Callable[[], float] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.config = config or BFLConfig()
        self.ledger = ledger
        self._sleep = sleep_fn or time.sleep
        self._clock = clock_fn or time.monotonic
        self._rng = rng or random.Random()
        self._submit_bucket = TokenBucket(
            rate_per_sec=max(1e-6, self.config.max_submits_per_minute / 60.0),
            capacity=max(1, self.config.submit_burst),
            clock=self._clock,
            sleep=self._sleep,
        )
        self._session_lock = threading.RLock()
        self._session_calls = 0
        self._session_spent_micro_usd = 0
        self._spec_locks: dict[str, threading.Lock] = {}
        self._spec_locks_guard = threading.Lock()
        self._telemetry_lock = threading.Lock()
        self._telemetry: dict[str, Any] = {
            "submits_attempted": 0,
            "submits_succeeded": 0,
            "mock_generations": 0,
            "cache_hits": 0,
            "idempotency_savings_micro_usd": 0,
            "pending_resumes": 0,
            "retries_429": 0,
            "retries_5xx": 0,
            "retries_network": 0,
            "submit_uncertain": 0,
            "terminal_errors": 0,
            "api_errors": 0,
            "rate_limit_wait_sec": 0.0,
            "retry_sleep_sec": 0.0,
        }

    @property
    def session_calls(self) -> int:
        with self._session_lock:
            return self._session_calls

    @session_calls.setter
    def session_calls(self, value: int) -> None:
        with self._session_lock:
            self._session_calls = int(value)

    @property
    def session_spent_micro_usd(self) -> int:
        with self._session_lock:
            return self._session_spent_micro_usd

    @property
    def session_spent_usd(self) -> float:
        return micro_usd_to_usd(self.session_spent_micro_usd)

    @session_spent_usd.setter
    def session_spent_usd(self, value: float) -> None:
        with self._session_lock:
            self._session_spent_micro_usd = usd_to_micro_usd(value)

    def _bump_telemetry(self, **deltas: int | float) -> None:
        with self._telemetry_lock:
            for key, delta in deltas.items():
                if key in self._telemetry:
                    self._telemetry[key] += delta

    def telemetry_snapshot(self) -> dict[str, Any]:
        """Return a thread-safe, secret-redacted snapshot of retry, cache, and budget telemetry."""
        with self._telemetry_lock:
            snap = dict(self._telemetry)
        with self._session_lock:
            session_calls = self._session_calls
            session_micro = self._session_spent_micro_usd
        snap["rate_limit_wait_sec"] = round(float(snap["rate_limit_wait_sec"]), 6)
        snap["retry_sleep_sec"] = round(float(snap["retry_sleep_sec"]), 6)
        snap["idempotency_savings_usd"] = micro_usd_to_usd(int(snap["idempotency_savings_micro_usd"]))
        snap["session_calls"] = session_calls
        snap["session_spent_micro_usd"] = session_micro
        snap["session_spent_usd"] = micro_usd_to_usd(session_micro)
        snap["session_max_calls"] = self.config.session_max_calls
        snap["session_max_usd"] = self.config.session_max_usd
        snap["mock_mode"] = self.config.mock_mode
        if self.ledger is not None:
            snap["ledger"] = {
                "max_usd": self.ledger.max_usd,
                "max_micro_usd": self.ledger.max_micro_usd,
                "total_spent_usd": self.ledger.total_spent_usd,
                "total_spent_micro_usd": self.ledger.total_spent_micro_usd,
                "reserved_micro_usd": self.ledger.reserved_micro_usd,
                "remaining_usd": self.ledger.remaining_usd,
                "remaining_micro_usd": self.ledger.remaining_micro_usd,
                "ignore_mock_rows": self.ledger.ignore_mock_rows,
            }
        return redact_secrets(snap)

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
            strip_negative_syntax(shot.prompt),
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

        Gates run in this order, and a failed gate sends nothing: payload
        validation, spec-hash cache, per-session cap, ledger budget cap.
        The live path saves the sample under its real extension (.png, .jpg,
        .webp or .mp4), so the returned artifact_path may not end in .png.
        Every new result gets a ``<shot>.receipt.json`` next to the artifact.
        """
        out_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = out_dir / f"{shot.shot_id}.png"

        payload, ref_label = self.build_payload(
            shot, characters=characters, previous_frames=previous_frames
        )
        problems = validate_model_payload(shot.model, payload)
        if problems:
            raise BFLRequestValidationError(
                f"Shot '{shot.shot_id}' ({shot.model.value}) failed pre-flight validation: "
                + "; ".join(problems)
            )
        spec_hash = compute_spec_hash(shot.model, payload)

        with self._lock_for(spec_hash):
            if self.config.idempotent:
                cached = self._cached_result(shot, spec_hash, out_dir, ref_label=ref_label)
                if cached is not None:
                    return cached
            return self._generate_uncached(
                shot, artifact_path, payload, ref_label, spec_hash, characters
            )

    def _lock_for(self, spec_hash: str) -> threading.Lock:
        with self._spec_locks_guard:
            return self._spec_locks.setdefault(spec_hash, threading.Lock())

    def _cached_result(
        self,
        shot: ShotSpec,
        spec_hash: str,
        out_dir: Path,
        *,
        ref_label: str | None = None,
    ) -> GenerationResult | None:
        """Return the earlier Ready render of this exact spec if its file is intact."""
        if self.ledger is None:
            return None
        for entry in reversed(self.ledger.entries):
            if entry.get("spec_hash") != spec_hash:
                continue
            if bool(entry.get("mocked")) != self.config.mock_mode:
                continue
            if entry.get("status") != "Ready" or not entry.get("artifact_path"):
                return None
            source = Path(str(entry["artifact_path"]))
            if not source.is_file() or sha256_hex(source.read_bytes()) != entry.get("artifact_sha256"):
                return None
            target = out_dir / source.name
            if target.resolve() != source.resolve():
                target.write_bytes(source.read_bytes())
            avoided_micro = _entry_micro_usd(entry)
            if avoided_micro == 0 and (not self.config.mock_mode or self.config.charge_mock_budget):
                avoided_micro = usd_to_micro_usd(
                    planned_shot_cost_usd(shot, has_reference=ref_label is not None)
                )
            self._bump_telemetry(cache_hits=1, idempotency_savings_micro_usd=avoided_micro)
            return GenerationResult(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=str(entry.get("request_id", "")),
                status="Ready",
                artifact_path=target,
                width=shot.width,
                height=shot.height,
                seed=shot.seed,
                mocked=bool(entry.get("mocked")),
                estimated_cost_usd=0.0,
                reference_chained_from=entry.get("reference_chained_from"),
                metadata={
                    "cache_hit": True,
                    "spec_hash": spec_hash,
                    "artifact_sha256": entry.get("artifact_sha256"),
                    "reference_chained_from": entry.get("reference_chained_from"),
                    "idempotency_savings_micro_usd": avoided_micro,
                    "idempotency_savings_usd": micro_usd_to_usd(avoided_micro),
                },
            )
        return None

    def _reserve_session_budget(self, shot: ShotSpec, cost_micro: int) -> None:
        """Atomically enforce and reserve per-session call and integer micro-USD caps."""
        cfg = self.config
        with self._session_lock:
            if cfg.session_max_calls is not None and (self._session_calls + 1) > cfg.session_max_calls:
                raise SessionCapExceededError(
                    f"Session call cap reached before shot '{shot.shot_id}': "
                    f"{self._session_calls} of {cfg.session_max_calls} calls used"
                )
            if cfg.session_max_usd is not None:
                cap_micro = usd_to_micro_usd(cfg.session_max_usd)
                if (self._session_spent_micro_usd + cost_micro) > cap_micro:
                    raise SessionCapExceededError(
                        f"Session USD cap reached before shot '{shot.shot_id}': "
                        f"${micro_usd_to_usd(self._session_spent_micro_usd):.4f} + "
                        f"${micro_usd_to_usd(cost_micro):.4f} > ${cfg.session_max_usd:.4f}"
                    )
            self._session_calls += 1
            self._session_spent_micro_usd += cost_micro

    def _release_session_budget(self, cost_micro: int) -> None:
        """Roll back a per-session reservation when a request was rejected before billing."""
        with self._session_lock:
            self._session_calls = max(0, self._session_calls - 1)
            self._session_spent_micro_usd = max(0, self._session_spent_micro_usd - cost_micro)

    def _generate_uncached(
        self,
        shot: ShotSpec,
        artifact_path: Path,
        payload: dict[str, Any],
        ref_label: str | None,
        spec_hash: str,
        characters: dict[str, CharacterRef] | None,
    ) -> GenerationResult:
        estimated_cost = (
            planned_shot_cost_usd(shot, has_reference=ref_label is not None)
            if (not self.config.mock_mode or self.config.charge_mock_budget)
            else 0.0
        )
        cost_micro = usd_to_micro_usd(estimated_cost)
        self._reserve_session_budget(shot, cost_micro)
        reservation_token: str | None = None
        if self.ledger is not None:
            try:
                reservation_token = self.ledger.reserve_budget(
                    shot.shot_id, shot.model.value, estimated_cost
                )
            except Exception:
                self._release_session_budget(cost_micro)
                raise
        started = self._clock()

        if self.config.mock_mode:
            try:
                rgb = self._mock_rgb_for_shot(shot, characters=characters)
                write_solid_png(artifact_path, shot.width, shot.height, rgb)
            except Exception:
                if self.ledger is not None:
                    self.ledger.release_reservation(reservation_token)
                self._release_session_budget(cost_micro)
                raise
            self._bump_telemetry(mock_generations=1)
            req_id = hashlib.sha256(
                f"mock:{shot.shot_id}:{shot.seed}:{shot.model.value}:{ref_label or ''}".encode(
                    "utf-8"
                )
            ).hexdigest()[:16]
            result = GenerationResult(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=f"mock-{req_id}",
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
        else:
            result = self._generate_live(
                shot=shot,
                artifact_path=artifact_path,
                payload=payload,
                estimated_cost_usd=estimated_cost,
                cost_micro=cost_micro,
                reference_chained_from=ref_label,
                spec_hash=spec_hash,
                reservation_token=reservation_token,
            )
            reservation_token = None
        latency_ms = int(round((self._clock() - started) * 1000))
        artifact_sha = sha256_hex(result.artifact_path.read_bytes())
        result.metadata.update(
            {"spec_hash": spec_hash, "artifact_sha256": artifact_sha, "latency_ms": latency_ms}
        )
        receipt_path = write_render_receipt(result, payload, latency_ms=latency_ms)
        result.metadata["receipt_path"] = str(receipt_path)
        if self.ledger is not None:
            self.ledger.record(
                shot_id=shot.shot_id,
                model=shot.model.value,
                request_id=result.request_id,
                seed=shot.seed,
                estimated_cost_usd=estimated_cost,
                mocked=result.mocked,
                status=result.status,
                provider_cost=result.metadata.get("provider_cost"),
                spec_hash=spec_hash,
                artifact_path=str(result.artifact_path),
                artifact_sha256=artifact_sha,
                latency_ms=latency_ms,
                reference_chained_from=ref_label,
                reservation_token=reservation_token,
            )
        return result

    # ------------------------------------------------------------------ HTTP

    def _redact(self, text: str) -> str:
        secret = os.environ.get(self.config.api_key_env, "").strip()
        extra = (secret,) if len(secret) >= 6 else ()
        return str(redact_secrets(text, extra_secrets=extra))

    def get_credits(self) -> dict[str, float]:
        """Read-only GET /v1/credits probe returning current credit count and USD equivalent."""
        api_key = self._resolve_api_key()
        endpoint = f"{self.config.base_url.rstrip('/')}/v1/credits"
        req = urlrequest.Request(endpoint, headers={"x-key": api_key, "accept": "application/json"})
        data = self._request_json_with_retry(req, timeout=30.0)
        credits = float(data.get("credits", 0.0))
        return {"credits": credits, "usd": round(credits * 0.01, 4)}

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

        Only 429/502/503/504, network errors and bad JSON are retried, with
        exponential backoff and full jitter (sleep a random time in [0, delay]).
        429 honours Retry-After. Any other 4xx/5xx is final and raised with the
        response body, key redacted.
        """
        last_err: Exception | None = None
        delay = max(0.05, self.config.poll_interval_sec)
        attempts = max(1, self.config.max_retries)
        for attempt in range(attempts):
            wait = self._full_jitter(delay)
            retry_kind: str | None = None
            try:
                with urlrequest.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urlerror.HTTPError as exc:
                body = self._http_error_body(exc)
                if exc.code not in RETRYABLE_HTTP_STATUSES:
                    self._bump_telemetry(api_errors=1)
                    raise BFLAPIError(
                        f"BFL API returned HTTP {exc.code} for {req.full_url}: {body}",
                        status_code=exc.code,
                        body=body,
                    ) from None
                if exc.code == 429:
                    wait = self._retry_after_sec(exc, delay)
                    retry_kind = "retries_429"
                else:
                    retry_kind = "retries_5xx"
                last_err = BFLAPIError(f"HTTP {exc.code}: {body}", status_code=exc.code, body=body)
            except (urlerror.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                retry_kind = "retries_network"
                last_err = exc
            if attempt + 1 >= attempts:
                break
            if retry_kind is not None:
                self._bump_telemetry(**{retry_kind: 1, "retry_sleep_sec": wait})
            self._sleep(wait)
            delay = min(self.config.max_poll_interval_sec, delay * self.config.backoff_factor)
        raise RuntimeError(f"BFL API request failed after retries: {last_err}") from last_err

    def _full_jitter(self, delay: float) -> float:
        """AWS-style full jitter: a uniform random wait in [0, delay]."""
        return self._rng.uniform(0.0, max(0.0, delay))

    def _jittered_poll_delay(self, delay: float) -> float:
        ratio = max(0.0, min(0.9, self.config.poll_jitter_ratio))
        if ratio == 0.0:
            return delay
        return delay * self._rng.uniform(1.0 - ratio, 1.0 + ratio)

    def _submit_once(self, req: urlrequest.Request, shot_id: str) -> dict[str, Any]:
        """POST a generation job exactly once.

        A POST that times out may already be accepted and billed, so it is never
        repeated. The only retry is HTTP 429, where BFL has refused the job.
        """
        attempts = max(1, self.config.max_retries)
        delay = max(0.05, self.config.poll_interval_sec)
        for attempt in range(attempts):
            waited = self._submit_bucket.acquire()
            self._bump_telemetry(submits_attempted=1, rate_limit_wait_sec=waited)
            try:
                with urlrequest.urlopen(req, timeout=30.0) as resp:
                    raw = resp.read()
            except urlerror.HTTPError as exc:
                body = self._http_error_body(exc)
                if exc.code == 429 and attempt + 1 < attempts:
                    sleep_sec = self._retry_after_sec(exc, delay)
                    self._bump_telemetry(retries_429=1, retry_sleep_sec=sleep_sec)
                    self._sleep(sleep_sec)
                    delay = min(self.config.max_poll_interval_sec, delay * self.config.backoff_factor)
                    continue
                self._bump_telemetry(api_errors=1)
                hint = " (out of credits)" if exc.code == 402 else ""
                raise BFLAPIError(
                    f"BFL submit for shot '{shot_id}' was rejected with HTTP {exc.code}{hint}: {body}",
                    status_code=exc.code,
                    body=body,
                ) from None
            except (urlerror.URLError, TimeoutError, OSError) as exc:
                self._bump_telemetry(submit_uncertain=1)
                raise BFLSubmitUncertainError(
                    f"BFL submit for shot '{shot_id}' got no response ({self._redact(str(exc))}). "
                    "The job may already be accepted and billed. Check the BFL dashboard before "
                    "rerunning. This client will not POST it again on its own."
                ) from None
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._bump_telemetry(submit_uncertain=1)
                raise BFLSubmitUncertainError(
                    f"BFL submit for shot '{shot_id}' returned a body that is not JSON. "
                    "The job may already be accepted and billed. Check the BFL dashboard."
                ) from None
        self._bump_telemetry(api_errors=1)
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
                wait = self._full_jitter(delay)
                self._bump_telemetry(retries_network=1, retry_sleep_sec=wait)
                self._sleep(wait)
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
        cost_micro: int,
        reference_chained_from: str | None,
        spec_hash: str | None = None,
        reservation_token: str | None = None,
    ) -> GenerationResult:
        try:
            api_key = self._resolve_api_key()
        except Exception:
            if self.ledger is not None:
                self.ledger.release_reservation(reservation_token)
            self._release_session_budget(cost_micro)
            raise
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
            # Job may be billed: transition reservation into SubmitUncertain ledger row
            # and keep session spend charged.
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
                    spec_hash=spec_hash,
                    reservation_token=reservation_token,
                )
            raise
        except Exception:
            # Explicit HTTP rejection (e.g. 400/401/402/422/500): BFL did not bill the job.
            if self.ledger is not None:
                self.ledger.release_reservation(reservation_token)
            self._release_session_budget(cost_micro)
            raise

        polling_url = submit_data.get("polling_url")
        request_id = str(submit_data.get("id", "unknown"))
        provider_cost = submit_data.get("cost")
        if not polling_url:
            if self.ledger is not None:
                self.ledger.release_reservation(reservation_token)
            self._release_session_budget(cost_micro)
            raise RuntimeError(f"BFL API did not return polling_url for {shot.shot_id}")
        self._bump_telemetry(submits_succeeded=1)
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
                spec_hash=spec_hash,
                reservation_token=reservation_token,
            )
        result = self.poll_accepted_job(
            shot=shot,
            artifact_path=artifact_path,
            request_id=request_id,
            polling_url=str(polling_url),
            estimated_cost_usd=estimated_cost_usd,
            reference_chained_from=reference_chained_from,
            record_ready=False,
            spec_hash=spec_hash,
        )
        if result.metadata.get("provider_cost") is None and provider_cost is not None:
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
        spec_hash: str | None = None,
    ) -> GenerationResult:
        """Poll an already accepted job and download its sample. Does not POST."""
        api_key = self._resolve_api_key()
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        deadline = self._clock() + self.config.timeout_sec
        poll_delay = max(0.01, self.config.poll_interval_sec)
        polls = 0
        while self._clock() < deadline:
            polls += 1
            poll_req = urlrequest.Request(polling_url, headers={"x-key": api_key})
            result = self._request_json_with_retry(poll_req, timeout=30.0)
            status = str(result.get("status", "Pending"))
            if status == "Ready":
                sample_url = result["result"]["sample"]
                settled_cost = result.get("cost")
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
                artifact_sha = sha256_hex(data)
                meta: dict[str, Any] = {
                    "sample_url": sample_url,
                    "polls": polls,
                    "format": extension.lstrip("."),
                    "reference_chained_from": reference_chained_from,
                    "resumed_pending": record_ready,
                    "artifact_sha256": artifact_sha,
                }
                if spec_hash is not None:
                    meta["spec_hash"] = spec_hash
                if settled_cost is not None:
                    meta["provider_cost"] = settled_cost
                    meta["settled_cost_credits"] = settled_cost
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
                    metadata=meta,
                )
                if record_ready:
                    self._bump_telemetry(pending_resumes=1)
                    if self.ledger is not None:
                        self.ledger.record(
                            shot_id=shot.shot_id,
                            model=shot.model.value,
                            request_id=request_id,
                            seed=shot.seed,
                            estimated_cost_usd=estimated_cost_usd,
                            mocked=False,
                            status="Ready",
                            polling_url=polling_url,
                            provider_cost=settled_cost,
                            spec_hash=spec_hash,
                            artifact_path=str(final_path),
                            artifact_sha256=artifact_sha,
                            reference_chained_from=reference_chained_from,
                        )
                return generated
            if status not in IN_PROGRESS_STATUSES:
                self._bump_telemetry(terminal_errors=1)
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
                        spec_hash=spec_hash,
                    )
                detail = self._redact(json.dumps(result)[:1000])
                raise BFLTerminalStatusError(
                    f"BFL generation failed for {shot.shot_id}: status={status!r} {detail}",
                    status=status,
                )
            remaining = deadline - self._clock()
            if remaining <= 0:
                break
            self._sleep(min(remaining, self._jittered_poll_delay(poll_delay)))
            poll_delay = min(
                self.config.max_poll_interval_sec,
                poll_delay * self.config.backoff_factor,
            )

        raise TimeoutError(
            f"Timed out waiting for BFL generation of shot '{shot.shot_id}' after "
            f"{self.config.timeout_sec:g}s ({polls} polls, request {request_id}). The ledger row "
            "stays Pending, so the next run polls the same job instead of paying again."
        )
