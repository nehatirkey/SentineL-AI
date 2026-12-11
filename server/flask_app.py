"""Flask backend serving MJPEG streams, incident APIs, and the Security Dashboard."""

import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request

from config.settings import VENUE_PROFILE

DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "dashboard"


def _make_placeholder_jpeg(cam_id: str, message: str) -> bytes:
    """Render a clean offline/waiting placeholder image as JPEG bytes."""
    canvas = np.zeros((360, 640, 3), dtype=np.uint8)
    canvas[:] = (24, 28, 36)
    cv2.putText(
        canvas,
        f"SENTINEL AI | {cam_id}",
        (36, 155),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (96, 165, 250),
        2,
    )
    cv2.putText(
        canvas,
        message,
        (36, 200),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (203, 213, 225),
        1,
    )
    ok, buf = cv2.imencode(".jpg", canvas)
    return buf.tobytes() if ok else b""


def create_app(
    camera_manager: Any,
    sensor_manager: Any,
    db_manager: Any,
    detector: Any,
    get_latest_frame: Callable[[str], Optional[np.ndarray]],
) -> Flask:
    """Create and configure the Flask dashboard and REST API application."""
    app = Flask(
        __name__,
        template_folder=str(DASHBOARD_DIR / "templates"),
        static_folder=str(DASHBOARD_DIR / "static"),
    )

    @app.route("/")
    def index() -> str:
        return render_template("index.html", venue=VENUE_PROFILE)

    @app.route("/video_feed/<cam_id>")
    def video_feed(cam_id: str) -> Response:
        def generate():
            while True:
                frame = get_latest_frame(cam_id)
                if frame is not None:
                    ok, buffer = cv2.imencode(".jpg", frame)
                    jpg_bytes = buffer.tobytes() if ok else b""
                else:
                    cam_info = camera_manager.get_status().get(cam_id, {})
                    msg = (
                        cam_info.get("error")
                        or ("Waiting for camera stream..." if cam_info.get("enabled") else "Camera disabled")
                    )
                    jpg_bytes = _make_placeholder_jpeg(cam_id, msg)

                if jpg_bytes:
                    yield (
                        b"--frame\r\n"
                        b"Content-Type: image/jpeg\r\n\r\n" + jpg_bytes + b"\r\n"
                    )
                time.sleep(0.06)

        return Response(
            generate(),
            mimetype="multipart/x-mixed-replace; boundary=frame",
        )

    @app.route("/api/status")
    def api_status():
        return jsonify(
            {
                "venue": VENUE_PROFILE,
                "detector_mode": detector.mode,
                "database_mode": db_manager.mode,
                "sensor_mode": sensor_manager.mode,
                "cameras": camera_manager.get_status(),
                "sensors": sensor_manager.get_snapshot(),
            }
        )

    @app.route("/api/alerts")
    def api_alerts():
        return jsonify({"incidents": db_manager.get_incidents(limit=50)})

    @app.route("/api/detections")
    def api_detections():
        category = request.args.get("category", "ALL")
        limit = min(int(request.args.get("limit", 80)), 200)
        return jsonify(
            {
                "database_mode": db_manager.mode,
                "detections": db_manager.get_detections(limit=limit, category=category),
            }
        )

    @app.route("/api/analytics")
    def api_analytics():
        return jsonify(
            {
                "database_mode": db_manager.mode,
                **db_manager.get_detection_stats(),
            }
        )

    @app.route("/api/alerts/<incident_id>/acknowledge", methods=["POST"])
    def acknowledge_alert(incident_id: str):
        body = request.get_json(silent=True) or {}
        updated = db_manager.update_incident_status(
            incident_id, "ACKNOWLEDGED", body.get("notes", "")
        )
        if updated is None:
            return jsonify({"error": "Incident not found"}), 404
        return jsonify({"incident": updated})

    @app.route("/api/alerts/<incident_id>/resolve", methods=["POST"])
    def resolve_alert(incident_id: str):
        body = request.get_json(silent=True) or {}
        updated = db_manager.update_incident_status(
            incident_id, "RESOLVED", body.get("notes", "")
        )
        if updated is None:
            return jsonify({"error": "Incident not found"}), 404
        return jsonify({"incident": updated})

    @app.route("/api/sensors/simulate", methods=["POST"])
    def simulate_sensor():
        data: Dict[str, Any] = request.get_json(silent=True) or {}
        cam_id = str(data.get("cam_id", "CAM-01"))
        sensor = str(data.get("sensor", "pir")).lower()
        active = bool(data.get("active", True))
        sensor_manager.update_sensor(cam_id, sensor, active)
        db_manager.log_sensor_event(cam_id, sensor, active)
        return jsonify(
            {
                "cam_id": cam_id,
                "sensor": sensor,
                "active": active,
                "active_sensors": sensor_manager.get_active_sensors(cam_id),
            }
        )

    return app

