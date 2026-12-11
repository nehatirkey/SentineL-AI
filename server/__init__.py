"""Backend server, alert dispatch, and Flask dashboard APIs."""

from server.alert_manager import AlertManager
from server.flask_app import create_app

__all__ = ["AlertManager", "create_app"]

