"""YOLOv8 ONNX-based ball detector for FRC 2026 REBUILT"""

import cv2
import numpy as np
from typing import List, Tuple

from .utils import BallDetection
from .config_loader import MLClassifierConfig, CameraIntrinsics


class YOLODetector:
    """
    Ball detector using a YOLOv8n ONNX model trained on FRC 2026 FUEL balls.

    Replaces ColorBallDetector as the primary detector when a trained model
    is available. Exposes the same detect() interface so the pipeline requires
    no structural changes.

    Inference path:
        BGR frame → letterbox resize → BCHW float32 → ONNX Runtime →
        (1, 5, 8400) output → confidence filter → NMS → BallDetection list
    """

    def __init__(
        self,
        model_path: str,
        config: MLClassifierConfig,
        camera_intrinsics: CameraIntrinsics,
    ) -> None:
        self.conf_threshold = config.confidence_threshold
        self.iou_threshold  = getattr(config, 'iou_threshold', 0.45)
        self.input_size     = config.input_size if config.input_size >= 320 else 640
        self.camera_intrinsics = camera_intrinsics

        # Load ONNX model — prefer GPU, fall back to CPU automatically
        try:
            import onnxruntime as ort
        except ImportError:
            raise ImportError(
                "onnxruntime not installed. Run: pip install onnxruntime-gpu"
            )

        providers = ['TensorrtExecutionProvider', 'CUDAExecutionProvider', 'CPUExecutionProvider']
        self._session = ort.InferenceSession(model_path, providers=providers)
        self._input_name = self._session.get_inputs()[0].name

        active = self._session.get_providers()[0]
        print(f'[YOLODetector] Loaded {model_path} — provider: {active}')

    # ──────────────────────────────────────────────────────────
    # Public interface (same as ColorBallDetector)
    # ──────────────────────────────────────────────────────────

    def detect(self, frame_bgr: np.ndarray, timestamp: float) -> List[BallDetection]:
        """
        Run YOLO inference on a single BGR frame.

        Args:
            frame_bgr:  Input frame, shape (H, W, 3), dtype uint8
            timestamp:  Monotonic timestamp for the BallDetection records

        Returns:
            List of BallDetection sorted by confidence descending.
        """
        img, ratio, pad = self._letterbox(frame_bgr, self.input_size)

        # BGR → RGB, HWC → BCHW, normalise, cast
        blob = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        blob = blob.transpose(2, 0, 1)[np.newaxis].astype(np.float32) / 255.0

        raw = self._session.run(None, {self._input_name: blob})[0]  # (1, 5, 8400)
        return self._postprocess(raw, ratio, pad, frame_bgr.shape, timestamp)

    # ──────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────

    def _letterbox(
        self, img: np.ndarray, size: int
    ) -> Tuple[np.ndarray, float, Tuple[int, int]]:
        """
        Resize img to (size × size) with grey padding to preserve aspect ratio.

        Returns:
            img_padded: The padded image
            ratio:      Scale factor applied (same for both axes)
            pad:        (pad_left, pad_top) in pixels
        """
        h, w = img.shape[:2]
        ratio = size / max(h, w)
        new_w, new_h = int(round(w * ratio)), int(round(h * ratio))
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

        pad_w = (size - new_w) / 2
        pad_h = (size - new_h) / 2
        top    = int(round(pad_h - 0.1))
        bottom = int(round(pad_h + 0.1))
        left   = int(round(pad_w - 0.1))
        right  = int(round(pad_w + 0.1))

        img = cv2.copyMakeBorder(
            img, top, bottom, left, right,
            cv2.BORDER_CONSTANT, value=(114, 114, 114)
        )
        return img, ratio, (left, top)

    def _postprocess(
        self,
        output: np.ndarray,
        ratio: float,
        pad: Tuple[int, int],
        orig_shape: Tuple[int, int, int],
        timestamp: float,
    ) -> List[BallDetection]:
        """
        Convert raw ONNX output to BallDetection objects.

        YOLOv8n single-class ONNX output shape: (1, 5, 8400)
        Rows: [cx, cy, w, h, class_conf] — coordinates in 640-pixel input space.
        """
        preds = output[0].T  # (8400, 5)

        scores = preds[:, 4]
        mask   = scores >= self.conf_threshold
        if not np.any(mask):
            return []

        boxes  = preds[mask, :4].copy()   # cx, cy, w, h in letterboxed 640 space
        scores = scores[mask]

        # Undo letterbox: remove padding offset then undo scale
        boxes[:, 0] -= pad[0]  # cx
        boxes[:, 1] -= pad[1]  # cy
        boxes[:, :4] /= ratio  # back to original pixel space

        # NMS expects (x, y, w, h) in top-left form
        nms_boxes = np.stack([
            boxes[:, 0] - boxes[:, 2] / 2,  # x1
            boxes[:, 1] - boxes[:, 3] / 2,  # y1
            boxes[:, 2],                     # w
            boxes[:, 3],                     # h
        ], axis=1).tolist()

        indices = cv2.dnn.NMSBoxes(
            nms_boxes, scores.tolist(),
            self.conf_threshold, self.iou_threshold
        )
        if len(indices) == 0:
            return []

        detections = []
        for i in np.array(indices).flatten():
            cx   = float(boxes[i, 0])
            cy   = float(boxes[i, 1])
            w    = float(boxes[i, 2])
            h    = float(boxes[i, 3])
            conf = float(scores[i])

            # Convert bounding box to circle: radius = half the shorter side
            radius = max(1, int(min(w, h) / 2))
            dist   = self._estimate_distance(radius)

            detections.append(BallDetection(
                center=(int(cx), int(cy)),
                radius=radius,
                confidence=conf,
                distance_m=dist,
                timestamp=timestamp,
            ))

        detections.sort(key=lambda d: d.confidence, reverse=True)
        return detections

    def _estimate_distance(self, radius_px: float) -> float:
        """Pinhole camera distance estimate: d = (D_real * f) / (2 * r_px)"""
        if radius_px <= 0:
            return 0.0
        return (
            self.camera_intrinsics.ball_diameter_m
            * self.camera_intrinsics.focal_length_px
        ) / (radius_px * 2)

