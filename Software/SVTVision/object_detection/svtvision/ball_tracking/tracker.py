"""Multi-frame ball tracker using Kalman filtering and Hungarian data association"""

import numpy as np
from typing import List, Tuple, Optional
from dataclasses import dataclass, field
from scipy.optimize import linear_sum_assignment
from .utils import BallDetection, TrackingError
from .config_loader import TrackerConfig


@dataclass
class Track:
    """
    Represents a tracked ball across multiple frames using Kalman filtering.

    Attributes:
        track_id: Unique identifier for this track
        state: Kalman filter state vector [x, y, vx, vy]
        covariance: Kalman filter state covariance matrix (4×4)
        frames_since_update: Number of frames since last detection match
        confidence: Current track confidence [0.0, 1.0]
        history: Historical detections associated with this track
    """
    track_id: int
    state: np.ndarray                           # [x, y, vx, vy]
    covariance: np.ndarray                      # 4×4 covariance matrix
    frames_since_update: int = 0
    confidence: float = 1.0
    history: List[BallDetection] = field(default_factory=list)

    @property
    def position(self) -> Tuple[float, float]:
        """Returns current estimated position (x, y) in pixels"""
        return (float(self.state[0]), float(self.state[1]))

    @property
    def velocity(self) -> Tuple[float, float]:
        """Returns current estimated velocity (vx, vy) in pixels/sec"""
        return (float(self.state[2]), float(self.state[3]))

    def is_confirmed(self) -> bool:
        """Checks if track is confirmed (3+ consecutive matches)"""
        return len(self.history) >= 3


class BallTracker:
    """
    Multi-frame ball tracker using Kalman filtering and Hungarian data association.

    This tracker maintains persistent track IDs across frames, estimates ball
    velocity, and handles occlusions (temporary loss of detection). It uses a
    constant velocity motion model and the Hungarian algorithm for optimal
    detection-to-track assignment.

    State Vector: [x, y, vx, vy]
        - x, y: Ball center position in pixels
        - vx, vy: Ball velocity in pixels per second

    Thread Safety:
        This class is NOT thread-safe. Call update() from single thread.
    """

    def __init__(self, config: TrackerConfig) -> None:
        """
        Initializes ball tracker.

        Args:
            config: Tracker configuration

        Raises:
            ValueError: If configuration parameters are invalid
        """
        self.config = config
        self.active_tracks: List[Track] = []
        self.next_track_id: int = 0

    def update(
        self,
        detections: List[BallDetection],
        dt: float
    ) -> List[Track]:
        """
        Updates tracker with new detections.

        This is the main tracking loop:
        1. Predict: Propagate all tracks forward by dt using motion model
        2. Associate: Match detections to tracks using Hungarian algorithm
        3. Update: Apply Kalman update to matched tracks
        4. Create: Spawn new tracks for unmatched detections
        5. Prune: Delete tracks with age > max_track_age_frames

        Args:
            detections: List of ball detections from current frame
            dt: Time delta since last update in seconds (typically 0.033 for 30fps)

        Returns:
            List[Track]: All active tracks (CONFIRMED + OCCLUDED states).
                         Tracks are sorted by confidence (descending).

        Raises:
            ValueError: If dt <= 0 or dt > 1.0 (unreasonable time delta)
        """
        if dt <= 0 or dt > 1.0:
            raise ValueError(f"Time delta must be in (0, 1], got {dt}")

        # Step 1: Predict all tracks forward
        for track in self.active_tracks:
            self._predict_track(track, dt)

        # Step 2: Data association (Hungarian algorithm)
        assignments = self._associate_detections(detections)

        # Step 3: Update matched tracks
        matched_track_ids = set()
        for det_idx, track_idx in assignments:
            track = self.active_tracks[track_idx]
            self._update_track(track, detections[det_idx])
            matched_track_ids.add(track_idx)

        # Step 4: Increment age for unmatched tracks
        for i, track in enumerate(self.active_tracks):
            if i not in matched_track_ids:
                track.frames_since_update += 1
                track.confidence *= 0.9  # Decay confidence during occlusion

        # Step 5: Create new tracks for unmatched detections
        matched_det_ids = {det_idx for det_idx, _ in assignments}
        for i, detection in enumerate(detections):
            if i not in matched_det_ids:
                self._create_track(detection)

        # Step 6: Prune dead tracks
        self.active_tracks = [
            track for track in self.active_tracks
            if track.frames_since_update < self.config.max_track_age_frames
        ]

        # Sort by confidence (descending)
        self.active_tracks.sort(key=lambda t: t.confidence, reverse=True)

        return self.active_tracks

    def _predict_track(self, track: Track, dt: float) -> None:
        """
        Predicts track state forward by dt using Kalman filter.

        Motion Model: Constant velocity
            x_new = x + vx * dt
            y_new = y + vy * dt
            vx_new = vx
            vy_new = vy

        Args:
            track: Track to predict
            dt: Time delta in seconds
        """
        # State transition matrix: [x, y, vx, vy]
        F = np.array([
            [1, 0, dt, 0],
            [0, 1, 0, dt],
            [0, 0, 1, 0],
            [0, 0, 0, 1]
        ], dtype=np.float64)

        # Process noise covariance
        Q = np.eye(4, dtype=np.float64) * self.config.velocity_noise_std ** 2

        # Predict
        track.state = F @ track.state
        track.covariance = F @ track.covariance @ F.T + Q

    def _associate_detections(
        self,
        detections: List[BallDetection]
    ) -> List[Tuple[int, int]]:
        """
        Associates detections to tracks using Hungarian algorithm.

        Cost Matrix:
            cost[i, j] = euclidean_distance(detection[i], track[j])

        Args:
            detections: List of detections from current frame

        Returns:
            List[Tuple[int, int]]: List of (detection_idx, track_idx) assignments
        """
        if len(detections) == 0 or len(self.active_tracks) == 0:
            return []

        # Compute cost matrix (Euclidean distance)
        # Tracks that missed frames (camera shake) get a wider gate so they can
        # still re-associate after a jump, without the large gate causing
        # inter-ball confusion when balls are clustered close together.
        cost_matrix = np.zeros((len(detections), len(self.active_tracks)), dtype=np.float64)
        for i, detection in enumerate(detections):
            for j, track in enumerate(self.active_tracks):
                dist = np.linalg.norm(
                    np.array(detection.center, dtype=np.float64) - track.state[:2]
                )
                gate = (self.config.distance_threshold_px * 3.0
                        if track.frames_since_update > 0
                        else self.config.distance_threshold_px)
                cost_matrix[i, j] = dist if dist <= gate else 1e6

        # Solve assignment problem
        det_indices, track_indices = linear_sum_assignment(cost_matrix)

        # Filter out large-cost assignments
        assignments = []
        for det_idx, track_idx in zip(det_indices, track_indices):
            if cost_matrix[det_idx, track_idx] < 1e6:
                assignments.append((int(det_idx), int(track_idx)))

        return assignments

    def _update_track(self, track: Track, detection: BallDetection) -> None:
        """
        Updates track with new detection using Kalman filter update step.

        Measurement Model:
            z = [x, y]  (observe only position, not velocity)

        Args:
            track: Track to update
            detection: Matched detection
        """
        # Measurement matrix (observe only x, y)
        H = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0]
        ], dtype=np.float64)

        # Measurement noise covariance
        R = np.eye(2, dtype=np.float64) * self.config.position_noise_std ** 2

        # Measurement
        z = np.array([detection.center[0], detection.center[1]], dtype=np.float64)

        if track.frames_since_update > 0:
            # Hard-snap position after any missed frames (camera shake recovery).
            # Blending slowly from a stale prediction makes the circle visually lag;
            # snapping directly to the fresh measurement is always more accurate here.
            track.state[0] = z[0]
            track.state[1] = z[1]
            # Reset velocity to zero — previous estimate was in old camera coordinates
            track.state[2] = 0.0
            track.state[3] = 0.0
            track.covariance = np.diag([
                self.config.position_noise_std ** 2,
                self.config.position_noise_std ** 2,
                self.config.velocity_noise_std ** 2 * 10,
                self.config.velocity_noise_std ** 2 * 10,
            ])
        else:
            # Normal Kalman update when track has been continuously matched
            y_inn = z - (H @ track.state)  # Innovation
            S = H @ track.covariance @ H.T + R  # Innovation covariance
            K = track.covariance @ H.T @ np.linalg.inv(S)  # Kalman gain
            track.state = track.state + K @ y_inn
            track.covariance = (np.eye(4, dtype=np.float64) - K @ H) @ track.covariance

        # Update metadata
        track.frames_since_update = 0
        track.confidence = detection.confidence
        track.history.append(detection)

        # Limit history size (prevent memory growth)
        if len(track.history) > 30:
            track.history = track.history[-30:]

    def _create_track(self, detection: BallDetection) -> None:
        """
        Creates new track from unmatched detection.

        Args:
            detection: Detection to initialize track
        """
        # Initialize state: [x, y, vx=0, vy=0]
        initial_state = np.array([
            detection.center[0],
            detection.center[1],
            0.0,  # Unknown velocity, assume stationary
            0.0
        ], dtype=np.float64)

        # Initialize covariance (high uncertainty for velocity)
        initial_covariance = np.diag([
            self.config.position_noise_std ** 2,
            self.config.position_noise_std ** 2,
            self.config.velocity_noise_std ** 2 * 10,  # High velocity uncertainty
            self.config.velocity_noise_std ** 2 * 10
        ])

        new_track = Track(
            track_id=self.next_track_id,
            state=initial_state,
            covariance=initial_covariance,
            frames_since_update=0,
            confidence=detection.confidence,
            history=[detection]
        )

        self.active_tracks.append(new_track)
        self.next_track_id += 1

    def get_nearest_track(self) -> Optional[Track]:
        """
        Returns the nearest confirmed track (highest confidence).

        Returns:
            Optional[Track]: Nearest track if any confirmed tracks exist, None otherwise
        """
        confirmed_tracks = [t for t in self.active_tracks if t.is_confirmed()]
        if not confirmed_tracks:
            return None
        # Tracks are already sorted by confidence
        return confirmed_tracks[0]
