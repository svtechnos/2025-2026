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
  tracks:      [],
  nearest:     null,
  latency_ms:  0,
  fps:         0,
  health:      'INITIALIZING',
  debugMode:   false,
  latencyHistory: [],   // last 60 values for sparkline
};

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

socket.on('disconnect', () => {
  console.log('[WS] Disconnected');
  setHealth('DISCONNECTED');
});

socket.on('telemetry', (data) => {
  state.tracks     = data.tracks     || [];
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

  // Sync slider values if server pushed an update
  if (data.hsv_lower) syncHSVSliders(data.hsv_lower, data.hsv_upper);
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

// Resize canvas to match rendered image size
function resizeCanvas() {
  canvas.width  = feedImg.clientWidth  || IMG_W;
  canvas.height = feedImg.clientHeight || IMG_H;
}
window.addEventListener('resize', resizeCanvas);
feedImg.addEventListener('load', resizeCanvas);
setTimeout(resizeCanvas, 200);

// Coordinate scale: image may be rendered smaller than IMG_W×IMG_H
function scaleX(px) { return (px / IMG_W) * canvas.width;  }
function scaleY(py) { return (py / IMG_H) * canvas.height; }
function scaleR(r)  { return (r  / IMG_W) * canvas.width;  }

// Draw loop — always runs, canvas is only visible when debug is ON
function drawLoop() {
  requestAnimationFrame(drawLoop);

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

  tracks.forEach((t, i) => {
    const cx   = scaleX(t.x);
    const cy   = scaleY(t.y);
    const r    = scaleR(t.radius);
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

    // ── Velocity arrow ──
    const vscale = 0.6;
    const ex = cx + t.vx * vscale;
    const ey = cy + t.vy * vscale;
    if (Math.abs(ex - cx) + Math.abs(ey - cy) > 8) {
      drawArrow(ctx, cx, cy, ex, ey, '#ffaa00', 2);
    }

    // ── Label box ──
    const lines = [
      `ID #${t.id}${isNearest ? '  ◀ nearest' : ''}`,
      `dist: ${t.distance_m.toFixed(2)} m`,
      `conf: ${(t.confidence * 100).toFixed(0)}%`,
      `vel:  (${t.vx.toFixed(0)}, ${t.vy.toFixed(0)}) px/s`,
    ];

    const lx = cx + r + 8;
    const ly = cy - 30;
    const lineH = 16;
    const boxW  = 170;
    const boxH  = lines.length * lineH + 10;

    // Box background
    ctx.fillStyle = 'rgba(0,0,0,0.72)';
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    roundRect(ctx, lx, ly, boxW, boxH, 4);
    ctx.fill();
    ctx.stroke();

    // Text
    ctx.font = '12px monospace';
    lines.forEach((line, j) => {
      ctx.fillStyle = j === 0 ? color : '#cccccc';
      ctx.fillText(line, lx + 7, ly + 15 + j * lineH);
    });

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
    `DEBUG  │  tracks: ${tracks.length}  │  `+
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
// Init
// ─────────────────────────────────────────────────────

updateHSVSwatch();
drawLoop();
