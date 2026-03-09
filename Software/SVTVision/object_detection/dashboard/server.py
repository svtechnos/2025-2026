"""
SVTVision Ball Detection Dashboard Server

Streams live camera feed, detection overlays, and telemetry
via Flask + SocketIO. Falls back to simulated frames when no
camera is connected (development mode).

Run:
    cd object_detection
    python dashboard/server.py
    Open http://localhost:5800
"""

import sys
import os
import time
import threading
import math
import cv2
import numpy as np
from flask import Flask, render_template, Response, request, jsonify
from flask_socketio import SocketIO

# Allow imports from the object_detection package root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import gimbal as _gimbal
from nt_publisher import NTPublisher

from svtvision.ball_tracking.color_detector import ColorBallDetector
from svtvision.ball_tracking.tracker import BallTracker
from svtvision.ball_tracking.ball_pipeline import BallDetectionPipeline
from svtvision.ball_tracking.config_loader import (
    BallTrackingConfig, ColorDetectorConfig, TrackerConfig,
    MLClassifierConfig, CameraIntrinsics, PerformanceConfig
)

# ─────────────────────────────────────────────────────
# App Setup
# ─────────────────────────────────────────────────────

app = Flask(__name__)
app.config['SECRET_KEY'] = 'svtvision-secret'
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')

# CLAHE instance for low-light frame preprocessing (created once, reused every frame)
_clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))

# Normal and low-light YOLO confidence thresholds
_CONF_NORMAL    = 0.40
_CONF_LOW_LIGHT = 0.28


def _apply_low_light_boost(frame_bgr: np.ndarray) -> np.ndarray:
    """
    Boost frame visibility for dark environments using CLAHE on the LAB
    luminance channel.  Enhances local contrast without blowing out
    bright regions, making dim balls more detectable by YOLO.
    """
    lab = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = _clahe.apply(l)
    return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)


def _on_gimbal_state(s: dict):
    """Called by gimbal module when connection state changes."""
    socketio.emit('gimbal_state', s)


def _on_gimbal_imu(imu: dict):
    """Called by gimbal module when new IMU data arrives (20 Hz)."""
    socketio.emit('gimbal_imu', imu)


def _on_gimbal_log(msg: str, level: str = "info"):
    """Forward gimbal print output to the dashboard console."""
    socketio.emit('log', {'msg': msg, 'level': level})


_gimbal.set_state_callback(_on_gimbal_state)
_gimbal.set_imu_callback(_on_gimbal_imu)
_gimbal.set_log_callback(_on_gimbal_log)


# ─────────────────────────────────────────────────────
# Shared State
# ─────────────────────────────────────────────────────

class SharedState:
    """Thread-safe container for latest pipeline results"""

    def __init__(self):
        self._lock = threading.Lock()
        self.latest_frame   = None   # Raw BGR frame (no overlay)
        self.latest_tracks  = []
        self.latest_dets    = []
        self.latency_ms     = 0.0
        self.fps            = 0.0
        self.health         = 'INITIALIZING'
        self.debug_mode     = True
        self.low_light_mode = False
        self.hsv_lower      = [20, 100, 100]
        self.hsv_upper      = [35, 255, 255]
        self.active_model   = 'v2'

    def update(self, frame, tracks, dets, latency_ms, fps):
        with self._lock:
            self.latest_frame  = frame
            self.latest_tracks = tracks
            self.latest_dets   = dets
            self.latency_ms    = latency_ms
            self.fps           = fps
            self.health        = _compute_health(latency_ms, fps)

    def get_frame(self):
        with self._lock:
            return self.latest_frame.copy() if self.latest_frame is not None else None

    def snapshot(self):
        with self._lock:
            return (
                self.latest_tracks[:],
                self.latest_dets[:],
                self.latency_ms,
                self.fps,
                self.health,
                self.debug_mode,
            )


state = SharedState()


def _compute_health(latency_ms, fps):
    if latency_ms > 120 or fps < 10:
        return 'CRITICAL'
    if latency_ms > 70 or fps < 20:
        return 'WARNING'
    if fps == 0:
        return 'INITIALIZING'
    return 'HEALTHY'


# ─────────────────────────────────────────────────────
# Default Pipeline Config
# ─────────────────────────────────────────────────────

def build_default_config():
    config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'ball_tracking.yaml')
    if os.path.exists(config_path):
        try:
            return BallTrackingConfig.from_yaml(config_path)
        except Exception as e:
            print(f'[Server] Config load failed ({e}), using defaults')

    return BallTrackingConfig(
        enabled=True,
        processing_fps=30,
        camera_id='front_camera_1',
        color_detector=ColorDetectorConfig(
            hsv_lower=(20, 100, 100),
            hsv_upper=(35, 255, 255),
            min_circularity=0.7,
            min_area_px=100,
            max_area_px=50000,
            morph_kernel_size=5,
        ),
        tracker=TrackerConfig(
            max_track_age_frames=10,
            min_track_confidence=0.5,
            distance_threshold_px=100.0,
            velocity_noise_std=0.1,
            position_noise_std=0.05,
        ),
        ml_classifier=MLClassifierConfig(enabled=False),
        camera_intrinsics=CameraIntrinsics(
            focal_length_px=1000.0,
            ball_diameter_m=0.150,
            image_width=1280,
            image_height=720,
        ),
        performance=PerformanceConfig(
            log_latency=False,
            latency_warn_threshold_ms=20.0,
            latency_error_threshold_ms=50.0,
            fps_window_size=30,
        ),
    )


config = build_default_config()
pipeline = BallDetectionPipeline(config)

# Available YOLO model versions (relative to object_detection root)
_MODEL_PATHS = {
    'v1': 'models/instance segmentation/v1/best.onnx',
    'v2': 'models/instance segmentation/v2/best (3).onnx',
}

# NetworkTables publisher — server mode, other laptops connect to this machine
_nt = NTPublisher(server_mode=True)

# Dummy data published at 10 Hz when no real camera/detections are available
_DUMMY_NEAREST = {'x': 640.0, 'y': 400.0, 'distance_m': 2.0, 'confidence': 0.91}

def _dummy_nt_thread():
    """Publishes hardcoded dummy detection data until a real camera connects."""
    import time as _time
    print('[NT] Dummy data thread started — publishing placeholder detections')
    while not _stop_event.is_set():
        if state.latest_frame is None:
            _nt.update(
                nearest=_DUMMY_NEAREST,
                ball_count=1,
                cluster_count=0,
                fps=0.0,
                latency_ms=0.0,
                health='NO_CAMERA',
                detector_type='DUMMY',
                focal_length_px=config.camera_intrinsics.focal_length_px,
                image_center_x=config.camera_intrinsics.image_center_x,
            )
        _time.sleep(0.1)   # 10 Hz


# ─────────────────────────────────────────────────────
# Simulated Camera (fallback when no hardware)
# ─────────────────────────────────────────────────────

class SimulatedCamera:
    """
    Generates synthetic 1280×720 frames with moving yellow balls.
    Used automatically when no real camera is detected.
    """

    def __init__(self, width=1280, height=720, num_balls=3):
        self.width  = width
        self.height = height
        self.t      = 0.0

        # Each ball: [cx, cy, radius, vx, vy, phase_offset]
        self.balls = [
            [300,  360, 45, 60,  40, 0.0],
            [700,  200, 38, -40, 55, 2.1],
            [1000, 500, 52, -30, -45, 4.3],
        ]

    def read(self):
        dt = 0.033
        self.t += dt

        bg = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        # Subtle grey field
        bg[:] = (40, 40, 40)
        # Field lines
        cv2.line(bg, (0, self.height // 2), (self.width, self.height // 2), (55, 55, 55), 1)
        cv2.line(bg, (self.width // 2, 0), (self.width // 2, self.height), (55, 55, 55), 1)
        cv2.putText(bg, 'SIMULATED FEED - No Camera Detected', (10, 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (80, 80, 80), 1)

        for ball in self.balls:
            cx, cy, r, vx, vy, phase = ball

            # Oscillate positions
            cx_now = int(cx + math.sin(self.t * vx / 200 + phase) * 180)
            cy_now = int(cy + math.cos(self.t * vy / 200 + phase) * 130)

            cx_now = max(r + 5, min(self.width  - r - 5, cx_now))
            cy_now = max(r + 5, min(self.height - r - 5, cy_now))

            # Yellow ball in HSV space
            roi_size = r * 2 + 10
            x1 = max(0, cx_now - r - 5)
            y1 = max(0, cy_now - r - 5)
            x2 = min(self.width,  x1 + roi_size)
            y2 = min(self.height, y1 + roi_size)

            roi = bg[y1:y2, x1:x2]
            roi_hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            cv2.circle(roi_hsv, (cx_now - x1, cy_now - y1), r, (27, 220, 220), -1)
            bg[y1:y2, x1:x2] = cv2.cvtColor(roi_hsv, cv2.COLOR_HSV2BGR)

            # Subtle specular highlight
            cv2.circle(bg, (cx_now - r // 4, cy_now - r // 4), r // 5, (255, 245, 150), -1)

        return True, bg

    def isOpened(self):
        return True

    def release(self):
        pass


def open_camera():
    """Try devices 0-3 in order and open the first one that returns frames."""
    for dev_idx in range(4):
        cap = cv2.VideoCapture(dev_idx)
        if not cap.isOpened():
            continue
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1920)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1200)
        cap.set(cv2.CAP_PROP_FPS,          50)
        ret, frame = cap.read()
        if ret and frame is not None and frame.shape[0] > 0:
            actual_h, actual_w = frame.shape[:2]
            print(f'[Server] Camera opened on device {dev_idx} — {actual_w}×{actual_h}')
            with _camera_state['lock']:
                _camera_state['current_device'] = dev_idx
            return cap
        cap.release()

    print('[Server] No camera found — using SimulatedCamera')
    return SimulatedCamera()


# ─────────────────────────────────────────────────────
# Detection Thread
# ─────────────────────────────────────────────────────

_stop_event = threading.Event()

# Camera switch state — detection thread polls this each frame
_camera_state = {
    'lock':            threading.Lock(),
    'current_device':  0,      # updated when a switch succeeds
    'requested_device': None,  # set by SocketIO event; None = no pending switch
}


def open_camera_device(dev_idx):
    """Open a specific device index and return the cap, or None on failure."""
    cap = cv2.VideoCapture(dev_idx)
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1200)
    cap.set(cv2.CAP_PROP_FPS,          50)
    ret, frame = cap.read()
    if not ret or frame is None or frame.shape[0] == 0:
        cap.release()
        return None
    actual_h, actual_w = frame.shape[:2]
    print(f'[Server] Camera switched to device {dev_idx} — {actual_w}×{actual_h}')
    return cap


def detection_thread(camera):
    """
    Background thread: captures frames, runs pipeline, updates shared state.
    Runs at up to 30 fps. Broadcasts telemetry at 10 Hz via SocketIO.
    Camera is opened on the main thread and passed in.
    """
    emit_interval = 0.1   # 10 Hz telemetry
    last_emit = 0.0

    print('[Server] Detection thread started')

    while not _stop_event.is_set():
        # Check for pending camera switch request
        with _camera_state['lock']:
            requested = _camera_state['requested_device']
        if requested is not None:
            new_cap = open_camera_device(requested)
            if new_cap is not None:
                camera.release()
                camera = new_cap
                with _camera_state['lock']:
                    _camera_state['current_device']  = requested
                    _camera_state['requested_device'] = None
                socketio.emit('camera_switched', {'device': requested, 'ok': True})
            else:
                print(f'[Server] Switch to device {requested} failed')
                with _camera_state['lock']:
                    _camera_state['requested_device'] = None
                socketio.emit('camera_switched', {'device': requested, 'ok': False})

        ret, frame = camera.read()
        if not ret or frame is None:
            time.sleep(0.033)
            continue

        # Resize to configured resolution
        h, w = config.camera_intrinsics.image_height, config.camera_intrinsics.image_width
        frame = cv2.resize(frame, (w, h))

        timestamp = time.monotonic()

        # Low-light mode: lower YOLO threshold + enable HSV fusion.
        # CLAHE is NOT applied to the inference frame — preprocessing that
        # differs from training-data distribution hurts YOLO accuracy.
        # HSV is lighting-robust for known-colour (yellow) balls.
        if pipeline.yolo_detector:
            pipeline.yolo_detector.conf_threshold = (
                _CONF_LOW_LIGHT if state.low_light_mode else _CONF_NORMAL
            )
        pipeline.low_light_mode = state.low_light_mode

        result = pipeline.process(frame, timestamp)

        state.update(frame, result.tracks, result.detections,
                     result.latency_ms, result.fps)

        # Emit telemetry at 10 Hz (not every frame — reduces WS load)
        now = time.monotonic()
        if now - last_emit >= emit_interval:
            last_emit = now
            _emit_telemetry(result)

    camera.release()
    print('[Server] Detection thread stopped')


def _emit_telemetry(result):
    """Serialise pipeline result and emit via SocketIO."""
    tracks_payload = []
    for t in result.tracks:
        if t.is_confirmed():
            x, y = t.position
            vx, vy = t.velocity
            dist = t.history[-1].distance_m if t.history else 0.0
            tracks_payload.append({
                'id':         t.track_id,
                'x':          round(x, 1),
                'y':          round(y, 1),
                'vx':         round(vx, 1),
                'vy':         round(vy, 1),
                'radius':     t.history[-1].radius if t.history else 20,
                'confidence': round(t.confidence, 3),
                'distance_m': round(dist, 2),
            })

    # Sort by distance so index 0 is always the nearest ball (green circle)
    tracks_payload.sort(key=lambda t: t['distance_m'])
    nearest = tracks_payload[0] if tracks_payload else None
    stats   = pipeline.get_latency_stats()
    health  = state.health

    clusters_payload = []
    for c in result.clusters:
        clusters_payload.append({
            'id':         c.cluster_id,
            'x':          round(c.centroid_x, 1),
            'y':          round(c.centroid_y, 1),
            'count':      c.ball_count,
            'ball_ids':   c.ball_ids,
            'distance_m': round(c.distance_m, 2),
            'span_px':    round(c.span_radius_px, 1),
            'span_m':     round(c.span_m, 3),
        })

    # Publish to NetworkTables (10 Hz, same cadence as SocketIO telemetry)
    _nt.update(
        nearest=nearest,
        ball_count=len(tracks_payload),
        cluster_count=len(clusters_payload),
        fps=result.fps,
        latency_ms=result.latency_ms,
        health=state.health,
        detector_type=pipeline.detector_type,
        focal_length_px=config.camera_intrinsics.focal_length_px,
        image_center_x=config.camera_intrinsics.image_center_x,
        tracks=tracks_payload,
        clusters=clusters_payload,
        timestamp_ms=int(time.monotonic() * 1000),
        latency_p95_ms=stats.get('p95', 0.0),
        latency_mean_ms=stats.get('mean', 0.0),
    )

    socketio.emit('telemetry', {
        'tracks':        tracks_payload,
        'count':         len(tracks_payload),
        'nearest':       nearest,
        'clusters':      clusters_payload,
        'latency_ms':    round(result.latency_ms, 1),
        'fps':           round(result.fps, 1),
        'health':        health,
        'latency_p95':   round(stats.get('p95', 0), 1),
        'latency_mean':  round(stats.get('mean', 0), 1),
        'debug_mode':      state.debug_mode,
        'low_light_mode':  state.low_light_mode,
        'detector_type':   pipeline.detector_type,
        'active_model':    state.active_model,
        'timestamp_ms':  int(time.monotonic() * 1000),
    })


# ─────────────────────────────────────────────────────
# MJPEG Stream
# ─────────────────────────────────────────────────────

def generate_frames():
    """
    Yields MJPEG frames. Draws detection overlay when debug_mode is True,
    so even clients without JavaScript see the overlay.
    """
    while True:
        frame = state.get_frame()
        if frame is None:
            time.sleep(0.033)
            continue

        ret, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if not ret:
            continue

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' +
            buf.tobytes() +
            b'\r\n'
        )
        time.sleep(0.033)   # ~30 fps cap


def _draw_debug_overlay(frame, tracks, clusters=None):
    """Draws bounding circles, cluster outlines, and a HUD bar onto frame."""
    import math as _math
    out = frame.copy()

    # Draw cluster outlines (dashed orange ring + centroid crosshair + count label)
    if clusters:
        for c in clusters:
            cx, cy = int(c.centroid_x), int(c.centroid_y)
            span   = max(int(c.span_radius_px), 20)
            # Draw dashed circle by plotting short arcs
            import math as _math
            steps, dash = 36, 0.6
            for k in range(steps):
                if k % 2 == 0:
                    a0 = 2 * _math.pi * k / steps
                    a1 = 2 * _math.pi * (k + dash) / steps
                    pts = [
                        (int(cx + span * _math.cos(a)), int(cy + span * _math.sin(a)))
                        for a in [a0 + (a1 - a0) * s / 6 for s in range(7)]
                    ]
                    for p, q in zip(pts, pts[1:]):
                        cv2.line(out, p, q, (0, 140, 255), 2)
            # Centroid dot
            cv2.circle(out, (cx, cy), 4, (0, 140, 255), -1)
            # Ball count label
            cv2.putText(out, f'x{c.ball_count}  {c.distance_m:.1f}m',
                        (cx + span + 4, cy + 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 140, 255), 1)

    # Draw individual ball circles
    confirmed = [t for t in tracks if t.is_confirmed()]
    for i, t in enumerate(confirmed):
        x, y = int(t.position[0]), int(t.position[1])
        r = t.history[-1].radius if t.history else 20
        color = (0, 255, 0) if i == 0 else (0, 220, 255)
        cv2.circle(out, (x, y), r, color, 2)
        cv2.circle(out, (x, y), 3, color, -1)

    # Frame info bar
    n_clusters = len(clusters) if clusters else 0
    cv2.rectangle(out, (0, 0), (360, 22), (0, 0, 0), -1)
    cv2.putText(out, f'Tracks: {len(confirmed)}  Clusters: {n_clusters}  '
                     f'Lat: {state.latency_ms:.1f}ms  FPS: {state.fps:.1f}',
                (6, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)

    return out


# ─────────────────────────────────────────────────────
# Flask Routes
# ─────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/video_feed')
def video_feed():
    return Response(
        generate_frames(),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


@app.route('/api/gimbal/set', methods=['POST'])
def api_gimbal_set():
    """Low-latency HTTP endpoint for gimbal pan/tilt commands.
    Bypasses SocketIO polling overhead — round-trip ~5ms instead of ~150ms.
    """
    data = request.get_json(force=True, silent=True) or {}
    pan  = float(data.get('pan',  _gimbal._current_pan))
    tilt = float(data.get('tilt', _gimbal._current_tilt))
    pan  = max(-180.0, min(180.0, pan))
    tilt = max(0.0,    min(90.0,  tilt))
    _gimbal.send_pan_tilt(pan, tilt)
    return '', 204


# ─────────────────────────────────────────────────────
# SocketIO Events
# ─────────────────────────────────────────────────────

@socketio.on('connect')
def on_connect():
    print('[SocketIO] Client connected')
    gs = _gimbal.get_state()
    socketio.emit('init', {
        'hsv_lower':      state.hsv_lower,
        'hsv_upper':      state.hsv_upper,
        'active_device':  _camera_state['current_device'],
        'active_model':   state.active_model,
        'gimbal':         gs,
    })


@socketio.on('disconnect')
def on_disconnect():
    print('[SocketIO] Client disconnected')


@socketio.on('toggle_debug')
def on_toggle_debug(data):
    state.debug_mode = bool(data.get('enabled', False))
    print(f'[SocketIO] Debug mode → {state.debug_mode}')


@socketio.on('toggle_low_light')
def on_toggle_low_light(data):
    state.low_light_mode = bool(data.get('enabled', False))
    mode = 'ON' if state.low_light_mode else 'OFF'
    conf = _CONF_LOW_LIGHT if state.low_light_mode else _CONF_NORMAL
    print(f'[SocketIO] Low-light mode → {mode} (YOLO threshold {conf}, HSV {"on" if state.low_light_mode else "off"})')
    socketio.emit('log', {'msg': f'[Vision] Low-light mode {mode} — YOLO threshold {conf}, HSV fusion {"on" if state.low_light_mode else "off"}',
                          'level': 'info' if state.low_light_mode else 'warn'})


@socketio.on('switch_camera')
def on_switch_camera(data):
    dev = int(data.get('device', 0))
    print(f'[SocketIO] Camera switch requested → device {dev}')
    with _camera_state['lock']:
        _camera_state['requested_device'] = dev


@socketio.on('switch_model')
def on_switch_model(data):
    version = data.get('version', 'v1')
    path = _MODEL_PATHS.get(version)
    if not path:
        socketio.emit('log', {'msg': f'[Model] Unknown version: {version}', 'level': 'warn'})
        return
    ok = pipeline.switch_model(path)
    if ok:
        state.active_model = version
        socketio.emit('model_switched', {'version': version, 'ok': True})
        socketio.emit('log', {'msg': f'[Model] Switched to {version} ({path})', 'level': 'info'})
    else:
        socketio.emit('model_switched', {'version': version, 'ok': False})
        socketio.emit('log', {'msg': f'[Model] Failed to load {version}', 'level': 'error'})


@socketio.on('update_hsv')
def on_update_hsv(data):
    lower = data.get('lower', state.hsv_lower)
    upper = data.get('upper', state.hsv_upper)
    try:
        pipeline.color_detector.update_hsv_thresholds(
            tuple(lower), tuple(upper)
        )
        state.hsv_lower = lower
        state.hsv_upper = upper
        print(f'[SocketIO] HSV updated → lower={lower}, upper={upper}')
    except ValueError as e:
        print(f'[SocketIO] HSV update rejected: {e}')


@socketio.on('list_serial_ports')
def on_list_serial_ports():
    ports = _gimbal.list_ports()
    socketio.emit('serial_ports', ports)
    descs = [f"{p['device']} ({p['description']})" if p.get('description') else p['device'] for p in ports]
    msg = f"[Server] Found {len(ports)} port(s)" + (f": {', '.join(descs)}" if descs else "")
    socketio.emit('log', {'msg': msg, 'level': 'info' if ports else 'warn'})


@socketio.on('gimbal_connect')
def on_gimbal_connect(data):
    port = data.get('port', None) or None   # empty string → None (auto)
    label = port if port else 'auto-detect'
    socketio.emit('log', {'msg': f'[Server] Gimbal connect → {label}', 'level': 'info'})
    # Run in background — probe can block several seconds per port
    def _do_connect():
        ok, found_port, fw = _gimbal.connect(port)
        socketio.emit('gimbal_state', {**_gimbal.get_state(), 'fw': fw, 'error': '' if ok else 'Not found'})
    threading.Thread(target=_do_connect, daemon=True).start()


@socketio.on('gimbal_disconnect')
def on_gimbal_disconnect():
    socketio.emit('log', {'msg': '[Server] Gimbal disconnect', 'level': 'warn'})
    _gimbal.disconnect()


@socketio.on('gimbal_set')
def on_gimbal_set(data):
    pan  = float(data.get('pan',  _gimbal._current_pan))
    tilt = float(data.get('tilt', _gimbal._current_tilt))
    pan  = max(-180.0, min(180.0, pan))
    tilt = max(0.0,    min(90.0,  tilt))
    _gimbal.send_pan_tilt(pan, tilt)
    # No echo back — client already tracks commanded angles locally


@socketio.on('gimbal_home')
def on_gimbal_home():
    _gimbal.send_pan_tilt(0.0, 42.0)
    socketio.emit('gimbal_state', _gimbal.get_state())
    socketio.emit('log', {'msg': '[Gimbal] CMD home → pan=0° tilt=42°', 'level': 'info'})


# ─────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────

if __name__ == '__main__':
    camera = open_camera()

    t = threading.Thread(target=detection_thread, args=(camera,), daemon=True)
    t.start()

    threading.Thread(target=_dummy_nt_thread, daemon=True).start()

    print('[Server] Dashboard running at http://localhost:5800')
    try:
        socketio.run(app, host='0.0.0.0', port=5800, debug=False, allow_unsafe_werkzeug=True)
    finally:
        _stop_event.set()
        _nt.stop()
