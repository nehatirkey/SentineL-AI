
"""Sentinel AI – Main entry point connecting webcam detection, MongoDB analytics, and Flask dashboard."""

import threading
import time
import webbrowser
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from camera.camera_manager import CameraManager
from config.settings import CAMERAS, DETECTION_CONFIG, SERVER_CONFIG, UI_CONFIG
from database.db_manager import DatabaseManager
from detection.verifier import AlertVerifier
from detection.yolo_detector import ThreatDetector
from sensors.sensor_manager import SensorManager
from server.alert_manager import AlertManager
from server.flask_app import create_app


class SentinelPipeline:
    """Runs real-time detection, MongoDB logging, and sensor fusion across cameras."""

    def __init__(
        self,
        camera_manager: CameraManager,
        sensor_manager: SensorManager,
        detector: ThreatDetector,
        verifier: AlertVerifier,
        alert_manager: AlertManager,
        db_manager: DatabaseManager,
    ) -> None:
        self.camera_manager = camera_manager
        self.sensor_manager = sensor_manager
        self.detector = detector
        self.verifier = verifier
        self.alert_manager = alert_manager
        self.db_manager = db_manager

        self._frames_lock = threading.Lock()
        self._annotated_frames: Dict[str, np.ndarray] = {}
        self._last_detection_log: Dict[Tuple[str, str, str], float] = {}
        self._log_cooldown = DETECTION_CONFIG["detection_log_cooldown_seconds"]

        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Start the detection pipeline in a background thread."""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the detection pipeline."""
        self._running = False

        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def get_latest_frame(self, cam_id: str) -> Optional[np.ndarray]:
        """Return a safe copy of the latest annotated camera frame."""
        with self._frames_lock:
            frame = self._annotated_frames.get(cam_id)
            return None if frame is None else frame.copy()

    def _record_detections(
        self,
        cam_id: str,
        location: str,
        detections,
        active_sensors,
        tamper_detected: bool,
    ) -> None:
        """Log relevant detections while avoiding repeated database entries."""
        now = time.time()

        if tamper_detected:
            key = (cam_id, "DANGER", "camera_tamper")

            if (now - self._last_detection_log.get(key, 0.0)) >= self._log_cooldown:
                self._last_detection_log[key] = now

                self.db_manager.log_detection(
                    {
                        "cam_id": cam_id,
                        "location": location,
                        "category": "DANGER",
                        "object_name": "camera_tamper",
                        "event_type": "CAMERA_TAMPER",
                        "confidence": 1.0,
                        "supporting_sensors": active_sensors,
                    }
                )

        for det in detections:
            if det.category not in {"WEAPON", "DANGER", "SUSPICIOUS"}:
                continue

            key = (cam_id, det.category, det.label)

            if (now - self._last_detection_log.get(key, 0.0)) < self._log_cooldown:
                continue

            self._last_detection_log[key] = now

            self.db_manager.log_detection(
                {
                    "cam_id": cam_id,
                    "location": location,
                    "category": det.category,
                    "object_name": det.label,
                    "event_type": det.event_type,
                    "confidence": det.confidence,
                    "supporting_sensors": active_sensors,
                }
            )

    def _loop(self) -> None:
        """Continuously process frames from all configured cameras."""
        while self._running:
            for cam_id, stream in self.camera_manager.cameras.items():
                frame = stream.get_frame()

                if frame is None:
                    continue

                detections = self.detector.detect(
                    frame,
                    stream.restricted_zone,
                    cam_id=cam_id,
                )

                active_sensors = self.sensor_manager.get_active_sensors(cam_id)

                self._record_detections(
                    cam_id=cam_id,
                    location=stream.location,
                    detections=detections,
                    active_sensors=active_sensors,
                    tamper_detected=stream.tamper_detected,
                )

                verified = self.verifier.evaluate(
                    cam_id=cam_id,
                    detections=detections,
                    active_sensors=active_sensors,
                    tamper_detected=stream.tamper_detected,
                )

                alert_banner = None

                if verified is not None:
                    alert_banner = (
                        f"{verified.category}: "
                        f"{verified.label} ({verified.severity})"
                    )

                    self.alert_manager.dispatch(verified, stream.location)

                annotated = self.detector.annotate_frame(
                    frame=frame,
                    cam_id=cam_id,
                    detections=detections,
                    restricted_zone=stream.restricted_zone,
                    alert_text=alert_banner,
                    tamper_detected=stream.tamper_detected,
                )

                with self._frames_lock:
                    self._annotated_frames[cam_id] = annotated

            time.sleep(0.04)


def _run_local_webcam_window(
    pipeline: SentinelPipeline,
    cam_id: str = "CAM-01",
) -> None:
    """Display the live OpenCV detection window. Press Q or close window to hide it."""
    window_name = (
        f"Sentinel AI | Live Webcam Detection ({cam_id}) [Press Q to hide]"
    )
    window_shown = False

    print("[CAMERA] Opening live webcam detection window...")

    try:
        while True:
            frame = pipeline.get_latest_frame(cam_id)

            if frame is not None:
                cv2.imshow(window_name, frame)
                window_shown = True

            key = cv2.waitKey(30) & 0xFF

            if key in (ord("q"), ord("Q")):
                break

            if window_shown and cv2.getWindowProperty(window_name, cv2.WND_PROP_VISIBLE) < 1:
                break

    except Exception as exc:
        print(
            f"[CAMERA] Local preview window unavailable ({exc}). "
            "Using web dashboard stream."
        )

    finally:
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass


def main() -> None:
    """Initialize and start all Sentinel AI components."""
    print("=== Starting Sentinel AI – Intelligent Public Safety System ===")

    db_manager = DatabaseManager()
    sensor_manager = SensorManager()
    camera_manager = CameraManager(CAMERAS)
    detector = ThreatDetector()
    verifier = AlertVerifier()
    alert_manager = AlertManager(db_manager)

    pipeline = SentinelPipeline(
        camera_manager=camera_manager,
        sensor_manager=sensor_manager,
        detector=detector,
        verifier=verifier,
        alert_manager=alert_manager,
        db_manager=db_manager,
    )

    sensor_manager.start()
    camera_manager.start_all()
    pipeline.start()

    app = create_app(
        camera_manager=camera_manager,
        sensor_manager=sensor_manager,
        db_manager=db_manager,
        detector=detector,
        get_latest_frame=pipeline.get_latest_frame,
    )

    host = SERVER_CONFIG["host"]
    port = SERVER_CONFIG["port"]
    dashboard_url = f"http://{host}:{port}"

    server_thread = threading.Thread(
        target=lambda: app.run(
            host=host,
            port=port,
            debug=False,
            threaded=True,
            use_reloader=False,
        ),
        daemon=True,
    )

    server_thread.start()

    print(
        f"[SERVER] MongoDB Analytics & Live Dashboard running at {dashboard_url}"
    )

    if UI_CONFIG.get("auto_open_browser", True):
        threading.Timer(
            1.2,
            lambda: webbrowser.open(dashboard_url),
        ).start()

    try:
        if UI_CONFIG.get("show_local_window", True):
            _run_local_webcam_window(pipeline, cam_id="CAM-01")

            print(
                f"[SENTINEL AI] Local preview closed. "
                f"Web dashboard & detection still active at {dashboard_url}. "
                "Press Ctrl+C to stop."
            )

        while server_thread.is_alive():
            time.sleep(1.0)

    except KeyboardInterrupt:
        print("\n[SENTINEL AI] Shutting down...")

    finally:
        pipeline.stop()
        camera_manager.stop_all()
        sensor_manager.stop()


if __name__ == "__main__":
    main()
