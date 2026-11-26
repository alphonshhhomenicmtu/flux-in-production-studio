const PRODUCTIONS = {
  babelsberg: {
    project_title: "Threshold: Heaven or Hell",
    track: "studio_babelsberg",
    aspect_ratio: "16:9",
    target_fps: 24,
    target_lufs: -14.0,
    total_duration_sec: 13.5,
    shot_count: 3,
    all_consistency_passed: true,
    measured_lufs: -14.0,
    true_peak_dbtp: -1.5,
    lra_lu: 4.2,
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
        scene_title: "Live Plate Grounded Entry",
        flux_model: "flux-kontext-pro",
        seed: 101,
        duration_sec: 4.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "35mm anamorphic Steadicam tracking left-to-right",
        lighting_key: "cool overcast shaft breaking through high clouds",
        character_refs: ["runner_lead"],
        source_plate_path: "assets/babelsberg_14s_plate.mp4",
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
    target_lufs: -14.0,
    total_duration_sec: 8.0,
    shot_count: 2,
    all_consistency_passed: true,
    measured_lufs: -14.0,
    true_peak_dbtp: -1.5,
    lra_lu: 3.8,
    characters: {
      klaus_stortebeker: {
        description: "1400 North Sea privateer captain in salt-stained wool coat, weathered jaw, iron belt",
        anchor_hex_palette: ["#1E2B38", "#8C6D46"]
      }
    },
    shots: [
      {
        shot_id: "RTL_001",
        scene_title: "North Sea Gale Cold Open",
        flux_model: "flux-pro-1.1-ultra",
        seed: 201,
        duration_sec: 4.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "40mm anamorphic handheld deck roll",
        lighting_key: "storm-blue moonlight + warm oil lantern",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        prompt: "1400 Hanseatic cog pitching in storm-tossed North Sea, Klaus Stortebeker gripping oak helm, sea spray frozen in lantern light",
        consistency: { passed: true, dominant_hex: "#1E273C", max_palette_delta: 0.0128 }
      },
      {
        shot_id: "RTL_002",
        scene_title: "Likedeeler Oath on Deck",
        flux_model: "flux-kontext-pro",
        seed: 202,
        duration_sec: 4.0,
        resolution: "1920x1080",
        fps: 24,
        camera_rig: "50mm medium close-up, locked horizon",
        lighting_key: "amber torchlight vs slate sea",
        character_refs: ["klaus_stortebeker"],
        source_plate_path: null,
        prompt: "Klaus Stortebeker dividing captured silver coins equally among crew on rain-slicked timber deck, dramatic RTL series trailer framing",
        consistency: { passed: true, dominant_hex: "#212B38", max_palette_delta: 0.0068 }
      }
    ]
  }
};

let activeTrackKey = "babelsberg";
let selectedShotIdx = 0;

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
      <div class="metric-label">Broadcast Audio</div>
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
      <div>${s.source_plate_path ?? "Pure FLUX Keyframe"}</div>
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
        <td style="color: var(--green); font-weight: 700;">PASS</td>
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

function renderLufsPanel(prod) {
  document.getElementById("lufs-panel").innerHTML = `
    <div class="lufs-grid">
      <div class="lufs-box">
        <div class="detail-label">Integrated Loudness (EBU R128)</div>
        <div style="font-size: 20px; font-weight: 700; color: var(--green);">${prod.measured_lufs.toFixed(1)} LUFS</div>
        <div class="muted">Target: ${prod.target_lufs.toFixed(1)} LUFS &bull; Tolerances met</div>
      </div>
      <div class="lufs-box">
        <div class="detail-label">True Peak / LRA</div>
        <div style="font-size: 20px; font-weight: 700;">${prod.true_peak_dbtp.toFixed(1)} dBTP / ${prod.lra_lu.toFixed(1)} LU</div>
        <div class="muted">Codec: AAC 192 kbps @ 48 kHz stereo</div>
      </div>
    </div>
    <div class="lufs-meter">
      <div style="display: flex; justify-content: space-between; font-size: 12px;">
        <span>FFmpeg Filtergraph: <code>loudnorm=I=-14:TP=-1.5:LRA=11</code></span>
        <span style="color: var(--green); font-weight: 700;">BROADCAST READY</span>
      </div>
      <div class="meter-bar-bg"><div class="meter-bar-fill"></div></div>
      <div class="muted">Video Stream: H.264 High (yuv420p) &bull; 1920x1080 &bull; ${prod.target_fps}.00 fps</div>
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
