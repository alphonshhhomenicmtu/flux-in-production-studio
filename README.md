# FLUX: In Production: Studio Pipeline and Storyboard Studio

Pre-build production pipeline and interactive Storyboard and Shot-Continuity Studio for **Encode Club x Black Forest Labs, FLUX: In Production** (Nov 30 to Dec 11, 2026).

- **Live Storyboard Studio (GitHub Pages):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/ (HTTP 200 on 2026-11-28)
- **Production & Continuity Pitch Deck (PDF):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/flux-production-deck.pdf (`docs/flux-production-deck.pdf`)
- **1080p/24fps Pipeline Reel (YouTube):** https://www.youtube.com/watch?v=ravl_6X0nKE (oEmbed HTTP 200 on 2026-11-28)
- **GitHub Repository:** https://github.com/alphonshhhomenicmtu/flux-in-production-studio
- **License:** Apache-2.0 ([LICENSE](./LICENSE))

## 30-Second Judge Quickstart

```bash
# 1. Run full automated QA & pipeline tests (61/61 passing, $0 spend)
uv run --with pytest pytest -q

# 2. Generate a full 1080p/24fps storyboard + manifest in offline mock mode ($0 spend)
uv run python -m src.cli run --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --mock

# 3. Exercise the Credit-Cap Cost Ledger & resume-safe BFL runner ($0 mock)
uv run python scripts/run_bfl_production.py --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --max-usd 250.0 --mock

# 4. Dry-run the RTL credit package under the $5 smoke cap ($0, no network)
uv run python scripts/run_real_rtl_credits.py --out dist/rtl_dry --max-usd 5
```

`uv run --with pytest pytest -q` on 2026-11-29: **61 passed** in ~30s. That covers resume without re-billing (PNG and JPEG samples), dry-run ledger isolation, FFmpeg EBU R128 `-14.2 LUFS` loudness, and the pre-credit red-team fixes listed below. A `tests/conftest.py` guard strips `BFL_API_KEY` and blocks `urlopen` in every test, so the suite cannot spend credits even with a real key exported. There is no `SUBMISSION_READY.md` in this repo; this README is the judge-facing note.

## Spend Safety (what stops a wasted or double-billed call)

- **Live is opt-in.** Both runners stay offline unless you pass `--live`, and `--live` without `BFL_API_KEY` refuses to start. An exported key alone never spends money. `run_bfl_production.py --smoke` caps a first run at $5 and one shot.
- **The submit POST is sent once.** If it times out, the client writes a `SubmitUncertain` ledger row (still counted against the cap) and stops. The RTL runner will not POST that shot again until you check the BFL dashboard and pass `--resubmit <SHOT_ID>`. Only HTTP 429 (BFL refused the job) is retried, honouring `Retry-After`.
- **4xx fails fast with the reason.** 402/403/422 are not retried, and the response body is kept with the key redacted. Polling stops at the first `Request Moderated`, `Content Moderated`, `Task not found` or `Error` and records that status.
- **Real output formats.** Still models request `output_format: png`. Every sample is sniffed by magic bytes and saved as `.png`, `.jpg`, `.webp` or `.mp4`, and resume accepts all four, so a JPEG never triggers a re-bill.
- **Per-model schemas.** FLUX.2 [pro] gets width/height rounded up to multiples of 16 (1920x1088). Kontext gets `aspect_ratio` and `input_image`. Ultra gets `aspect_ratio` and `image_prompt`. The video shot carries the anchor as `input_image`.
- **One bad shot does not lose the paid ones.** A failed still is marked `status: failed` in the manifest and the run continues. A failed video shot is replaced by an ffmpeg push-in on the anchor, labelled `"fallback": "ffmpeg_push_in"` (never passed off as FLUX video). If the anchor fails, the run stops before paying for shots that would chain from it.
- **Continuity from decoded pixels.** `src/consistency.py` decodes real pixels (ffmpeg thumbnail, or a pure-Python PNG decoder that undoes the row filters), compares each still with the anchor frame (`anchor_drift`), and gates resolution on aspect and scale, since the assembler scales every frame to 1080p.

`flux-3-video` and the FLUX.2 per-megapixel rates are unconfirmed. Check them on docs.bfl.ai before the first billed call.

## Architecture Flow

```text
[1. Storyboard JSON] -> src/storyboard.py (1080p/24fps, Camera Rig, FLUX Model Routing)
        │
        ▼
[2. BFL FLUX Client] -> src/bfl_client.py (api.bfl.ai/v1 async + Credit-Cap JSONL Ledger + $0 Mock)
        │
        ▼
[3. Continuity Guard] -> src/consistency.py (Anchor Palette / Luminance / Resolution Gate)
        │
        ▼
[4. Cinema Assembler] -> src/assembler.py (1920x1080 @ 24fps yuv420p + EBU R128 -14.2 LUFS)
        │
        ▼
[5. Broadcast QA]     -> src/master_qa.py + web/ (ffprobe / ebur128 Audit + Interactive Studio)
```

## Components

1. **Storyboard Schema (`src/storyboard.py`)**: Validated multi-shot JSON schema (`Storyboard`, `ShotSpec`, `CharacterRef`) enforcing 1080p aspect ratio, 24fps timing, camera rig/lighting keys, and FLUX model routing (`flux-pro-1.1-ultra`, `flux-kontext-pro`, `flux-2-pro`, `flux-3-video`).
2. **BFL FLUX API Client & Credit-Cap Ledger (`src/bfl_client.py`)**: Official async polling client (`api.bfl.ai/v1/...` with `x-key` auth, exponential backoff, seed locking, and `FLUX-Kontext` / `FLUX-2-Pro` reference chaining) plus a **Credit-Cap Cost Ledger** (`--max-usd 250.0`, JSONL spend tracking, submit-once POST, per-model payloads) and a **deterministic offline mock mode** at **$0 spend**.
3. **Character & Palette Consistency Guard (`src/consistency.py`)**: Decodes real pixels and checks generated keyframes against the anchor frame, anchor palette, and an aspect/scale resolution gate to catch identity or lighting drift before video assembly.
4. **1080p / 24fps Cinema Assembler (`src/assembler.py`)**: Builds an FFmpeg filtergraph & command plan for **1920x1080 @ 24fps (`yuv420p`)** with **EBU R128 `-14 LUFS`** loudness normalization and exports a reproducible `shot_manifest.json`.
5. **Broadcast Mastering QA Auditor (`src/master_qa.py`)**: Verifies rendered MP4 masters (`1920x1080`, `24 fps`, duration bounds, `-14.2 ± 1.0 LUFS` via `ffprobe`/`ffmpeg ebur128`) and generates storyboard contact sheets & `qa_report.json`.
6. **Interactive Storyboard Studio (`web/`)**: Static web app with no API key. It visualizes both example productions (**Studio Babelsberg, Threshold: Heaven or Hell** and **RTL, Störtebeker: Equal Sharers**) with a 24fps shot timeline, consistency anchor matrix, `-14 LUFS` mastering readout, FLUX prompt-diff inspector, and exportable `shot_manifest.json`.

## Preview Frames (`docs/frames/`)

- `docs/frames/bb_001.png`: Studio Babelsberg `BB_001` offline preview (studio plate is not in this repo)
- `docs/frames/bb_002.png`: Studio Babelsberg `BB_002` (Splat Cloud-Break Transition)
- `docs/frames/bb_003.png`: Studio Babelsberg `BB_003` (Infernal Fracture and Fire)
- `docs/frames/rtl_001.png`: RTL Störtebeker `RTL_001` from `examples/rtl_stortebeker.json` (North Sea Gale Cold Open). The Nov 30 credit runner (`scripts/run_real_rtl_credits.py`) uses its own ids: `RTL_ANCHOR`, `RTL_K01`, `RTL_F02`, `RTL_K03`, `RTL_F04`, `RTL_VID`.

All preview frames above are offline mock or synthetic renders, not FLUX output.
