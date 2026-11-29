# Nov 30 launch-readiness checklist

**Workspace:** `encode/flux-in-production`  
**Programme:** Encode Club x Black Forest Labs, FLUX: In Production  
**Checked:** 2026-11-27T16:45:08Z  
**Verdict at audit time: NO-GO** for a kickoff claim that the Babelsberg film, live credits, or the public reel are finished.  
**Offline runner: ready** to switch to `--live` on Nov 30 after a human adds `BFL_API_KEY` and the studio plate.

**Pages fixes after this audit (same day):** `web/app.js` no longer names `assets/babelsberg_14s_plate.mp4`. BB_001 is an offline preview and the page does not request a plate file. Both tracks show probed **-14.2 LUFS** against spec **-14.2 +/- 1.0**. The RTL board is the credit runner's **6 shots / 36.0s** (`RTL_ANCHOR` through `RTL_VID`). The Drive file id is removed from `README.md` and `REGISTRATION_ANSWERS.md`. YouTube `ravl_6X0nKE` title was not changed from here. Live credits are still not spent.

No commit and no push. No live BFL call. The key was not printed.

## What was run

| Check | Result |
| --- | --- |
| `uv run --with pytest pytest -q` | **30 passed** in 2.41s (30 collected). Same pass count as the README line from 2026-11-27. That line quotes 0.92s; this machine took 2.41s. |
| `scripts/run_real_rtl_credits.py --out /tmp/flux-rtl-dry --max-usd 250` | Exit 0. Mode `dry-run`. 1 anchor + 4 stills + 1 video. Duration **36.0s**. All 6 request ids start with `mock-`. Estimated package **$0.73** (now **$0.85** with the per-megapixel FLUX.2 estimate, 2026-11-29) under the **$250** hard cap. FFmpeg plan is `1920:1080`, `fps=24`, `loudnorm=I=-14.0`. |
| Same script with `--live` and no `BFL_API_KEY` | Exit 2. Message: `BFL_API_KEY is required with --live. Refusing to fall back to a mock spend.` |
| CJK scan of `*.md`, `*.html`, `*.js`, `*.css`, `*.py`, `*.json` | **0 hits**. |

Dry-run ledger records the simulated **$0.73** as `total_spent_usd`. The note says `Mode: dry-run` and the ids are `mock-`. Do not paste that figure as a billed invoice.

## Links (curl -L, 2026-11-27)

| URL | HTTP | Note |
| --- | --- | --- |
| https://alphonshhhomenicmtu.github.io/flux-in-production-studio/ | 200 | 3,493 bytes. Matches local `web/index.html` size. |
| `.../app.js` and `.../styles.css` | 200 | `app.js` byte-match with local `web/app.js` (14,293 bytes). |
| `.../flux-production-deck.pdf` | 200 | 608,255 bytes, `application/pdf`. Byte-identical to `docs/flux-production-deck.pdf` and `web/flux-production-deck.pdf`. PDF metadata stamp `D:20261126180722Z`. No text layer (Chrome print), so slide copy was not re-read. |
| https://github.com/alphonshhhomenicmtu/flux-in-production-studio | 200 | Repo page loads. |
| https://www.encodeclub.com/programmes/bfl-flux-in-production | 200 | HTML shell only. Prize and Nov 30 date are not in the server HTML. Local `PLAN.md` still says **$25,000+ cash** plus **$300** FLUX credits, kickoff Nov 30, submit **Dec 11, 23:59 CET**. |
| `.../register` | 200 | Same shell. Registration is still a human form. |
| YouTube `ravl_6X0nKE` oEmbed | 200 | Title: **FLUX In Production - Studio Babelsberg 1080p 24fps Pipeline Reel** (Joey Lee). |
| YouTube `EHzgFv-Iw2o`, `pggBrUXMLTo`, `LRU8ifuRyeM` (registration side links) | 200 | oEmbed only. Not re-watched. |
| Drive `1EdfjWr_ZB7EJzIn2bj6UcVzT4Gkdq2_n` | 200 body, **sign-in wall** | Not an anonymous judge link. |
| `.../assets/babelsberg_14s_plate.mp4` | **404** | Path hardcoded on `BB_001` in `web/app.js`. File is not in the repo. |

## Local masters (ffprobe + ebur128)

| File | Probe |
| --- | --- |
| `dist/babelsberg/master_1080p24.mp4` | H.264 + AAC, 1920x1080, 24 fps, **13.500s**, 359,801 bytes. Integrated loudness **−14.2 LUFS**. |
| `dist/stortebeker/master_1080p24.mp4` | H.264 + AAC, 1920x1080, 24 fps, **8.000s**, 213,941 bytes. Integrated loudness **−14.2 LUFS**. |

`docs/frames/bb_001.png`, `bb_002.png`, `bb_003.png`, and `rtl_001.png` are 1920x1080 and about **8.6 KB** each. They are layout previews, not FLUX stills. `rtl_002` has no matching frame file. README lists only `rtl_001`.

## Gaps (why NO-GO)

1. **Live credits are not generated.** Nov 30 has not opened. `--live` correctly refuses without `BFL_API_KEY`. This check did not spend the $300 programme credit.
2. **Babelsberg plate is absent.** Studio assets arrive at kickoff. Pages still labels `BB_001` "Live Plate Grounded Entry" and points at `assets/babelsberg_14s_plate.mp4`, which is **404**.
3. **YouTube title overclaims Babelsberg.** The public reel title says Studio Babelsberg. The local Babelsberg master is a 13.5s assembly proof. The 14s plate and Gaussian splat are not in the repo.
4. **Pages LUFS is a constant, not the probed master.** `web/app.js` sets `measured_lufs: -14.0` and the pill says `-14.0 LUFS COMPLIANT` for both tracks. Probed masters are **−14.2 LUFS**. Both sit inside the auditor band (`-14.2 ± 1.0` in `src/master_qa.py`). The site number is not an ffprobe readout.
5. **Public RTL board does not match the credit runner.** Pages shows 2 RTL shots and **8.0s**. `scripts/run_real_rtl_credits.py` builds 6 shots and **36.0s** (`RTL_ANCHOR` through `RTL_VID`). Judges who only open Pages will not see the Nov 30 package.
6. **Drive mirror is not public.** The README and `REGISTRATION_ANSWERS.md` paste a Google sign-in page as the backup reel.
7. **Registration paste still leads with Babelsberg.** `REGISTRATION_ANSWERS.md` tells the human to select Heaven or Hell as primary and says the pipeline is already solving floating actors and background stutter. That plate does not exist yet. RTL is the only package that can run on Nov 30 without studio files.
8. **Encode prize string was not re-verified on the live programme HTML.** Do not treat the 200 response as a fresh prize confirmation. Keep the figure in `PLAN.md` until the rendered page is read in a browser.

## Nov 30 human steps (not done here)

1. Claim the **$300** FLUX credits in the Encode / BFL portal. Put the key only in the shell environment, never in git.
2. Download the Babelsberg 14s plate and Gaussian splat before any public "live plate" line stays up.
3. Smoke first: `uv run python scripts/run_real_rtl_credits.py --out dist/rtl-live --live --max-usd 5` only after the key is set. Confirm request ids are not `mock-`, check image size and format, and check the ledger against the BFL dashboard. Re-run the same command: the ledger must show zero new POSTs. Raise `--max-usd` only after that. Exit code 3 means some shots failed (see `status` in `shot_manifest.json`).
4. Retitle or replace YouTube `ravl_6X0nKE` if the cut is still the pre-plate assembly. Replace the Drive link with a file that opens logged out, or drop it.
5. Point Pages `measured_lufs` at a real ebur128 number, and either show the 6-shot RTL package or label the 8s board as a preview.
6. Submit before **2026-12-11 23:59 CET** (`PLAN.md`). Deadline was not changed in this audit.
