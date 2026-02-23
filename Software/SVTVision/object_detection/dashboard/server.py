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
from flask import Flask, render_template, Response
from flask_socketio import SocketIO

# Allow imports from the object_detection package root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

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
        self.debug_mode     = False
        self.hsv_lower      = [20, 100, 100]
        self.hsv_upper      = [35, 255, 255]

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
    if latency_ms > 50 or fps < 10:
        return 'CRITICAL'
    if latency_ms > 20 or fps < 25:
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
    """Open real camera or fall back to simulation."""
    cap = cv2.VideoCapture(0)
    if cap.isOpened():
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)
        print('[Server] Real camera opened on device 0')
        return cap
    cap.release()
    print('[Server] No camera found — using SimulatedCamera')
    return SimulatedCamera()


# ─────────────────────────────────────────────────────
# Detection Thread
# ─────────────────────────────────────────────────────

_stop_event = threading.Event()


def detection_thread():
    """
    Background thread: captures frames, runs pipeline, updates shared state.
    Runs at up to 30 fps. Broadcasts telemetry at 10 Hz via SocketIO.
    """
    camera = open_camera()
    emit_interval = 0.1   # 10 Hz telemetry
    last_emit = 0.0

    print('[Server] Detection thread started')

    while not _stop_event.is_set():
        ret, frame = camera.read()
        if not ret or frame is None:
            time.sleep(0.033)
            continue

        # Resize to configured resolution
        h, w = config.camera_intrinsics.image_height, config.camera_intrinsics.image_width
        frame = cv2.resize(frame, (w, h))

        timestamp = time.monotonic()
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

    nearest = tracks_payload[0] if tracks_payload else None
    stats   = pipeline.get_latency_stats()
    health  = state.health

    socketio.emit('telemetry', {
        'tracks':      tracks_payload,
        'count':       len(tracks_payload),
        'nearest':     nearest,
        'latency_ms':  round(result.latency_ms, 1),
        'fps':         round(result.fps, 1),
        'health':      health,
        'latency_p95': round(stats.get('p95', 0), 1),
        'latency_mean': round(stats.get('mean', 0), 1),
        'debug_mode':  state.debug_mode,
        'hsv_lower':   state.hsv_lower,
        'hsv_upper':   state.hsv_upper,
        'timestamp_ms': int(time.monotonic() * 1000),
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

        tracks, _, _, _, _, debug = state.snapshot()

        if debug:
            frame = _draw_debug_overlay(frame, tracks)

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


def _draw_debug_overlay(frame, tracks):
    """Draws bounding boxes, labels, and velocity vectors onto frame."""
    out = frame.copy()
    for i, t in enumerate(tracks):
        if not t.is_confirmed():
            continue
        x, y = int(t.position[0]), int(t.position[1])
        r = t.history[-1].radius if t.history else 20
        dist = t.history[-1].distance_m if t.history else 0.0
        conf = t.confidence
        vx, vy = t.velocity

        color = (0, 255, 0) if i == 0 else (0, 220, 255)

        # Bounding circle
        cv2.circle(out, (x, y), r, color, 2)
        # Centre dot
        cv2.circle(out, (x, y), 3, color, -1)

        # Velocity arrow
        vscale = 0.3
        ex, ey = int(x + vx * vscale), int(y + vy * vscale)
        if abs(ex - x) + abs(ey - y) > 5:
            cv2.arrowedLine(out, (x, y), (ex, ey), (255, 180, 0), 2, tipLength=0.3)

        # Label box
        label_lines = [
            f'ID:{t.track_id}  conf:{conf:.2f}',
            f'{dist:.2f}m',
        ]
        lx, ly = x + r + 6, y - 10
        for j, line in enumerate(label_lines):
            cv2.putText(out, line, (lx, ly + j * 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)

    # Frame info bar
    cv2.rectangle(out, (0, 0), (280, 22), (0, 0, 0), -1)
    cv2.putText(out, f'Tracks: {len([t for t in tracks if t.is_confirmed()])}  '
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


# ─────────────────────────────────────────────────────
# SocketIO Events
# ─────────────────────────────────────────────────────

@socketio.on('connect')
def on_connect():
    print('[SocketIO] Client connected')


@socketio.on('disconnect')
def on_disconnect():
    print('[SocketIO] Client disconnected')


@socketio.on('toggle_debug')
def on_toggle_debug(data):
    state.debug_mode = bool(data.get('enabled', False))
    print(f'[SocketIO] Debug mode → {state.debug_mode}')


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


# ─────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────

if __name__ == '__main__':
    t = threading.Thread(target=detection_thread, daemon=True)
    t.start()

    print('[Server] Dashboard running at http://localhost:5800')
    socketio.run(app, host='0.0.0.0', port=5800, debug=False, allow_unsafe_werkzeug=True)
