"""Core unit tests for Sentinel AI (no camera hardware or MongoDB required)."""

import tempfile
import unittest
from pathlib import Path

from database.db_manager import DatabaseManager
from detection.verifier import AlertVerifier
from detection.yolo_detector import DetectionResult, is_center_in_zone
from sensors.sensor_manager import SensorManager


class TestSentinelCore(unittest.TestCase):
    def test_restricted_zone_containment(self):
        frame_shape = (480, 640, 3)
        zone = [0.5, 0.5, 1.0, 1.0]
        inside_box = (400, 300, 500, 400)
        outside_box = (50, 50, 150, 150)

        self.assertTrue(is_center_in_zone(inside_box, frame_shape, zone))
        self.assertFalse(is_center_in_zone(outside_box, frame_shape, zone))

    def test_multiframe_verification_prevents_single_frame_false_alert(self):
        verifier = AlertVerifier(required_frames=3, window_size=5)
        det = DetectionResult(
            label="knife",
            confidence=0.82,
            bbox=(10, 10, 80, 80),
            event_type="POTENTIAL_WEAPON",
        )

        # First 2 frames should NOT trigger an alert
        self.assertIsNone(verifier.evaluate("CAM-01", [det], []))
        self.assertIsNone(verifier.evaluate("CAM-01", [det], []))

        # 3rd frame confirms consistency
        event = verifier.evaluate("CAM-01", [det], ["pir"])
        self.assertIsNotNone(event)
        self.assertEqual(event.severity, "CRITICAL")
        self.assertTrue(event.requires_human_review)

    def test_metal_detector_alone_never_triggers_weapon_alert(self):
        verifier = AlertVerifier(required_frames=3, window_size=5)
        sensors = SensorManager(mode="SIMULATED")
        sensors.update_sensor("CAM-01", "metal_detector", True)

        event = verifier.evaluate("CAM-01", [], sensors.get_active_sensors("CAM-01"))
        self.assertIsNone(event)

    def test_database_fallback_incident_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "incidents.json"
            det_path = Path(tmpdir) / "detections.json"
            db = DatabaseManager(
                fallback_file=str(db_path),
                detections_fallback_file=str(det_path),
                use_mongo=False,
            )

            created = db.log_incident(
                {
                    "cam_id": "CAM-01",
                    "event_type": "ZONE_INTRUSION",
                    "severity": "MEDIUM",
                    "summary": "Test intrusion",
                }
            )
            self.assertEqual(created["status"], "OPEN")

            acked = db.update_incident_status(created["incident_id"], "ACKNOWLEDGED")
            self.assertEqual(acked["status"], "ACKNOWLEDGED")

            resolved = db.update_incident_status(created["incident_id"], "RESOLVED")
            self.assertEqual(resolved["status"], "RESOLVED")

    def test_detection_logging_and_analytics_stats(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "incidents.json"
            det_path = Path(tmpdir) / "detections.json"
            db = DatabaseManager(
                fallback_file=str(db_path),
                detections_fallback_file=str(det_path),
                use_mongo=False,
            )

            db.log_detection(
                {
                    "cam_id": "CAM-01",
                    "category": "WEAPON",
                    "object_name": "knife",
                    "event_type": "POTENTIAL_WEAPON",
                    "confidence": 0.89,
                }
            )
            db.log_detection(
                {
                    "cam_id": "CAM-01",
                    "category": "DANGER",
                    "object_name": "person",
                    "event_type": "ZONE_INTRUSION",
                    "confidence": 0.78,
                }
            )
            db.log_detection(
                {
                    "cam_id": "CAM-01",
                    "category": "SUSPICIOUS",
                    "object_name": "backpack",
                    "event_type": "SUSPICIOUS_OBJECT",
                    "confidence": 0.71,
                }
            )

            weapons = db.get_detections(category="WEAPON")
            self.assertEqual(len(weapons), 1)
            self.assertEqual(weapons[0]["object_name"], "knife")

            stats = db.get_detection_stats()
            self.assertEqual(stats["counts"]["WEAPON"], 1)
            self.assertEqual(stats["counts"]["DANGER"], 1)
            self.assertEqual(stats["counts"]["SUSPICIOUS"], 1)
            self.assertEqual(stats["weapons_list"][0]["name"], "knife")


if __name__ == "__main__":
    unittest.main()

