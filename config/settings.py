"""Centralized configuration for Sentinel AI – Intelligent Public Safety System."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

VENUE_PROFILE = {
    "name": "Central Heritage Museum – Main Wing",
    "type": "Museum / Public Building",
    "supported_venues": [
        "Museums and heritage sites",
        "Hospitals",
        "Shopping malls",
        "Cinema halls and theatres",
        "Banks and ATMs",
        "Railway stations and public buildings",
    ],
}

# Camera nodes: CAM-01 defaults to local webcam (index 0) for development.
# Replace source with ESP32-CAM stream URL (e.g. "http://192.168.1.50:81/stream")
# or RTSP URL when connecting network cameras.
CAMERAS = {
    "CAM-01": {
        "name": "Main Entrance Gate",
        "location": "Lobby / Security Check",
        "source": 0,
        "enabled": True,
        "restricted_zone": [0.60, 0.25, 0.95, 0.95],  # [x1, y1, x2, y2] normalized 0..1
    },
    "CAM-02": {
        "name": "Restricted Artifact Corridor",
        "location": "Gallery Wing A",
        "source": "http://192.168.1.102:81/stream",
        "enabled": False,
        "restricted_zone": [0.15, 0.20, 0.85, 0.90],
    },
    "CAM-03": {
        "name": "Emergency Exit Passage",
        "location": "East Stairwell",
        "source": "http://192.168.1.103:81/stream",
        "enabled": False,
        "restricted_zone": None,
    },
    "CAM-04": {
        "name": "Vault / Cash Counter Perimeter",
        "location": "North Wing",
        "source": "http://192.168.1.104:81/stream",
        "enabled": False,
        "restricted_zone": [0.20, 0.20, 0.80, 0.85],
    },
}

DETECTION_CONFIG = {
    "model_path": str(BASE_DIR / "yolov8n.pt"),
    "confidence_threshold": 0.40,
    # Categorized classes for live webcam detection & MongoDB analytics.
    # Extend with custom-trained weapon weights (e.g. gun, pistol, rifle) anytime.
    "weapon_classes": {"knife", "scissors", "baseball bat", "gun", "pistol", "rifle", "weapon"},
    "danger_classes": {"fire", "smoke", "explosive"},
    "suspicious_classes": {"backpack", "suitcase", "handbag"},
    "monitored_classes": {"person", "cell phone", "bottle", "laptop"},
    "verification_frames": 4,
    "verification_window": 6,
    "detection_log_cooldown_seconds": 3.0,
    "tamper_brightness_threshold": 15.0,
    "tamper_std_threshold": 6.0,
}

UI_CONFIG = {
    "show_local_window": True,
    "auto_open_browser": True,
}

SENSOR_CONFIG = {
    "mode": os.getenv("SENTINEL_SENSOR_MODE", "SIMULATED"),  # SIMULATED | SERIAL | MQTT
    "serial_port": os.getenv("SENTINEL_SERIAL_PORT", "COM3"),
    "baud_rate": 115200,
    "mqtt_broker": os.getenv("SENTINEL_MQTT_BROKER", "localhost"),
    "mqtt_port": 1883,
    "mqtt_topic": "sentinel/sensors/#",
    "sensor_window_seconds": 12,
    "sensor_types": [
        "pir",
        "door_magnetic",
        "metal_detector",
        "camera_tamper",
        "ir_passage",
    ],
}

DATABASE_CONFIG = {
    "mongo_uri": os.getenv("SENTINEL_MONGO_URI", "mongodb://localhost:27017/"),
    "db_name": "sentinel_ai",
    "connect_timeout_ms": 1500,
    "fallback_file": str(BASE_DIR / "database" / "incidents_fallback.json"),
    "detections_fallback_file": str(BASE_DIR / "database" / "detections_fallback.json"),
}

ALERT_CONFIG = {
    "cooldown_seconds": 25,
    "email_enabled": False,
    "smtp_host": os.getenv("SENTINEL_SMTP_HOST", "smtp.gmail.com"),
    "smtp_port": 587,
    "smtp_user": os.getenv("SENTINEL_SMTP_USER", ""),
    "smtp_password": os.getenv("SENTINEL_SMTP_PASSWORD", ""),
    "recipient_email": os.getenv("SENTINEL_ALERT_EMAIL", ""),
}

SERVER_CONFIG = {
    "host": "127.0.0.1",
    "port": 5000,
    "debug": False,
}

