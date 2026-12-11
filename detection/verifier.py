"""Multi-frame verification and sensor-fusion alert assessment."""

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional, Tuple

from config.settings import DETECTION_CONFIG
from detection.yolo_detector import DetectionResult


@dataclass
class VerifiedEvent:
    """Verified security event combining visual consistency and sensor evidence."""

    cam_id: str
    event_type: str
    category: str  # "WEAPON" | "DANGER" | "SUSPICIOUS"
    label: str
    confidence: float
    visual_hits: int
    window_size: int
    supporting_sensors: List[str]
    severity: str  # "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"
    summary: str
    requires_human_review: bool = True


class AlertVerifier:
    """Prevents single-frame false positives and fuses supporting sensor evidence.

    Important design principle:
    Sensors (e.g., metal detector, PIR) support visual verification and never act
    alone as definitive proof of a weapon. Human security staff always review alerts.
    """

    _EVENT_PRIORITY = (
        ("POTENTIAL_WEAPON", "WEAPON"),
        ("DANGER_HAZARD", "DANGER"),
        ("ZONE_INTRUSION", "DANGER"),
        ("SUSPICIOUS_OBJECT", "SUSPICIOUS"),
        ("SUSPICIOUS_ACTIVITY", "SUSPICIOUS"),
    )

    def __init__(
        self,
        required_frames: Optional[int] = None,
        window_size: Optional[int] = None,
    ) -> None:
        self.required_frames = required_frames or DETECTION_CONFIG["verification_frames"]
        self.window_size = window_size or DETECTION_CONFIG["verification_window"]
        self._history: Dict[Tuple[str, str], Deque[bool]] = defaultdict(
            lambda: deque(maxlen=self.window_size)
        )

    def evaluate(
        self,
        cam_id: str,
        detections: List[DetectionResult],
        active_sensors: List[str],
        tamper_detected: bool = False,
    ) -> Optional[VerifiedEvent]:
        """Update sliding window for a camera and return a VerifiedEvent if warranted."""
        if tamper_detected:
            sensors = sorted(set(active_sensors + ["camera_tamper"]))
            return VerifiedEvent(
                cam_id=cam_id,
                event_type="CAMERA_TAMPER",
                category="DANGER",
                label="obstruction",
                confidence=1.0,
                visual_hits=1,
                window_size=1,
                supporting_sensors=sensors,
                severity="HIGH",
                summary=f"Possible camera obstruction or tampering on {cam_id}.",
            )

        best_by_type: Dict[str, DetectionResult] = {}
        for det in detections:
            prev = best_by_type.get(det.event_type)
            if prev is None or det.confidence > prev.confidence:
                best_by_type[det.event_type] = det

        for event_type, category in self._EVENT_PRIORITY:
            key = (cam_id, event_type)
            hit = event_type in best_by_type
            self._history[key].append(hit)
            hits = sum(1 for item in self._history[key] if item)

            if hit and hits >= self.required_frames:
                det = best_by_type[event_type]
                severity = self._compute_severity(category, active_sensors)
                sensor_note = (
                    f" Supporting sensors: {', '.join(active_sensors)}."
                    if active_sensors
                    else " No supporting sensor triggers."
                )
                return VerifiedEvent(
                    cam_id=cam_id,
                    event_type=event_type,
                    category=category,
                    label=det.label,
                    confidence=det.confidence,
                    visual_hits=hits,
                    window_size=len(self._history[key]),
                    supporting_sensors=list(active_sensors),
                    severity=severity,
                    summary=(
                        f"[{category}] {det.label} ({det.confidence:.0%}) verified across "
                        f"{hits}/{len(self._history[key])} frames on {cam_id}.{sensor_note} "
                        "Human verification required."
                    ),
                )

        # Door + PIR together without visual weapon claim -> Suspicious Activity
        if "door_magnetic" in active_sensors and "pir" in active_sensors:
            return VerifiedEvent(
                cam_id=cam_id,
                event_type="SENSOR_ANOMALY",
                category="SUSPICIOUS",
                label="door_and_motion",
                confidence=0.65,
                visual_hits=0,
                window_size=self.window_size,
                supporting_sensors=list(active_sensors),
                severity="MEDIUM",
                summary=(
                    f"Door magnetic + PIR motion triggered near {cam_id}. "
                    "Visual check recommended (sensor data alone is not proof of threat)."
                ),
            )

        return None

    @staticmethod
    def _compute_severity(category: str, active_sensors: List[str]) -> str:
        if category == "WEAPON":
            return "CRITICAL" if active_sensors else "HIGH"
        if category == "DANGER":
            return "HIGH" if active_sensors else "MEDIUM"
        return "MEDIUM" if active_sensors else "LOW"
