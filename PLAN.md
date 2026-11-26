# FLUX: In Production — Strategic Plan & Production Roadmap

**Programme:** Encode Club x Black Forest Labs — *FLUX: In Production*  
**URL:** https://www.encodeclub.com/programmes/bfl-flux-in-production  
**Dates:** Nov 30 – Dec 11, 2026 (Build Window) | Submission Deadline: **Dec 11, 2026 23:59 CET** | Finale: **Dec 16, 2026**  
**Prize Pool:** $25,000+ cash ($10,000 Grand Prize, $3,000 1st / $2,000 2nd per track) + $300 FLUX API credits per selected creator/team + partner awards.  
**Account:** `alphonshhhomenicmtu50@gmail.com` (`@alphonshhhomenicmtu`)

---

## 1. Studio Briefs & Expected Value (EV) Analysis

Each selected creator or team may submit **one video entry + one short written workflow note** to **one track**.

| Track | Partner | Core Brief & Deliverables | Asset / Tool Constraints | Judging Rubric | EV & Fit Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. TV Series (*Klaus Störtebeker*)** | **RTL Deutschland** | Blockbuster swashbuckler trailer, cold open, or montage about ~1400 pirate Klaus Störtebeker & the Likedeeler. Include series placement note (linear TV / RTL+ / vertical drama). | Zero studio assets provided (full creative freedom). Dialogue in EN or DE. All image/video gen via FLUX. | 1–5 scale on: **The Hook**, **Story & Characters**, **Spectacle & Craft**, **Continuity**, **Use of FLUX**. | **High EV (Zero-Blocker).** Can start immediately; rewards cinematic pacing and shot-to-shot character continuity. |
| **2. Short Films** | **Nura Studios** | 1–2 min original short film in one of 5 Nura world sets (*Kodachrome*, *Small Wonders*, *Mediterranean*, *Woolly*, *Pish Posh*). | **Requires active Nura Showcraft subscription** (`nurastudios.com`); all generative video must be made inside Showcraft UI. | Weighted /100: **Storytelling & Performance (30%)**, **Style Fidelity (25%)**, **Consistency (25%)**, **Editing & Film Craft (20%)**. | **Lower EV.** Subscription paywall + closed web UI limits our programmatic BFL API pipeline advantage. |
| **3. *Heaven or Hell?*** | **Studio Babelsberg × BFL** | Turn one 14-second live-action shot + a Gaussian splat into an up-to-2-minute short film where characters run through heaven and hell. | Studio provides 14s live-action shot + Gaussian splat at kickoff (Nov 30). Must solve floating actors, background stutter, and identity drift. | 1–5 scale on: **The Hook**, **Story & Characters**, **Spectacle & Craft**, **Continuity**, **Use of FLUX**. | **Highest EV / Moat.** 90% of entrants struggle with camera tracking, splat rendering, and V2V continuity—our engineering pipeline directly solves this. |

### Track Selection Decision
- **Primary Target:** **Studio Babelsberg (*Heaven or Hell?*)** — highest technical differentiation and strongest shot at the **$10,000 Grand Prize** because judges (Tim Deussen, Lukas Kaddik) explicitly look for solved production problems (no floating actors, no stuttering backgrounds, locked character identity).
- **Zero-Wait Pre-Build / Fallback:** **RTL (*Klaus Störtebeker*)** — requires no external studio plates. We use *Störtebeker* as our pre-Nov 30 reference storyboard to validate our FLUX API client, character/palette consistency checker, and 1080p/24fps FFmpeg assembly pipeline end-to-end. On Nov 30, if Babelsberg's 14s plate + splat integrate cleanly in 48 hours, we ship Babelsberg; otherwise we pivot seamlessly to RTL.

---

## 2. Winning Creative & Technical Differentiation

1. **Deterministic Storyboard-to-Cinema Pipeline (`src/pipeline.py`):**
   - Typed multi-shot JSON storyboard schema with explicit `camera_rig`, `lighting_key`, `character_refs`, `seed`, and `flux_model` per shot.
   - Reproducible workflow manifest exported alongside the final cut so judges can verify *"clear enough for another team to repeat"* (Use of FLUX criterion).
2. **Identity & Palette Continuity Guard (`consistency.py`):**
   - Automated pre-assembly checks across generated keyframes: dominant color palette drift (HSV/Lab delta), aspect/resolution lock (1920x1080), and character reference anchor verification before burning video-gen credits.
   - Uses **FLUX.1 Kontext / FLUX.2 Pro** multi-reference conditioning for locked faces, costumes, and lighting across cuts.
3. **Broadcast-Grade Cinema Assembly (`assembler.py`):**
   - Strict **1920x1080 @ 24fps** (`yuv420p`, `libx264` High Profile) with crossfade/cut transitions, **EBU R128 `-14 LUFS`** loudness-normalized audio bed + SFX, and zero-frame-drop shot manifest export.
4. **FLUX-Only Generation Compliance:**
   - 100% of image and video generation routed through official Black Forest Labs APIs (`api.bfl.ai/v1/flux-pro-1.1-ultra`, `flux-kontext-pro`, `flux-2-pro`, `flux-3-video`), while non-generative audio/editing/compositing/tracking uses standard post tools (explicitly permitted by rules).

---

## 3. Execution Timeline (Nov 27 – Dec 16, 2026)

| Window | Milestone | Key Actions |
| :--- | :--- | :--- |
| **Nov 27 – Nov 29** (Pre-Kickoff) | Registration & Offline Pipeline | Submit Encode Club 9-step application; finalize `src/` pipeline + `pytest` offline mock suite ($0 spend). |
| **Nov 30** (Kickoff) | Credits & Studio Assets | Claim **$300 FLUX credits**; download Studio Babelsberg 14s plate + Gaussian splat; attend BFL technical workshop. |
| **Dec 1 – Dec 4** (Week 1) | Track Lock & Lookdev | Lock Babelsberg vs RTL; generate character/world anchor sheets; run camera-track / splat background render tests. |
| **Dec 5 – Dec 9** (Week 2a) | Full Shot Production | Batch-generate all storyboard shots via BFL API; run automated consistency gate; regenerate any drifting shots. |
| **Dec 10 – Dec 11** (Week 2b) | Assembly & Submission | Assemble 1080p/24fps master + `-14 LUFS` mix; write reproducible FLUX workflow note; submit before **Dec 11, 23:59 CET**. |
| **Dec 16** | Judging & Finale | Live finale showcase & winner announcement. |
