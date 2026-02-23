"""HSV color-based ball detector for yellow FUEL game pieces"""

import cv2
import numpy as np
from typing import List, Optional, Tuple
from .utils import BallDetection, BallTrackingException
from .config_loader import ColorDetectorConfig, CameraIntrinsics


class ColorBallDetector:
    """
    HSV color-based ball detector for yellow FUEL game pieces.

    This detector uses HSV color space thresholding combined with morphological
    operations and circularity filtering to detect yellow balls. Distance is
    estimated using the pinhole camera model based on known ball diameter.

    Thread Safety:
        This class is NOT thread-safe. Create separate instances per thread.
    """

    def __init__(
        self,
        config: ColorDetectorConfig,
        camera_intrinsics: CameraIntrinsics
    ) -> None:
        """
        Initializes color ball detector.

        Args:
            config: Color detector configuration (HSV thresholds, filters)
            camera_intrinsics: Camera calibration parameters

        Raises:
            ValueError: If configuration parameters are invalid
        """
        self.config = config
        self.intrinsics = camera_intrinsics

        # Pre-compute morphological kernel
        self.morph_kernel = cv2.getStructuringElement(
            cv2.MORPH_ELLIPSE,
            (config.morph_kernel_size, config.morph_kernel_size)
        )

        # HSV thresholds as numpy arrays for cv2.inRange
        self.hsv_lower = np.array(config.hsv_lower, dtype=np.uint8)
        self.hsv_upper = np.array(config.hsv_upper, dtype=np.uint8)

    def detect(
        self,
        frame_bgr: np.ndarray,
        timestamp: float
    ) -> List[BallDetection]:
        """
        Detects yellow balls in a single frame.

        Args:
            frame_bgr: Input frame in BGR color space (OpenCV format)
                       Shape: (height, width, 3), dtype: uint8
            timestamp: Frame timestamp in seconds (monotonic clock)

        Returns:
            List[BallDetection]: List of detected balls, sorted by confidence (descending).
                                 Empty list if no balls detected.

        Raises:
            ValueError: If frame is invalid (wrong shape, dtype, or empty)
            BallTrackingException: If OpenCV operation fails
        """
        # Input validation
        if frame_bgr is None or frame_bgr.size == 0:
            raise ValueError("Frame is None or empty")
        if frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3:
            raise ValueError(f"Frame must be BGR image with shape (H, W, 3), got {frame_bgr.shape}")
        if frame_bgr.dtype != np.uint8:
            raise ValueError(f"Frame must be uint8, got {frame_bgr.dtype}")

        try:
            # Convert BGR → HSV
            hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)

            # Threshold for yellow
            mask = cv2.inRange(hsv, self.hsv_lower, self.hsv_upper)

            # Morphological operations
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.morph_kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.morph_kernel)

            # Find contours
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            # Process contours
            detections = []
            for contour in contours:
                detection = self._process_contour(contour, timestamp)
                if detection is not None:
                    detections.append(detection)

            # Sort by confidence (descending)
            detections.sort(key=lambda d: d.confidence, reverse=True)

            return detections

        except cv2.error as e:
            raise BallTrackingException(f"OpenCV error in color detection: {e}") from e

    def _process_contour(
        self,
        contour: np.ndarray,
        timestamp: float
    ) -> Optional[BallDetection]:
        """
        Processes a single contour to extract ball detection.

        Args:
            contour: OpenCV contour (N×1×2 array)
            timestamp: Frame timestamp

        Returns:
            BallDetection if contour passes filters, None otherwise
        """
        # Area filter
        area = cv2.contourArea(contour)
        if area < self.config.min_area_px or area > self.config.max_area_px:
            return None

        # Circularity filter
        perimeter = cv2.arcLength(contour, True)
        if perimeter == 0:
            return None

        circularity = 4 * np.pi * area / (perimeter ** 2)
        if circularity < self.config.min_circularity:
            return None

        # Extract ball parameters
        (x, y), radius = cv2.minEnclosingCircle(contour)

        # Distance estimation (pinhole camera model)
        distance_m = self._estimate_distance(radius)

        return BallDetection(
            center=(int(x), int(y)),
            radius=int(radius),
            confidence=circularity,
            distance_m=distance_m,
            timestamp=timestamp
        )

    def _estimate_distance(self, radius_px: float) -> float:
        """
        Estimates distance to ball using pinhole camera model.

        Formula:
            distance = (real_diameter * focal_length) / pixel_diameter

        Args:
            radius_px: Ball radius in pixels

        Returns:
            float: Estimated distance in meters

        Raises:
            ValueError: If radius_px <= 0
        """
        if radius_px <= 0:
            raise ValueError(f"Radius must be positive, got {radius_px}")

        pixel_diameter = 2 * radius_px
        distance_m = (
            self.intrinsics.ball_diameter_m *
            self.intrinsics.focal_length_px /
            pixel_diameter
        )

        return distance_m

    def update_hsv_thresholds(
        self,
        lower: Tuple[int, int, int],
        upper: Tuple[int, int, int]
    ) -> None:
        """
        Updates HSV thresholds for real-time tuning via dashboard.

        Args:
            lower: New lower threshold (H, S, V)
            upper: New upper threshold (H, S, V)

        Raises:
            ValueError: If thresholds are out of range
        """
        # Validate ranges
        if not (0 <= lower[0] <= 180 and 0 <= upper[0] <= 180):
            raise ValueError(f"Hue must be in [0, 180], got {lower[0]}, {upper[0]}")
        if not (0 <= lower[1] <= 255 and 0 <= upper[1] <= 255):
            raise ValueError(f"Saturation must be in [0, 255], got {lower[1]}, {upper[1]}")
        if not (0 <= lower[2] <= 255 and 0 <= upper[2] <= 255):
            raise ValueError(f"Value must be in [0, 255], got {lower[2]}, {upper[2]}")

        self.hsv_lower = np.array(lower, dtype=np.uint8)
        self.hsv_upper = np.array(upper, dtype=np.uint8)
        self.config.hsv_lower = lower
        self.config.hsv_upper = upper

    def get_debug_mask(self, frame_bgr: np.ndarray) -> np.ndarray:
        """
        Returns the HSV threshold mask for debugging.

        Args:
            frame_bgr: Input frame in BGR format

        Returns:
            np.ndarray: Binary mask showing yellow regions
        """
        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, self.hsv_lower, self.hsv_upper)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.morph_kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.morph_kernel)
        return mask
