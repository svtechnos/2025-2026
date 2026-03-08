"""Main orchestrator for ball detection pipeline"""

import os
import math
import time
import cv2
import numpy as np
from typing import List, Optional
from .color_detector import ColorBallDetector
from .tracker import BallTracker, Track
from .utils import BallDetection, BallCluster, PipelineResult, BallTrackingException
from .config_loader import BallTrackingConfig


def _merge_detections(detections: List[BallDetection], iou_threshold: float = 0.3) -> List[BallDetection]:
    """
    Deduplicate overlapping detections from YOLO and HSV using NMS.
    When both detectors fire on the same ball, keeps the higher-confidence one.
    """
    if len(detections) <= 1:
        return detections

    boxes  = [[d.center[0] - d.radius, d.center[1] - d.radius,
               d.radius * 2, d.radius * 2] for d in detections]
    scores = [float(d.confidence) for d in detections]

    indices = cv2.dnn.NMSBoxes(boxes, scores, score_threshold=0.0, nms_threshold=iou_threshold)
    if len(indices) == 0:
        return []
    return [detections[i] for i in np.array(indices).flatten()]


def _trim_to_span(member_idxs: List[int],
                  x_reals: List,
                  depths: List,
                  max_span_m: float) -> List[int]:
    """
    Sliding-window trim: return the largest subset of member_idxs whose
    real-world horizontal span (rightmost_x - leftmost_x) <= max_span_m.
    Among windows of equal ball count, keeps the one nearest to the camera.
    Balls with no depth estimate (x_real=None) are always retained.

    O(n log n) — optimal, no iterative trimming needed.
    """
    positioned   = [(x_reals[i], i) for i in member_idxs if x_reals[i] is not None]
    unpositioned = [i for i in member_idxs if x_reals[i] is None]

    if len(positioned) <= 1:
        return member_idxs

    positioned.sort()
    xs   = [p[0] for p in positioned]
    idxs = [p[1] for p in positioned]

    best_count    = 1
    best_left     = 0
    best_min_dist = min((depths[i] for i in idxs if depths[i] is not None), default=float('inf'))

    left = 0
    for right in range(len(positioned)):
        while xs[right] - xs[left] > max_span_m:
            left += 1
        count   = right - left + 1
        win_min = min((depths[idxs[k]] for k in range(left, right + 1)
                       if depths[idxs[k]] is not None), default=float('inf'))
        if count > best_count or (count == best_count and win_min < best_min_dist):
            best_count    = count
            best_left     = left
            best_min_dist = win_min

    return idxs[best_left: best_left + best_count] + unpositioned


def _cluster_tracks(tracks: List[Track],
                    cluster_diameter_m: float = 0.6572,
                    max_span_m: float = 0.635,
                    max_depth_gap_m: float = 1.2,
                    focal_length_px: float = 1000.0,
                    image_center_x: float = 640.0,
                    cluster_radius_px: float = 150.0) -> List[BallCluster]:
    """
    Groups confirmed tracks whose real-world floor-plane distance fits within
    cluster_diameter_m, then trims each cluster so its horizontal span
    (leftmost to rightmost x_real) is at most max_span_m (25.00 in = 0.635 m).

    Formation: greedy all-pairs check — a ball joins a cluster only if it is
    within cluster_diameter_m of every existing member (no chaining).

    Span trim: sliding window on x_real finds the largest subset that fits in
    max_span_m; among equal-size windows keeps the nearest to the camera.

    Returns clusters sorted by ball_count descending (most balls first),
    distance_m as tiebreaker — cluster 0 is always the best intake target.
    """
    confirmed = [t for t in tracks if t.is_confirmed()]
    n = len(confirmed)
    if n == 0:
        return []

    # Pre-compute depth and real-world X for each track
    depths = [
        t.history[-1].distance_m if t.history else None
        for t in confirmed
    ]
    x_reals = [
        (confirmed[i].position[0] - image_center_x) * depths[i] / focal_length_px
        if depths[i] is not None else None
        for i in range(n)
    ]

    def can_pair(i: int, j: int) -> bool:
        """True if balls i and j are within cluster_diameter_m on the floor plane."""
        xi, di = x_reals[i], depths[i]
        xj, dj = x_reals[j], depths[j]
        if xi is not None and xj is not None and di is not None and dj is not None:
            return math.hypot(xi - xj, di - dj) <= cluster_diameter_m
        if xi is not None and xj is not None:
            return (abs(xi - xj) <= cluster_diameter_m and
                    (di is None or dj is None or abs(di - dj) <= max_depth_gap_m))
        pi_x, pi_y = confirmed[i].position
        pj_x, pj_y = confirmed[j].position
        return math.hypot(pi_x - pj_x, pi_y - pj_y) <= cluster_radius_px

    # Greedy clustering: seed from nearest ball, add a new ball only when it fits
    # within cluster_diameter_m of EVERY existing member.  This strictly enforces
    # the diameter bound — Union-Find allows chaining which inflates cluster size.
    order = sorted(range(n),
                   key=lambda i: depths[i] if depths[i] is not None else float('inf'))

    cluster_members: List[List[int]] = []
    for i in order:
        best_cluster = -1
        best_count = -1
        for c_idx, members in enumerate(cluster_members):
            if all(can_pair(i, m) for m in members):
                if len(members) > best_count:
                    best_cluster = c_idx
                    best_count = len(members)
        if best_cluster == -1:
            cluster_members.append([i])
        else:
            cluster_members[best_cluster].append(i)

    # Span trim: ensure leftmost–rightmost real-world x <= max_span_m
    if max_span_m > 0:
        cluster_members = [
            _trim_to_span(m, x_reals, depths, max_span_m)
            for m in cluster_members
        ]
        cluster_members = [m for m in cluster_members if m]

    clusters: List[BallCluster] = []
    for cluster_id, member_idxs in enumerate(cluster_members):
        members = [confirmed[m] for m in member_idxs]
        positions = [t.position for t in members]
        cx = sum(p[0] for p in positions) / len(positions)
        cy = sum(p[1] for p in positions) / len(positions)

        distances = [t.history[-1].distance_m for t in members if t.history]
        min_dist = min(distances) if distances else 0.0

        # Span: distance from centroid to the farthest ball edge
        span_px = max(
            math.hypot(p[0] - cx, p[1] - cy) + (t.history[-1].radius if t.history else 20)
            for p, t in zip(positions, members)
        )

        # Real-world horizontal span (leftmost to rightmost x_real)
        member_x_reals = [x_reals[m] for m in member_idxs if x_reals[m] is not None]
        span_m = (max(member_x_reals) - min(member_x_reals)) if len(member_x_reals) >= 2 else 0.0

        clusters.append(BallCluster(
            cluster_id=cluster_id,
            centroid_x=cx,
            centroid_y=cy,
            ball_count=len(members),
            ball_ids=[t.track_id for t in members],
            distance_m=min_dist,
            span_radius_px=span_px,
            span_m=span_m,
        ))

    clusters.sort(key=lambda c: (-c.ball_count, c.distance_m))
    # Re-assign sequential IDs after sort
    for idx, c in enumerate(clusters):
        c.cluster_id = idx

    return clusters


def _resolve_model_path(model_path: str) -> str:
    """Return an absolute path to the model file, checking a few candidate locations."""
    if os.path.isabs(model_path) and os.path.exists(model_path):
        return model_path
    # Relative to cwd
    if os.path.exists(model_path):
        return os.path.abspath(model_path)
    # Relative to object_detection/ root (two levels up from this file)
    pkg_root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
    candidate = os.path.join(pkg_root, model_path)
    if os.path.exists(candidate):
        return candidate
    return model_path  # Return as-is; existence check will fail gracefully


class BallDetectionPipeline:
    """
    Main orchestrator for ball detection pipeline.

    This class coordinates the entire detection pipeline:
    1. Color detection (ColorBallDetector)
    2. Optional ML confirmation (BallClassifier) - Phase 3
    3. Multi-frame tracking (BallTracker)
    4. Performance monitoring (latency, FPS)

    Thread Safety:
        NOT thread-safe. Create separate instances per processing thread.
    """

    def __init__(self, config: BallTrackingConfig) -> None:
        """
        Initializes ball detection pipeline.

        Args:
            config: Master configuration for all pipeline components

        Raises:
            ValueError: If configuration is invalid
        """
        self.config = config

        # HSV detector always runs
        self.color_detector = ColorBallDetector(config.color_detector, config.camera_intrinsics)

        # YOLO detector loaded alongside HSV when model is available
        self.yolo_detector = None
        model_path = _resolve_model_path(config.ml_classifier.model_path)

        if config.ml_classifier.enabled and os.path.exists(model_path):
            try:
                from .yolo_detector import YOLODetector
                self.yolo_detector = YOLODetector(model_path, config.ml_classifier, config.camera_intrinsics)
                print(f'[Pipeline] YOLO + HSV fusion active: {model_path}')
            except Exception as e:
                print(f'[Pipeline] YOLO load failed ({e}), running HSV only')
        else:
            if config.ml_classifier.enabled:
                print(f'[Pipeline] Model not found at {model_path}, running HSV only')

        self.detector_type = 'yolo+hsv' if self.yolo_detector else 'hsv'

        self.tracker = BallTracker(config.tracker)
        self.ml_classifier: Optional = None
        self.low_light_mode: bool = False

        # Performance monitoring
        self._frame_timestamps: List[float] = []
        self._latency_samples: List[float] = []

    def process(
        self,
        frame_bgr: np.ndarray,
        timestamp: float,
    ) -> PipelineResult:
        """
        Processes a single frame through the detection pipeline.

        Pipeline Stages:
            1. Color detection (5-10ms)
            2. ML confirmation (3-5ms, optional) - Phase 3
            3. Multi-frame tracking (1-2ms)
            4. Performance monitoring (<1ms)

        Args:
            frame_bgr: Input frame in BGR color space, shape (H, W, 3), dtype uint8
            timestamp: Frame timestamp in seconds (monotonic clock)

        Returns:
            PipelineResult: Contains tracks, detections, latency, FPS, and metadata

        Raises:
            ValueError: If frame or timestamp is invalid
            BallTrackingException: If pipeline stage fails
        """
        t_start = time.perf_counter()

        # Stage 1: Detection — YOLO always; HSV added in low-light mode
        hsv_dets  = (self.color_detector.detect(frame_bgr, timestamp)
                     if self.low_light_mode else [])
        yolo_dets = (self.yolo_detector.detect(frame_bgr, timestamp)
                     if self.yolo_detector else [])
        detections = _merge_detections(hsv_dets + yolo_dets)

        # Stage 2: ML confirmation (optional, Phase 3)
        if self.ml_classifier is not None and len(detections) > 0:
            # TODO: Implement ML confirmation in Phase 3
            pass

        # Stage 3: Multi-frame tracking
        dt = self._compute_dt(timestamp)
        tracks = self.tracker.update(detections, dt)

        # Stage 3b: Cluster nearby confirmed tracks for path planner
        cfg = self.config.clustering
        cam = self.config.camera_intrinsics
        clusters = (
            _cluster_tracks(
                tracks,
                cluster_diameter_m=cfg.cluster_diameter_m,
                max_span_m=cfg.max_span_m,
                max_depth_gap_m=cfg.max_depth_gap_m,
                focal_length_px=cam.focal_length_px,
                image_center_x=cam.image_center_x,
                cluster_radius_px=cfg.cluster_radius_px,
            )
            if cfg is not None and cfg.enabled
            else []
        )

        # Stage 4: Performance monitoring
        t_end = time.perf_counter()
        latency_ms = (t_end - t_start) * 1000.0
        fps = self._update_fps(timestamp)

        # Log latency samples for statistics
        self._latency_samples.append(latency_ms)
        if len(self._latency_samples) > 100:
            self._latency_samples = self._latency_samples[-100:]

        # Check performance thresholds
        if latency_ms > self.config.performance.latency_error_threshold_ms:
            print(f"ERROR: Pipeline latency {latency_ms:.1f}ms exceeds threshold "
                  f"{self.config.performance.latency_error_threshold_ms}ms")
        elif latency_ms > self.config.performance.latency_warn_threshold_ms:
            print(f"WARNING: Pipeline latency {latency_ms:.1f}ms exceeds threshold "
                  f"{self.config.performance.latency_warn_threshold_ms}ms")

        return PipelineResult(
            tracks=tracks,
            detections=detections,
            latency_ms=latency_ms,
            fps=fps,
            timestamp=timestamp,
            clusters=clusters,
        )

    def _compute_dt(self, timestamp: float) -> float:
        """
        Computes time delta since last frame.

        Args:
            timestamp: Current frame timestamp

        Returns:
            float: Time delta in seconds (capped at 0.1 sec to handle pauses)
        """
        if len(self._frame_timestamps) == 0:
            dt = 1.0 / self.config.processing_fps  # Default to configured FPS
        else:
            dt = timestamp - self._frame_timestamps[-1]
            dt = min(dt, 0.1)  # Cap at 100ms to handle pauses

        self._frame_timestamps.append(timestamp)
        if len(self._frame_timestamps) > self.config.performance.fps_window_size:
            self._frame_timestamps = self._frame_timestamps[-self.config.performance.fps_window_size:]

        return dt

    def _update_fps(self, timestamp: float) -> float:
        """
        Computes current processing FPS.

        Args:
            timestamp: Current frame timestamp

        Returns:
            float: FPS averaged over last N frames
        """
        if len(self._frame_timestamps) < 2:
            return 0.0

        time_span = self._frame_timestamps[-1] - self._frame_timestamps[0]
        if time_span == 0:
            return 0.0

        fps = (len(self._frame_timestamps) - 1) / time_span
        return fps

    def switch_model(self, model_path: str) -> bool:
        """
        Hot-swap the YOLO model at runtime without restarting the pipeline.

        Returns True on success, False if the model file doesn't exist or fails to load.
        """
        resolved = _resolve_model_path(model_path)
        if not os.path.exists(resolved):
            print(f'[Pipeline] Model not found: {resolved}')
            return False
        try:
            from .yolo_detector import YOLODetector
            self.yolo_detector = YOLODetector(resolved, self.config.ml_classifier, self.config.camera_intrinsics)
            self.detector_type = 'yolo+hsv'
            print(f'[Pipeline] Model switched to: {resolved}')
            return True
        except Exception as e:
            print(f'[Pipeline] Model switch failed ({e})')
            return False

    def get_latency_stats(self) -> dict:
        """
        Returns latency statistics for monitoring.

        Returns:
            dict: Statistics including mean, median, p95, p99 latency in ms
        """
        if len(self._latency_samples) == 0:
            return {'mean': 0, 'median': 0, 'p95': 0, 'p99': 0, 'min': 0, 'max': 0}

        samples = np.array(self._latency_samples)
        return {
            'mean': float(np.mean(samples)),
            'median': float(np.median(samples)),
            'p95': float(np.percentile(samples, 95)),
            'p99': float(np.percentile(samples, 99)),
            'min': float(np.min(samples)),
            'max': float(np.max(samples))
        }

    def draw_detections(
        self,
        frame_bgr: np.ndarray,
        tracks: List[Track]
    ) -> np.ndarray:
        """
        Draws detection overlays on frame for visualization.

        Args:
            frame_bgr: Input frame to draw on (will be copied)
            tracks: List of tracks to visualize

        Returns:
            np.ndarray: Frame with detection overlays
        """
        output = frame_bgr.copy()

        for track in tracks:
            if not track.is_confirmed():
                continue  # Only draw confirmed tracks

            x, y = track.position
            x, y = int(x), int(y)

            # Draw circle
            color = (0, 255, 0) if track == tracks[0] else (0, 255, 255)  # Green for nearest, yellow for others
            cv2.circle(output, (x, y), 30, color, self.config.dashboard['overlay_thickness'])

            # Draw track ID
            if self.config.dashboard['show_track_ids']:
                cv2.putText(output, f"ID:{track.track_id}", (x + 35, y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

            # Draw confidence
            if self.config.dashboard['show_confidence']:
                cv2.putText(output, f"{track.confidence:.2f}", (x + 35, y + 10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

            # Draw distance
            if self.config.dashboard['show_distance'] and len(track.history) > 0:
                dist = track.history[-1].distance_m
                cv2.putText(output, f"{dist:.1f}m", (x + 35, y + 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

        return output
