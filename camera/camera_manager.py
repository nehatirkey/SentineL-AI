"""Multi-camera manager supporting USB webcams and ESP32-CAM / IP streams."""

import os
import threading
import time
from typing import Any, Dict, Optional

import cv2
import numpy as np

from config.settings import CAMERAS, DETECTION_CONFIG


class CameraStream:
    """Threaded camera reader that keeps the newest frame and checks for tampering."""

    def __init__(self, cam_id: str, config: Dict[str, Any]) -> None:
        self.cam_id = cam_id
        self.name = config.get("name", cam_id)
        self.location = config.get("location", "Unknown")
        self.source = config.get("source", 0)
        self.restricted_zone = config.get("restricted_zone")

        self._frame: Optional[np.ndarray] = None
        self._capture: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        self.connected = False
        self.online = False
        self.tamper_detected = False
        self.last_frame_time: Optional[float] = None
        self.error_message: Optional[str] = None

    def start(self) -> "CameraStream":
        """Start background capture thread."""
        if self._running:
            return self
        self._running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop capturing and release the camera device."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._release_capture()
        self.connected = False
        self.online = False

    def _open_capture(self) -> bool:
        self._release_capture()
        if isinstance(self.source, int) and os.name == "nt":
            cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
        else:
            cap = cv2.VideoCapture(self.source)

        if not cap.isOpened():
            cap.release()
            self.connected = False
            self.online = False
            self.error_message = f"Unable to open camera source: {self.source}"
            return False

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self._capture = cap
        self.connected = True
        self.online = True
        self.error_message = None
        return True

    def _release_capture(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    @staticmethod
    def _check_tamper(frame: np.ndarray) -> bool:
        """Detect lens obstruction or covered camera via brightness and contrast."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        mean_brightness = float(np.mean(gray))
        std_contrast = float(np.std(gray))
        return (
            mean_brightness < DETECTION_CONFIG["tamper_brightness_threshold"]
            or std_contrast < DETECTION_CONFIG["tamper_std_threshold"]
        )

    def _capture_loop(self) -> None:
        while self._running:
            if self._capture is None or not self._capture.isOpened():
                if not self._open_capture():
                    time.sleep(2.0)
                    continue

            ok, frame = self._capture.read()
            if not ok or frame is None:
                self.connected = False
                self.online = False
                self.error_message = "Frame read failed; reconnecting..."
                self._release_capture()
                time.sleep(1.0)
                continue

            tampered = self._check_tamper(frame)
            with self._lock:
                self._frame = frame
                self.tamper_detected = tampered
                self.connected = True
                self.online = True
                self.error_message = None
                self.last_frame_time = time.time()

            time.sleep(0.01)

    def get_frame(self) -> Optional[np.ndarray]:
        """Return a thread-safe copy of the latest captured frame."""
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def read(self) -> Optional[np.ndarray]:
        """Alias for get_frame()."""
        return self.get_frame()

    def get_status(self) -> Dict[str, Any]:
        """Return current connection and tamper status for the dashboard API."""
        return {
            "cam_id": self.cam_id,
            "name": self.name,
            "location": self.location,
            "source": str(self.source),
            "connected": self.connected,
            "tamper_detected": self.tamper_detected,
            "restricted_zone": self.restricted_zone,
            "error": self.error_message,
            "last_frame_time": self.last_frame_time,
        }


class CameraManager:
    """Manages all enabled camera streams (CAM-01 to CAM-04)."""

    def __init__(self, camera_configs: Optional[Dict[str, Dict[str, Any]]] = None) -> None:
        configs = camera_configs if camera_configs is not None else CAMERAS
        self.cameras: Dict[str, CameraStream] = {
            cam_id: CameraStream(cam_id, cfg)
            for cam_id, cfg in configs.items()
            if cfg.get("enabled", False)
        }
        self.streams = self.cameras
        self._all_configs = configs

    def start_all(self) -> None:
        """Start all enabled camera streams."""
        for cam_id, stream in self.cameras.items():
            print(f"[SENTINEL AI] {cam_id} starting ({stream.location})")
            stream.start()

    def stop_all(self) -> None:
        """Stop all camera streams cleanly."""
        for stream in self.cameras.values():
            stream.stop()

    def get_frame(self, cam_id: str) -> Optional[np.ndarray]:
        stream = self.cameras.get(cam_id)
        return stream.get_frame() if stream else None

    def read(self, cam_id: str) -> Optional[np.ndarray]:
        return self.get_frame(cam_id)

    def is_online(self, cam_id: str) -> bool:
        stream = self.cameras.get(cam_id)
        return bool(stream and stream.online)

    def get_status(self) -> Dict[str, Dict[str, Any]]:
        """Return status for all configured cameras (including disabled ones)."""
        status: Dict[str, Dict[str, Any]] = {}
        for cam_id, cfg in self._all_configs.items():
            if cam_id in self.cameras:
                info = self.cameras[cam_id].get_status()
                info["enabled"] = True
            else:
                info = {
                    "cam_id": cam_id,
                    "name": cfg.get("name", cam_id),
                    "location": cfg.get("location", "Unknown"),
                    "source": str(cfg.get("source", "")),
                    "enabled": False,
                    "connected": False,
                    "tamper_detected": False,
                    "restricted_zone": cfg.get("restricted_zone"),
                    "error": "Camera disabled in settings",
                }
            status[cam_id] = info
        return status
