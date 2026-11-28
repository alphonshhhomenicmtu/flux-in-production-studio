# FLUX: In Production: Studio Pipeline and Storyboard Studio

Pre-build production pipeline and interactive Storyboard and Shot-Continuity Studio for **Encode Club x Black Forest Labs, FLUX: In Production** (Nov 30 to Dec 11, 2026).

- **Live Storyboard Studio (GitHub Pages):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/ (HTTP 200 on 2026-11-28)
- **Production & Continuity Pitch Deck (PDF):** https://alphonshhhomenicmtu.github.io/flux-in-production-studio/flux-production-deck.pdf (`docs/flux-production-deck.pdf`)
- **1080p/24fps Pipeline Reel (YouTube):** https://www.youtube.com/watch?v=ravl_6X0nKE (oEmbed HTTP 200 on 2026-11-28)
- **GitHub Repository:** https://github.com/alphonshhhomenicmtu/flux-in-production-studio
- **License:** Apache-2.0 ([LICENSE](./LICENSE))

## 30-Second Judge Quickstart

```bash
# 1. Run full automated QA & pipeline tests (34/34 passing, $0 spend)
uv run --with pytest pytest -q

# 2. Generate a full 1080p/24fps storyboard + manifest in offline mock mode ($0 spend)
uv run python -m src.cli run --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --mock

# 3. Exercise the Credit-Cap Cost Ledger & resume-safe BFL runner ($0 mock)
uv run python scripts/run_bfl_production.py --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --max-usd 250.0 --mock
```

`uv run --with pytest pytest -q` on 2026-11-28: **34 passed** in ~13.5s (includes resume-safe ledger non-rebilling, dry-run ledger isolation, and FFmpeg EBU R128 `-14.2 LUFS` broadcast loudness verification). The mock flags stay at $0 spend. There is no `SUBMISSION_READY.md` in this repo; this README is the judge-facing note.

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
2. **BFL FLUX API Client & Credit-Cap Ledger (`src/bfl_client.py`)**: Official async polling client (`api.bfl.ai/v1/...` with `x-key` auth, exponential backoff, seed locking, and `FLUX-Kontext` / `FLUX-2-Pro` reference chaining) plus a **Credit-Cap Cost Ledger** (`--max-usd 250.0`, JSONL spend tracking) and a **deterministic offline mock mode** at **$0 spend**.
3. **Character & Palette Consistency Guard (`src/consistency.py`)**: Checks generated keyframes against anchor palette/luminance/resolution invariants to catch identity or lighting drift before video assembly.
4. **1080p / 24fps Cinema Assembler (`src/assembler.py`)**: Builds an FFmpeg filtergraph & command plan for **1920x1080 @ 24fps (`yuv420p`)** with **EBU R128 `-14 LUFS`** loudness normalization and exports a reproducible `shot_manifest.json`.
5. **Broadcast Mastering QA Auditor (`src/master_qa.py`)**: Verifies rendered MP4 masters (`1920x1080`, `24 fps`, duration bounds, `-14.2 ± 1.0 LUFS` via `ffprobe`/`ffmpeg ebur128`) and generates storyboard contact sheets & `qa_report.json`.
6. **Interactive Storyboard Studio (`web/`)**: Static web app with no API key. It visualizes both example productions (**Studio Babelsberg, Threshold: Heaven or Hell** and **RTL, Störtebeker: Equal Sharers**) with a 24fps shot timeline, consistency anchor matrix, `-14 LUFS` mastering readout, FLUX prompt-diff inspector, and exportable `shot_manifest.json`.

## Preview Frames (`docs/frames/`)

- `docs/frames/bb_001.png`: Studio Babelsberg `BB_001` offline preview (studio plate is not in this repo)
- `docs/frames/bb_002.png`: Studio Babelsberg `BB_002` (Splat Cloud-Break Transition)
- `docs/frames/bb_003.png`: Studio Babelsberg `BB_003` (Infernal Fracture and Fire)
- `docs/frames/rtl_001.png`: RTL Störtebeker `RTL_001` (North Sea Gale Cold Open)

## Quickstart

```bash
uv run --with pytest pytest -q
uv run python -m src.cli run --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --mock
uv run python scripts/run_bfl_production.py --storyboard examples/babelsberg_heaven_hell.json --out dist/babelsberg --max-usd 250.0 --mock
```

`uv run --with pytest pytest -q` on 2026-11-27: **30 passed** in 0.92s. The mock flags stay at $0 spend. There is no `SUBMISSION_READY.md` in this repo. This README is the judge-facing note.
