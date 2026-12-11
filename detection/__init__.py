"""AI visual detection, restricted-zone monitoring, and multi-frame verification."""

from detection.verifier import AlertVerifier, VerifiedEvent
from detection.yolo_detector import DetectionResult, ThreatDetector

__all__ = ["ThreatDetector", "DetectionResult", "AlertVerifier", "VerifiedEvent"]

