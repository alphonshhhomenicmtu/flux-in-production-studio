# FLUX: In Production — Pre-Credit Red-Team Fix Spec (2026-11-29)

Reviewer: Claude Opus 5.5 (one read-only pass, no source edits). Baseline: `uv run --with pytest pytest -q` gives **34 passed in 11.9s**.
Scope: `src/bfl_client.py`, `scripts/run_real_rtl_credits.py`, `scripts/run_bfl_production.py`, `src/consistency.py`, `src/master_qa.py`, `web/`, `README.md`.

> Caveat: The BFL API details below come from my knowledge of the public docs up to mid-2026. **Before the first billed POST on Nov 30, spend 5 minutes on `docs.bfl.ai` checking each model's request schema and output format.** Anything marked VERIFY depends on that check.

---

## P0: fix these before spending any credits

### 1. Live output is probably JPEG, but every downstream stage requires PNG (wastes credits and breaks resume)
- `generate_shot` always saves the sample as `frames/<id>.png` (`bfl_client.py:340`, `:501`). The payload never sets `output_format`. BFL's default output for FLUX.2, Kontext and Ultra is **jpeg** (VERIFY).
- What breaks:
  - `artifact_is_valid()` (`run_real_rtl_credits.py`) only accepts a PNG magic number or `ftyp`. A billed JPEG counts as invalid, so **every resume pays for the shot again**. This defeats the "resume-safe, no re-billing" claim.
  - `inspect_png_metrics()` (`consistency.py:50`) raises `Unsupported image format`. `run_bfl_production.py` crashes after shot 1 is already paid for.
  - The pure-Python contact sheet rejects it as well (that path has an ffmpeg fallback).
- **Fix:** add `"output_format": "png"` to the payload for still models. After download, sniff the magic bytes and pick the real extension (`.png`, `.jpg`, `.mp4`). Make `artifact_is_valid` accept JPEG (`\xff\xd8\xff`). Add a test that feeds a JPEG sample through resume and asserts no second POST.

### 2. Kontext and Ultra get the wrong schema (`width`/`height` sent, `aspect_ratio` missing)
- `build_payload` (`bfl_client.py:310`) sends `width/height/seed/safety_tolerance` to every model.
  - `flux-kontext-pro`: takes `aspect_ratio` (for example `"16:9"`) and `input_image`, not width/height. Without it you get the default 1:1 frame of about 1024². (VERIFY)
  - `flux-pro-1.1-ultra`: takes `aspect_ratio`, `raw`, and **`image_prompt`** (+ `image_prompt_strength`), not `input_image`. (VERIFY)
  - `flux-2-pro`: takes width/height but requires **multiples of 16**. **1080 is not a multiple of 16** (1080/16 = 67.5), so the request gets a 422 or silent rounding to 1072/1088. (VERIFY)
- What breaks: `check_shot_consistency` demands an exact `width == 1920 and height == 1080`, so **every real shot fails the resolution gate**. `run_bfl_production` returns exit code 2, and the "all_consistency_passed" judge story collapses.
- **Fix:** add a per-model payload builder, something like `MODEL_SCHEMA = {kontext: aspect, ultra: aspect + image_prompt, flux2: wh16}`. Request FLUX.2 at 1920×1088 (or 1920×1072). Change the resolution gate to "aspect within 1% and long edge ≥ 1920". The assembler already scales and pads to 1080p.

### 3. Unknown and moderated statuses loop until timeout, and HTTP 4xx gets retried
- `poll_accepted_job` (`:533`) only treats `Error` and `Failed` as terminal. BFL also returns **`Request Moderated`, `Content Moderated`, and `Task not found`** (VERIFY the exact strings). Each of these spins for the full 180s before raising `TimeoutError`.
- `_request_json_with_retry` catches `URLError`, and `HTTPError` is a subclass of it. So **402 (out of credits), 422 (bad schema), 403 and 404 are each retried 3×**, and the response body that holds the error detail is thrown away.
- **Danger, double billing:** the POST in `_generate_live` goes through that same retry loop. If the response times out after BFL has accepted the job, the client POSTs again and is **billed twice**, and the first job id is never written to the ledger.
- **Fix:** (a) any status other than `Pending`/`Ready` is terminal. Raise with the status, and write a `status=<that>` ledger row. (b) On `HTTPError`, read `exc.read()` (redact the key) and do not retry 4xx except 429. On 429, honour `Retry-After`. (c) **Never retry the POST**: send it once, and on timeout raise with a message telling the operator to check the BFL dashboard.

### 4. `run_bfl_production.py` turns live just because a key is exported (accidental spend)
- `mock_mode = force_mock or (not has_api_key)` (`run_bfl_production.py:37`). The RTL runner is correctly opt-in (`--live`), but this runner is opt-out. Tomorrow `BFL_API_KEY` will be exported in the shell. If someone then runs README step 3 without `--mock`, or any non-mocked test or helper, **real money goes out on the 3-shot Babelsberg storyboard**.
- **Fix:** match the RTL runner. Add a required `--live` flag, and refuse to run if `--live` is set without a key. Also add an autouse pytest fixture in `tests/conftest.py` that runs `monkeypatch.delenv("BFL_API_KEY")` and `monkeypatch.setattr(urlrequest, "urlopen", explode)` unless a test opts in.

### 5. The `flux-3-video` endpoint is probably not a real BFL endpoint, and shot 6 failing aborts the whole package
- `FluxModel.FLUX_3_VIDEO = "flux-3-video"` is costed at $0.50 and POSTed to `/v1/flux-3-video`. I don't know of a public BFL video endpoint with that name (VERIFY on day 1). Also:
  - `build_payload` sends still-image params (width/height/seed) and **no reference image**, because video is excluded from the `input_image` model set. The "same identity as the anchor" promise is not actually wired up.
  - The response saves to `RTL_VID.png`. `_is_mp4` handles that, but the extension is misleading.
  - A 404/422 on `RTL_VID` raises out of the `for shot` loop in `run_rtl_credits`, so **no manifest, workflow note, or ffmpeg script gets written** for the 5 shots already paid for.
- **Fix:** wrap each shot in try/except. Record failures in the manifest as `status: failed`, and keep going. Make video a **graceful fallback**: if the endpoint returns 404, render `RTL_VID` from the anchor still with ffmpeg `zoompan` (a slow push-in), labelled honestly in the manifest as `"fallback": "ffmpeg_push_in"`. Once the docs confirm the real video model name and schema, update the enum.

---

## P1: correctness gaps that judges or reviewers will notice

6. **The DRIFT guard samples raw PNG bytes, not pixels.** `inspect_png_metrics` (`consistency.py:76`) indexes the decompressed IDAT stream without undoing the per-row PNG filters (Sub/Up/Avg/Paeth). The mock PNGs use filter 0 so tests pass, but real FLUX PNGs use filters, so `mean_rgb` and the drift numbers come out as noise. It also rejects palette (type 3) and 16-bit PNGs. **Fix:** decode through `ffmpeg -i f -vf scale=16:16 -f rawvideo -pix_fmt rgb24 -`, which is already a dependency, or use Pillow if allowed. Better still, compare against the **anchor frame's** histogram rather than two hand-picked hex values. That turns the metric into actual character continuity and makes a much stronger judge story.
7. **The RTL runner never runs the consistency guard.** `run_real_rtl_credits.py` skips `check_shot_consistency` entirely, even though the headline track is the one with the "same face" claims. Add per-shot drift against `RTL_ANCHOR` to the manifest and the workflow note.
8. **Cost table drift.** FLUX.2 [pro] is priced per megapixel, and input/reference images add to the cost (VERIFY). A 1920×1088 shot with one reference costs more than the flat $0.05. Under a $250 cap this is not dangerous, but the ledger "spent" figure will not reconcile with the BFL dashboard. Record BFL's own `cost`/credits field from the submit response if one exists, and fall back to the estimate.
9. **The sample download has no retry.** `urlopen(sample_url)` (`:500`) failing after `Ready` leaves a Pending row, and resume re-polls it. That is fine, but signed sample URLs expire after about 10 min (VERIFY). Add 2 retries and log `sample_expired` clearly.

---

## Highest-ROI judge multipliers (after the P0 fixes)

1. **Swap mock frames for real FLUX frames everywhere a judge looks.** Today `docs/frames/*.png` and the GitHub Pages studio show mock or synthetic visuals. After the live run, drop the 6 real RTL frames and the contact sheet into `docs/frames/`, and have `web/app.js` render them in the shot timeline alongside the **real `request_id`, model, seed, and ledger cost**. "Real API, real receipts" is the strongest proof point we can show.
2. **Put the anchor-vs-shot continuity view front and centre:** the anchor on the left, each Kontext/FLUX.2 shot on the right, with the drift score and prompt diff. That is the thesis of the whole entry (shot-to-shot character consistency), so show it visually.
3. **Add a ledger receipt to the README:** a 6-row table of shot / model / request_id / est $ / cumulative $, plus "total spent $X of $250 cap, 0 re-bills on resume". That turns the guardrail engineering into something a judge can see at a glance.
4. **Fix README drift:** the bottom section still says "30 passed in 0.92s (2026-11-27)" while the top says 34. Delete the duplicate Quickstart. The README also lists `rtl_001.png` as "RTL_001", but the runner's IDs are `RTL_ANCHOR`/`RTL_K01`... Align the names.
5. **Re-render the YouTube reel with the real frames and the -14.2 LUFS master**, and link the 1080p24 master the QA auditor passed (`qa_report.json` verdict in the README).

---

## Nov 30 run order (bounded spend)

1. Apply P0 fixes 1–5 and add tests for JPEG resume, moderated status, no POST retry, and the per-model schema. Confirm the suite is green.
2. `uv run python scripts/run_real_rtl_credits.py --out dist/rtl_live --live --max-usd 5`: a **$5 smoke cap** first. Check that each of the 6 request ids exists in the BFL dashboard, check image dimensions and format, and check that the ledger matches the dashboard.
3. Re-run the same command with no changes. The ledger must show **zero new POSTs**, which proves resume is safe.
4. Only after that, raise the cap for iteration passes (alternate seeds, Babelsberg track). Keep `--max-usd` explicit on every invocation.
