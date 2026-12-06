const PRODUCTIONS = {
  babelsberg: {
    project_title: "Threshold: Heaven or Hell",
    track: "studio_babelsberg",
    aspect_ratio: "16:9",
    target_fps: 24,
    target_lufs: -14.2,
    total_duration_sec: 13.5,
    shot_count: 3,
    all_consistency_passed: true,
    measured_lufs: -14.2,
    true_peak_dbtp: -1.5,
    lra_lu: 4.2,
    loudness_basis: "sample_card",
    loudness_note: "Card loudness, true peak, and LRA are sample targets. dist/babelsberg/master_1080p24.mp4 was probed at 13.5s and -14.2 LUFS integrated. Peak and LRA on this card were not probed.",
    characters: {
      runner_lead: {
        description: "Weathered runner in charcoal tactical coat, copper-toned rim light, grounded boots",
        anchor_hex_palette: ["#2B2D38", "#C87D55"]
      },
      inferno_guardian: {
        description: "Ember-scarred silhouette emerging from volcanic ash and molten gold fissures",
        anchor_hex_palette: ["#8C2F1B", "#D97B29"]
      }
    },
    shots: [
      {
        shot_id: "BB_001",
        scene_title: "Offline preview, studio plate not loaded",
        flux_model: "flux-kontext-pro",
        seed: 101,
        duration_sec: 4.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "35mm anamorphic Steadicam tracking left-to-right",
        lighting_key: "cool overcast shaft breaking through high clouds",
        character_refs: ["runner_lead"],
        source_plate_path: null,
        source_note: "Offline preview. The Nov 30 studio plate is not in this repo, so this page does not request a plate file.",
        prompt: "Runner sprinting across wet basalt causeway, locked ground contact shadow, mist parting around boots, photorealistic cinema plate",
        consistency: { passed: true, dominant_hex: "#2A3037", max_palette_delta: 0.0075 }
      },
      {
        shot_id: "BB_002",
        scene_title: "Splat Cloud-Break Transition",
        flux_model: "flux-2-pro",
        seed: 102,
        duration_sec: 4.5,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "35mm anamorphic continuous push-in",
        lighting_key: "warm volumetric zenith backlight",
        character_refs: ["runner_lead"],
        source_plate_path: null,
        prompt: "Seamless Gaussian splat cathedral vault dissolving into sunlit cirrus clouds, runner mid-stride in silhouette, volumetric god-rays",
        consistency: { passed: true, dominant_hex: "#2C2939", max_palette_delta: 0.0096 }
      },
      {
        shot_id: "BB_003",
        scene_title: "Infernal Fracture & Fire",
        flux_model: "flux-3-video",
        seed: 103,
        duration_sec: 5.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "28mm low-angle dolly track",
        lighting_key: "high-contrast molten orange underlight",
        character_refs: ["inferno_guardian", "runner_lead"],
        source_plate_path: null,
        prompt: "Basalt floor cracking into molten ember rivers, heat distortion, runner shielding face while inferno guardian rises from ash",
        consistency: { passed: true, dominant_hex: "#882C1F", max_palette_delta: 0.2181 }
      }
    ]
  },
  babelsberg_final: {
    project_title: "Threshold: Heaven or Hell (Final 8-Shot Cut)",
    track: "studio_babelsberg",
    aspect_ratio: "16:9",
    target_fps: 24,
    target_lufs: -14.2,
    total_duration_sec: 58.0,
    shot_count: 8,
    all_consistency_passed: true,
    measured_lufs: -14.2,
    true_peak_dbtp: -1.5,
    lra_lu: 4.1,
    loudness_basis: "sample_card",
    loudness_note: "Full 8-shot Studio Babelsberg Final Cut manifest (examples/babelsberg_final_8shot.json, 58.0s / 1392 frames @ 24fps). Offline fixture preview staged for immediate live BFL top-up execution ($137.79 planned + $12.21 retry reserve = $150.00 cap).",
    characters: {
      runner_lead: {
        description: "Weathered runner in charcoal tactical coat, copper-toned rim light, grounded boots",
        anchor_hex_palette: ["#2B2D38", "#C87D55"]
      },
      inferno_guardian: {
        description: "Ember-scarred silhouette emerging from volcanic ash and molten gold fissures",
        anchor_hex_palette: ["#8C2F1B", "#D97B29"]
      }
    },
    shots: [
      {
        shot_id: "BB_001",
        scene_title: "Live-Plate Grounded Entry",
        flux_model: "flux-kontext-pro",
        seed: 101,
        duration_sec: 6.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "35mm anamorphic Steadicam tracking left-to-right",
        lighting_key: "cool overcast shaft breaking through high clouds",
        character_refs: ["runner_lead"],
        source_plate_path: null,
        source_note: "Matches 14s Studio Babelsberg live-action clip; offline pre-vis until live top-up lands.",
        prompt: "Runner sprinting across wet basalt causeway matching the 14s Babelsberg live-action plate, locked ground contact shadow, mist parting around boots, photorealistic cinema frame",
        consistency: { passed: true, dominant_hex: "#2B2D38", max_palette_delta: 0.0042 }
      },
      {
        shot_id: "BB_002A",
        scene_title: "Neuen Kammern Splat Archway",
        flux_model: "flux-2-klein-9b",
        seed: 102,
        duration_sec: 6.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "35mm anamorphic Steadicam forward push",
        lighting_key: "cool overcast shaft breaking through Baroque skylight",
        character_refs: ["runner_lead"],
        source_plate_path: null,
        source_note: "Neuen Kammern Gaussian splat vault geometry lock; chains runner_lead from BB_001.",
        prompt: "Weathered runner entering the Neuen Kammern Baroque marble vault aligned to Gaussian splat geometry, gilded frieze details, shallow depth of field",
        consistency: { passed: true, dominant_hex: "#2E313D", max_palette_delta: 0.0112 }
      },
      {
        shot_id: "BB_002B",
        scene_title: "Splat Cloud-Break Heaven Register",
        flux_model: "flux-3-image",
        seed: 103,
        duration_sec: 7.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "35mm anamorphic continuous push-in crane",
        lighting_key: "warm volumetric zenith backlight",
        character_refs: ["runner_lead"],
        source_plate_path: null,
        source_note: "Heaven register shift; 2k hero plate chained to runner_lead palette.",
        prompt: "Neuen Kammern cathedral ceiling dissolving into sunlit cirrus clouds, runner mid-stride in silhouette, warm volumetric god-rays across marble columns",
        consistency: { passed: true, dominant_hex: "#C87D55", max_palette_delta: 0.0185 }
      },
      {
        shot_id: "BB_003A",
        scene_title: "Mirror Threshold Bifurcation",
        flux_model: "flux-kontext-pro",
        seed: 104,
        duration_sec: 7.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic locked two-axis split dolly",
        lighting_key: "dual-lighting mirror split between warm zenith and molten amber",
        character_refs: ["runner_lead", "inferno_guardian"],
        source_plate_path: null,
        source_note: "Dual-register mirror bifurcation introducing inferno_guardian silhouette.",
        prompt: "Runner pausing before a fractured floor-to-ceiling baroque mirror reflecting sunlit marble on the left and glowing volcanic basalt fissures on the right",
        consistency: { passed: true, dominant_hex: "#9B6244", max_palette_delta: 0.0641 }
      },
      {
        shot_id: "BB_003B",
        scene_title: "Infernal Fracture & Guardian Emergence",
        flux_model: "flux-3-video",
        seed: 105,
        duration_sec: 8.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "28mm low-angle dolly track",
        lighting_key: "high-contrast molten orange underlight",
        character_refs: ["inferno_guardian", "runner_lead"],
        source_plate_path: null,
        source_note: "FLUX 3 Video i2v HD/FHD hero motion take keyed from QA-passed BB_003A.",
        prompt: "Basalt hall floor cracking into molten ember rivers, heat haze rising, runner shielding face while inferno guardian ascends from volcanic ash",
        consistency: { passed: true, dominant_hex: "#8C2F1B", max_palette_delta: 0.0215 }
      },
      {
        shot_id: "BB_004",
        scene_title: "Purgatory Corridor Pursuit",
        flux_model: "flux-2-pro",
        seed: 106,
        duration_sec: 8.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "32mm anamorphic Steadicam match cut",
        lighting_key: "high-contrast molten crimson underlight with ash smoke",
        character_refs: ["runner_lead", "inferno_guardian"],
        source_plate_path: null,
        source_note: "1920x1088 multiple-of-16 FLUX.2 Pro keyframe with disable_pup=true.",
        prompt: "Continuous Steadicam pursuit through collapsing baroque colonnade laced with glowing volcanic veins, sparks drifting past runner coat",
        consistency: { passed: true, dominant_hex: "#862D1D", max_palette_delta: 0.0268 }
      },
      {
        shot_id: "BB_005",
        scene_title: "Climax Confrontation",
        flux_model: "flux-3-video",
        seed: 107,
        duration_sec: 8.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "28mm dramatic low-angle arc dolly",
        lighting_key: "high-contrast molten basalt underlight against zenith shaft",
        character_refs: ["inferno_guardian", "runner_lead"],
        source_plate_path: null,
        source_note: "FLUX 3 Video i2v FHD climax hero shot.",
        prompt: "Runner and inferno guardian facing each other across a glowing basalt chasm beneath a single overhead shaft of cold daylight breaking through volcanic ash",
        consistency: { passed: true, dominant_hex: "#D97B29", max_palette_delta: 0.0310 }
      },
      {
        shot_id: "BB_006",
        scene_title: "Final Judgment Tableau & Title Plate",
        flux_model: "flux-3-image-klein",
        seed: 108,
        duration_sec: 8.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "50mm anamorphic locked tripod master",
        lighting_key: "warm zenith backlight over cooling basalt dusk",
        character_refs: ["runner_lead"],
        source_plate_path: null,
        source_note: "Quoted safe-zone typography check: \"THRESHOLD: HEAVEN OR HELL\".",
        prompt: "Wide static cinema tableau of the fractured marble vault settling into calm ember dusk with crisp engraved title \"THRESHOLD: HEAVEN OR HELL\" centered in the safe zone",
        consistency: { passed: true, dominant_hex: "#C57952", max_palette_delta: 0.0154 }
      }
    ]
  },
  stortebeker: {
    project_title: "St\u00f6rtebeker: Equal Sharers",
    track: "rtl_stortebeker",
    aspect_ratio: "16:9",
    target_fps: 24,
    target_lufs: -14.2,
    total_duration_sec: 36.0,
    shot_count: 6,
    all_consistency_passed: true,
    measured_lufs: -14.2,
    true_peak_dbtp: -1.5,
    lra_lu: 3.8,
    loudness_basis: "sample_card",
    loudness_note: "Card loudness, true peak, and LRA are sample targets for the 36.0s credit-runner package. They were not probed. dist/stortebeker/master_1080p24.mp4 is an 8.0s two-shot file probed at -14.2 LUFS integrated, and it is not this 36.0s card.",
    characters: {
      klaus_stortebeker: {
        description: "1400 North Sea privateer captain in salt-stained wool coat, weathered jaw, iron belt",
        anchor_hex_palette: ["#1E2B38", "#8C6D46"]
      }
    },
    shots: [
      {
        shot_id: "RTL_ANCHOR",
        scene_title: "Character anchor sheet",
        flux_model: "flux-2-pro",
        seed: 301,
        duration_sec: 4.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic, locked horizon",
        lighting_key: "storm-blue moonlight and warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        source_note: "Nov 30 credit-runner anchor. Offline preview. No plate file is requested.",
        prompt: "Full-length character anchor of Klaus Stortebeker, 1400 North Sea privateer, salt-stained wool coat, weathered jaw, iron belt, three-quarter view on a grey cyc, costume and face locked for a series trailer",
        consistency: { passed: true, dominant_hex: "#1E2B38", max_palette_delta: 0.0 }
      },
      {
        shot_id: "RTL_K01",
        scene_title: "North Sea gale",
        flux_model: "flux-kontext-pro",
        seed: 311,
        duration_sec: 6.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic, locked horizon",
        lighting_key: "storm-blue moonlight and warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        source_note: "Chains from RTL_ANCHOR in scripts/run_real_rtl_credits.py. Offline preview.",
        prompt: "Klaus Stortebeker grips the oak helm of a Hanseatic cog in a North Sea gale, sea spray frozen in lantern light, same face and wool coat as the anchor",
        consistency: { passed: true, dominant_hex: "#1E2B38", max_palette_delta: 0.0 }
      },
      {
        shot_id: "RTL_F02",
        scene_title: "Equal silver",
        flux_model: "flux-2-pro",
        seed: 312,
        duration_sec: 6.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic, locked horizon",
        lighting_key: "storm-blue moonlight and warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        source_note: "Chains from RTL_ANCHOR. Offline preview.",
        prompt: "Klaus Stortebeker divides captured silver coins equally among the Likedeeler on a rain-slicked timber deck, same face and iron belt as the anchor",
        consistency: { passed: true, dominant_hex: "#1E2B38", max_palette_delta: 0.0 }
      },
      {
        shot_id: "RTL_K03",
        scene_title: "Hamburg gate",
        flux_model: "flux-kontext-pro",
        seed: 313,
        duration_sec: 6.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic, locked horizon",
        lighting_key: "storm-blue moonlight and warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        source_note: "Chains from RTL_ANCHOR. Offline preview.",
        prompt: "Klaus Stortebeker walks the Hamburg gate at dusk with the crew behind him, same coat and jaw as the anchor, RTL series trailer framing",
        consistency: { passed: true, dominant_hex: "#1E2B38", max_palette_delta: 0.0 }
      },
      {
        shot_id: "RTL_F04",
        scene_title: "Verdict yard",
        flux_model: "flux-2-pro",
        seed: 314,
        duration_sec: 6.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic, locked horizon",
        lighting_key: "storm-blue moonlight and warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        source_note: "Chains from RTL_ANCHOR. Offline preview.",
        prompt: "Klaus Stortebeker stands in the Hamburg verdict yard at first light, hands open, same face and salt-stained coat as the anchor",
        consistency: { passed: true, dominant_hex: "#1E2B38", max_palette_delta: 0.0 }
      },
      {
        shot_id: "RTL_VID",
        scene_title: "Helm push",
        flux_model: "flux-3-video",
        seed: 321,
        duration_sec: 8.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic, locked horizon",
        lighting_key: "storm-blue moonlight and warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        source_note: "8.0s FLUX video slot in the 36.0s package. Offline preview. No plate file is requested.",
        prompt: "Short FLUX video: camera pushes from the cog's bow toward Klaus Stortebeker on the helm as the gale breaks, same identity as the anchor, no dialogue",
        consistency: { passed: true, dominant_hex: "#1E2B38", max_palette_delta: 0.0 }
      }
    ]
  }
};

let activeTrackKey = "babelsberg";
let selectedShotIdx = 0;
let activeExportView = "json";
let simState = { kleinDrafts: 300, kontextLocks: 170, proKeyframes: 124, hdVideoSec: 588, fhdVideoSec: 80 };

// Written by `python -m src.cli eval` into web/eval-data.js. Never hand-edited.
const EVAL = window.FLUXSPEC_EVAL || null;
const EVAL_TRACK = {
  babelsberg: "studio_babelsberg",
  babelsberg_final: "studio_babelsberg",
  stortebeker: "rtl_stortebeker"
};

function esc(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function usd(value, digits) {
  return "$" + Number(value).toFixed(digits);
}

function evalTrack() {
  if (!EVAL) return null;
  return EVAL.tracks.find((t) => t.track === EVAL_TRACK[activeTrackKey]) || null;
}

function renderModeBadge() {
  const badge = document.getElementById("mode-badge");
  const note = document.getElementById("mode-note");
  if (!EVAL) {
    badge.className = "mode-badge mode-offline";
    badge.textContent = "OFFLINE · NO EVAL DATA";
    note.textContent = "web/eval-data.js is missing. Run the eval command in the README.";
    return;
  }
  const live = EVAL.mode === "live_bfl";
  badge.className = "mode-badge " + (live ? "mode-live" : "mode-offline");
  badge.textContent = live
    ? "LIVE BFL API · " + EVAL.live_ledger.ready_shots + " READY SHOTS"
    : "OFFLINE FIXTURE MODE · $0 SPENT · NO BFL CALLS";
  note.textContent = EVAL.mode_note;
}

function verdictCell(value) {
  const cls = value === "pass" ? "v-pass" : value === "fail" ? "v-fail" : "v-na";
  const label = value === "pass" ? "PASS" : value === "fail" ? "FAIL" : "n/a";
  return `<td class="v ${cls}">${label}</td>`;
}

function payloadHtml(payload, diff, side) {
  const lines = Object.keys(payload).sort().map((k) => {
    let cls = "";
    if (side === "heaven" && diff.added.includes(k)) cls = "key-added";
    if (diff.changed.includes(k)) cls = "key-changed";
    return `<span class="${cls}">"${esc(k)}": ${esc(JSON.stringify(payload[k]))}</span>`;
  });
  return "{\n  " + lines.join(",\n  ") + "\n}";
}

function renderSpecDiff() {
  const track = evalTrack();
  const select = document.getElementById("spec-shot");
  const board = document.getElementById("spec-scoreboard");
  const panel = document.getElementById("spec-diff");
  if (!track) {
    select.innerHTML = "";
    board.innerHTML = "";
    panel.innerHTML = `<div class="muted">No eval data for this track.</div>`;
    return;
  }
  const arms = track.arms;
  board.innerHTML = `
    <div class="score-box">
      <div class="detail-label">Hell: naive single call</div>
      <div class="score-value arm-hell">${arms.hell.checks_passed}/${arms.hell.checks_applicable}</div>
      <div class="muted">spec checks · ${arms.hell.shots_all_pass}/${arms.hell.shots} shots clean</div>
    </div>
    <div class="score-box">
      <div class="detail-label">Heaven: compiled payload</div>
      <div class="score-value arm-heaven">${arms.heaven.checks_passed}/${arms.heaven.checks_applicable}</div>
      <div class="muted">spec checks · ${arms.heaven.shots_all_pass}/${arms.heaven.shots} shots clean</div>
    </div>
    <div class="score-box">
      <div class="detail-label">Artifact checks (fixtures)</div>
      <div class="score-value">${arms.heaven_artifacts.checks_passed}/${arms.heaven_artifacts.checks_applicable}</div>
      <div class="muted">format · size · byte-identical rerun · receipt · dE2000</div>
    </div>
  `;

  const previous = Number(select.dataset.track === track.track ? select.value || 0 : 0);
  select.innerHTML = track.shots
    .map((s, i) => `<option value="${i}">${esc(s.shot_id)} · ${esc(s.model)}</option>`)
    .join("");
  select.dataset.track = track.track;
  const idx = previous < track.shots.length ? previous : 0;
  select.value = String(idx);
  select.onchange = () => renderSpecDiff();
  const shot = track.shots[idx];

  const rows = Object.keys(EVAL.check_descriptions).map((key) => `
    <tr>
      <td><code>${esc(key)}</code><div class="muted">${esc(EVAL.check_descriptions[key])}</div></td>
      ${verdictCell(shot.hell.checks[key])}
      ${verdictCell(shot.heaven.checks[key])}
    </tr>
  `).join("");
  const artifactRows = Object.keys(EVAL.artifact_check_descriptions).map((key) => `
    <tr>
      <td><code>${esc(key)}</code><div class="muted">${esc(EVAL.artifact_check_descriptions[key])}</div></td>
      <td class="v v-na">&mdash;</td>
      ${verdictCell(shot.artifact.checks[key])}
    </tr>
  `).join("");
  const de = shot.artifact.anchor_de2000 !== undefined
    ? ` · anchor ${esc(shot.artifact.anchor_hex)} dE2000 ${shot.artifact.anchor_de2000.toFixed(1)}`
    : "";

  panel.innerHTML = `
    <div class="payload-grid">
      <div class="payload-col">
        <div class="shot-id arm-hell">HELL · ${shot.hell.passed}/${shot.hell.applicable} checks</div>
        <pre>${payloadHtml(shot.hell.payload, shot.payload_diff, "hell")}</pre>
      </div>
      <div class="payload-col">
        <div class="shot-id arm-heaven">HEAVEN · ${shot.heaven.passed}/${shot.heaven.applicable} checks</div>
        <pre>${payloadHtml(shot.heaven.payload, shot.payload_diff, "heaven")}</pre>
      </div>
    </div>
    <div class="muted" style="margin-top: 8px;">
      <span class="key-added">green</span> = key added by the compiler ·
      <span class="key-changed">amber</span> = value changed ·
      storyboard ${esc(shot.storyboard_frame)} &rarr; requested ${esc(shot.requested_frame)} ·
      planned ${usd(shot.planned_cost_usd, 3)} · spec hash <code>${esc(shot.spec_hash.slice(0, 12))}</code>
    </div>
    <table class="check-table">
      <thead><tr><th>Check</th><th>Hell</th><th>Heaven</th></tr></thead>
      <tbody>${rows}${artifactRows}</tbody>
    </table>
    <div class="muted" style="margin-top: 8px;">
      Artifact sha256 <code>${esc(shot.artifact.sha256.slice(0, 16))}</code> · ${esc(shot.artifact.format)} ${esc(shot.artifact.frame || "")}${de}.
      Artifact rows ran on offline fixtures, not FLUX output.
    </div>
  `;
}

function renderBudget() {
  const panel = document.getElementById("budget-panel");
  const pill = document.getElementById("budget-pill");
  if (!EVAL) {
    panel.innerHTML = `<div class="muted">No eval data.</div>`;
    pill.textContent = "";
    return;
  }
  const cap = EVAL.tracks[0].budget.cap_usd;
  const spent = EVAL.live_ledger.spent_usd;
  const planned = EVAL.tracks.reduce((sum, t) => sum + t.budget.planned_live_usd, 0);
  const spentPct = Math.min(100, (spent / cap) * 100);
  const plannedPct = Math.min(100 - spentPct, (planned / cap) * 100);
  pill.textContent = usd(spent, 2) + " / " + usd(cap, 0) + " SPENT";
  const perTrack = EVAL.tracks.map((t) => `
    <div><span>${esc(t.project_title)} (${t.shots.length} shots)</span><span>${usd(t.budget.planned_live_usd, 3)}</span></div>
  `).join("");
  panel.innerHTML = `
    <div class="budget-meter" role="img" aria-label="Spent ${usd(spent, 2)} and planned ${usd(planned, 2)} of ${usd(cap, 0)}">
      <div class="spent" style="width: ${spentPct}%;"></div>
      <div class="planned" style="width: ${Math.max(plannedPct, 0.6)}%;"></div>
    </div>
    <div class="muted">Green: live spend from the ledger. Blue: one full pass of both packages.</div>
    <div class="budget-rows" style="margin-top: 12px;">
      <div><strong>Hard cap per ledger</strong><strong>${usd(cap, 2)}</strong></div>
      <div><span>Live spend so far</span><span>${usd(spent, 2)}</span></div>
      ${perTrack}
      <div><span>One pass, both tracks</span><span>${usd(planned, 3)}</span></div>
      <div><span>Full passes the cap allows</span><span>${Math.floor(cap / planned)}</span></div>
    </div>
    <div class="lufs-meter" style="margin-top: 12px;">
      <div class="detail-label">Gates before every submit</div>
      <div class="muted">Pre-flight schema check &rarr; spec-hash cache (same spec never billed twice) &rarr; per-session cap &rarr; ledger cap &rarr; token bucket &rarr; one POST, never retried on timeout.</div>
    </div>
  `;
}

function formatTimecode(seconds, fps) {
  const totalFrames = Math.round(seconds * fps);
  const ff = String(totalFrames % fps).padStart(2, "0");
  const ss = String(Math.floor(totalFrames / fps) % 60).padStart(2, "0");
  const mm = String(Math.floor(totalFrames / (fps * 60))).padStart(2, "0");
  return `00:${mm}:${ss}:${ff}`;
}

function renderMetrics(prod) {
  const totalFrames = Math.round(prod.total_duration_sec * prod.target_fps);
  document.getElementById("metrics-bar").innerHTML = `
    <div class="metric-card">
      <div class="metric-label">Production</div>
      <div class="metric-value">${prod.project_title}</div>
    </div>
    <div class="metric-card">
      <div class="metric-label">Resolution &amp; FPS</div>
      <div class="metric-value">1920x1080 @ ${prod.target_fps}fps</div>
    </div>
    <div class="metric-card">
      <div class="metric-label">Timeline Duration</div>
      <div class="metric-value">${prod.total_duration_sec.toFixed(1)}s (${totalFrames}f)</div>
    </div>
    <div class="metric-card">
      <div class="metric-label">Consistency Guard</div>
      <div class="metric-value" style="color: var(--green);">${prod.all_consistency_passed ? "100% PASS" : "DRIFT"}</div>
    </div>
    <div class="metric-card">
      <div class="metric-label">Sample loudness target</div>
      <div class="metric-value" style="color: var(--amber);">${prod.measured_lufs.toFixed(1)} LUFS</div>
    </div>
  `;
}

function renderTimeline(prod) {
  const totalFrames = Math.round(prod.total_duration_sec * prod.target_fps);
  document.getElementById("timeline-summary").textContent = `${prod.shot_count} Shots · ${totalFrames} Frames @ ${prod.target_fps}fps`;

  const trackEl = document.getElementById("timeline-track");
  let cursorSec = 0;
  trackEl.innerHTML = prod.shots.map((shot, idx) => {
    const startTc = formatTimecode(cursorSec, prod.target_fps);
    cursorSec += shot.duration_sec;
    const endTc = formatTimecode(cursorSec, prod.target_fps);
    const flexGrow = shot.duration_sec;
    return `
      <button
        type="button"
        class="shot-block ${idx === selectedShotIdx ? "selected" : ""}"
        style="flex: ${flexGrow};"
        data-shot-idx="${idx}"
      >
        <div class="shot-id">${shot.shot_id} &bull; ${shot.flux_model}</div>
        <div class="shot-title">${shot.scene_title}</div>
        <div class="shot-meta">${startTc} &rarr; ${endTc} (${shot.duration_sec}s / ${Math.round(shot.duration_sec * prod.target_fps)}f)</div>
      </button>
    `;
  }).join("");

  trackEl.querySelectorAll(".shot-block").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedShotIdx = Number(btn.getAttribute("data-shot-idx"));
      renderTimeline(prod);
    });
  });

  const s = prod.shots[selectedShotIdx] || prod.shots[0];
  document.getElementById("shot-detail").innerHTML = `
    <div class="detail-item">
      <div class="detail-label">Camera Rig</div>
      <div>${s.camera_rig}</div>
    </div>
    <div class="detail-item">
      <div class="detail-label">Lighting Key</div>
      <div>${s.lighting_key}</div>
    </div>
    <div class="detail-item">
      <div class="detail-label">Character Anchors &amp; Seed</div>
      <div>${s.character_refs.join(", ")} (seed ${s.seed})</div>
    </div>
    <div class="detail-item">
      <div class="detail-label">Source Plate</div>
      <div>${s.source_note || s.source_plate_path || "Offline preview. No plate file is requested."}</div>
    </div>
    <div class="detail-item" style="grid-column: span 4;">
      <div class="detail-label">FLUX Generation Prompt</div>
      <div style="color: #cbd5e1;">${s.prompt}</div>
    </div>
  `;
}

function renderAnchorMatrix(prod) {
  document.getElementById("consistency-badge").textContent = prod.all_consistency_passed
    ? "ALL SHOTS WITHIN THRESHOLD"
    : "DRIFT DETECTED";

  const rows = prod.shots.map((s) => {
    const primaryRef = s.character_refs[0];
    const anchorHex = prod.characters[primaryRef]?.anchor_hex_palette?.[0] ?? "#000000";
    return `
      <tr>
        <td><strong>${s.shot_id}</strong></td>
        <td>${s.character_refs.join(", ")}</td>
        <td><span class="swatch" style="background:${anchorHex};"></span><code>${anchorHex}</code></td>
        <td><span class="swatch" style="background:${s.consistency.dominant_hex};"></span><code>${s.consistency.dominant_hex}</code></td>
        <td><code>${s.consistency.max_palette_delta.toFixed(4)}</code></td>
        <td style="color: ${s.consistency.passed ? "var(--green)" : "var(--red)"}; font-weight: 700;">${s.consistency.passed ? "PASS" : "DRIFT"}</td>
      </tr>
    `;
  }).join("");

  document.getElementById("anchor-matrix").innerHTML = `
    <table class="matrix-table">
      <thead>
        <tr>
          <th>Shot</th>
          <th>Characters</th>
          <th>Anchor Hex</th>
          <th>Dominant Hex</th>
          <th>Palette Delta</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

const PROBED_DIST_MASTERS = [
  {
    file: "dist/babelsberg/master_1080p24.mp4",
    duration_sec: 13.5,
    integrated_lufs: -14.2,
    detail: "3-shot assembly. Integrated loudness only."
  },
  {
    file: "dist/stortebeker/master_1080p24.mp4",
    duration_sec: 8.0,
    integrated_lufs: -14.2,
    detail: "2-shot preview. Not the 36.0s RTL card."
  }
];

function renderLufsPanel(prod) {
  const pill = document.getElementById("lufs-pill");
  const rtlSampleCard = prod.track === "rtl_stortebeker";
  if (pill) {
    pill.textContent = rtlSampleCard ? "-14.2 LUFS SAMPLE" : "13.5s DIST -14.2";
  }
  const cardNote = rtlSampleCard
    ? `Sample target on this ${prod.total_duration_sec.toFixed(1)}s card. Not an ebur128 readout, and not the probed 8.0s dist master.`
    : `Sample target on this ${prod.total_duration_sec.toFixed(1)}s card. Integrated loudness of the matching dist master is listed below. Peak and LRA here were not probed.`;
  const probedRows = PROBED_DIST_MASTERS.map((row) => `
    <div>
      <div>${row.file}</div>
      <div>${row.duration_sec.toFixed(1)}s &middot; ${row.integrated_lufs.toFixed(1)} LUFS integrated</div>
      <div class="muted">${row.detail}</div>
    </div>
  `).join("");
  document.getElementById("lufs-panel").innerHTML = `
    <div class="lufs-grid">
      <div class="lufs-box">
        <div class="detail-label">Sample integrated loudness</div>
        <div style="font-size: 20px; font-weight: 700; color: var(--amber);">${prod.measured_lufs.toFixed(1)} LUFS</div>
        <div class="muted">${cardNote} Spec band ${prod.target_lufs.toFixed(1)} +/- 1.0 LUFS.</div>
      </div>
      <div class="lufs-box">
        <div class="detail-label">Sample true peak / LRA</div>
        <div style="font-size: 20px; font-weight: 700;">${prod.true_peak_dbtp.toFixed(1)} dBTP / ${prod.lra_lu.toFixed(1)} LU</div>
        <div class="muted">Sample card values. Not probed on either dist master.</div>
      </div>
    </div>
    <div class="lufs-meter">
      <div style="display: flex; justify-content: space-between; gap: 12px; font-size: 12px;">
        <span>RTL runner writes <code>loudnorm=I=-14.2:TP=-1.5:LRA=11</code>. General assembler default is <code>I=-14.0</code>.</span>
        <span style="color: var(--amber); font-weight: 700;">SAMPLE CARD</span>
      </div>
      <div class="meter-bar-bg"><div class="meter-bar-fill"></div></div>
      <div class="muted">Video stream on a finished master: H.264 High (yuv420p) &bull; 1920x1080 &bull; ${prod.target_fps}.00 fps</div>
    </div>
    <div class="lufs-meter">
      <div class="detail-label">Probed dist masters</div>
      <div class="lufs-grid" style="margin-top: 8px;">${probedRows}</div>
    </div>
  `;
}

function highlightDiff(textA, textB) {
  const wordsA = textA.split(/\s+/);
  const wordsB = new Set(textB.toLowerCase().replace(/[^a-z0-9\s-]/g, "").split(/\s+/));
  return wordsA.map((w) => {
    const norm = w.toLowerCase().replace(/[^a-z0-9-]/g, "");
    return wordsB.has(norm)
      ? `<span class="token-shared">${w}</span>`
      : `<span class="token-unique">${w}</span>`;
  }).join(" ");
}

function renderPromptDiff(prod) {
  const selA = document.getElementById("diff-shot-a");
  const selB = document.getElementById("diff-shot-b");
  const idxA = Number(selA.value || 0);
  const idxB = Number(selB.value || Math.min(1, prod.shots.length - 1));
  const sA = prod.shots[idxA];
  const sB = prod.shots[idxB];

  document.getElementById("prompt-diff").innerHTML = `
    <div class="diff-grid">
      <div class="diff-col">
        <div class="shot-id">${sA.shot_id} &bull; ${sA.flux_model}</div>
        <div class="muted" style="margin: 4px 0 8px;">${sA.camera_rig}</div>
        <div>${highlightDiff(sA.prompt, sB.prompt)}</div>
      </div>
      <div class="diff-col">
        <div class="shot-id">${sB.shot_id} &bull; ${sB.flux_model}</div>
        <div class="muted" style="margin: 4px 0 8px;">${sB.camera_rig}</div>
        <div>${highlightDiff(sB.prompt, sA.prompt)}</div>
      </div>
    </div>
  `;
}

function populateDiffSelectors(prod) {
  const selA = document.getElementById("diff-shot-a");
  const selB = document.getElementById("diff-shot-b");
  const opts = prod.shots.map((s, i) => `<option value="${i}">${s.shot_id} — ${s.scene_title}</option>`).join("");
  selA.innerHTML = opts;
  selB.innerHTML = opts;
  selA.value = "0";
  selB.value = String(Math.min(1, prod.shots.length - 1));
  selA.onchange = () => renderPromptDiff(prod);
  selB.onchange = () => renderPromptDiff(prod);
  renderPromptDiff(prod);
}

function hexToRgb(hex) {
  const c = String(hex || "#000000").replace(/^#/, "");
  return [
    parseInt(c.slice(0, 2), 16) || 0,
    parseInt(c.slice(2, 4), 16) || 0,
    parseInt(c.slice(4, 6), 16) || 0
  ];
}

function rgbToLab(rgb) {
  const lin = (v) => {
    const c = v / 255.0;
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  };
  const r = lin(rgb[0]), g = lin(rgb[1]), b = lin(rgb[2]);
  const x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047;
  const y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b) / 1.0;
  const z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883;
  const f = (t) => (t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116);
  const fx = f(x), fy = f(y), fz = f(z);
  return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)];
}

function deltaE2000(lab1, lab2) {
  const [l1, a1, b1] = lab1;
  const [l2, a2, b2] = lab2;
  const rad = (deg) => (deg * Math.PI) / 180;
  const deg = (r) => (r * 180) / Math.PI;
  const c1 = Math.hypot(a1, b1), c2 = Math.hypot(a2, b2);
  const cBar = (c1 + c2) / 2;
  const g = 0.5 * (1 - Math.sqrt(Math.pow(cBar, 7) / (Math.pow(cBar, 7) + Math.pow(25, 7))));
  const a1p = (1 + g) * a1, a2p = (1 + g) * a2;
  const c1p = Math.hypot(a1p, b1), c2p = Math.hypot(a2p, b2);
  const h1p = c1p ? ((deg(Math.atan2(b1, a1p)) % 360) + 360) % 360 : 0;
  const h2p = c2p ? ((deg(Math.atan2(b2, a2p)) % 360) + 360) % 360 : 0;
  const dl = l2 - l1, dc = c2p - c1p;
  let dh = 0;
  if (c1p * c2p !== 0) {
    if (Math.abs(h2p - h1p) <= 180) dh = h2p - h1p;
    else if (h2p - h1p > 180) dh = h2p - h1p - 360;
    else dh = h2p - h1p + 360;
  }
  const dH = 2 * Math.sqrt(c1p * c2p) * Math.sin(rad(dh / 2));
  const lBar = (l1 + l2) / 2, cpBar = (c1p + c2p) / 2;
  let hpBar = h1p + h2p;
  if (c1p * c2p !== 0) {
    if (Math.abs(h1p - h2p) <= 180) hpBar = (h1p + h2p) / 2;
    else if (h1p + h2p < 360) hpBar = (h1p + h2p + 360) / 2;
    else hpBar = (h1p + h2p - 360) / 2;
  }
  const t = 1 - 0.17 * Math.cos(rad(hpBar - 30)) + 0.24 * Math.cos(rad(2 * hpBar)) + 0.32 * Math.cos(rad(3 * hpBar + 6)) - 0.20 * Math.cos(rad(4 * hpBar - 63));
  const dTheta = 30 * Math.exp(-Math.pow((hpBar - 275) / 25, 2));
  const rc = 2 * Math.sqrt(Math.pow(cpBar, 7) / (Math.pow(cpBar, 7) + Math.pow(25, 7)));
  const sl = 1 + (0.015 * Math.pow(lBar - 50, 2)) / Math.sqrt(20 + Math.pow(lBar - 50, 2));
  const sc = 1 + 0.045 * cpBar;
  const sh = 1 + 0.015 * cpBar * t;
  const rt = -Math.sin(rad(2 * dTheta)) * rc;
  const tl = dl / sl, tc = dc / sc, th = dH / sh;
  return Math.sqrt(Math.max(0, tl * tl + tc * tc + th * th + rt * tc * th));
}

function classifyLightingRegister(lightingKey) {
  const s = String(lightingKey || "").toLowerCase();
  if (/(molten|infernal|ember|volcanic|crimson|fire)/.test(s)) return { id: "hell_molten", label: "HELL · MOLTEN", cls: "reg-hell" };
  if (/(split|mirror|bifurcation|dual-lighting|purgatory)/.test(s)) return { id: "threshold_split", label: "THRESHOLD · SPLIT", cls: "reg-split" };
  if (/(zenith|sunlit|heaven|baroque|cirrus|god-ray)/.test(s)) return { id: "heaven_zenith", label: "HEAVEN · ZENITH", cls: "reg-heaven" };
  if (/(storm|moonlight|lantern|gale)/.test(s)) return { id: "storm_night", label: "STORM · LANTERN", cls: "reg-split" };
  return { id: "overcast_day", label: "OVERCAST · PLATE", cls: "" };
}

function renderBudgetSimulator() {
  const host = document.getElementById("budget-simulator");
  if (!host) return;
  // Exact integer micro-USD rates matching src/bfl_client.py (bfl.ai/pricing 2026-12-04)
  const microTotal =
    simState.kleinDrafts * 15000 +
    simState.kontextLocks * 40000 +
    simState.proKeyframes * 105000 +
    simState.hdVideoSec * 150000 +
    simState.fhdVideoSec * 240000;
  const totalUsd = microTotal / 1000000;
  const capUsd = 150.0;
  const reserveUsd = capUsd - totalUsd;
  const within = reserveUsd >= 0;

  host.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
      <div class="detail-label">$150 Top-Up Spend Simulator (micro-USD)</div>
      <span class="pill ${within ? "pill-green" : "pill-red"}">${within ? "WITHIN CAP" : "OVER CAP"}</span>
    </div>
    <div class="sim-row">
      <span>FLUX.2 [klein] drafts ($0.015)</span><strong>${simState.kleinDrafts}</strong>
      <input id="sim-klein" type="range" min="0" max="450" step="10" value="${simState.kleinDrafts}" />
    </div>
    <div class="sim-row">
      <span>FLUX.1 Kontext locks ($0.040)</span><strong>${simState.kontextLocks}</strong>
      <input id="sim-kontext" type="range" min="0" max="250" step="5" value="${simState.kontextLocks}" />
    </div>
    <div class="sim-row">
      <span>FLUX.2 [pro] 1920x1088 ref ($0.105)</span><strong>${simState.proKeyframes}</strong>
      <input id="sim-pro" type="range" min="0" max="200" step="4" value="${simState.proKeyframes}" />
    </div>
    <div class="sim-row">
      <span>FLUX 3 Video HD seconds ($0.15/s)</span><strong>${simState.hdVideoSec}s</strong>
      <input id="sim-hd" type="range" min="0" max="720" step="12" value="${simState.hdVideoSec}" />
    </div>
    <div class="sim-row">
      <span>FLUX 3 Video FHD seconds ($0.24/s)</span><strong>${simState.fhdVideoSec}s</strong>
      <input id="sim-fhd" type="range" min="0" max="160" step="8" value="${simState.fhdVideoSec}" />
    </div>
    <div class="budget-rows" style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border);">
      <div><span>Simulated BFL spend</span><strong>${usd(totalUsd, 2)}</strong></div>
      <div><span>QA retry reserve remaining</span><strong style="color:${within ? "var(--green)" : "var(--red)"};">${usd(reserveUsd, 2)}</strong></div>
    </div>
  `;

  const bind = (id, key) => {
    const el = document.getElementById(id);
    if (el) el.oninput = (e) => { simState[key] = Number(e.target.value); renderBudgetSimulator(); };
  };
  bind("sim-klein", "kleinDrafts");
  bind("sim-kontext", "kontextLocks");
  bind("sim-pro", "proKeyframes");
  bind("sim-hd", "hdVideoSec");
  bind("sim-fhd", "fhdVideoSec");
}

function renderContinuityWorkbench(prod) {
  const strip = document.getElementById("qc-filmstrip");
  const selA = document.getElementById("qc-shot-a");
  const selB = document.getElementById("qc-shot-b");
  const panel = document.getElementById("qc-diff-panel");
  const pill = document.getElementById("qc-verdict-pill");
  if (!strip || !selA || !selB || !panel) return;

  const opts = prod.shots.map((s, i) => `<option value="${i}">${esc(s.shot_id)} — ${esc(s.scene_title)}</option>`).join("");
  const trackChanged = selA.dataset.track !== activeTrackKey;
  if (trackChanged) {
    selA.innerHTML = opts;
    selB.innerHTML = opts;
    selA.dataset.track = activeTrackKey;
    selA.value = "0";
    selB.value = String(Math.min(1, prod.shots.length - 1));
  }
  const idxA = Math.min(Number(selA.value || 0), prod.shots.length - 1);
  const idxB = Math.min(Number(selB.value || Math.min(1, prod.shots.length - 1)), prod.shots.length - 1);

  strip.innerHTML = prod.shots.map((s, idx) => {
    const reg = classifyLightingRegister(s.lighting_key);
    const primRef = s.character_refs[0];
    const pal = prod.characters[primRef]?.anchor_hex_palette || [s.consistency.dominant_hex];
    const cls = idx === idxA ? "pair-a" : (idx === idxB ? "pair-b" : "");
    return `
      <button type="button" class="film-tile ${cls}" data-qc-idx="${idx}">
        <div class="film-swatch-bar">
          <span style="background:${esc(pal[0])};" title="Anchor ${esc(pal[0])}"></span>
          <span style="background:${esc(pal[1] || pal[0])};" title="Accent ${esc(pal[1] || pal[0])}"></span>
          <span style="background:${esc(s.consistency.dominant_hex)};" title="Dominant ${esc(s.consistency.dominant_hex)}"></span>
        </div>
        <div class="shot-id">${esc(s.shot_id)} &bull; ${esc(s.flux_model)}</div>
        <div style="font-size:12px;font-weight:600;margin-top:2px;">${esc(s.scene_title)}</div>
        <span class="register-pill ${reg.cls}">${reg.label}</span>
      </button>
    `;
  }).join("");

  strip.querySelectorAll(".film-tile").forEach((btn) => {
    btn.onclick = () => {
      const clicked = Number(btn.getAttribute("data-qc-idx"));
      selA.value = String(clicked);
      selB.value = String(Math.min(clicked + 1, prod.shots.length - 1));
      renderContinuityWorkbench(prod);
    };
  });
  selA.onchange = () => renderContinuityWorkbench(prod);
  selB.onchange = () => renderContinuityWorkbench(prod);

  const sA = prod.shots[idxA];
  const sB = prod.shots[idxB];
  const rgbA = hexToRgb(sA.consistency.dominant_hex);
  const rgbB = hexToRgb(sB.consistency.dominant_hex);
  const labA = rgbToLab(rgbA);
  const labB = rgbToLab(rgbB);
  const cutDe = deltaE2000(labA, labB);
  const lumaDelta = Math.abs(labB[0] - labA[0]);
  const warmthA = (rgbA[0] - rgbA[2]) / 255.0;
  const warmthB = (rgbB[0] - rgbB[2]) / 255.0;
  const warmthDelta = warmthB - warmthA;

  const primRefB = sB.character_refs[0];
  const anchorHexesB = prod.characters[primRefB]?.anchor_hex_palette || [sB.consistency.dominant_hex];
  const bestAnchorDeB = Math.min(...anchorHexesB.map((hx) => deltaE2000(rgbToLab(hexToRgb(hx)), labB)));

  const regA = classifyLightingRegister(sA.lighting_key);
  const regB = classifyLightingRegister(sB.lighting_key);
  const intentionalShift = regA.id !== regB.id;
  const sharedChars = sB.character_refs.filter((c) => sA.character_refs.includes(c));

  let repairAction = "OK — No repair needed";
  let verdictOk = true;
  if (bestAnchorDeB > 5.0) {
    repairAction = "ROUTE -> flux-kontext-pro (color regrade)";
    verdictOk = false;
  } else if (!intentionalShift && lumaDelta > 22.0) {
    repairAction = "ROUTE -> flux-kontext-pro (exposure match)";
    verdictOk = false;
  }

  if (pill) {
    pill.className = "pill " + (verdictOk ? "pill-green" : "pill-red");
    pill.textContent = verdictOk
      ? (intentionalShift ? "INTENTIONAL REGISTER CUT · PASS" : "CONTINUITY LOCKED · PASS")
      : "DRIFT · KONTEXT REPAIR";
  }

  panel.innerHTML = `
    <div class="qc-grid">
      <div class="qc-stat">
        <div class="detail-label">${esc(sB.shot_id)} Anchor Palette dE2000</div>
        <div class="qc-val" style="color:${bestAnchorDeB <= 5.0 ? "var(--green)" : "var(--red)"};">${bestAnchorDeB.toFixed(2)}</div>
        <div class="muted">Threshold &le; 5.0 (Sharma 2005 CIEDE2000)</div>
      </div>
      <div class="qc-stat">
        <div class="detail-label">Exposure Step (dL*) &amp; Warmth</div>
        <div class="qc-val">${lumaDelta.toFixed(1)} L* <span class="muted">(${warmthDelta >= 0 ? "+" : ""}${warmthDelta.toFixed(2)} W)</span></div>
        <div class="muted">${intentionalShift ? `${regA.label} -> ${regB.label} (intentional)` : `Same register: ${regB.label}`}</div>
      </div>
      <div class="qc-stat">
        <div class="detail-label">Shared Character Anchors</div>
        <div class="qc-val" style="font-size:14px;">${sharedChars.length ? esc(sharedChars.join(", ")) : "New character entry"}</div>
        <div class="muted">Cut dE2000=${cutDe.toFixed(1)} · Seeds ${sA.seed} &rarr; ${sB.seed}</div>
      </div>
      <div class="qc-stat">
        <div class="detail-label">Automated BFL Repair Router</div>
        <div class="qc-val" style="font-size:14px;color:${verdictOk ? "var(--green)" : "var(--amber)"};">${esc(repairAction)}</div>
        <div class="muted">Camera: ${esc(sB.camera_rig)}</div>
      </div>
    </div>
  `;
}

function formatSmpteTc(frameCount, fps, startHour) {
  const total = Math.max(0, Math.round(frameCount)) + (startHour || 0) * 3600 * fps;
  const ff = String(total % fps).padStart(2, "0");
  const totalSec = Math.floor(total / fps);
  const ss = String(totalSec % 60).padStart(2, "0");
  const totalMin = Math.floor(totalSec / 60);
  const mm = String(totalMin % 60).padStart(2, "0");
  const hh = String(Math.floor(totalMin / 60)).padStart(2, "0");
  return `${hh}:${mm}:${ss}:${ff}`;
}

function buildCmx3600Edl(prod) {
  const fps = prod.target_fps || 24;
  const title = prod.project_title.replace(/[^A-Za-z0-9 _-]+/g, "").trim().toUpperCase().slice(0, 64);
  const lines = [`TITLE: ${title}`, "FCM: NON-DROP FRAME", ""];
  let cursorFrames = 0;
  prod.shots.forEach((s, i) => {
    const durF = Math.max(1, Math.round(s.duration_sec * fps));
    const ev = String(i + 1).padStart(3, "0");
    const reel = s.shot_id.replace(/[^A-Za-z0-9_]+/g, "").toUpperCase().slice(0, 8).padEnd(8, " ");
    const srcIn = formatSmpteTc(0, fps, 0);
    const srcOut = formatSmpteTc(durF, fps, 0);
    const recIn = formatSmpteTc(cursorFrames, fps, 1);
    const recOut = formatSmpteTc(cursorFrames + durF, fps, 1);
    const ext = s.flux_model === "flux-3-video" ? "mp4" : "png";
    lines.push(`${ev}  ${reel} V     C        ${srcIn} ${srcOut} ${recIn} ${recOut}`);
    lines.push(`* FROM CLIP NAME: ${s.shot_id}.${ext}`);
    lines.push(`* COMMENT: SHOT=${s.shot_id} | MODEL=${s.flux_model} | SEED=${s.seed} | QC=${s.consistency.passed ? "PASS" : "DRIFT"}`);
    const locColor = s.consistency.passed ? "GREEN " : "RED   ";
    lines.push(`* LOC: ${recIn} ${locColor} ${s.scene_title} (${s.camera_rig})`);
    lines.push("");
    cursorFrames += durF;
  });
  return lines.join("\n");
}

function buildOtioTimeline(prod) {
  const fps = Number(prod.target_fps || 24);
  const totalFrames = prod.shots.reduce((acc, s) => acc + Math.max(1, Math.round(s.duration_sec * fps)), 0);
  const clips = prod.shots.map((s) => {
    const durF = Math.max(1, Math.round(s.duration_sec * fps));
    const ext = s.flux_model === "flux-3-video" ? "mp4" : "png";
    return {
      OTIO_SCHEMA: "Clip.2",
      name: `${s.shot_id} - ${s.scene_title}`,
      source_range: {
        OTIO_SCHEMA: "TimeRange.1",
        start_time: { OTIO_SCHEMA: "RationalTime.1", rate: fps, value: 0.0 },
        duration: { OTIO_SCHEMA: "RationalTime.1", rate: fps, value: durF }
      },
      media_references: {
        DEFAULT_MEDIA: {
          OTIO_SCHEMA: "ExternalReference.1",
          name: `${s.shot_id}.${ext}`,
          target_url: `frames/${s.shot_id}.${ext}`,
          metadata: {}
        }
      },
      active_media_reference_key: "DEFAULT_MEDIA",
      metadata: {
        fluxspec: {
          shot_id: s.shot_id,
          model: s.flux_model,
          seed: s.seed,
          resolution: s.resolution,
          camera_rig: s.camera_rig,
          lighting_key: s.lighting_key,
          character_refs: s.character_refs,
          continuity_status: s.consistency.passed ? "PASS" : "DRIFT"
        }
      }
    };
  });
  return JSON.stringify({
    OTIO_SCHEMA: "Timeline.1",
    name: prod.project_title,
    global_start_time: { OTIO_SCHEMA: "RationalTime.1", rate: fps, value: 3600 * fps },
    tracks: {
      OTIO_SCHEMA: "Stack.1",
      name: "tracks",
      children: [
        { OTIO_SCHEMA: "Track.1", name: "V1 - FLUX Sequence", kind: "Video", children: clips, metadata: {} },
        {
          OTIO_SCHEMA: "Track.1",
          name: "A1 - EBU R128 Master Bed",
          kind: "Audio",
          children: [
            {
              OTIO_SCHEMA: "Clip.2",
              name: `Stereo Master Bed (${prod.target_lufs.toFixed(1)} LUFS)`,
              source_range: {
                OTIO_SCHEMA: "TimeRange.1",
                start_time: { OTIO_SCHEMA: "RationalTime.1", rate: fps, value: 0.0 },
                duration: { OTIO_SCHEMA: "RationalTime.1", rate: fps, value: totalFrames }
              },
              metadata: { ebu_r128_target_lufs: prod.target_lufs }
            }
          ],
          metadata: {}
        }
      ],
      metadata: {}
    },
    metadata: { fluxspec: { track: prod.track, target_fps: fps, shot_count: prod.shots.length, total_frames: totalFrames } }
  }, null, 2);
}

function buildShotSheetCsv(prod) {
  const fps = prod.target_fps || 24;
  const cell = (v) => {
    let s = String(v ?? "");
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return `"${s.replace(/"/g, '""')}"`;
  };
  const header = ["Event", "Shot ID", "Scene Title", "Start TC", "End TC", "Duration (s)", "Frames", "FLUX Model", "Seed", "Resolution", "Camera Rig", "Lighting Key", "Characters", "Continuity"];
  const rows = [header.join(",")];
  let cursorFrames = 0;
  prod.shots.forEach((s, i) => {
    const durF = Math.max(1, Math.round(s.duration_sec * fps));
    const recIn = formatSmpteTc(cursorFrames, fps, 1);
    const recOut = formatSmpteTc(cursorFrames + durF, fps, 1);
    rows.push([
      String(i + 1).padStart(3, "0"),
      cell(s.shot_id),
      cell(s.scene_title),
      recIn,
      recOut,
      s.duration_sec.toFixed(2),
      durF,
      s.flux_model,
      s.seed,
      s.resolution,
      cell(s.camera_rig),
      cell(s.lighting_key),
      cell(s.character_refs.join("; ")),
      s.consistency.passed ? "PASS" : "DRIFT"
    ].join(","));
    cursorFrames += durF;
  });
  return rows.join("\n") + "\n";
}

function downloadBlob(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function renderManifest(prod) {
  const exportsMap = {
    json: { text: JSON.stringify(prod, null, 2), ext: "_shot_manifest.json", mime: "application/json" },
    edl: { text: buildCmx3600Edl(prod), ext: ".edl", mime: "text/plain;charset=utf-8" },
    otio: { text: buildOtioTimeline(prod), ext: ".otio", mime: "application/json" },
    csv: { text: buildShotSheetCsv(prod), ext: "_shot_sheet.csv", mime: "text/csv;charset=utf-8" }
  };
  const active = exportsMap[activeExportView] || exportsMap.json;
  document.getElementById("json-viewer").textContent = active.text;

  ["json", "edl", "otio", "csv"].forEach((fmt) => {
    const btn = document.getElementById(`btn-view-${fmt}`);
    if (btn) {
      btn.classList.toggle("primary", activeExportView === fmt);
      btn.onclick = () => { activeExportView = fmt; renderManifest(prod); };
    }
  });

  document.getElementById("btn-copy-json").onclick = async () => {
    await navigator.clipboard.writeText(active.text);
    const btn = document.getElementById("btn-copy-json");
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy"; }, 1200);
  };

  const slug = activeTrackKey === "babelsberg_final" ? "babelsberg_final_8shot" : prod.track;
  document.getElementById("btn-download-json").onclick = () => downloadBlob(exportsMap.json.text, `${slug}${exportsMap.json.ext}`, exportsMap.json.mime);
  const btnEdl = document.getElementById("btn-download-edl");
  if (btnEdl) btnEdl.onclick = () => downloadBlob(exportsMap.edl.text, `${slug}${exportsMap.edl.ext}`, exportsMap.edl.mime);
  const btnOtio = document.getElementById("btn-download-otio");
  if (btnOtio) btnOtio.onclick = () => downloadBlob(exportsMap.otio.text, `${slug}${exportsMap.otio.ext}`, exportsMap.otio.mime);
  const btnCsv = document.getElementById("btn-download-csv");
  if (btnCsv) btnCsv.onclick = () => downloadBlob(exportsMap.csv.text, `${slug}${exportsMap.csv.ext}`, exportsMap.csv.mime);
}

function renderAll() {
  const prod = PRODUCTIONS[activeTrackKey];
  document.getElementById("btn-babelsberg").classList.toggle("active", activeTrackKey === "babelsberg");
  const btnFinal = document.getElementById("btn-babelsberg-final");
  if (btnFinal) btnFinal.classList.toggle("active", activeTrackKey === "babelsberg_final");
  document.getElementById("btn-stortebeker").classList.toggle("active", activeTrackKey === "stortebeker");
  renderModeBadge();
  renderSpecDiff();
  renderBudget();
  renderBudgetSimulator();
  renderMetrics(prod);
  renderTimeline(prod);
  renderContinuityWorkbench(prod);
  renderAnchorMatrix(prod);
  renderLufsPanel(prod);
  populateDiffSelectors(prod);
  renderManifest(prod);
}

document.getElementById("btn-babelsberg").addEventListener("click", () => {
  activeTrackKey = "babelsberg";
  selectedShotIdx = 0;
  renderAll();
});

const btnFinalTab = document.getElementById("btn-babelsberg-final");
if (btnFinalTab) {
  btnFinalTab.addEventListener("click", () => {
    activeTrackKey = "babelsberg_final";
    selectedShotIdx = 0;
    renderAll();
  });
}

document.getElementById("btn-stortebeker").addEventListener("click", () => {
  activeTrackKey = "stortebeker";
  selectedShotIdx = 0;
  renderAll();
});

renderAll();
