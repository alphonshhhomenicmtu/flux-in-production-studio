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

// Written by `python -m src.cli eval` into web/eval-data.js. Never hand-edited.
const EVAL = window.FLUXSPEC_EVAL || null;
const EVAL_TRACK = { babelsberg: "studio_babelsberg", stortebeker: "rtl_stortebeker" };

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

function renderManifest(prod) {
  const jsonStr = JSON.stringify(prod, null, 2);
  document.getElementById("json-viewer").textContent = jsonStr;

  document.getElementById("btn-copy-json").onclick = async () => {
    await navigator.clipboard.writeText(jsonStr);
    const btn = document.getElementById("btn-copy-json");
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy JSON"; }, 1200);
  };

  document.getElementById("btn-download-json").onclick = () => {
    const blob = new Blob([jsonStr], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${prod.track}_shot_manifest.json`;
    a.click();
    URL.revokeObjectURL(url);
  };
}

function renderAll() {
  const prod = PRODUCTIONS[activeTrackKey];
  document.getElementById("btn-babelsberg").classList.toggle("active", activeTrackKey === "babelsberg");
  document.getElementById("btn-stortebeker").classList.toggle("active", activeTrackKey === "stortebeker");
  renderModeBadge();
  renderSpecDiff();
  renderBudget();
  renderMetrics(prod);
  renderTimeline(prod);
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

document.getElementById("btn-stortebeker").addEventListener("click", () => {
  activeTrackKey = "stortebeker";
  selectedShotIdx = 0;
  renderAll();
});

renderAll();
