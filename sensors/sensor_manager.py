"""Sensor Manager supporting SIMULATED, SERIAL (ESP32 USB), and MQTT modes."""

import json
import threading
import time
from typing import Any, Dict, List, Optional

from config.settings import SENSOR_CONFIG


class SensorManager:
    """Collects and expires supporting sensor evidence for each camera node."""

    def __init__(self, mode: Optional[str] = None) -> None:
        self.mode = (mode or SENSOR_CONFIG["mode"]).upper()
        self.sensor_window_seconds = SENSOR_CONFIG["sensor_window_seconds"]
        self.sensor_types = list(SENSOR_CONFIG["sensor_types"])

        self._lock = threading.Lock()
        # {cam_id: {sensor_type: {"active": bool, "updated_at": float, "value": Any}}}
        self._readings: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._mqtt_client = None

    def start(self) -> None:
        """Start background listener when running in SERIAL or MQTT mode."""
        if self._running:
            return
        self._running = True

        if self.mode == "SERIAL":
            self._thread = threading.Thread(target=self._serial_loop, daemon=True)
            self._thread.start()
        elif self.mode == "MQTT":
            self._start_mqtt()
        else:
            print("[SENSORS] Running in SIMULATED sensor mode.")

    def stop(self) -> None:
        """Stop background sensor listeners."""
        self._running = False
        if self._mqtt_client is not None:
            try:
                self._mqtt_client.loop_stop()
                self._mqtt_client.disconnect()
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def update_sensor(
        self,
        cam_id: str,
        sensor_type: str,
        active: bool,
        value: Any = None,
    ) -> None:
        """Record a sensor state update for a camera node."""
        if sensor_type not in self.sensor_types:
            return
        with self._lock:
            cam_map = self._readings.setdefault(cam_id, {})
            cam_map[sensor_type] = {
                "active": bool(active),
                "updated_at": time.time(),
                "value": value,
            }

    def get_active_sensors(self, cam_id: str) -> List[str]:
        """Return sensor names that are currently active within the fusion window."""
        now = time.time()
        active: List[str] = []
        with self._lock:
            cam_map = self._readings.get(cam_id, {})
            for sensor_type, info in cam_map.items():
                is_fresh = (now - info["updated_at"]) <= self.sensor_window_seconds
                if info["active"] and is_fresh:
                    active.append(sensor_type)
        return sorted(active)

    def get_snapshot(self) -> Dict[str, Dict[str, Any]]:
        """Return a dashboard-friendly view of all recent sensor states."""
        now = time.time()
        snapshot: Dict[str, Dict[str, Any]] = {}
        with self._lock:
            for cam_id, cam_map in self._readings.items():
                snapshot[cam_id] = {}
                for sensor_type in self.sensor_types:
                    info = cam_map.get(sensor_type)
                    if info is None:
                        snapshot[cam_id][sensor_type] = {"active": False, "age_s": None}
                    else:
                        age = round(now - info["updated_at"], 1)
                        is_active = info["active"] and age <= self.sensor_window_seconds
                        snapshot[cam_id][sensor_type] = {
                            "active": is_active,
                            "age_s": age,
                            "value": info.get("value"),
                        }
        return snapshot

    def _handle_payload(self, raw: str) -> None:
        """Parse JSON line from ESP32: {'cam_id': 'CAM-01', 'sensor': 'pir', 'active': true}."""
        try:
            data = json.loads(raw.strip())
            cam_id = str(data.get("cam_id", "CAM-01"))
            sensor_type = str(data.get("sensor", "")).lower()
            active = bool(data.get("active", False))
            self.update_sensor(cam_id, sensor_type, active, data.get("value"))
        except Exception as exc:
            print(f"[SENSORS] Ignored malformed payload ({exc}): {raw!r}")

    def _serial_loop(self) -> None:
        try:
            import serial  # type: ignore
        except ImportError:
            print("[SENSORS] pyserial not installed; falling back to SIMULATED mode.")
            self.mode = "SIMULATED"
            return

        port = SENSOR_CONFIG["serial_port"]
        baud = SENSOR_CONFIG["baud_rate"]
        while self._running:
            try:
                with serial.Serial(port, baud, timeout=1) as ser:
                    print(f"[SENSORS] Connected to ESP32 Serial on {port}")
                    while self._running:
                        line = ser.readline().decode("utf-8", errors="ignore")
                        if line.strip():
                            self._handle_payload(line)
            except Exception as exc:
                print(f"[SENSORS] Serial read error on {port}: {exc}")
                time.sleep(3.0)

    def _start_mqtt(self) -> None:
        try:
            import paho.mqtt.client as mqtt  # type: ignore
        except ImportError:
            print("[SENSORS] paho-mqtt not installed; falling back to SIMULATED mode.")
            self.mode = "SIMULATED"
            return

        client = mqtt.Client()

        def on_connect(cli: Any, _userdata: Any, _flags: Any, rc: int) -> None:
            if rc == 0:
                cli.subscribe(SENSOR_CONFIG["mqtt_topic"])
                print("[SENSORS] Connected to MQTT broker.")

        def on_message(_cli: Any, _userdata: Any, msg: Any) -> None:
            self._handle_payload(msg.payload.decode("utf-8", errors="ignore"))

        client.on_connect = on_connect
        client.on_message = on_message
        try:
            client.connect(SENSOR_CONFIG["mqtt_broker"], SENSOR_CONFIG["mqtt_port"], 60)
            client.loop_start()
            self._mqtt_client = client
        except Exception as exc:
            print(f"[SENSORS] MQTT unavailable ({exc}); falling back to SIMULATED mode.")
            self.mode = "SIMULATED"

