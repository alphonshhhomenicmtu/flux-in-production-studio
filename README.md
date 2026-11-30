# FLUX: In Production: Studio Pipeline and Storyboard Studio

Pre-build production pipeline and interactive Storyboard and Shot-Continuity Studio for **Encode Club x Black Forest Labs, FLUX: In Production** (Nov 30 to Dec 11, 2026).

- **Live Storyboard Studio (GitHub Pages):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/ (HTTP 200 on 2026-11-28)
- **Production & Continuity Pitch Deck (PDF):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/flux-production-deck.pdf (`docs/flux-production-deck.pdf`)
- **1080p/24fps Pipeline Reel (YouTube):** https://www.youtube.com/watch?v=ravl_6X0nKE (oEmbed HTTP 200 on 2026-11-28)
- **GitHub Repository:** https://github.com/alphonshhhomenicmtu/flux-in-production-studio
- **License:** Apache-2.0 ([LICENSE](./LICENSE))

## 30-Second Judge Quickstart

```bash
# 1. Run full automated QA & pipeline tests (101/101 passing, $0 spend)
uv run --with pytest pytest -q

# 1b. Score naive (Hell) vs compiled (Heaven) payloads; writes evals/results.json + web/eval-data.js
uv run python -m src.cli eval --storyboard examples/babelsberg_heaven_hell.json --rtl-package \
  --out evals/results.json --web-out web/eval-data.js

# 2. Generate a full 1080p/24fps storyboard + manifest in offline mock mode ($0 spend)
uv run python -m src.cli run --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --mock

# 3. Exercise the Credit-Cap Cost Ledger & resume-safe BFL runner ($0 mock)
uv run python scripts/run_bfl_production.py --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --max-usd 250.0 --mock

# 4. Dry-run the RTL credit package under the $5 smoke cap ($0, no network)
uv run python scripts/run_real_rtl_credits.py --out dist/rtl_dry --max-usd 5
```

`uv run --with pytest pytest -q` on 2026-12-01: **101 passed** in ~31s. That covers resume without re-billing (PNG and JPEG samples), dry-run ledger isolation, FFmpeg EBU R128 `-14.2 LUFS` loudness, the pre-credit red-team fixes, and the guardrails below (validator, retry classes, poll deadline, token bucket, session caps, spec-hash cache, receipts, evaluator). No BFL credits have been spent yet; every number on this page comes from offline runs. A `tests/conftest.py` guard strips `BFL_API_KEY` and blocks `urlopen` in every test, so the suite cannot spend credits even with a real key exported. There is no `SUBMISSION_READY.md` in this repo; this README is the judge-facing note.

## Spend Safety (what stops a wasted or double-billed call)

- **Live is opt-in.** Both runners stay offline unless you pass `--live`, and `--live` without `BFL_API_KEY` refuses to start. An exported key alone never spends money. `run_bfl_production.py --smoke` caps a first run at $5 and one shot.
- **The submit POST is sent once.** If it times out, the client writes a `SubmitUncertain` ledger row (still counted against the cap) and stops. The RTL runner will not POST that shot again until you check the BFL dashboard and pass `--resubmit <SHOT_ID>`. Only HTTP 429 (BFL refused the job) is retried, honouring `Retry-After`.
- **4xx fails fast with the reason.** 402/403/422 are not retried, and the response body is kept with the key redacted. Polling stops at the first `Request Moderated`, `Content Moderated`, `Task not found` or `Error` and records that status.
- **Real output formats.** Still models request `output_format: png`. Every sample is sniffed by magic bytes and saved as `.png`, `.jpg`, `.webp` or `.mp4`, and resume accepts all four, so a JPEG never triggers a re-bill.
- **Per-model schemas.** FLUX.2 [pro] gets width/height rounded up to multiples of 16 (1920x1088). Kontext gets `aspect_ratio` and `input_image`. Ultra gets `aspect_ratio` and `image_prompt`. The video shot carries the anchor as `input_image`.
- **One bad shot does not lose the paid ones.** A failed still is marked `status: failed` in the manifest and the run continues. A failed video shot is replaced by an ffmpeg push-in on the anchor, labelled `"fallback": "ffmpeg_push_in"` (never passed off as FLUX video). If the anchor fails, the run stops before paying for shots that would chain from it.
- **Nothing invalid leaves the machine.** Before the budget check, every payload goes through a per-model validator: seed in `[0, 2^32-1]`, `safety_tolerance` in `[0, 6]`, `prompt_upsampling` must be `false`, FLUX.2 width/height must be multiples of 16 and at most 4 MP, Kontext/Ultra must send `aspect_ratio` (no width/height) inside the model's range, and the prompt must not carry `--no`/`--ar` flags or a "negative prompt:" clause. Those are stripped from the brief while compiling, because FLUX has no negative prompt and reads "--no fog" as a request for fog.
- **`prompt_upsampling` is locked off** on FLUX.2, Kontext and Ultra, so the compiled prompt is the prompt BFL runs and seeds stay comparable.
- **Same spec, one bill.** Each request gets `spec_hash = sha256(model + canonical payload)`, with reference images replaced by their own SHA-256. If the ledger already has a Ready row for that hash and the file on disk still matches its recorded SHA-256, the client returns that file and sends nothing. A per-hash lock means two threads asking for the same spec produce one POST. A restarted process gets the same behaviour from the ledger.
- **Retry classes.** GETs retry only on 429, 502, 503, 504, network errors and unparseable JSON, using exponential backoff with full jitter. 400/401/402/403/404/422 and 500 fail on the first answer.
- **Polling has a hard deadline.** The client polls the exact `polling_url` BFL returned, with a jittered, growing interval, and never sleeps past `timeout_sec`. On timeout the ledger row stays `Pending`, so the next run polls the same job.
- **Rate and session caps.** A token bucket spaces out submits (24/min, burst 4 by default). `session_max_calls` and `session_max_usd` cap one process on top of the ledger's global `--max-usd`.
- **Render receipts.** Every new result writes `<frame>.receipt.json`: spec hash, compiled prompt, payload (images as hashes), seed, request id, artifact SHA-256 and bytes, estimated and provider cost, latency. It never holds the API key or the signed sample URL, which expires.
- **Continuity from decoded pixels.** `src/consistency.py` decodes real pixels (ffmpeg thumbnail, or a pure-Python PNG decoder that undoes the row filters), compares each still with the anchor frame (`anchor_drift`), and gates resolution on aspect and scale, since the assembler scales every frame to 1080p.

`flux-3-video`, the FLUX.2 per-megapixel rates, the 4 MP limit and the Kontext/Ultra aspect ranges are unconfirmed. Check them on docs.bfl.ai before the first billed call. A wrong limit costs nothing: BFL rejects the request with a 4xx before billing.

## Heaven vs Hell: spec-adherence eval (`src/evaluator.py`)

The title is the test. For every shot the harness compiles two requests from the same storyboard:

- **Hell:** the naive single call. Raw brief text, no seed, the storyboard's 1920x1080 sent as-is, `prompt_upsampling: true`, no camera, lighting, palette or reference.
- **Heaven:** the exact payload `BFLClient` sends.

Both are scored on the same 10 checks (schema valid, seed locked, upsampling off, frame spec, anchor hex tokens, camera and lighting directives, continuity reference, no negative syntax, quoted text verbatim). The Heaven arm is then rendered twice through the offline fixture path, and those frames are checked for format, frame size, byte-identical reruns, receipt hash, and the primary anchor colour within CIEDE2000 5.0. The CIEDE2000 code is tested against the Sharma et al. reference pairs.

Committed results (`evals/results.json`, 2026-12-01, offline fixtures):

| Track | Hell checks | Heaven checks | Heaven artifact checks | Planned live cost |
| --- | --- | --- | --- | --- |
| Studio Babelsberg, 3 shots | 3/25 | 25/25 | 15/15 | $0.645 |
| RTL credit package, 6 shots | 6/52 | 52/52 | 30/30 | $0.850 |

What this does and does not show: the payload columns are a real measurement of what we send. The artifact column proves the plumbing on solid-colour fixtures, not FLUX image quality. With fixtures, the harness also catches a miss: `examples/rtl_stortebeker.json` shot `RTL_001` lands at dE2000 5.9 and is marked FAIL (see `tests/test_hardening.py`). A test fails if the committed results or `web/eval-data.js` drift from what the code produces.

## Not done yet

- **Real frames.** OCR on quoted text, identity similarity and the Hell-vs-Heaven comparison on actual FLUX output all need the credit grant. The harness reads `--live-ledger` and the web badge switches to "LIVE BFL API" once the ledger has Ready rows.
- **Webhooks.** BFL can call a `webhook_url` instead of being polled. These are CLI batch runs with no public endpoint to receive the callback, so the client polls with a hard deadline instead.
- **Durable storage.** Samples are downloaded the moment a job is Ready and kept on local disk with a SHA-256 in the receipt and ledger. There is no S3/R2 upload.
- **Model tiers.** `flux-2-klein` draft gating and Kontext repair loops are not wired in.

## Architecture Flow

```text
[1. Storyboard JSON] -> src/storyboard.py (1080p/24fps, Camera Rig, FLUX Model Routing)
        │
        ▼
[2. BFL FLUX Client] -> src/bfl_client.py (validator, spec-hash cache, caps, polling_url, receipts, $0 mock)
        │
        ▼
[3. Continuity Guard] -> src/consistency.py (Anchor Palette / Luminance / Resolution Gate)
        │
        ▼
[4. Cinema Assembler] -> src/assembler.py (1920x1080 @ 24fps yuv420p + EBU R128 -14.2 LUFS)
        │
        ▼
[5. Broadcast QA]     -> src/master_qa.py + web/ (ffprobe / ebur128 Audit + Interactive Studio)
        │
        ▼
[6. Spec Eval]        -> src/evaluator.py (Hell vs Heaven payload checks + fixture artifact checks)
```

## Components

1. **Storyboard Schema (`src/storyboard.py`)**: Validated multi-shot JSON schema (`Storyboard`, `ShotSpec`, `CharacterRef`) enforcing 1080p aspect ratio, 24fps timing, camera rig/lighting keys, and FLUX model routing (`flux-pro-1.1-ultra`, `flux-kontext-pro`, `flux-2-pro`, `flux-3-video`).
2. **BFL FLUX API Client & Credit-Cap Ledger (`src/bfl_client.py`)**: Official async polling client (`api.bfl.ai/v1/...` with `x-key` auth, exponential backoff, seed locking, and `FLUX-Kontext` / `FLUX-2-Pro` reference chaining) plus a **Credit-Cap Cost Ledger** (`--max-usd 250.0`, JSONL spend tracking, submit-once POST, per-model payloads) and a **deterministic offline mock mode** at **$0 spend**.
3. **Character & Palette Consistency Guard (`src/consistency.py`)**: Decodes real pixels and checks generated keyframes against the anchor frame, anchor palette, and an aspect/scale resolution gate to catch identity or lighting drift before video assembly.
4. **1080p / 24fps Cinema Assembler (`src/assembler.py`)**: Builds an FFmpeg filtergraph & command plan for **1920x1080 @ 24fps (`yuv420p`)** with **EBU R128 `-14 LUFS`** loudness normalization and exports a reproducible `shot_manifest.json`.
5. **Broadcast Mastering QA Auditor (`src/master_qa.py`)**: Verifies rendered MP4 masters (`1920x1080`, `24 fps`, duration bounds, `-14.2 ± 1.0 LUFS` via `ffprobe`/`ffmpeg ebur128`) and generates storyboard contact sheets & `qa_report.json`.
6. **Interactive Storyboard Studio (`web/`)**: Static web app with no API key. A badge at the top says whether the data came from offline fixtures or the live BFL API. It shows the Hell-vs-Heaven payloads side by side with every check, and a credit meter (live spend, planned spend per pass, hard cap), all read from the generated `web/eval-data.js`. It also visualizes both example productions (**Studio Babelsberg, Threshold: Heaven or Hell** and **RTL, Störtebeker: Equal Sharers**) with a 24fps shot timeline, consistency anchor matrix, `-14 LUFS` mastering readout, FLUX prompt-diff inspector, and exportable `shot_manifest.json`.

## Preview Frames (`docs/frames/`)

- `docs/frames/bb_001.png`: Studio Babelsberg `BB_001` offline preview (studio plate is not in this repo)
- `docs/frames/bb_002.png`: Studio Babelsberg `BB_002` (Splat Cloud-Break Transition)
- `docs/frames/bb_003.png`: Studio Babelsberg `BB_003` (Infernal Fracture and Fire)
- `docs/frames/rtl_001.png`: RTL Störtebeker `RTL_001` from `examples/rtl_stortebeker.json` (North Sea Gale Cold Open). The Nov 30 credit runner (`scripts/run_real_rtl_credits.py`) uses its own ids: `RTL_ANCHOR`, `RTL_K01`, `RTL_F02`, `RTL_K03`, `RTL_F04`, `RTL_VID`.

All preview frames above are offline mock or synthetic renders, not FLUX output.
