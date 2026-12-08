"""Utility classes and data models for ball tracking"""

from dataclasses import dataclass
from typing import Tuple, List, Optional
import numpy as np


@dataclass(frozen=True)
class BallDetection:
    """
    Immutable data class representing a single ball detection.

    Attributes:
        center: Ball center in pixel coordinates (x, y). Origin is top-left.
        radius: Ball radius in pixels
        confidence: Detection confidence [0.0, 1.0]
        distance_m: Estimated distance in meters
        timestamp: Detection timestamp (monotonic clock)
    """
    center: Tuple[int, int]
    radius: int
    confidence: float
    distance_m: float
    timestamp: float

    def __post_init__(self) -> None:
        """Validates detection parameters"""
        if self.radius < 0:
            raise ValueError(f"Radius must be non-negative, got {self.radius}")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be in [0, 1], got {self.confidence}")
        if self.distance_m < 0.0:
            raise ValueError(f"Distance must be non-negative, got {self.distance_m}")

    def to_dict(self) -> dict:
        """Converts detection to dictionary for NT4 publishing"""
        return {
            'center_x': self.center[0],
            'center_y': self.center[1],
            'radius': self.radius,
            'confidence': self.confidence,
            'distance_m': self.distance_m,
            'timestamp': self.timestamp
        }


@dataclass
class PipelineResult:
    """Result from ball detection pipeline"""
    tracks: List['Track']
    detections: List[BallDetection]
    latency_ms: float
    fps: float
    timestamp: float


# Exceptions

class BallTrackingException(Exception):
    """Base exception for ball tracking module"""
    pass


class ConfigurationError(BallTrackingException):
    """Raised when configuration validation fails"""
    pass


class CameraCalibrationError(BallTrackingException):
    """Raised when camera calibration parameters are invalid"""
    pass


class ModelLoadError(BallTrackingException):
    """Raised when ML model loading fails (Phase 3)"""
    pass


class TrackingError(BallTrackingException):
    """Raised when Kalman filter tracking fails"""
    pass
