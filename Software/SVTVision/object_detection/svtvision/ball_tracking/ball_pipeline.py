"""Main orchestrator for ball detection pipeline"""

import time
import numpy as np
from typing import List, Optional
from .color_detector import ColorBallDetector
from .tracker import BallTracker, Track
from .utils import BallDetection, PipelineResult, BallTrackingException
from .config_loader import BallTrackingConfig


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

        # Initialize components
        self.color_detector = ColorBallDetector(
            config.color_detector,
            config.camera_intrinsics
        )
        self.tracker = BallTracker(config.tracker)

        # Optional ML classifier (Phase 3)
        self.ml_classifier: Optional = None
        if config.ml_classifier.enabled:
            # TODO: Implement ML classifier in Phase 3
            print("Warning: ML classifier enabled but not implemented yet (Phase 3)")
            # from .ml_classifier import BallClassifier
            # self.ml_classifier = BallClassifier(config.ml_classifier)

        # Performance monitoring
        self._frame_timestamps: List[float] = []
        self._latency_samples: List[float] = []

    def process(
        self,
        frame_bgr: np.ndarray,
        timestamp: float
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

        # Stage 1: Color detection
        detections = self.color_detector.detect(frame_bgr, timestamp)

        # Stage 2: ML confirmation (optional, Phase 3)
        if self.ml_classifier is not None and len(detections) > 0:
            # TODO: Implement ML confirmation in Phase 3
            pass

        # Stage 3: Multi-frame tracking
        dt = self._compute_dt(timestamp)
        tracks = self.tracker.update(detections, dt)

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
            timestamp=timestamp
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
