"""Unit tests for ColorBallDetector"""

import pytest
import numpy as np
import cv2
from svtvision.ball_tracking.color_detector import ColorBallDetector
from svtvision.ball_tracking.config_loader import ColorDetectorConfig, CameraIntrinsics


@pytest.fixture
def detector_config():
    """Standard detector configuration for testing"""
    return ColorDetectorConfig(
        hsv_lower=(20, 100, 100),
        hsv_upper=(35, 255, 255),
        min_circularity=0.7,
        min_area_px=100,
        max_area_px=50000,
        morph_kernel_size=5
    )


@pytest.fixture
def camera_intrinsics():
    """Standard camera intrinsics for testing"""
    return CameraIntrinsics(
        focal_length_px=1000.0,
        ball_diameter_m=0.150,
        image_width=1920,
        image_height=1080
    )


@pytest.fixture
def detector(detector_config, camera_intrinsics):
    """Initialized detector"""
    return ColorBallDetector(detector_config, camera_intrinsics)


def create_synthetic_ball(center=(640, 480), radius=50, hsv_color=(25, 200, 200)):
    """Creates synthetic image with single yellow ball"""
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)
    img[:, :] = (128, 128, 128)  # Gray background

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    cv2.circle(hsv, center, radius, hsv_color, -1)
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)


class TestColorBallDetector:
    """Test suite for ColorBallDetector"""

    def test_detect_single_ball(self, detector):
        """Test detection of single yellow ball"""
        frame = create_synthetic_ball(center=(640, 480), radius=50)
        detections = detector.detect(frame, timestamp=123.0)

        assert len(detections) == 1
        det = detections[0]
        assert abs(det.center[0] - 640) < 10
        assert abs(det.center[1] - 480) < 10
        assert 40 < det.radius < 60
        assert det.confidence >= 0.8  # High circularity

    def test_detect_multiple_balls(self, detector):
        """Test detection of multiple balls"""
        img = np.zeros((1080, 1920, 3), dtype=np.uint8)
        img[:, :] = (128, 128, 128)

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        positions = [(320, 300), (960, 540), (1600, 800)]
        for pos in positions:
            cv2.circle(hsv, pos, 50, (25, 200, 200), -1)

        frame = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        detections = detector.detect(frame, timestamp=123.0)

        assert len(detections) == 3
        for det in detections:
            assert det.confidence >= 0.7

    def test_reject_non_circular(self, detector_config, camera_intrinsics):
        """Test rejection of non-circular shapes"""
        img = np.zeros((1080, 1920, 3), dtype=np.uint8)
        img[:, :] = (128, 128, 128)

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        # Draw yellow rectangle (low circularity)
        cv2.rectangle(hsv, (300, 200), (400, 300), (25, 200, 200), -1)

        frame = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

        # Use strict circularity threshold
        strict_config = ColorDetectorConfig(
            hsv_lower=(20, 100, 100),
            hsv_upper=(35, 255, 255),
            min_circularity=0.8  # Strict
        )
        detector = ColorBallDetector(strict_config, camera_intrinsics)
        detections = detector.detect(frame, timestamp=123.0)

        assert len(detections) == 0  # Rectangle rejected

    def test_filter_by_area(self, detector):
        """Test area filtering (min/max)"""
        img = np.zeros((1080, 1920, 3), dtype=np.uint8)
        img[:, :] = (128, 128, 128)

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        # Too small (radius=3)
        cv2.circle(hsv, (300, 300), 3, (25, 200, 200), -1)
        # Just right (radius=30)
        cv2.circle(hsv, (960, 540), 30, (25, 200, 200), -1)
        # Too large (radius=150)
        cv2.circle(hsv, (1600, 800), 150, (25, 200, 200), -1)

        frame = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
        detections = detector.detect(frame, timestamp=123.0)

        assert len(detections) == 1  # Only medium ball
        assert 20 < detections[0].radius < 40

    def test_invalid_input(self, detector):
        """Test handling of invalid inputs"""
        with pytest.raises(ValueError, match="Frame is None"):
            detector.detect(None, timestamp=123.0)

        with pytest.raises(ValueError, match="empty"):
            detector.detect(np.array([]), timestamp=123.0)

        with pytest.raises(ValueError, match="BGR image"):
            detector.detect(np.zeros((1080, 1920), dtype=np.uint8), timestamp=123.0)

    def test_update_hsv_thresholds(self, detector):
        """Test runtime HSV threshold updates"""
        # Initially detects yellow (H=25)
        frame_yellow = create_synthetic_ball(hsv_color=(25, 200, 200))
        dets1 = detector.detect(frame_yellow, timestamp=123.0)
        assert len(dets1) == 1

        # Update to orange range
        detector.update_hsv_thresholds(lower=(10, 100, 100), upper=(20, 255, 255))

        # No longer detects yellow
        dets2 = detector.detect(frame_yellow, timestamp=124.0)
        assert len(dets2) == 0

        # Now detects orange
        frame_orange = create_synthetic_ball(hsv_color=(15, 200, 200))
        dets3 = detector.detect(frame_orange, timestamp=125.0)
        assert len(dets3) == 1


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
