# FLUX: In Production: Studio Pipeline and Storyboard Studio

Pre-build production pipeline and interactive Storyboard and Shot-Continuity Studio for **Encode Club x Black Forest Labs, FLUX: In Production** (Nov 30 to Dec 11, 2026).

- **Live Storyboard Studio (GitHub Pages):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/ (HTTP 200)
- **Character & Look Continuity Contact Sheet (16:9 PNG):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/babelsberg-continuity-contact-sheet.png (`web/babelsberg-continuity-contact-sheet.png`, offline pre-vis fixture sheet)
- **Production & Continuity Pitch Deck (PDF):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/flux-production-deck.pdf (`docs/flux-production-deck.pdf`)
- **1080p/24fps Pipeline Reel (YouTube):** https://www.youtube.com/watch?v=ravl_6X0nKE (oEmbed HTTP 200)
- **GitHub Repository:** https://github.com/alphonshhhomenicmtu/flux-in-production-studio
- **License:** Apache-2.0 ([LICENSE](./LICENSE))

## 30-Second Judge Quickstart

```bash
# 1. Run full automated QA & pipeline tests (125/125 passing, $0 spend)
uv run --with pytest pytest -q

# 1b. Score naive (Hell) vs compiled (Heaven) payloads; writes evals/results.json + web/eval-data.js
uv run python -m src.cli eval --storyboard examples/babelsberg_heaven_hell.json --rtl-package \
  --out evals/results.json --web-out web/eval-data.js

# 2. Generate the 8-shot Studio Babelsberg Final Cut (58s, 1,392 frames @ 24fps) + continuity & editorial bundle ($0 mock)
uv run python scripts/run_bfl_production.py --storyboard examples/babelsberg_final_8shot.json --out dist/babelsberg_final --max-usd 150.0 --mock

# 3. Audit shot-to-shot continuity (CIEDE2000, SSIM, Bhattacharyya histogram, exposure dL*) & export NLE bundle (.edl / .otio / .csv)
uv run python -m src.cli audit-continuity --storyboard examples/babelsberg_final_8shot.json --frames-dir dist/babelsberg_final/frames --out dist/babelsberg_final/continuity_report.json
uv run python -m src.cli export-editorial --storyboard examples/babelsberg_final_8shot.json --out-dir dist/babelsberg_final/editorial --continuity-report dist/babelsberg_final/continuity_report.json

# 4. Dry-run the RTL credit package under the $5 smoke cap ($0, no network)
uv run python scripts/run_real_rtl_credits.py --out dist/rtl_dry --max-usd 5
```

`python3 -m pytest -q` on 2026-12-07: **125 passed** with zero third-party runtime dependencies (`dependencies = []`). That covers resume without re-billing (PNG and JPEG samples), dry-run ledger isolation, FFmpeg EBU R128 `-14.2 LUFS` loudness, verified live BFL OpenAPI request schemas and pricing, exact integer micro-USD budget accounting, recursive secret redaction, Gaussian Structural SSIM, pure-Python Hell-vs-Heaven comparison grid export, quantitative sequence continuity auditing (`src/continuity_audit.py`), NLE editorial exports (`src/editorial_export.py` — CMX 3600 `.edl`, OpenTimelineIO `.otio`, and formula-safe shot-sheet `.csv`), the full 8-shot Studio Babelsberg Final Cut (`examples/babelsberg_final_8shot.json`), Web Studio headless runtime checks, and the guardrails below. No BFL credits have been spent yet; every number on this page comes from offline runs. A `tests/conftest.py` guard strips `BFL_API_KEY` and blocks `urlopen` in every test, so the suite cannot spend credits even with a real key exported. There is no `SUBMISSION_READY.md` in this repo; this README is the judge-facing note.

## Spend Safety (what stops a wasted or double-billed call)

- **Live is opt-in.** Both runners stay offline unless you pass `--live`, and `--live` without `BFL_API_KEY` refuses to start. An exported key alone never spends money. `run_bfl_production.py --smoke` caps a first run at $5 and one shot. `BFLClient.get_credits()` checks `GET /v1/credits` (1 credit = $0.01 USD) before billing.
- **Exact integer micro-USD accounting.** `CreditCapLedger` tracks spend and caps in integer micro-USD (`1 USD = 1,000,000 micro-USD`) so cumulative totals across large runs never drift from binary floating-point rounding, and scrubs secrets recursively (including dicts, lists, tuples, and sets) before writing JSONL or receipts.
- **The submit POST is sent once.** If it times out, the client writes a `SubmitUncertain` ledger row (still counted against the cap) and stops. The RTL runner will not POST that shot again until you check the BFL dashboard and pass `--resubmit <SHOT_ID>`. Only HTTP 429 (BFL refused the job) is retried, honouring `Retry-After`.
- **4xx fails fast with the reason.** 402/403/422 are not retried, and the response body is kept with the key redacted. Polling treats `Pending`, `Queued`, `Processing`, `Reasoning`, and `Generating` as in-progress (matching `/v1/get_result`'s `StatusResponse` enum), captures settled `cost` on `Ready`, and stops immediately on terminal statuses (`Request Moderated`, `Content Moderated`, `No Card Generated`, `Task not found`, `Error`).
- **Real output formats.** Still models that support `output_format` request PNG explicitly. Every sample is sniffed by magic bytes and saved as `.png`, `.jpg`, `.webp` or `.mp4`, and resume accepts all four, so a JPEG never triggers a re-bill.
- **Verified per-model OpenAPI schemas (checked against `api.bfl.ai/openapi.json` and `bfl.ai/pricing` on 2026-12-04):**
  - `flux-2-pro`: `width`/`height` multiples of 16 (`>= 64`, max 4 MP), **`disable_pup: true`** (BFL's FLUX.2 parameter to disable default prompt upsampling), `safety_tolerance` `0–5`, reference in `input_image`, billed at `$0.03` first MP + `$0.015` per additional MP + `$0.015/MP` per reference.
  - `flux-2-klein-9b`: `width`/`height` multiples of 16 (`>= 64`, max 4 MP), `safety_tolerance` `0–5`, reference in `input_image`, billed at `$0.015` first MP + `$0.002/MP`.
  - `flux-kontext-pro`: `aspect_ratio` (`9:21`–`21:9`), `prompt_upsampling: false`, `safety_tolerance` `0–6`, reference in `input_image`, `$0.04`/image.
  - `flux-pro-1.1-ultra`: `aspect_ratio` (`9:21`–`21:9`), `raw: false`, `prompt_upsampling: false`, `safety_tolerance` `0–6`, reference in `image_prompt`, `$0.06`/image.
  - `flux-3-video`: strict `additionalProperties: false` schema — `mode: "i2v"` with `keyframes` (or `mode: "t2v"` without a reference), `aspect_ratio`, integer `duration` in `5–20`, `resolution: "hd"`, `generate_audio: true`, `safety_tolerance` `0–4`, no `seed` or `input_image`, billed per second (`$0.15/s` HD, `$0.24/s` FHD, `$0.06/s` HD draft).
  - `flux-3-image` / `flux-3-image-klein`: `width`/`height`, `safety_tolerance` `0–4`, references in `images`, equal-area tier pricing (`$0.041`–`$0.607` / `$0.008`–`$0.036`).
- **One bad shot does not lose the paid ones.** A failed still is marked `status: failed` in the manifest and the run continues. A failed video shot is replaced by an ffmpeg push-in on the anchor, labelled `"fallback": "ffmpeg_push_in"` (never passed off as FLUX video). If the anchor fails, the run stops before paying for shots that would chain from it.
- **Nothing invalid leaves the machine.** Before the budget check, every payload goes through a per-model validator enforcing exact OpenAPI bounds, prompt length, optional `webhook_url` URI format, and stripping Midjourney/SD `--no`/`--ar` flags and `negative prompt:` clauses (FLUX has no negative prompt and reads `--no fog` as a request for fog).
- **Same spec, one bill.** Each request gets `spec_hash = sha256(model + canonical payload)`, with reference images (`input_image`, `image_prompt`, `keyframes`, `images`) replaced by their own SHA-256. If the ledger already has a Ready row for that hash and the file on disk still matches its recorded SHA-256, the client returns that file and sends nothing. A per-hash lock means two threads asking for the same spec produce one POST. A restarted process gets the same behaviour from the ledger.
- **Retry classes.** GETs retry only on 429, 502, 503, 504, network errors and unparseable JSON, using exponential backoff with full jitter. 400/401/402/403/404/422 and 500 fail on the first answer.
- **Polling has a hard deadline.** The client polls the exact `polling_url` BFL returned, with a jittered, growing interval, and never sleeps past `timeout_sec`. On timeout the ledger row stays `Pending`, so the next run polls the same job.
- **Rate and session caps.** A token bucket spaces out submits (24/min, burst 4 by default). `session_max_calls` and `session_max_usd` cap one process on top of the ledger's global `--max-usd`.
- **Render receipts.** Every new result writes `<frame>.receipt.json`: spec hash, compiled prompt, payload (images as hashes), seed, request id, artifact SHA-256 and bytes, estimated USD + micro-USD and provider cost, latency. It never holds the API key or the signed sample URL, which expires.
- **Continuity, SSIM, and comparison grids from decoded pixels.** `src/consistency.py` decodes real pixels (ffmpeg thumbnail or pure-Python PNG decoder with row filters undone), `src/evaluator.py` computes guarded Sharma (2005) CIEDE2000 and pure-Python Gaussian Structural SSIM, and `src/comparison_grid.py` exports deterministic Hell-vs-Heaven side-by-side PNG grids with anchor swatches, `dE00`, `SSIM`, cost, and `PASS/FAIL` badges.

## Heaven vs Hell: spec-adherence eval (`src/evaluator.py`)

The title is the test. For every shot the harness compiles two requests from the same storyboard:

- **Hell:** the naive single call. Raw brief text, no seed, the storyboard's 1920x1080 sent as-is, `prompt_upsampling: true`, no camera, lighting, palette or reference.
- **Heaven:** the exact OpenAPI-verified payload `BFLClient` sends.

Both are scored on the same 10 checks (schema valid, seed locked where supported, upsampling disabled via `disable_pup` or `prompt_upsampling`, frame/video spec, anchor hex tokens, camera and lighting directives, continuity reference, no negative syntax, quoted text verbatim). The Heaven arm is then rendered twice through the offline fixture path, and those frames are checked for format, frame size, byte-identical reruns (plus `repro_ssim`), receipt hash, and the primary anchor colour within CIEDE2000 5.0. The CIEDE2000 code is tested against the Sharma et al. reference pairs.

Committed results (`evals/results.json`, 2026-12-04, offline fixtures, verified live BFL pricing):

| Track | Hell checks | Heaven checks | Heaven artifact checks | Planned live cost |
| --- | --- | --- | --- | --- |
| Studio Babelsberg, 3 shots | 3/24 | 24/24 | 15/15 | $0.895 |
| RTL credit package, 6 shots | 6/51 | 51/51 | 30/30 | $1.550 |

What this does and does not show: the payload columns are a real measurement of what we send. The artifact column proves the plumbing on solid-colour fixtures, not FLUX image quality. With fixtures, the harness also catches a miss: `examples/rtl_stortebeker.json` shot `RTL_001` lands at dE2000 5.9 and is marked FAIL (see `tests/test_hardening.py`). A test fails if the committed results or `web/eval-data.js` drift from what the code produces.

## Not done yet

- **Real frames.** Live FLUX renders for *Threshold: Heaven or Hell*, OCR on quoted text, and real Hell-vs-Heaven visual comparison grids activate next as soon as the $50 BFL starter credit is redeemed on `dashboard.bfl.ai`. The harness reads `--live-ledger` and the web badge switches to "LIVE BFL API" once the ledger has Ready rows.
- **Webhooks.** BFL supports optional `webhook_url` + `webhook_secret` callbacks (validated by `validate_model_payload`). CLI batch runs have no public callback endpoint, so the client polls `polling_url` with a hard deadline by default.
- **Durable storage.** Samples are downloaded immediately when `Ready` (before signed URL expiry) and stored locally with SHA-256 receipts. There is no S3/R2 upload.
- **Automated draft-to-hero loop.** `flux-2-klein-9b` and `flux-3-image-klein` schemas/pricing are wired into `BFLClient`; the multi-stage draft sweep + hero promotion runner executes in the live shoot phase.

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

1. **Storyboard Schema (`src/storyboard.py`)**: Validated multi-shot JSON schema (`Storyboard`, `ShotSpec`, `CharacterRef`) enforcing 1080p aspect ratio, 24fps timing, camera rig/lighting keys, and verified BFL model routing (`flux-pro-1.1-ultra`, `flux-kontext-pro`, `flux-2-pro`, `flux-2-klein-9b`, `flux-3-image`, `flux-3-image-klein`, `flux-3-video`).
2. **BFL FLUX API Client & Micro-USD Credit-Cap Ledger (`src/bfl_client.py`)**: Async polling client (`api.bfl.ai/v1/...` with `x-key` auth, `GET /v1/credits` probe, exponential backoff with jitter, OpenAPI-verified per-model schemas, and reference chaining) plus an exact integer micro-USD **Credit-Cap Cost Ledger** (`--max-usd 250.0`, secret-redacted JSONL spend tracking, submit-once POST) and a **deterministic offline mock mode** at **$0 spend**.
3. **Character & Palette Consistency Guard (`src/consistency.py`)**: Decodes real pixels and checks generated keyframes against the anchor frame, anchor palette, and an aspect/scale resolution gate to catch identity or lighting drift before video assembly.
4. **1080p / 24fps Cinema Assembler (`src/assembler.py`)**: Builds an FFmpeg filtergraph & command plan for **1920x1080 @ 24fps (`yuv420p`)** with **EBU R128 `-14 LUFS`** loudness normalization and exports a reproducible `shot_manifest.json`.
5. **Broadcast Mastering QA Auditor (`src/master_qa.py`)**: Verifies rendered MP4 masters (`1920x1080`, `24 fps`, duration bounds, `-14.2 ± 1.0 LUFS` via `ffprobe`/`ffmpeg ebur128`) and generates storyboard contact sheets & `qa_report.json`.
6. **Spec Evaluator & Pure-Python Comparison Grid (`src/evaluator.py`, `src/comparison_grid.py`)**: Scores Hell vs. Heaven payloads, runs guarded Sharma (2005) CIEDE2000 + Gaussian Structural SSIM, and renders deterministic side-by-side PNG comparison grids with anchor hex swatches, `dE00`, `SSIM`, cost, and `PASS/FAIL` badges.
7. **Quantitative Sequence Continuity Auditor (`src/continuity_audit.py`)**: Evaluates decoded frames across adjacent cuts and shared character anchor links using CIELAB mean `(L*, a*, b*)`, BT.709 luminance, p90-p10 contrast, highlight clip / shadow crush ratios, warmth index, Gaussian full-frame & center-crop SSIM, and Bhattacharyya RGB histogram similarity. Distinguishes intentional lighting-register shifts (e.g., Heaven zenith to Hell molten) from accidental exposure drift and emits deterministic `continuity_report.json` repair queues targeting `flux-kontext-pro` or `flux-2-pro`.
8. **Studio Editorial Handoff Exporter (`src/editorial_export.py`)**: Exports 24fps non-drop-frame SMPTE (`01:00:00:00`) **CMX 3600 `.edl`** (with GREEN/RED continuity locators), **ASWF OpenTimelineIO `.otio`** (`Timeline.1` video + EBU R128 `-14.2 LUFS` audio track + FLUX provenance metadata), and **RFC-4180 formula-safe Shot-Sheet `.csv`** for DaVinci Resolve, Avid Media Composer, Premiere Pro, and producer spreadsheets.
9. **Interactive Storyboard Studio (`web/`)**: Static web app with no API key. A badge at the top says whether the data came from offline fixtures or the live BFL API. It covers three tracks (**Studio Babelsberg 3-Shot Eval**, **Studio Babelsberg 8-Shot Final Cut — 58s / 1,392 frames**, and **RTL Störtebeker**), with side-by-side Hell-vs-Heaven payload diffs, a credit meter plus an interactive `$150` top-up spend simulator, a 24fps shot timeline, a **Filmstrip & Shot-to-Shot Continuity QC Workbench** (live Sharma CIEDE2000, exposure `dL*`, warmth shift, register pills, and BFL repair routing), consistency anchor matrix, `-14 LUFS` mastering readout, and 1-click `.json` / `.edl` / `.otio` / `.csv` preview and download.

## Preview Frames (`docs/frames/`)

- `docs/frames/bb_001.png`: Studio Babelsberg `BB_001` offline preview (studio plate is not in this repo)
- `docs/frames/bb_002.png`: Studio Babelsberg `BB_002` (Splat Cloud-Break Transition)
- `docs/frames/bb_003.png`: Studio Babelsberg `BB_003` (Infernal Fracture and Fire)
- `docs/frames/rtl_001.png`: RTL Störtebeker `RTL_001` from `examples/rtl_stortebeker.json` (North Sea Gale Cold Open). The Nov 30 credit runner (`scripts/run_real_rtl_credits.py`) uses its own ids: `RTL_ANCHOR`, `RTL_K01`, `RTL_F02`, `RTL_K03`, `RTL_F04`, `RTL_VID`.

All preview frames above are offline mock or synthetic renders, not FLUX output.
