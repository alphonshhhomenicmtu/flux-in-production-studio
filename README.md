# FluxSpec Studio: Deterministic Production Pipeline for Black Forest Labs FLUX

Production orchestration pipeline, quantitative visual continuity auditor, and interactive browser QC workbench built for **Encode Club x Black Forest Labs: FLUX: In Production** (Studio Babelsberg track, Final Cut deadline: Dec 11, 2026).

**Live Black Forest Labs API Production Proof (Verified 2026-12-09):** All **8/8 shots** of the Studio Babelsberg `"Threshold: Heaven or Hell"` Final Cut (`58.0s` / `1,392` frames @ `24fps`, including **2 live 8-second HD `flux-3-video` clips**) have been rendered live across **all 6 `api.bfl.ai` endpoints** (`$2.640` actual settled / `264.0` credits vs. `$2.691` conservative ledger cap estimate), audited at pixel level (`95.5/100` sequence score, `7/7` adjacent cuts PASS), surgically repaired via live `flux-kontext-pro` (`BB_001` CIEDE2000 dropped `6.873 -> 3.506` PASS, Subject SSIM `0.630`, `$0.040` = `98.5%` spend saved), verified via an **8/8 SHA-256 idempotency re-run** (`0` HTTP POSTs, `$0.000` extra spend), and broadcast-mastered at `1920x1080 @ 24.0fps` (`-14.4 LUFS` EBU R128 PASS). Total live spend across the full 8-shot render + 4 Kontext repair diagnostics reconciled to `0.000` credits (`15,000.0 -> 14,720.0` credits remaining, `$2.800` total spent out of the `$150.00` WIP credit pool).

- **Live QC Workbench (GitHub Pages, LIVE BFL API VERIFIED):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/
- **Live BFL 8-Shot Continuity Contact Sheet (1920x1080 PNG):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/babelsberg-continuity-contact-sheet.png (`web/babelsberg-continuity-contact-sheet.png`)
- **8-Slide Production & Live Proof Pitch Deck (PDF):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/flux-production-deck.pdf (`docs/flux-production-deck.pdf`)
- **1080p/24fps Pipeline Assembly Reel (YouTube):** https://www.youtube.com/watch?v=Rdq-wseP55E
- **GitHub Repository:** https://github.com/alphonshhhomenicmtu/flux-in-production-studio
- **License:** Apache-2.0 ([LICENSE](./LICENSE))

---

## Live Black Forest Labs Production Receipts (2026-12-09)

Executed live via `scripts/run_bfl_production.py --storyboard examples/babelsberg_final_8shot.json --out dist/babelsberg_live --live --check-credits --max-usd 35.0 --session-max-usd 35.0 --render`:

| Shot | BFL Endpoint | Request ID (prefix) | Native Output | Latency | Settled USD (Credits) | Real Dominant Hex & BT.709 Y | Real Anchor dE2000 | Continuity Score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `BB_001` | `flux-kontext-pro` | `f1e0afc2` | `1392x752` PNG | `11.8s` | `$0.040` (`4.0 cr`) | `#404240` (`Y=0.258`) | `6.87 -> 3.51*` | `94.4 -> 95.8*` |
| `BB_002A` | `flux-2-klein-9b` | `b2c6c3d8` | `1920x1088` PNG | `17.5s` | `$0.019` (`1.9 cr`) | `#6A6A67` (`Y=0.414`) | `5.73` | `97.8` |
| `BB_002B` | `flux-3-image` | `53d50965` | `1920x1080` PNG | `48.5s` | `$0.070` (`7.0 cr`) | `#675F55` (`Y=0.378`) | `7.32` | `93.0` |
| `BB_003A` | `flux-kontext-pro` | `2f39015e` | `1392x752` PNG | `32.3s` | `$0.040` (`4.0 cr`) | `#5E412E` (`Y=0.272`) | `6.87` | `94.4` |
| `BB_003B` | `flux-3-video` (`i2v` 8s) | `d37baa92` | `1280x704` MP4 | `112.3s` | `$1.200` (`120.0 cr`) | `#5D3F2D` (`Y=0.268`) | `5.73` | `97.8` |
| `BB_004` | `flux-2-pro` (`disable_pup`) | `33ebc27a` | `1920x1088` PNG | `25.8s` | `$0.060` (`6.0 cr`) | `#5E311F` (`Y=0.225`) | `4.36 PASS` | `94.8` |
| `BB_005` | `flux-3-video` (`i2v` 8s) | `4255266e` | `1280x704` MP4 | `128.5s` | `$1.200` (`120.0 cr`) | `#5D3F2D` (`Y=0.268`) | `5.73` | `97.8` |
| `BB_006` | `flux-3-image-klein` | `23776a5d` | `1920x1080` PNG | `21.0s` | `$0.011` (`1.1 cr`) | `#3E3A36` (`Y=0.229`) | `6.91` | `94.3` |

`*` **Live Surgical `flux-kontext-pro` Repair Proof (`BB_001_REPAIR`, `req 7916d88d`, `$0.040`, `23.8s`):** Regrading only `BB_001` flipped `runner_lead` (`#2B2D38`) CIEDE2000 from **`6.873` (FAIL) to `3.506` (PASS, `-3.367` improvement)** while preserving structure (`Subject SSIM 0.630`, `Full SSIM 0.601`, `Bhattacharyya Hist Sim 0.927`, `BT.709 dY +0.085`), saving **`98.5%`** compared with a full 8-shot re-render (`$0.040` vs. `$2.691`). Across three additional diagnostic Kontext passes (`$0.120` total), `BB_003A` (`req 10aeb6fc`) dropped `runner_lead` `dE2000` `6.87 -> 2.70` PASS (`+4.5` score to `98.9`, `Subject SSIM 0.709`) while flagging a dual-character trade-off (`inferno_guardian` `5.36`), `BB_002B` (`req 4ef4f925`) improved `7.32 -> 7.07` (`+0.8` score), and `BB_002A` (`req c7d89ff6`) over-darkened (`dL* = 26.7 > 22.0`) and was **automatically rejected by our quantitative continuity gate**.

- **Exact Live Credit Reconciliation (`GET /v1/credits`):** `15,000.0 cr` (`$150.000`) start - `264.0 cr` (`$2.640`) 8-shot cut - `16.0 cr` (`$0.160`) 4x Kontext repair diagnostics - `0.0 cr` (`$0.000`) 8/8 SHA-256 re-run = **`14,720.0 cr` (`$147.200`) remaining (`0.000 cr` delta)**.
- **Real Production SHA-256 Idempotency Proof:** Resuming mid-sequence after fixing MP4 video probing served shots 1 to 5 from verified SHA-256 cache (`$1.375` saved), and a full post-render re-run (`dist/babelsberg_live/run_telemetry_rerun_cache.json`) returned **`8/8 CACHE_HIT` at `0` HTTP POSTs and `$0.000` extra spend (`$2.691` avoided)**.
- **Broadcast Mastering QA (`dist/babelsberg_live/qa_report.json` & `live_reel_qa_report.json`):** Both `master_1080p24.mp4` (`29.4 MB`) and `fluxspec_babelsberg_live_reel.mp4` (`28.5 MB`) passed `audit_master` via `ffprobe` + `ffmpeg ebur128`: **`1920x1080`, `24.0 fps` exact, `58.0s` (`1,392` frames), H.264 High (`yuv420p`) + 48 kHz Stereo AAC (`-14.4 LUFS`, within `-14.2 +/- 1.0 LUFS`)**.

---

## 60-Second Judge Verification Guide

### Option A: Zero-Install Browser Walkthrough (GitHub Pages, 0 API Keys)

1. Open the [Live QC Workbench](https://alphonshhhomenicmtu.github.io/flux-in-production-studio/). It opens directly in **`LIVE BFL API VERIFIED`** mode showcasing all **8 real rendered Studio Babelsberg thumbnails** (`web/live_shots/BB_*.jpg`), live BFL request IDs, and exact credit reconciliation (`14,720 / 15,000 cr remaining`).
2. Click **Start 60s Walkthrough** at the top of the page.
3. **Step 1 (8-Shot Final Cut):** Inspect the `58.0s` (`1,392` frames @ `24fps` non-drop-frame) sequence (`BB_001` through `BB_006`) across all six live BFL endpoints, complete with real per-shot `request_id`, `spec_hash`, `artifact_sha256`, latency, and settled credit receipts.
4. **Step 2 (Hell vs. Heaven Spec Proof):** Compare naive single-call payloads (`3/24` Studio Babelsberg, `6/51` RTL) against OpenAPI-compiled payloads (`24/24` and `51/51`) with `disable_pup: true`, `mode: "i2v"` keyframes, locked seeds, and stripped negative flags.
5. **Step 3 (Continuity Delta Table & Live Before/After CIEDE2000 Repair):** Inspect side-by-side real BFL frames for every cut (`CIELAB dE2000`, `BT.709 dY`, `Subject SSIM`, `Bhattacharyya Hist Sim`, and `THRESHOLD SPLIT` lighting-register separation on `BB_003A`). Click **Simulate BB_004 Drift Gate** to watch `BB_004` flip `.edl`/`.otio` markers to `RED`, then view the real **Before/After `BB_001` live `flux-kontext-pro` repair images** (`6.87 -> 3.51 PASS`, `98.5%` spend saved) and real **8/8 SHA-256 Cache Re-Run** trace right below.
6. **Step 4 (Integer Micro-USD Guardrail):** Click **Test Cap Breach Block** in the `$150` top-up spend simulator to verify local pre-dispatch rejection at `0` HTTP calls when a request exceeds `150,000,000 micro-USD`.
7. **Step 5 (24fps NLE Handoff):** Preview and download verified **SMPTE CMX 3600 `.edl`**, **ASWF OpenTimelineIO `.otio`** (with `Marker.2` continuity locators and `-14.2 LUFS` audio track), and **RFC-4180 formula-safe `.csv`** files in one click.

### Option B: Local Offline CLI Verification (`$0` Spend, Zero Runtime Dependencies)

```bash
# 1. Run full automated QA & pipeline suite (151/151 passing, $0 spend, network blocked in conftest.py)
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

# 5. Optional live execution against api.bfl.ai (requires BFL_API_KEY, hard-capped by --max-usd)
BFL_API_KEY="$BFL_API_KEY" uv run python scripts/run_bfl_production.py \
  --storyboard examples/babelsberg_final_8shot.json --out dist/babelsberg_live \
  --live --check-credits --max-usd 35.0 --session-max-usd 35.0 --render
```

Verified on 2026-12-09: **`151 passed`** (`0` failed, `0` skipped) with zero third-party Python runtime dependencies (`pyproject.toml` `dependencies = []`), `0` `gitleaks` findings across tracked files and live outputs, and `0` console errors / `0px` horizontal overflow in headless Chrome at `1440x900` and `390x844` (with all live thumbnails loaded at `960x540`). `tests/conftest.py` strips `BFL_API_KEY` and blocks `urlopen` in every test so offline CI can never accidentally spend credits.

---

## Studio Babelsberg Post-Production Fit

Generative models produce isolated frames, while theatrical post-production delivers locked multi-shot sequences. FluxSpec Studio targets four concrete failure points on a Studio Babelsberg editorial and DI workflow:

1. **Display-Referred Color Hygiene Pre-ACEScg IDT (`src/continuity_audit.py`):** Because hosted FLUX endpoints emit 8-bit display-referred sRGB plates (and H.264 MP4 clips on `flux-3-video`), FluxSpec decodes both image and `.mp4` frames and measures **BT.709 luminance (`Y` and signed cut delta `dY`)**, **CIELAB lightness (`dL*`)**, **highlight clipping and shadow crush ratios**, **Sharma (2005) CIEDE2000** against locked character hex anchors (`<= 5.0`), **Bhattacharyya RGB histogram similarity**, and **Gaussian Structural SSIM** before plates reach DI grading.
2. **Intentional Lighting-Register Separation:** An exterior overcast plate (`BB_001`) cutting into Baroque skylight (`BB_002A`), a mirror threshold split (`BB_003A`), or volcanic underlight (`BB_003B`) is supposed to shift exposure and warmth. FluxSpec classifies lighting registers (`threshold_split`, `hell_molten`, `heaven_zenith`, `storm_night`, `overcast_day`) and scopes strict exposure-jump alerts to cuts inside the same lighting register, eliminating false alarms on creative cuts while routing genuine drift to `flux-kontext-pro` (and automatically rejecting over-darkened retries such as `BB_002A_REPAIR`).
3. **24fps Theatrical Non-Drop-Frame NLE Conform (`src/editorial_export.py`):** All timing math runs on exact integer frame counts (`58.0s = 1,392 frames @ 24fps`, starting at Reel 1 Hour 1 `01:00:00:00`). One command exports synchronized **SMPTE CMX 3600 `.edl`** (8-char uppercase reel IDs + `GREEN`/`RED` continuity locators), **ASWF OpenTimelineIO `.otio`** (`Timeline.1` video track + `Marker.2` QA markers + `A1 - EBU R128 Master Bed` at `-14.2 LUFS` / `-1.5 dBTP` + per-shot `spec_hash` provenance), and **RFC-4180 CRLF `.csv`** shot sheets with spreadsheet formula-injection neutralization.
4. **Broadcast Mastering & Legal Provenance (`src/assembler.py`, `src/master_qa.py`):** Every generated artifact writes a `<frame>.receipt.json` capturing model endpoint, locked seed, prompt digest, reference image SHA-256, output SHA-256, and integer micro-USD cost, then mixes still PNGs and live `.mp4` video shots cleanly via FFmpeg (`-stream_loop -1 -t`, `format=yuv420p,setpts=PTS-STARTPTS`) into a `1920x1080 @ 24fps` + EBU R128 master verified via `ffprobe` and `ebur128`.

---

## Spend Safety & Live BFL API Contracts (`src/bfl_client.py`)

- **Live billing is strictly opt-in.** Both runners default to offline mode unless `--live` is explicitly passed, and `--live` refuses to start without `BFL_API_KEY`. `run_bfl_production.py --smoke` caps a first live test at `$5` and one shot, `--check-credits` probes `GET /v1/credits` (`1 credit = $0.01 USD`) before sending any POST, and live runs automatically ignore prior mock dry-run rows in `credit_ledger.jsonl`.
- **Thread-safe atomic integer micro-USD accounting.** `CreditCapLedger` enforces hard caps and in-flight pre-dispatch reservations (`reserve_budget` / `release_reservation`) under an internal `RLock` in exact integer micro-USD (`1 USD = 1,000,000 micro-USD`), preventing concurrent workers from overshooting the budget or tearing JSONL lines. `BFLClient` tracks per-session spend in integer micro-USD, releases reservations automatically when BFL rejects a POST (`HTTP 400/401/402/422`), retains charges on `SubmitUncertain`, and scrubs secrets recursively before writing JSONL, receipts, or `run_telemetry.json`.
- **Submit-once POST, crash-safe resume & retry telemetry.** If a submit POST times out, the ledger writes `SubmitUncertain` and `run_bfl_production.py` blocks automatic resubmission until `--resubmit <SHOT_ID>` is explicitly confirmed. Only HTTP 429 is retried on submit (honoring `Retry-After`), while polling retries `429/502/503/504` with full-jitter backoff. Pending jobs persist `polling_url` so a restarted process resumes polling at `$0.00` extra POSTs, and `BFLClient.telemetry_snapshot()` exports exact retry, cache-hit, micro-USD savings, and resume diagnostics to `run_telemetry.json`.
- **SHA-256 `spec_hash` idempotency.** Each call computes `spec_hash = sha256(model + canonical payload)` with reference images hashed by content. If a `Ready` ledger row and verified on-disk file already match that hash, the cached plate is returned at `$0.00` extra spend (proven live on 8/8 shots saving `$2.691`, and saving `98.5%` on single-shot `flux-kontext-pro` continuity repairs). A per-hash lock prevents duplicate concurrent POSTs.
- **Strict per-model OpenAPI schemas (verified live against `api.bfl.ai/openapi.json` and real execution on 2026-12-09):**
  - `flux-2-pro`: `width`/`height` multiples of 16 (`>= 64`, max 4 MP), `disable_pup: true`, `safety_tolerance` `0-5`, reference in `input_image`, settled live at `$0.060` (`6.0 cr`) for 1920x1088 with reference (conservative pre-flight cap `$0.105`).
  - `flux-2-klein-9b`: `width`/`height` multiples of 16 (`>= 64`, max 4 MP), `safety_tolerance` `0-5`, reference in `input_image`, settled live at `$0.019` (`1.9 cr`) for 1920x1088 with reference (conservative cap `$0.025`).
  - `flux-kontext-pro`: `aspect_ratio` (`9:21` to `21:9`), `prompt_upsampling: false`, `safety_tolerance` `0-6`, reference in `input_image`, settled live at `$0.040`/image (`4.0 cr`).
  - `flux-pro-1.1-ultra`: `aspect_ratio` (`9:21` to `21:9`), `raw: false`, `prompt_upsampling: false`, `safety_tolerance` `0-6`, reference in `image_prompt`, `$0.060`/image.
  - `flux-3-video`: strict `additionalProperties: false` schema (`mode: "i2v"` with `keyframes` base64 string or `mode: "t2v"`, `aspect_ratio`, integer `duration` in `5-20`, `resolution: "hd"`, `generate_audio: true`, `safety_tolerance` `0-4`, no `seed` or `input_image`), settled live at `$1.200` (`120.0 cr`) per 8s 1280x704 24fps H.264+AAC clip.
  - `flux-3-image` / `flux-3-image-klein`: `width`/`height`, `safety_tolerance` `0-4`, references in `images`, settled live at `$0.070` (`7.0 cr`) and `$0.011` (`1.1 cr`) at 1920x1080.

---

## Heaven vs. Hell Spec-Adherence Evaluation (`src/evaluator.py`)

For every shot, the harness compiles two requests from the same storyboard:

- **Hell:** Naive single call. Raw brief text, no locked seed, storyboard `1920x1080` sent verbatim, `prompt_upsampling: true`, no camera rig, lighting key, anchor palette, or continuity reference.
- **Heaven:** Exact OpenAPI-verified payload dispatched by `BFLClient`.

Committed results (`evals/results.json` offline deterministic CI + live 8-shot BFL execution):

| Track | Hell Checks | Heaven Checks | Artifact Verification | Cost (1 Pass) |
| --- | --- | --- | --- | --- |
| Studio Babelsberg (3-shot eval) | 3/24 | 24/24 | 15/15 (offline fixtures) | $0.895 planned (`895,000 uUSD`) |
| RTL Störtebeker (6-shot package) | 6/51 | 51/51 | 30/30 (offline fixtures) | $1.550 planned (`1,550,000 uUSD`) |
| Studio Babelsberg Final Cut (8 shots, 58.0s) | 0% pass@1 | 100% pass@1 | **8/8 LIVE BFL + `95.5/100` audit + `-14.4 LUFS` QA PASS** | **`$2.640` live settled** (`$2.691` cap est) |

Honest boundary: `evals/results.json` and `web/eval-data.js` remain locked to deterministic `$0` offline fixtures so automated CI (`tests/test_hardening.py`) stays reproducible with zero credentials, while `web/live-bfl-proof.js`, `web/live_shots/`, and `web/babelsberg-continuity-contact-sheet.png` carry the verified live `api.bfl.ai` production renders, receipts, and pixel metrics.

---

## Architecture Flow

```text
[1. Storyboard JSON]   -> src/storyboard.py (1080p/24fps, Camera Rig, Lighting Key, 6 BFL Models)
        |
        v
[2. BFL FLUX Client]   -> src/bfl_client.py (OpenAPI validator, SHA-256 cache, micro-USD cap, receipts)
        |
        v
[3. Continuity Audit]  -> src/continuity_audit.py + src/consistency.py (PNG + MP4 ffprobe, CIEDE2000, BT.709, SSIM)
        |
        v
[4. Editorial Handoff] -> src/editorial_export.py (24fps SMPTE CMX 3600 .edl, ASWF .otio, RFC-4180 .csv)
        |
        v
[5. Cinema Assembler]  -> src/assembler.py + src/master_qa.py (Mixed PNG+MP4 1920x1080 @ 24fps yuv420p, -14.2 LUFS)
        |
        v
[6. Eval & QC Studio]  -> src/evaluator.py + web/ (LIVE BFL API Verified Gallery + 60s Judge Walkthrough UI)
```

---

## Module Inventory

1. **`src/storyboard.py`**: Validated multi-shot JSON schema (`Storyboard`, `ShotSpec`, `CharacterRef`) enforcing 16:9 geometry, 24fps timing, camera rig and lighting keys, and routing across `flux-pro-1.1-ultra`, `flux-kontext-pro`, `flux-2-pro`, `flux-2-klein-9b`, `flux-3-image`, `flux-3-image-klein`, and `flux-3-video`.
2. **`src/bfl_client.py`**: Async polling client (`api.bfl.ai/v1/...` with `x-key` auth, `GET /v1/credits` probe, exponential backoff with jitter, OpenAPI validation, reference chaining) plus exact integer micro-USD `CreditCapLedger`, recursive secret redaction, and deterministic `$0` offline mock mode.
3. **`src/consistency.py`**: Pure-Python PNG/JPEG header parser plus `ffprobe` MP4 video dimension probing and `ffmpeg` thumbnail decoder checking anchor palette distance and aspect/scale resolution gates across stills and `flux-3-video` clips.
4. **`src/continuity_audit.py`**: Sequence-wide continuity auditor measuring CIELAB `(L*, a*, b*)`, BT.709 luminance (`Y` and signed cut delta `dY`), p90-p10 contrast, highlight clip / shadow crush ratios, warmth index, full-frame and 50% center-crop Gaussian SSIM, Bhattacharyya RGB histogram similarity, lighting-register shift awareness, and BFL repair routing (`flux-kontext-pro` / `flux-2-pro`).
5. **`src/editorial_export.py`**: Deterministic 24fps non-drop-frame SMPTE (`01:00:00:00`) exporter emitting CMX 3600 `.edl`, ASWF OpenTimelineIO `.otio`, and RFC-4180 CRLF `.csv` shot sheets with formula-injection neutralization.
6. **`src/assembler.py` & `src/master_qa.py`**: Multimodal PNG + MP4 FFmpeg `1920x1080 @ 24fps` (`yuv420p`) + EBU R128 `-14.2 LUFS` mastering pipeline, `ffprobe`/`ebur128` verification, single-frame & mixed-grid contact sheets, and `qa_report.json`.
7. **`src/evaluator.py` & `src/comparison_grid.py`**: Hell-vs-Heaven spec evaluator, guarded Sharma (2005) CIEDE2000 + Gaussian Structural SSIM, and deterministic side-by-side PNG comparison grid exporter.
8. **`web/`**: Static zero-key QC Workbench published on GitHub Pages displaying the **`LIVE BFL API VERIFIED`** 8-shot gallery (`web/live_shots/`), live credit reconciliation (`web/live-bfl-proof.js`), 1920x1080 live contact sheet (`web/babelsberg-continuity-contact-sheet.png`), real Before/After `BB_001` Kontext repair comparison, 5-step **60-Second Judge Walkthrough**, interactive drift gate simulation, integer micro-USD `$150` spend simulator, and 1-click `.json` / `.edl` / `.otio` / `.csv` downloads.

---

## Current Operational Scope (Honest Disclosure)

- **Live BFL renders vs. offline CI fixtures:** The 8-shot Studio Babelsberg Final Cut (`BB_001` through `BB_006`), the `BB_001` Before/After Kontext repair, the `1920x1080` contact sheet (`web/babelsberg-continuity-contact-sheet.png`), and the `58.0s` `1080p/24fps` masters (`dist/babelsberg_live/`) are 100% genuine live `api.bfl.ai` outputs reconciled to `0.000` credits (`280.0` credits settled, `14,720.0` remaining). The RTL Störtebeker preview cards, `docs/frames/`, and `evals/results.json` stay on deterministic `$0` offline fixtures so the 151-test CI suite executes without API keys.
- **Webhooks & storage:** Optional `webhook_url` validation is implemented in `validate_model_payload`; CLI batch runs default to deadline-bounded `polling_url` polling (`300s` live timeout for 8s HD video) and download signed media immediately on `Ready` to local disk with SHA-256 receipts.
