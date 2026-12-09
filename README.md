# FluxSpec Studio: Deterministic Production Pipeline for Black Forest Labs FLUX

Production orchestration pipeline, quantitative visual continuity auditor, and interactive browser QC workbench built for **Encode Club x Black Forest Labs: FLUX: In Production** (Studio Babelsberg track, Final Cut deadline: Dec 11, 2026).

- **Live QC Workbench (GitHub Pages):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/
- **Character & Look Continuity Contact Sheet (16:9 PNG):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/babelsberg-continuity-contact-sheet.png (`web/babelsberg-continuity-contact-sheet.png`, offline pre-vis fixture sheet)
- **Production & Continuity Pitch Deck (PDF):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/flux-production-deck.pdf (`docs/flux-production-deck.pdf`)
- **1080p/24fps Pipeline Assembly Reel (YouTube):** https://www.youtube.com/watch?v=ravl_6X0nKE
- **GitHub Repository:** https://github.com/alphonshhhomenicmtu/flux-in-production-studio
- **License:** Apache-2.0 ([LICENSE](./LICENSE))

---

## 60-Second Judge Verification Guide

### Option A: Zero-Install Browser Walkthrough (GitHub Pages, 0 API Keys)

1. Open the [Live QC Workbench](https://alphonshhhomenicmtu.github.io/flux-in-production-studio/) and click **Start 60s Walkthrough** at the top of the page.
2. **Step 1 (8-Shot Final Cut):** Inspect the full `58.0s` (`1,392` frames @ `24fps` non-drop-frame) Studio Babelsberg sequence (`BB_001` through `BB_006`), orchestrating all six verified BFL endpoints at `$2.691` (`2,691,000 micro-USD`) per single pass.
3. **Step 2 (Hell vs. Heaven Spec Proof):** Compare naive single-call payloads (`3/24` Studio Babelsberg, `6/51` RTL) against OpenAPI-compiled payloads (`24/24` and `51/51`) with `disable_pup: true`, `mode: "i2v"` keyframes, locked seeds, and stripped negative flags.
4. **Step 3 (Continuity Delta Table & Before/After CIEDE2000 Repair Telemetry):** Review every adjacent cut in the side-by-side table (`CIELAB dE2000`, `BT.709` luminance delta, `SSIM` lock badge, and intentional lighting-register separation where `BB_003A` maps to `THRESHOLD SPLIT`). Click **Simulate Drift Gate** to watch `BB_004` trigger a `RED` badge and flip its `.edl`/`.otio` markers live, then inspect the **Before/After CIEDE2000 Repair & Production Reliability Telemetry** card right below to toggle 1-Shot Kontext Repair (`98.5%` spend saved via SHA-256 `spec_hash` cache), 100% Cache Re-Run (`0` HTTP POSTs), and 429 / Crash-Resume / `SubmitUncertain` fault recovery.
5. **Step 4 (Integer Micro-USD Guardrail):** Click **Test Cap Breach Block** in the `$150` top-up spend simulator to verify local pre-dispatch rejection at `0` HTTP calls when a request exceeds `150,000,000 micro-USD`.
6. **Step 5 (24fps NLE Handoff):** Preview and download verified **SMPTE CMX 3600 `.edl`**, **ASWF OpenTimelineIO `.otio`** (with `Marker.2` continuity locators and `-14.2 LUFS` audio track), and **RFC-4180 formula-safe `.csv`** files in one click.

### Option B: Local Offline CLI Verification (`$0` Spend, Zero Runtime Dependencies)

```bash
# 1. Run full automated QA & pipeline suite (145/145 passing, $0 spend, network blocked in conftest.py)
uv run --with pytest pytest -q

# 2. Score naive (Hell) vs. compiled (Heaven) payloads; regenerates evals/results.json + web/eval-data.js
uv run python -m src.cli eval --storyboard examples/babelsberg_heaven_hell.json --rtl-package \
  --out evals/results.json --web-out web/eval-data.js

# 3. Generate the 8-shot Studio Babelsberg Final Cut (58.0s, 1,392 frames @ 24fps) + continuity, telemetry & editorial bundle ($0 mock)
uv run python scripts/run_bfl_production.py --storyboard examples/babelsberg_final_8shot.json \
  --out dist/babelsberg_final --max-usd 150.0 --mock

# 4. Run standalone sequence continuity audit (CIEDE2000, BT.709 luma, SSIM, Bhattacharyya histogram) & NLE exports
uv run python -m src.cli audit-continuity --storyboard examples/babelsberg_final_8shot.json \
  --frames-dir dist/babelsberg_final/frames --out dist/babelsberg_final/continuity_report.json
uv run python -m src.cli export-editorial --storyboard examples/babelsberg_final_8shot.json \
  --out-dir dist/babelsberg_final/editorial --continuity-report dist/babelsberg_final/continuity_report.json

# 5. Dry-run the 6-shot RTL credit package under a $5 smoke cap ($0, no network)
uv run python scripts/run_real_rtl_credits.py --out dist/rtl_dry --max-usd 5
```

Verified on 2026-12-09: **`145 passed`** (`0` failed, `0` skipped) with zero third-party Python runtime dependencies (`pyproject.toml` `dependencies = []`), `0` `gitleaks` findings across git history and tracked files, and `0` console errors / `0px` horizontal overflow in headless Chrome at `1440x900` and `390x844`. Every number on this page comes from deterministic offline runs at `$0` spend. `tests/conftest.py` strips `BFL_API_KEY` and blocks `urlopen` in every test, so the suite cannot spend credits even with a real key exported.

---

## Studio Babelsberg Post-Production Fit

Generative models produce isolated frames, while theatrical post-production delivers locked multi-shot sequences. FluxSpec Studio targets four concrete failure points on a Studio Babelsberg editorial and DI workflow:

1. **Display-Referred Color Hygiene Pre-ACEScg IDT (`src/continuity_audit.py`):** Because hosted FLUX endpoints emit 8-bit display-referred sRGB plates rather than scene-linear EXR files, FluxSpec measures **BT.709 luminance (`Y` and signed cut delta `dY`)**, **CIELAB lightness (`dL*`)**, **highlight clipping and shadow crush ratios**, **Sharma (2005) CIEDE2000** against locked character hex anchors (`<= 5.0`), **Bhattacharyya RGB histogram similarity**, and **Gaussian Structural SSIM** before plates reach DI grading.
2. **Intentional Lighting-Register Separation:** An exterior overcast plate (`BB_001`) cutting into Baroque skylight (`BB_002A`), a mirror threshold split (`BB_003A`), or volcanic underlight (`BB_003B`) is supposed to shift exposure and warmth. FluxSpec classifies lighting registers (`threshold_split`, `hell_molten`, `heaven_zenith`, `storm_night`, `overcast_day`) and scopes strict exposure-jump alerts to cuts inside the same lighting register, eliminating false alarms on creative cuts while routing genuine drift directly to `flux-kontext-pro`.
3. **24fps Theatrical Non-Drop-Frame NLE Conform (`src/editorial_export.py`):** All timing math runs on exact integer frame counts (`58.0s = 1,392 frames @ 24fps`, starting at Reel 1 Hour 1 `01:00:00:00`). One command exports synchronized **SMPTE CMX 3600 `.edl`** (8-char uppercase reel IDs + `GREEN`/`RED` continuity locators), **ASWF OpenTimelineIO `.otio`** (`Timeline.1` video track + `Marker.2` QA markers + `A1 - EBU R128 Master Bed` at `-14.2 LUFS` / `-1.5 dBTP` + per-shot `spec_hash` provenance), and **RFC-4180 CRLF `.csv`** shot sheets with spreadsheet formula-injection neutralization.
4. **Broadcast Mastering & Legal Provenance (`src/assembler.py`, `src/master_qa.py`):** Every generated artifact writes a `<frame>.receipt.json` capturing model endpoint, locked seed, prompt digest, reference image SHA-256, output SHA-256, and integer micro-USD cost, then feeds an FFmpeg `1920x1080 @ 24fps` (`yuv420p`) + EBU R128 `-14.2 LUFS` mastering plan verified via `ffprobe` and `ebur128`.

---

## Spend Safety & Live BFL API Contracts (`src/bfl_client.py`)

- **Live billing is strictly opt-in.** Both runners default to offline mode unless `--live` is explicitly passed, and `--live` refuses to start without `BFL_API_KEY`. `run_bfl_production.py --smoke` caps a first live test at `$5` and one shot, `--check-credits` probes `GET /v1/credits` (`1 credit = $0.01 USD`) before sending any POST, and live runs automatically ignore prior mock dry-run rows in `credit_ledger.jsonl`.
- **Thread-safe atomic integer micro-USD accounting.** `CreditCapLedger` enforces hard caps and in-flight pre-dispatch reservations (`reserve_budget` / `release_reservation`) under an internal `RLock` in exact integer micro-USD (`1 USD = 1,000,000 micro-USD`), preventing concurrent workers from overshooting the budget or tearing JSONL lines. `BFLClient` tracks per-session spend in integer micro-USD, releases reservations automatically when BFL rejects a POST (`HTTP 400/401/402/422`), retains charges on `SubmitUncertain`, and scrubs secrets recursively before writing JSONL, receipts, or `run_telemetry.json`.
- **Submit-once POST, crash-safe resume & retry telemetry.** If a submit POST times out, the ledger writes `SubmitUncertain` and `run_bfl_production.py` blocks automatic resubmission until `--resubmit <SHOT_ID>` is explicitly confirmed. Only HTTP 429 is retried on submit (honoring `Retry-After`), while polling retries `429/502/503/504` with full-jitter backoff. Pending jobs persist `polling_url` so a restarted process resumes polling at `$0.00` extra POSTs, and `BFLClient.telemetry_snapshot()` exports exact retry, cache-hit, micro-USD savings, and resume diagnostics to `run_telemetry.json`.
- **SHA-256 `spec_hash` idempotency.** Each call computes `spec_hash = sha256(model + canonical payload)` with reference images hashed by content. If a `Ready` ledger row and verified on-disk file already match that hash, the cached plate is returned at `$0.00` extra spend (saving `98.5%` on single-shot `flux-kontext-pro` continuity repairs). A per-hash lock prevents duplicate concurrent POSTs.
- **Strict per-model OpenAPI schemas (verified against `api.bfl.ai/openapi.json` and `bfl.ai/pricing` on 2026-12-04):**
  - `flux-2-pro`: `width`/`height` multiples of 16 (`>= 64`, max 4 MP), `disable_pup: true`, `safety_tolerance` `0-5`, reference in `input_image`, billed at `$0.03` first MP + `$0.015` per additional MP + `$0.015/MP` per reference (`$0.105` for 1920x1088 with reference).
  - `flux-2-klein-9b`: `width`/`height` multiples of 16 (`>= 64`, max 4 MP), `safety_tolerance` `0-5`, reference in `input_image`, billed at `$0.015` first MP + `$0.002/MP` (`$0.025` for 1920x1088 with reference).
  - `flux-kontext-pro`: `aspect_ratio` (`9:21` to `21:9`), `prompt_upsampling: false`, `safety_tolerance` `0-6`, reference in `input_image`, `$0.040`/image.
  - `flux-pro-1.1-ultra`: `aspect_ratio` (`9:21` to `21:9`), `raw: false`, `prompt_upsampling: false`, `safety_tolerance` `0-6`, reference in `image_prompt`, `$0.060`/image.
  - `flux-3-video`: strict `additionalProperties: false` schema (`mode: "i2v"` with `keyframes` or `mode: "t2v"` without a reference, `aspect_ratio`, integer `duration` in `5-20`, `resolution: "hd"`, `generate_audio: true`, `safety_tolerance` `0-4`, no `seed` or `input_image`), billed per second (`$0.15/s` HD, `$0.24/s` FHD, `$0.06/s` HD draft).
  - `flux-3-image` / `flux-3-image-klein`: `width`/`height`, `safety_tolerance` `0-4`, references in `images`, equal-area tier pricing (`$0.070` / `$0.011` at 1920x1080 1.5k tier).
- **Pre-flight sanitization & failure isolation.** Every payload passes `validate_model_payload` before budget reservation, stripping Midjourney/SD `--no`/`--ar` flags and `negative prompt:` clauses (FLUX has no negative prompt and treats `--no fog` as a request for fog). Polling handles `Pending`, `Queued`, `Processing`, `Reasoning`, and `Generating`, captures settled `cost` on `Ready`, and stops immediately on terminal statuses (`Request Moderated`, `Content Moderated`, `No Card Generated`, `Task not found`, `Error`).

---

## Heaven vs. Hell Spec-Adherence Evaluation (`src/evaluator.py`)

For every shot, the harness compiles two requests from the same storyboard:

- **Hell:** Naive single call. Raw brief text, no locked seed, storyboard `1920x1080` sent verbatim, `prompt_upsampling: true`, no camera rig, lighting key, anchor palette, or continuity reference.
- **Heaven:** Exact OpenAPI-verified payload dispatched by `BFLClient`.

Both arms are scored across 10 deterministic checks (schema validity, locked seed where supported, upsampling disabled, frame/video geometry, anchor hex tokens, camera and lighting directives, continuity reference chaining, zero negative syntax, verbatim quoted typography). The Heaven arm is rendered twice through offline fixtures to verify format sniffing, resolution gating, byte-identical reruns (`repro_ssim: 1.0`), receipt SHA-256 parity, and primary anchor color within Sharma (2005) CIEDE2000 `<= 5.0`.

Committed results (`evals/results.json`, offline fixtures, verified live BFL pricing):

| Track | Hell Checks | Heaven Checks | Heaven Artifact Checks (Fixtures) | Planned Live Cost (1 Pass) |
| --- | --- | --- | --- | --- |
| Studio Babelsberg (3-shot eval) | 3/24 | 24/24 | 15/15 | $0.895 (`895,000 uUSD`) |
| RTL Störtebeker (6-shot package) | 6/51 | 51/51 | 30/30 | $1.550 (`1,550,000 uUSD`) |
| Studio Babelsberg Final Cut (8 shots, 58.0s) | 0% pass@1 | 100% pass@1 | Audited via `audit-continuity` | $2.691 (`2,691,000 uUSD`) |

Honest boundary: payload columns measure exact API request compliance; fixture artifact checks prove pixel decoding, color math, SSIM, and receipt integrity on deterministic offline fixtures rather than live FLUX image aesthetics. A regression test fails if committed `evals/results.json` or `web/eval-data.js` drifts from `src/evaluator.py`.

---

## Architecture Flow

```text
[1. Storyboard JSON]   -> src/storyboard.py (1080p/24fps, Camera Rig, Lighting Key, 6 BFL Models)
        |
        v
[2. BFL FLUX Client]   -> src/bfl_client.py (OpenAPI validator, SHA-256 cache, micro-USD cap, receipts)
        |
        v
[3. Continuity Audit]  -> src/continuity_audit.py + src/consistency.py (CIEDE2000, BT.709, SSIM, repair queue)
        |
        v
[4. Editorial Handoff] -> src/editorial_export.py (24fps SMPTE CMX 3600 .edl, ASWF .otio, RFC-4180 .csv)
        |
        v
[5. Cinema Assembler]  -> src/assembler.py + src/master_qa.py (1920x1080 @ 24fps yuv420p, -14.2 LUFS)
        |
        v
[6. Eval & QC Studio]  -> src/evaluator.py + src/comparison_grid.py + web/ (60s Judge Walkthrough UI)
```

---

## Module Inventory

1. **`src/storyboard.py`**: Validated multi-shot JSON schema (`Storyboard`, `ShotSpec`, `CharacterRef`) enforcing 16:9 geometry, 24fps timing, camera rig and lighting keys, and routing across `flux-pro-1.1-ultra`, `flux-kontext-pro`, `flux-2-pro`, `flux-2-klein-9b`, `flux-3-image`, `flux-3-image-klein`, and `flux-3-video`.
2. **`src/bfl_client.py`**: Async polling client (`api.bfl.ai/v1/...` with `x-key` auth, `GET /v1/credits` probe, exponential backoff with jitter, OpenAPI validation, reference chaining) plus exact integer micro-USD `CreditCapLedger`, recursive secret redaction, and deterministic `$0` offline mock mode.
3. **`src/consistency.py`**: Pure-Python PNG decoder (with row filters undone) and ffmpeg thumbnail decoder checking anchor palette distance and aspect/scale resolution gates.
4. **`src/continuity_audit.py`**: Sequence-wide continuity auditor measuring CIELAB `(L*, a*, b*)`, BT.709 luminance (`Y` and signed cut delta `dY`), p90-p10 contrast, highlight clip / shadow crush ratios, warmth index, full-frame and 50% center-crop Gaussian SSIM, Bhattacharyya RGB histogram similarity, lighting-register shift awareness (`threshold_split` prioritized cleanly on dual-register cuts), and BFL repair routing (`flux-kontext-pro` / `flux-2-pro`). Supports both image frames and `.mp4` video shots via `audit-continuity`.
5. **`src/editorial_export.py`**: Deterministic 24fps non-drop-frame SMPTE (`01:00:00:00`) exporter emitting CMX 3600 `.edl`, ASWF OpenTimelineIO `.otio` (`Timeline.1` + `Marker.2` + `A1` EBU R128 track + `bt709_luma` / `spec_hash` provenance), and RFC-4180 CRLF `.csv` shot sheets with formula-injection neutralization.
6. **`src/assembler.py` & `src/master_qa.py`**: FFmpeg `1920x1080 @ 24fps` (`yuv420p`) + EBU R128 `-14.2 LUFS` mastering plan, `ffprobe`/`ebur128` verification, contact sheets, and `qa_report.json`.
7. **`src/evaluator.py` & `src/comparison_grid.py`**: Hell-vs-Heaven spec evaluator, guarded Sharma (2005) CIEDE2000 + Gaussian Structural SSIM, and deterministic side-by-side PNG comparison grid exporter.
8. **`web/`**: Static zero-key QC Workbench published on GitHub Pages with a 5-step **60-Second Judge Walkthrough**, side-by-side **Sequence Continuity Delta Table** (`CIELAB dE2000`, `BT.709`, `SSIM` badges), interactive drift gate simulation, **Before/After CIEDE2000 Repair & Production Reliability Telemetry** showcase (`98.5%` single-shot Kontext repair savings, 100% SHA-256 re-run cache hit, and 429 / Crash-Resume / `SubmitUncertain` fault trace), integer micro-USD `$150` spend simulator with local cap-breach block test, and 1-click `.json` / `.edl` / `.otio` / `.csv` preview and download.

---

## Current Operational Scope (Honest Disclosure)

- **Offline fixtures vs. live FLUX renders:** All committed metrics, preview frames (`docs/frames/`), and the GitHub Pages workbench run on deterministic offline fixtures at `$0` spend. Passing `--live` with an active `BFL_API_KEY` switches execution to live `api.bfl.ai` calls and flips the Web Studio badge to `LIVE BFL API` automatically once `--live-ledger` contains `Ready` rows.
- **Webhooks & storage:** Optional `webhook_url` validation is implemented in `validate_model_payload`; CLI batch runs default to deadline-bounded `polling_url` polling and download signed media immediately on `Ready` to local disk with SHA-256 receipts (no external S3/R2 dependency).

## Preview Frames (`docs/frames/`)

- `docs/frames/bb_001.png`: Studio Babelsberg `BB_001` offline preview (studio plate is not stored in this repo)
- `docs/frames/bb_002.png`: Studio Babelsberg `BB_002` (Splat Cloud-Break Transition)
- `docs/frames/bb_003.png`: Studio Babelsberg `BB_003` (Infernal Fracture and Fire)
- `docs/frames/rtl_001.png`: RTL Störtebeker `RTL_001` from `examples/rtl_stortebeker.json` (North Sea Gale Cold Open; `scripts/run_real_rtl_credits.py` uses `RTL_ANCHOR`, `RTL_K01`, `RTL_F02`, `RTL_K03`, `RTL_F04`, `RTL_VID`)

All preview frames in `docs/frames/` are offline mock or synthetic fixture renders, not live FLUX outputs.
