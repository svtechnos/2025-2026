/**
 * SVTVision Ball Detection Dashboard
 * Handles:
 *   - SocketIO connection and telemetry updates
 *   - Canvas overlay: bounding boxes, labels, velocity vectors (debug mode)
 *   - Health badge, stats panels
 *   - Latency sparkline
 *   - HSV slider sync + apply
 */

'use strict';

// ─────────────────────────────────────────────────────
// State
// ─────────────────────────────────────────────────────

const state = {
  tracks:        [],
  clusters:      [],
  nearest:       null,
  latency_ms:    0,
  fps:           0,
  health:        'INITIALIZING',
  debugMode:     true,
  lowLightMode:  false,
  activeModel:   'v2',
  latencyHistory: [],   // last 60 values for sparkline
};

// Fallback frame dimensions — overridden by feedImg.naturalWidth/Height at runtime
const IMG_W = 1280;
const IMG_H = 720;

// ─────────────────────────────────────────────────────
// SocketIO
// ─────────────────────────────────────────────────────

const socket = io();

socket.on('connect', () => {
  console.log('[WS] Connected');
  setHealth('CONNECTING');
});

// One-time slider sync when server sends initial state
socket.on('init', (data) => {
  if (data.hsv_lower) syncHSVSliders(data.hsv_lower, data.hsv_upper);
  if (data.active_device !== undefined) setActiveCamBtn(data.active_device);
  if (data.active_model  !== undefined) setActiveModelBtn(data.active_model);
  if (data.gimbal) {
    _gimbalConnected = !!data.gimbal.connected;
    _gimbalPan  = data.gimbal.pan  ?? 0;
    _gimbalTilt = data.gimbal.tilt ?? 42;
    _updateGimbalDisplay();
  }
});

socket.on('camera_switched', (data) => {
  const btns = document.querySelectorAll('.cam-btn');
  btns.forEach(b => b.classList.remove('switching'));
  if (data.ok) {
    setActiveCamBtn(data.device);
    setText('camera-status', `Device ${data.device}`);
  } else {
    // Switch failed — restore active state to current
    btns.forEach(b => {
      if (b.dataset.dev === String(data.device)) b.classList.remove('active');
    });
  }
});

socket.on('model_switched', (data) => {
  const btns = document.querySelectorAll('.model-btn');
  btns.forEach(b => b.classList.remove('switching'));
  if (data.ok) {
    setActiveModelBtn(data.version);
  } else {
    // Revert button to current active model
    setActiveModelBtn(state.activeModel);
  }
});

socket.on('disconnect', () => {
  console.log('[WS] Disconnected');
  setHealth('DISCONNECTED');
});

socket.on('telemetry', (data) => {
  state.tracks     = data.tracks     || [];
  state.clusters   = data.clusters   || [];
  state.nearest    = data.nearest    || null;
  state.latency_ms = data.latency_ms || 0;
  state.fps        = data.fps        || 0;
  state.health     = data.health     || 'UNKNOWN';

  // Keep latency history for sparkline (max 60 samples)
  state.latencyHistory.push(state.latency_ms);
  if (state.latencyHistory.length > 60) state.latencyHistory.shift();

  updateStats(data);
  updateTracksTable(data.tracks);
  drawSparkline();

  // HSV sliders are NOT synced here — only synced once on 'init' event

  // Keep low-light button in sync if server state ever differs
  if (data.low_light_mode !== undefined && data.low_light_mode !== state.lowLightMode) {
    state.lowLightMode = data.low_light_mode;
    _updateLowLightBtn();
  }
});

// ─────────────────────────────────────────────────────
// Stats Panels
// ─────────────────────────────────────────────────────

function updateStats(data) {
  // Health badge
  setHealth(data.health);

  // Feed overlays
  setText('feed-fps',     `${data.fps.toFixed(1)} fps`);
  setText('feed-latency', `${data.latency_ms.toFixed(1)} ms`);

  // Ball count badge
  const count = data.count || 0;
  setText('ball-count-badge', `${count} detected`);
  setText('tracks-total-badge', `${data.tracks.length} track${data.tracks.length !== 1 ? 's' : ''}`);

  // Nearest ball panel
  const n = data.nearest;
  if (n) {
    setText('n-id',      `#${n.id}`);
    setText('n-dist',    `${n.distance_m.toFixed(2)} m`);
    setText('n-conf',    `${(n.confidence * 100).toFixed(0)}%`);
    setText('n-pos',     `(${Math.round(n.x)}, ${Math.round(n.y)})`);

    // Bearing: positive = right, negative = left
    const bearing = ((n.x - IMG_W / 2) / (IMG_W / 2) * 30).toFixed(1);
    setText('n-bearing', `${bearing}°`);

    // Confidence colour bar
    const bar = document.getElementById('conf-bar');
    bar.style.width = `${(n.confidence * 100).toFixed(0)}%`;
    bar.style.background = confColor(n.confidence);
  } else {
    ['n-id', 'n-dist', 'n-conf', 'n-pos', 'n-bearing'].forEach(id => setText(id, '—'));
    const bar = document.getElementById('conf-bar');
    bar.style.width = '0%';
  }

  // Performance panel
  setText('p-latency',  `${data.latency_ms.toFixed(1)} ms`);
  setText('p-lat-p95',  `${(data.latency_p95 || 0).toFixed(1)} ms`);
  setText('p-lat-mean', `${(data.latency_mean || 0).toFixed(1)} ms`);
  setText('p-fps',      `${data.fps.toFixed(1)}`);

  // Colour-code latency
  const latEl = document.getElementById('p-latency');
  latEl.className = 'stat-value mono ' + (
    data.latency_ms < 15 ? 'ok' :
    data.latency_ms < 25 ? 'warn' : 'bad'
  );

  const fpsEl = document.getElementById('p-fps');
  fpsEl.className = 'stat-value mono ' + (
    data.fps > 27 ? 'ok' :
    data.fps > 20 ? 'warn' : 'bad'
  );
}

function updateTracksTable(tracks) {
  const tbody = document.getElementById('tracks-tbody');
  if (!tracks || tracks.length === 0) {
    tbody.innerHTML = '<tr><td colspan="4" class="empty-row">No confirmed tracks</td></tr>';
    return;
  }

  tbody.innerHTML = tracks.map((t, i) => `
    <tr class="${i === 0 ? 'row-nearest' : ''}">
      <td class="mono">#${t.id}</td>
      <td class="mono">(${Math.round(t.x)}, ${Math.round(t.y)})</td>
      <td class="mono">${t.distance_m.toFixed(2)}m</td>
      <td>
        <div class="mini-bar">
          <div class="mini-bar-fill" style="width:${(t.confidence*100).toFixed(0)}%;background:${confColor(t.confidence)}"></div>
        </div>
        <span class="mono small">${(t.confidence*100).toFixed(0)}%</span>
      </td>
    </tr>
  `).join('');
}

// ─────────────────────────────────────────────────────
// Health Badge
// ─────────────────────────────────────────────────────

function setHealth(status) {
  const el = document.getElementById('health-badge');
  el.textContent = `⬤ ${status}`;
  el.className = 'badge ' + (
    status === 'HEALTHY'      ? 'healthy'  :
    status === 'WARNING'      ? 'warning'  :
    status === 'CRITICAL'     ? 'critical' :
    status === 'DISCONNECTED' ? 'critical' : 'init'
  );
}

// ─────────────────────────────────────────────────────
// Canvas Overlay (Debug Mode)
// ─────────────────────────────────────────────────────

const canvas  = document.getElementById('overlay-canvas');
const ctx     = canvas.getContext('2d');
const feedImg = document.getElementById('camera-feed');

// Keep canvas drawing buffer in sync with its CSS display size.
// The feed-wrapper is forced to 16:9 via CSS aspect-ratio, so the canvas
// always has the same aspect ratio as the 1280×720 stream — no letterbox,
// no offset, simple linear mapping.
function resizeCanvas() {
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (w > 0 && h > 0) {
    canvas.width  = w;
    canvas.height = h;
  }
}
window.addEventListener('resize', resizeCanvas);
// Poll until the canvas has a non-zero CSS size (MJPEG img may delay layout)
(function waitForLayout() {
  if (canvas.clientWidth > 0) { resizeCanvas(); }
  else { setTimeout(waitForLayout, 50); }
})();

// Draw loop — always runs, canvas is only visible when debug is ON
function drawLoop() {
  requestAnimationFrame(drawLoop);

  // Always read actual frame dimensions from the live MJPEG image element.
  // Falls back to IMG_W/IMG_H until the first frame loads.
  const srcW = feedImg.naturalWidth  || IMG_W;
  const srcH = feedImg.naturalHeight || IMG_H;

  // Rebuild scale functions with current frame size every draw
  const sX = (px) => (px / srcW) * canvas.width;
  const sY = (py) => (py / srcH) * canvas.height;
  const sR = (r)  => (r  / srcW) * canvas.width;

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!state.debugMode) return;

  const tracks = state.tracks;
  if (!tracks || tracks.length === 0) {
    ctx.fillStyle = 'rgba(0,0,0,0.5)';
    ctx.fillRect(0, 0, canvas.width, 28);
    ctx.fillStyle = '#aaa';
    ctx.font = '13px monospace';
    ctx.fillText('DEBUG ON  —  No confirmed tracks', 10, 18);
    return;
  }

  // ── Cluster outlines (drawn first, underneath ball circles) ──
  const clusters = state.clusters || [];
  clusters.forEach((c, i) => {
    const cx   = sX(c.x);
    const cy   = sY(c.y);
    const span = sR(c.span_px);
    const isNearest = i === 0;
    const clrStroke = isNearest ? '#ff8800' : '#ffaa44';
    const clrFill   = isNearest ? 'rgba(255,136,0,0.08)' : 'rgba(255,170,68,0.06)';

    // Dashed spanning circle
    ctx.save();
    ctx.setLineDash([6, 5]);
    ctx.beginPath();
    ctx.arc(cx, cy, Math.max(span, 12), 0, Math.PI * 2);
    ctx.strokeStyle = clrStroke;
    ctx.lineWidth = isNearest ? 2.5 : 1.8;
    ctx.stroke();
    ctx.fillStyle = clrFill;
    ctx.fill();
    ctx.setLineDash([]);
    ctx.restore();

    // Centroid dot
    ctx.beginPath();
    ctx.arc(cx, cy, 4, 0, Math.PI * 2);
    ctx.fillStyle = clrStroke;
    ctx.fill();

    // Label: ball count, distance, width
    const spanIn = c.span_m != null ? (c.span_m * 39.3701).toFixed(1) + '"' : '?';
    ctx.font = 'bold 12px monospace';
    ctx.fillStyle = clrStroke;
    const labelX = cx + Math.max(span, 12) + 5;
    ctx.fillText(`×${c.count}  ${c.distance_m.toFixed(1)}m`, labelX, cy - 2);
    ctx.fillText(spanIn + ' wide', labelX, cy + 13);
  });

  tracks.forEach((t, i) => {
    const cx   = sX(t.x);
    const cy   = sY(t.y);
    const r    = sR(t.radius);
    const isNearest = i === 0;

    const color = isNearest ? '#00ff88' : '#00ccff';
    const dimColor = isNearest ? 'rgba(0,255,136,0.25)' : 'rgba(0,204,255,0.15)';

    // ── Filled ring ──
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.5;
    ctx.stroke();
    ctx.fillStyle = dimColor;
    ctx.fill();

    // ── Centre crosshair ──
    const cs = 6;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(cx - cs, cy); ctx.lineTo(cx + cs, cy);
    ctx.moveTo(cx, cy - cs); ctx.lineTo(cx, cy + cs);
    ctx.stroke();

    // ── Bearing line to bottom of frame ──
    if (isNearest) {
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = 'rgba(0,255,136,0.3)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx, cy + r);
      ctx.lineTo(cx, canvas.height);
      ctx.stroke();
      ctx.setLineDash([]);
    }
  });

  // ── HUD bar ──
  ctx.fillStyle = 'rgba(0,0,0,0.6)';
  ctx.fillRect(0, 0, canvas.width, 24);
  ctx.font = '12px monospace';
  ctx.fillStyle = '#aaffaa';
  ctx.fillText(
    `DEBUG  │  tracks: ${tracks.length}  │  clusters: ${clusters.length}  │  `+
    `lat: ${state.latency_ms.toFixed(1)}ms  │  `+
    `fps: ${state.fps.toFixed(1)}  │  `+
    `health: ${state.health}`,
    8, 16
  );
}

// ─────────────────────────────────────────────────────
// Debug Toggle
// ─────────────────────────────────────────────────────

function toggleDebug() {
  state.debugMode = !state.debugMode;
  const btn  = document.getElementById('debug-btn');
  const hint = document.getElementById('debug-hint');
  const wrap = document.querySelector('.feed-wrapper');

  if (state.debugMode) {
    btn.textContent = 'ON';
    btn.className   = 'debug-btn on';
    hint.textContent = 'Bounding boxes, labels, velocity vectors active';
    wrap.classList.add('debug-active');
  } else {
    btn.textContent = 'OFF';
    btn.className   = 'debug-btn off';
    hint.textContent = 'Bounding boxes hidden';
    wrap.classList.remove('debug-active');
  }

  socket.emit('toggle_debug', { enabled: state.debugMode });
}

// ─────────────────────────────────────────────────────
// Low-Light Toggle
// ─────────────────────────────────────────────────────

function _updateLowLightBtn() {
  const btn  = document.getElementById('ll-btn');
  const hint = document.getElementById('ll-hint');
  if (state.lowLightMode) {
    btn.textContent  = 'ON';
    btn.className    = 'debug-btn on';
    hint.textContent = 'YOLO threshold 0.28 + HSV colour fusion active';
  } else {
    btn.textContent  = 'OFF';
    btn.className    = 'debug-btn off';
    hint.textContent = 'Normal detection mode';
  }
}

function toggleLowLight() {
  state.lowLightMode = !state.lowLightMode;
  _updateLowLightBtn();
  socket.emit('toggle_low_light', { enabled: state.lowLightMode });
}

// ─────────────────────────────────────────────────────
// HSV Sliders
// ─────────────────────────────────────────────────────

function updateHSVLabel() {
  ['lh','uh','ls','us','lv','uv'].forEach(id => {
    setText(`${id}-val`, document.getElementById(id).value);
  });
  updateHSVSwatch();
}

function syncHSVSliders(lower, upper) {
  const ids = ['lh','ls','lv'];
  ids.forEach((id, i) => {
    document.getElementById(id).value = lower[i];
    setText(`${id}-val`, lower[i]);
  });
  ['uh','us','uv'].forEach((id, i) => {
    document.getElementById(id).value = upper[i];
    setText(`${id}-val`, upper[i]);
  });
  updateHSVSwatch();
}

function saveHSV() {
  const lower = [
    parseInt(document.getElementById('lh').value),
    parseInt(document.getElementById('ls').value),
    parseInt(document.getElementById('lv').value),
  ];
  const upper = [
    parseInt(document.getElementById('uh').value),
    parseInt(document.getElementById('us').value),
    parseInt(document.getElementById('uv').value),
  ];
  socket.emit('update_hsv', { lower, upper });
  const btn = document.querySelector('#panel-hsv .btn-small');
  btn.textContent = 'Sent ✓';
  setTimeout(() => { btn.textContent = 'Apply'; }, 1200);
}

function updateHSVSwatch() {
  // Approximate the midpoint hue → CSS hsl
  const lh = parseInt(document.getElementById('lh').value);
  const uh = parseInt(document.getElementById('uh').value);
  const midH = ((lh + uh) / 2) * 2;  // OpenCV H is 0-180, CSS is 0-360
  const ls   = parseInt(document.getElementById('ls').value);
  const us   = parseInt(document.getElementById('us').value);
  const midS = Math.round(((ls + us) / 2) / 255 * 100);
  document.getElementById('hsv-swatch').style.background =
    `hsl(${midH}, ${midS}%, 55%)`;
}

// ─────────────────────────────────────────────────────
// Latency Sparkline
// ─────────────────────────────────────────────────────

function drawSparkline() {
  const c   = document.getElementById('latency-chart');
  const ctx = c.getContext('2d');
  const w   = c.width;
  const h   = c.height;
  const data = state.latencyHistory;

  ctx.clearRect(0, 0, w, h);

  if (data.length < 2) return;

  const max = Math.max(30, ...data);
  const min = 0;

  // Threshold lines
  [15, 20].forEach(thresh => {
    const ty = h - ((thresh - min) / (max - min)) * h;
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = thresh === 15 ? 'rgba(80,200,80,0.4)' : 'rgba(200,150,50,0.4)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, ty);
    ctx.lineTo(w, ty);
    ctx.stroke();
    ctx.fillStyle = thresh === 15 ? 'rgba(80,200,80,0.6)' : 'rgba(200,150,50,0.6)';
    ctx.font = '9px monospace';
    ctx.fillText(`${thresh}ms`, 2, ty - 2);
  });
  ctx.setLineDash([]);

  // Filled area
  ctx.beginPath();
  ctx.moveTo(0, h);
  data.forEach((v, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - ((v - min) / (max - min)) * h;
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  ctx.lineTo(w, h);
  ctx.closePath();
  ctx.fillStyle = 'rgba(0,200,100,0.12)';
  ctx.fill();

  // Line
  ctx.beginPath();
  data.forEach((v, i) => {
    const x = (i / (data.length - 1)) * w;
    const y = h - ((v - min) / (max - min)) * h;
    const latColor = v < 15 ? '#00cc66' : v < 25 ? '#ffaa22' : '#ff4444';
    if (i === 0) {
      ctx.strokeStyle = latColor;
      ctx.beginPath();
      ctx.moveTo(x, y);
    } else {
      ctx.lineTo(x, y);
      ctx.strokeStyle = latColor;
    }
  });
  ctx.lineWidth = 1.8;
  ctx.stroke();
}

// ─────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────

function switchCamera(dev) {
  const btns = document.querySelectorAll('.cam-btn');
  btns.forEach(b => b.classList.remove('active', 'switching'));
  const target = document.getElementById(`cam-btn-${dev}`);
  if (target) target.classList.add('switching');
  setText('camera-status', `Switching…`);
  socket.emit('switch_camera', { device: dev });
}

function setActiveCamBtn(dev) {
  const btns = document.querySelectorAll('.cam-btn');
  btns.forEach(b => {
    b.classList.remove('active', 'switching');
    b.dataset.dev = b.id.replace('cam-btn-', '');
  });
  const active = document.getElementById(`cam-btn-${dev}`);
  if (active) active.classList.add('active');
}

function switchModel(version) {
  const btns = document.querySelectorAll('[id^="model-btn-"]');
  btns.forEach(b => b.classList.remove('active', 'switching'));
  const target = document.getElementById(`model-btn-${version}`);
  if (target) target.classList.add('switching');
  setText('model-status', 'Switching…');
  socket.emit('switch_model', { version });
}

function setActiveModelBtn(version) {
  state.activeModel = version;
  const btns = document.querySelectorAll('[id^="model-btn-"]');
  btns.forEach(b => b.classList.remove('active', 'switching'));
  const active = document.getElementById(`model-btn-${version}`);
  if (active) active.classList.add('active');
  setText('model-status', version);
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function confColor(c) {
  if (c > 0.85) return '#00cc66';
  if (c > 0.65) return '#ffaa22';
  return '#ff4444';
}

function drawArrow(ctx, x1, y1, x2, y2, color, lineWidth) {
  const angle = Math.atan2(y2 - y1, x2 - x1);
  const len   = Math.hypot(x2 - x1, y2 - y1);
  if (len < 5) return;

  ctx.strokeStyle = color;
  ctx.fillStyle   = color;
  ctx.lineWidth   = lineWidth;

  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.lineTo(x2, y2);
  ctx.stroke();

  const headLen = Math.min(10, len * 0.4);
  ctx.beginPath();
  ctx.moveTo(x2, y2);
  ctx.lineTo(x2 - headLen * Math.cos(angle - 0.4), y2 - headLen * Math.sin(angle - 0.4));
  ctx.lineTo(x2 - headLen * Math.cos(angle + 0.4), y2 - headLen * Math.sin(angle + 0.4));
  ctx.closePath();
  ctx.fill();
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

// ─────────────────────────────────────────────────────
// Gimbal Control
// ─────────────────────────────────────────────────────

let _gimbalConnected = false;
let _gimbalPan       = 0;
let _gimbalTilt      = 42;
let _gimbalRoll      = null;
let _gimbalPitch     = null;
let _gimbalYaw       = null;
let _dpadTimer       = null;
let _dpadDir         = null;
let _lastDpadLogTime    = 0;     // throttle dashboard→server TX log
let _gimbalFetchPending = false; // prevent request pile-up

const DPAD_STEP_DEG     = 4;    // degrees moved per tick
const DPAD_TICK_MS      = 55;   // tick interval while held (~18 Hz)
const DPAD_LOG_INTERVAL = 500;  // log at most every 500 ms during hold

socket.on('gimbal_state', (s) => {
  _gimbalConnected = !!s.connected;
  const badge = document.getElementById('gimbal-status-badge');
  if (badge) {
    badge.textContent = s.connected ? `Connected · ${s.port}` : (s.error || 'Disconnected');
    badge.classList.toggle('badge-ok',  s.connected);
    badge.classList.toggle('badge-bad', !s.connected);
  }
  if (s.pan  !== undefined) { _gimbalPan  = s.pan; }
  if (s.tilt !== undefined) { _gimbalTilt = s.tilt; }
  _updateGimbalDisplay();
});

socket.on('gimbal_imu', (imu) => {
  _gimbalRoll  = imu.roll;
  _gimbalPitch = imu.pitch;
  _gimbalYaw   = imu.yaw;
  _updateGimbalDisplay();
});

socket.on('serial_ports', (ports) => {
  const sel = document.getElementById('gimbal-port-select');
  if (!sel) return;
  sel.innerHTML = '<option value="">— Select port —</option>';
  ports.forEach(p => {
    const opt = document.createElement('option');
    opt.value = p.device;
    opt.textContent = p.description ? `${p.device}  (${p.description})` : p.device;
    sel.appendChild(opt);
  });
});

function _updateGimbalDisplay() {
  setText('gimbal-pan-val',   `${Math.round(_gimbalPan)}°`);
  setText('gimbal-tilt-val',  `${Math.round(_gimbalTilt)}°`);
  setText('gimbal-roll-val',  _gimbalRoll  !== null ? `${_gimbalRoll.toFixed(1)}°`  : '—°');
  setText('gimbal-pitch-val', _gimbalPitch !== null ? `${_gimbalPitch.toFixed(1)}°` : '—°');
  setText('gimbal-yaw-val',   _gimbalYaw   !== null ? `${_gimbalYaw.toFixed(1)}°`   : '—°');
}

function dpadStart(dir) {
  if (_dpadDir === dir) return;   // already held
  dpadStop();
  _dpadDir = dir;
  _dpadTick();   // immediate first move
  _dpadTimer = setInterval(_dpadTick, DPAD_TICK_MS);
}

function dpadStop() {
  if (_dpadTimer) { clearInterval(_dpadTimer); _dpadTimer = null; }
  _dpadDir = null;
}

function _dpadTick() {
  if (_dpadDir === 'panLeft')   _gimbalPan  = Math.max(-180, _gimbalPan  - DPAD_STEP_DEG);
  if (_dpadDir === 'panRight')  _gimbalPan  = Math.min( 180, _gimbalPan  + DPAD_STEP_DEG);
  if (_dpadDir === 'tiltUp')    _gimbalTilt = Math.min(  90, _gimbalTilt + DPAD_STEP_DEG);
  if (_dpadDir === 'tiltDown')  _gimbalTilt = Math.max(   0, _gimbalTilt - DPAD_STEP_DEG);
  _updateGimbalDisplay();

  // HTTP POST — ~5ms round-trip vs ~150ms for SocketIO polling
  if (!_gimbalFetchPending) {
    _gimbalFetchPending = true;
    const pan = _gimbalPan, tilt = _gimbalTilt;
    fetch('/api/gimbal/set', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pan, tilt }),
    }).finally(() => { _gimbalFetchPending = false; });
  }

  // Throttled log — show direction + target angles without flooding console
  const now = Date.now();
  if (now - _lastDpadLogTime >= DPAD_LOG_INTERVAL) {
    _lastDpadLogTime = now;
    const dirLabel = { panLeft: '◄ Pan L', panRight: '► Pan R', tiltUp: '▲ Tilt U', tiltDown: '▼ Tilt D' }[_dpadDir] || _dpadDir;
    appendLog(`→ CMD ${dirLabel}  pan=${Math.round(_gimbalPan)}°  tilt=${Math.round(_gimbalTilt)}°`, 'info');
  }
}

function scanPorts() {
  socket.emit('list_serial_ports');
}

function gimbalConnect() {
  const portInput = document.getElementById('gimbal-port-input');
  const port = portInput ? portInput.value.trim() : '';
  const badge = document.getElementById('gimbal-status-badge');
  if (badge) { badge.textContent = 'Connecting…'; badge.className = 'panel-badge gimbal-status-badge'; }
  socket.emit('gimbal_connect', { port: port || null });
}

function gimbalDisconnect() {
  dpadStop();
  socket.emit('gimbal_disconnect');
}

function gimbalHome() {
  dpadStop();
  _gimbalPan  = 0;
  _gimbalTilt = 42;
  _updateGimbalDisplay();
  fetch('/api/gimbal/set', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pan: 0, tilt: 42 }),
  }).catch(() => {});
  socket.emit('gimbal_home');  // still emit for the console log
}

// ─────────────────────────────────────────────────────
// Debug Console
// ─────────────────────────────────────────────────────

const MAX_CONSOLE_LINES = 100;
let _consoleLinesCount = 0;

socket.on('log', (data) => {
  appendLog(data.msg, data.level || 'info');
});

function appendLog(msg, level = 'info') {
  const body = document.getElementById('console-body');
  if (!body) return;

  const now = new Date();
  const ts  = `${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}:${String(now.getSeconds()).padStart(2,'0')}`;

  const line = document.createElement('div');
  line.className = `console-line log-${level}`;
  line.innerHTML = `<span class="console-ts">[${ts}]</span>${_escapeHtml(msg)}`;
  body.appendChild(line);

  _consoleLinesCount++;
  if (_consoleLinesCount > MAX_CONSOLE_LINES) {
    body.removeChild(body.firstChild);
    _consoleLinesCount--;
  }

  // Auto-scroll to bottom
  body.scrollTop = body.scrollHeight;
}

function clearConsole() {
  const body = document.getElementById('console-body');
  if (body) { body.innerHTML = ''; _consoleLinesCount = 0; }
}

function _escapeHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ─────────────────────────────────────────────────────
// Init
// ─────────────────────────────────────────────────────

updateHSVSwatch();
drawLoop();

// Apply initial button states to match default state values
(function initButtons() {
  const dbgBtn  = document.getElementById('debug-btn');
  const dbgHint = document.getElementById('debug-hint');
  const wrap    = document.querySelector('.feed-wrapper');
  if (state.debugMode) {
    dbgBtn.textContent  = 'ON';
    dbgBtn.className    = 'debug-btn on';
    dbgHint.textContent = 'Bounding boxes, labels, velocity vectors active';
    wrap.classList.add('debug-active');
  }
  _updateLowLightBtn();
})();
