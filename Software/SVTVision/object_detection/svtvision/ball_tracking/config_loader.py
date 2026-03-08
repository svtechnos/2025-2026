"""Configuration loader for ball tracking"""

import yaml
from pathlib import Path
from dataclasses import dataclass
from typing import Tuple, List
from .utils import ConfigurationError


@dataclass
class ColorDetectorConfig:
    """Configuration for ColorBallDetector"""
    hsv_lower: Tuple[int, int, int]
    hsv_upper: Tuple[int, int, int]
    min_circularity: float = 0.7
    min_area_px: int = 100
    max_area_px: int = 50000
    morph_kernel_size: int = 5


@dataclass
class TrackerConfig:
    """Configuration for BallTracker"""
    max_track_age_frames: int = 10
    min_track_confidence: float = 0.5
    distance_threshold_px: float = 100.0
    velocity_noise_std: float = 0.1
    position_noise_std: float = 0.05


@dataclass
class MLClassifierConfig:
    """Configuration for BallClassifier (Phase 3)"""
    enabled: bool = False
    model_path: str = "models/ball_classifier.onnx"
    confidence_threshold: float = 0.7
    batch_size: int = 5
    input_size: int = 64


@dataclass
class CameraIntrinsics:
    """Camera calibration parameters"""
    focal_length_px: float = 1000.0
    ball_diameter_m: float = 0.150
    camera_height_m: float = 0.50   # camera lens height above floor (metres) — measure and update
    image_width: int = 1920
    image_height: int = 1080
    image_center_x: int = 960
    image_center_y: int = 540


@dataclass
class PerformanceConfig:
    """Performance monitoring configuration"""
    log_latency: bool = True
    latency_warn_threshold_ms: float = 20.0
    latency_error_threshold_ms: float = 50.0
    fps_window_size: int = 30


@dataclass
class ClusteringConfig:
    """Configuration for ball clustering"""
    enabled: bool = True
    cluster_diameter_m: float = 0.6572  # 25.874 in — max floor-plane pairwise distance between any two cluster members
    max_span_m: float = 0.635           # 25.00 in — max real-world horizontal span (leftmost to rightmost ball)
    max_depth_gap_m: float = 1.2        # depth sanity guard — balls further apart in depth are NOT clustered
    cluster_radius_px: float = 150.0    # pixel-space fallback when depth is unavailable


@dataclass
class BallTrackingConfig:
    """Master configuration for ball tracking pipeline"""
    color_detector: ColorDetectorConfig
    tracker: TrackerConfig
    ml_classifier: MLClassifierConfig
    camera_intrinsics: CameraIntrinsics
    performance: PerformanceConfig
    clustering: ClusteringConfig = None

    enabled: bool = True
    processing_fps: int = 30
    camera_id: str = "front_camera_1"

    @classmethod
    def from_yaml(cls, yaml_path: str) -> 'BallTrackingConfig':
        """
        Loads configuration from YAML file.

        Args:
            yaml_path: Path to ball_tracking.yaml configuration file

        Returns:
            BallTrackingConfig: Loaded configuration

        Raises:
            FileNotFoundError: If YAML file not found
            ConfigurationError: If configuration validation fails
        """
        path = Path(yaml_path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {yaml_path}")

        with path.open('r') as f:
            data = yaml.safe_load(f)

        # Parse sections
        color_cfg = ColorDetectorConfig(
            hsv_lower=tuple(data['color_detector']['hsv_lower']),
            hsv_upper=tuple(data['color_detector']['hsv_upper']),
            min_circularity=data['color_detector']['min_circularity'],
            min_area_px=data['color_detector']['min_area_px'],
            max_area_px=data['color_detector']['max_area_px'],
            morph_kernel_size=data['color_detector']['morph_kernel_size']
        )

        tracker_cfg = TrackerConfig(
            max_track_age_frames=data['tracker']['max_track_age_frames'],
            min_track_confidence=data['tracker']['min_track_confidence'],
            distance_threshold_px=data['tracker']['distance_threshold_px'],
            velocity_noise_std=data['tracker']['velocity_noise_std'],
            position_noise_std=data['tracker']['position_noise_std']
        )

        ml_cfg = MLClassifierConfig(
            enabled=data['ml_classifier']['enabled'],
            model_path=data['ml_classifier']['model_path'],
            confidence_threshold=data['ml_classifier']['confidence_threshold'],
            batch_size=data['ml_classifier']['batch_size'],
            input_size=data['ml_classifier']['input_size']
        )

        intrinsics = CameraIntrinsics(
            focal_length_px=data['camera_intrinsics']['focal_length_px'],
            ball_diameter_m=data['camera_intrinsics']['ball_diameter_m'],
            camera_height_m=data['camera_intrinsics'].get('camera_height_m', 0.50),
            image_width=data['camera_intrinsics']['image_width'],
            image_height=data['camera_intrinsics']['image_height'],
            image_center_x=data['camera_intrinsics']['image_center_x'],
            image_center_y=data['camera_intrinsics']['image_center_y']
        )

        perf_cfg = PerformanceConfig(
            log_latency=data['performance']['log_latency'],
            latency_warn_threshold_ms=data['performance']['latency_warn_threshold_ms'],
            latency_error_threshold_ms=data['performance']['latency_error_threshold_ms'],
            fps_window_size=data['performance']['fps_window_size']
        )

        cluster_section = data.get('clustering', {})
        cluster_cfg = ClusteringConfig(
            enabled=cluster_section.get('enabled', True),
            cluster_diameter_m=cluster_section.get('cluster_diameter_m', 0.6572),
            max_span_m=cluster_section.get('max_span_m', 0.635),
            max_depth_gap_m=cluster_section.get('max_depth_gap_m', 1.2),
            cluster_radius_px=cluster_section.get('cluster_radius_px', 150.0),
        )

        config = cls(
            enabled=data['ball_tracking']['enabled'],
            processing_fps=data['ball_tracking']['processing_fps'],
            camera_id=data['ball_tracking']['camera_id'],
            color_detector=color_cfg,
            tracker=tracker_cfg,
            ml_classifier=ml_cfg,
            camera_intrinsics=intrinsics,
            performance=perf_cfg,
            clustering=cluster_cfg,
        )

        # Validate
        _validate_config(config)

        return config


def _validate_config(config: BallTrackingConfig) -> None:
    """
    Validates configuration parameters.

    Args:
        config: Configuration to validate

    Raises:
        ConfigurationError: If any parameter is out of valid range
    """
    # HSV ranges
    h_lower, s_lower, v_lower = config.color_detector.hsv_lower
    h_upper, s_upper, v_upper = config.color_detector.hsv_upper

    if not (0 <= h_lower <= 180 and 0 <= h_upper <= 180):
        raise ConfigurationError(f"HSV H must be in [0, 180], got {h_lower}, {h_upper}")
    if not (0 <= s_lower <= 255 and 0 <= s_upper <= 255):
        raise ConfigurationError(f"HSV S must be in [0, 255], got {s_lower}, {s_upper}")
    if not (0 <= v_lower <= 255 and 0 <= v_upper <= 255):
        raise ConfigurationError(f"HSV V must be in [0, 255], got {v_lower}, {v_upper}")

    # Circularity
    if not (0.0 <= config.color_detector.min_circularity <= 1.0):
        raise ConfigurationError(f"Circularity must be in [0, 1], got {config.color_detector.min_circularity}")

    # Camera intrinsics
    if config.camera_intrinsics.focal_length_px <= 0:
        raise ConfigurationError(f"Focal length must be positive, got {config.camera_intrinsics.focal_length_px}")
    if config.camera_intrinsics.ball_diameter_m <= 0:
        raise ConfigurationError(f"Ball diameter must be positive, got {config.camera_intrinsics.ball_diameter_m}")

    # Tracker
    if config.tracker.max_track_age_frames < 1:
        raise ConfigurationError(f"Max track age must be >= 1, got {config.tracker.max_track_age_frames}")

    # Processing FPS
    if config.processing_fps < 1 or config.processing_fps > 60:
        raise ConfigurationError(f"Processing FPS must be in [1, 60], got {config.processing_fps}")
