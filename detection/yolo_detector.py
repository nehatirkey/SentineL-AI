"""YOLO object detection, OpenCV motion fallback, and restricted-zone analysis."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from config.settings import DETECTION_CONFIG


@dataclass
class DetectionResult:
    """Single visual detection returned by ThreatDetector."""

    label: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # (x1, y1, x2, y2) in pixels
    event_type: str  # "POTENTIAL_WEAPON" | "ZONE_INTRUSION" | "SUSPICIOUS_ACTIVITY" | "MONITORED_OBJECT"
    category: str = "NORMAL"  # "WEAPON" | "DANGER" | "SUSPICIOUS" | "NORMAL"
    in_restricted_zone: bool = False


def is_center_in_zone(
    bbox: Tuple[int, int, int, int],
    frame_shape: Tuple[int, ...],
    restricted_zone: Optional[Sequence[float]],
) -> bool:
    """Return True when the bounding box center lies inside normalized [x1, y1, x2, y2]."""
    if not restricted_zone or len(restricted_zone) != 4:
        return False

    height, width = frame_shape[:2]
    if width <= 0 or height <= 0:
        return False

    zx1 = restricted_zone[0] * width
    zy1 = restricted_zone[1] * height
    zx2 = restricted_zone[2] * width
    zy2 = restricted_zone[3] * height

    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    return zx1 <= cx <= zx2 and zy1 <= cy <= zy2


class ThreatDetector:
    """Wraps YOLOv8 inference with an OpenCV motion fallback when ultralytics is absent."""

    _CATEGORY_COLORS = {
        "WEAPON": (0, 0, 255),        # Red
        "DANGER": (0, 69, 255),       # Red-Orange
        "SUSPICIOUS": (0, 180, 255),  # Amber
        "NORMAL": (0, 220, 100),      # Green
    }

    def __init__(
        self,
        model_path: Optional[str] = None,
        confidence_threshold: Optional[float] = None,
    ) -> None:
        self.model_path = model_path or DETECTION_CONFIG["model_path"]
        self.confidence_threshold = (
            confidence_threshold
            if confidence_threshold is not None
            else DETECTION_CONFIG["confidence_threshold"]
        )
        self.weapon_classes = set(DETECTION_CONFIG["weapon_classes"])
        self.danger_classes = set(DETECTION_CONFIG["danger_classes"])
        self.suspicious_classes = set(DETECTION_CONFIG["suspicious_classes"])
        self.monitored_classes = set(DETECTION_CONFIG["monitored_classes"])

        self.model = None
        self.mode = "OPENCV_MOTION"
        self.load_error: Optional[str] = None
        self._bg_subtractors: Dict[str, Any] = {}
        self._load_model()

    def _load_model(self) -> None:
        try:
            from ultralytics import YOLO  # type: ignore

            self.model = YOLO(self.model_path)
            self.mode = "YOLO"
            print(f"[DETECTION] Loaded YOLO model: {self.model_path}")
        except Exception as exc:
            self.model = None
            self.mode = "OPENCV_MOTION"
            self.load_error = str(exc)
            print(
                "[DETECTION] YOLO unavailable "
                f"({exc}). Running OpenCV motion/activity detector fallback."
            )

    def _classify_label(
        self, label: str, in_zone: bool
    ) -> Optional[Tuple[str, str]]:
        """Map an object label + zone location to (event_type, category)."""
        if label in self.weapon_classes:
            return ("POTENTIAL_WEAPON", "WEAPON")
        if label in self.danger_classes:
            return ("DANGER_HAZARD", "DANGER")
        if label == "person" and in_zone:
            return ("ZONE_INTRUSION", "DANGER")
        if label in self.suspicious_classes:
            return ("SUSPICIOUS_OBJECT", "SUSPICIOUS")
        if label in self.monitored_classes:
            return ("MONITORED_OBJECT", "NORMAL")
        return None

    def _detect_motion_fallback(
        self,
        frame: np.ndarray,
        cam_id: str,
        restricted_zone: Optional[Sequence[float]],
    ) -> List[DetectionResult]:
        """Lightweight OpenCV contour motion detector used when YOLO is unavailable."""
        subtractor = self._bg_subtractors.get(cam_id)
        if subtractor is None:
            subtractor = cv2.createBackgroundSubtractorMOG2(
                history=120, varThreshold=40, detectShadows=False
            )
            self._bg_subtractors[cam_id] = subtractor

        mask = subtractor.apply(frame)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        cleaned = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        contours, _ = cv2.findContours(
            cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        detections: List[DetectionResult] = []
        min_area = max(1800, int(frame.shape[0] * frame.shape[1] * 0.012))
        for cnt in contours:
            if cv2.contourArea(cnt) < min_area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            bbox = (x, y, x + w, y + h)
            in_zone = is_center_in_zone(bbox, frame.shape, restricted_zone)
            detections.append(
                DetectionResult(
                    label="moving_subject" if not in_zone else "zone_intruder",
                    confidence=0.72 if in_zone else 0.60,
                    bbox=bbox,
                    event_type="ZONE_INTRUSION" if in_zone else "SUSPICIOUS_ACTIVITY",
                    category="DANGER" if in_zone else "SUSPICIOUS",
                    in_restricted_zone=in_zone,
                )
            )
        return detections[:4]

    def detect(
        self,
        frame: np.ndarray,
        restricted_zone: Optional[Sequence[float]] = None,
        cam_id: str = "CAM-01",
    ) -> List[DetectionResult]:
        """Run YOLO object detection (or OpenCV motion fallback) on a frame."""
        if self.model is None:
            return self._detect_motion_fallback(frame, cam_id, restricted_zone)

        results = self.model.predict(
            source=frame,
            conf=self.confidence_threshold,
            verbose=False,
        )
        detections: List[DetectionResult] = []
        if not results:
            return detections

        names = results[0].names
        boxes = results[0].boxes
        if boxes is None:
            return detections

        for box in boxes:
            conf = float(box.conf[0])
            cls_id = int(box.cls[0])
            label = str(names.get(cls_id, cls_id)).lower()
            x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
            bbox = (x1, y1, x2, y2)
            in_zone = is_center_in_zone(bbox, frame.shape, restricted_zone)

            mapped = self._classify_label(label, in_zone)
            if mapped is None:
                continue
            event_type, category = mapped
            detections.append(
                DetectionResult(
                    label=label,
                    confidence=conf,
                    bbox=bbox,
                    event_type=event_type,
                    category=category,
                    in_restricted_zone=in_zone,
                )
            )

        return detections

    def annotate_frame(
        self,
        frame: np.ndarray,
        cam_id: str,
        detections: List[DetectionResult],
        restricted_zone: Optional[Sequence[float]] = None,
        alert_text: Optional[str] = None,
        tamper_detected: bool = False,
    ) -> np.ndarray:
        """Draw color-coded bounding boxes, restricted zone overlay, and status HUD."""
        annotated = frame.copy()
        height, width = annotated.shape[:2]

        if restricted_zone and len(restricted_zone) == 4:
            zx1 = int(restricted_zone[0] * width)
            zy1 = int(restricted_zone[1] * height)
            zx2 = int(restricted_zone[2] * width)
            zy2 = int(restricted_zone[3] * height)
            cv2.rectangle(annotated, (zx1, zy1), (zx2, zy2), (0, 200, 255), 2)
            cv2.putText(
                annotated,
                "RESTRICTED ZONE",
                (zx1 + 6, max(20, zy1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 200, 255),
                1,
            )

        for det in detections:
            x1, y1, x2, y2 = det.bbox
            color = self._CATEGORY_COLORS.get(det.category, (0, 220, 100))
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            tag = f"[{det.category}] {det.label.upper()} {det.confidence:.0%}"
            cv2.putText(
                annotated,
                tag,
                (x1, max(20, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                color,
                2,
            )

        hud_color = (0, 0, 255) if (alert_text or tamper_detected) else (0, 255, 0)
        cv2.putText(
            annotated,
            f"SENTINEL AI | {cam_id} [{self.mode}]",
            (16, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            hud_color,
            2,
        )

        if tamper_detected:
            cv2.putText(
                annotated,
                "DANGER: CAMERA TAMPER / OBSTRUCTION",
                (16, 62),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (0, 0, 255),
                2,
            )
        elif alert_text:
            cv2.putText(
                annotated,
                f"ALERT: {alert_text}",
                (16, 62),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (0, 0, 255),
                2,
            )

        return annotated
