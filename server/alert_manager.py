"""Smart alert manager with cooldown deduplication and email notification."""

import smtplib
import time
from email.message import EmailMessage
from typing import Any, Dict, Optional, Tuple

from config.settings import ALERT_CONFIG, VENUE_PROFILE
from database.db_manager import DatabaseManager
from detection.verifier import VerifiedEvent


class AlertManager:
    """Dispatches verified security alerts and records incidents."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager
        self.cooldown_seconds = ALERT_CONFIG["cooldown_seconds"]
        self._last_sent: Dict[Tuple[str, str], float] = {}

    def dispatch(
        self,
        event: VerifiedEvent,
        location: str,
    ) -> Optional[Dict[str, Any]]:
        """Log and notify if cooldown has elapsed for (cam_id, event_type)."""
        key = (event.cam_id, event.event_type)
        now = time.time()
        last = self._last_sent.get(key, 0.0)
        if (now - last) < self.cooldown_seconds:
            return None

        self._last_sent[key] = now
        incident = self.db.log_incident(
            {
                "cam_id": event.cam_id,
                "location": location,
                "venue": VENUE_PROFILE["name"],
                "event_type": event.event_type,
                "label": event.label,
                "confidence": round(event.confidence, 3),
                "visual_hits": event.visual_hits,
                "window_size": event.window_size,
                "supporting_sensors": event.supporting_sensors,
                "severity": event.severity,
                "summary": event.summary,
                "requires_human_review": event.requires_human_review,
            }
        )

        print(
            f"[ALERT:{event.severity}] {event.cam_id} ({location}) - "
            f"{event.summary} [ID: {incident['incident_id']}]"
        )

        if ALERT_CONFIG["email_enabled"]:
            self._send_email_notification(incident)

        return incident

    @staticmethod
    def _send_email_notification(incident: Dict[str, Any]) -> None:
        user = ALERT_CONFIG["smtp_user"]
        password = ALERT_CONFIG["smtp_password"]
        recipient = ALERT_CONFIG["recipient_email"]
        if not (user and password and recipient):
            return

        msg = EmailMessage()
        msg["Subject"] = (
            f"[Sentinel AI - {incident['severity']}] "
            f"{incident['event_type']} at {incident['cam_id']}"
        )
        msg["From"] = user
        msg["To"] = recipient
        msg.set_content(
            "\n".join(
                [
                    f"Incident ID: {incident['incident_id']}",
                    f"Venue: {incident['venue']}",
                    f"Camera: {incident['cam_id']} ({incident['location']})",
                    f"Timestamp: {incident['timestamp']}",
                    f"Severity: {incident['severity']}",
                    f"Supporting Sensors: {', '.join(incident['supporting_sensors']) or 'None'}",
                    f"Summary: {incident['summary']}",
                    "",
                    "Please verify this alert on the Sentinel AI Security Dashboard.",
                ]
            )
        )

        try:
            with smtplib.SMTP(ALERT_CONFIG["smtp_host"], ALERT_CONFIG["smtp_port"], timeout=10) as smtp:
                smtp.starttls()
                smtp.login(user, password)
                smtp.send_message(msg)
        except Exception as exc:
            print(f"[ALERT] Email notification failed: {exc}")

