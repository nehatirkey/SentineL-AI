"""DatabaseManager for Sentinel AI using MongoDB with local JSON fallback."""

import json
import threading
import uuid
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import DATABASE_CONFIG


class DatabaseManager:
    """Stores incidents, categorized detections (Danger/Suspicious/Weapons), and analytics."""

    def __init__(
        self,
        mongo_uri: Optional[str] = None,
        fallback_file: Optional[str] = None,
        detections_fallback_file: Optional[str] = None,
        use_mongo: bool = True,
    ) -> None:
        self.mongo_uri = mongo_uri or DATABASE_CONFIG["mongo_uri"]
        self.db_name = DATABASE_CONFIG["db_name"]
        self.fallback_path = Path(fallback_file or DATABASE_CONFIG["fallback_file"])
        self.detections_fallback_path = Path(
            detections_fallback_file or DATABASE_CONFIG["detections_fallback_file"]
        )
        self._lock = threading.Lock()

        self._client = None
        self._incidents_col = None
        self._detections_col = None
        self._sensors_col = None
        self.mode = "JSON_FALLBACK"

        if use_mongo:
            self._try_connect_mongo()

        if self.mode == "JSON_FALLBACK":
            self._ensure_json_file(self.fallback_path)
            self._ensure_json_file(self.detections_fallback_path)

    def _try_connect_mongo(self) -> None:
        try:
            from pymongo import MongoClient  # type: ignore

            client = MongoClient(
                self.mongo_uri,
                serverSelectionTimeoutMS=DATABASE_CONFIG["connect_timeout_ms"],
            )
            client.admin.command("ping")
            db = client[self.db_name]
            self._client = client
            self._incidents_col = db["incidents"]
            self._detections_col = db["detections"]
            self._sensors_col = db["sensor_logs"]
            self.mode = "MONGODB"
            print(f"[DATABASE] Connected to MongoDB ({self.db_name}).")
        except Exception as exc:
            self.mode = "JSON_FALLBACK"
            print(
                f"[DATABASE] MongoDB unavailable ({exc}). "
                f"Using local JSON storage: {self.fallback_path.parent}"
            )

    @staticmethod
    def _ensure_json_file(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("[]", encoding="utf-8")

    def _read_json(self, path: Path) -> List[Dict[str, Any]]:
        self._ensure_json_file(path)
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _write_json(self, path: Path, records: List[Dict[str, Any]]) -> None:
        self._ensure_json_file(path)
        path.write_text(json.dumps(records, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    # Incident workflow (OPEN -> ACKNOWLEDGED -> RESOLVED)
    # ------------------------------------------------------------------
    def log_incident(self, incident: Dict[str, Any]) -> Dict[str, Any]:
        """Insert a new verified incident record."""
        record = {
            "incident_id": str(uuid.uuid4())[:8].upper(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "OPEN",
            "acknowledged_at": None,
            "resolved_at": None,
            "notes": "",
            **incident,
        }

        if self.mode == "MONGODB" and self._incidents_col is not None:
            self._incidents_col.insert_one(dict(record))
            return record

        with self._lock:
            records = self._read_json(self.fallback_path)
            records.insert(0, record)
            self._write_json(self.fallback_path, records[:200])
        return record

    def get_incidents(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return most recent incidents first."""
        if self.mode == "MONGODB" and self._incidents_col is not None:
            cursor = (
                self._incidents_col.find({}, {"_id": 0})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return list(cursor)

        with self._lock:
            return self._read_json(self.fallback_path)[:limit]

    def update_incident_status(
        self,
        incident_id: str,
        status: str,
        notes: str = "",
    ) -> Optional[Dict[str, Any]]:
        """Transition an incident to ACKNOWLEDGED or RESOLVED."""
        normalized = status.upper()
        if normalized not in {"OPEN", "ACKNOWLEDGED", "RESOLVED"}:
            raise ValueError(f"Unsupported incident status: {status}")

        now_iso = datetime.now(timezone.utc).isoformat()
        updates: Dict[str, Any] = {"status": normalized}
        if notes:
            updates["notes"] = notes
        if normalized == "ACKNOWLEDGED":
            updates["acknowledged_at"] = now_iso
        elif normalized == "RESOLVED":
            updates["resolved_at"] = now_iso

        if self.mode == "MONGODB" and self._incidents_col is not None:
            self._incidents_col.update_one(
                {"incident_id": incident_id},
                {"$set": updates},
            )
            return self._incidents_col.find_one(
                {"incident_id": incident_id}, {"_id": 0}
            )

        with self._lock:
            records = self._read_json(self.fallback_path)
            for rec in records:
                if rec.get("incident_id") == incident_id:
                    rec.update(updates)
                    self._write_json(self.fallback_path, records)
                    return rec
        return None

    # ------------------------------------------------------------------
    # Categorized Detections (DANGER, SUSPICIOUS, WEAPON) & Graph Stats
    # ------------------------------------------------------------------
    def log_detection(self, detection: Dict[str, Any]) -> Dict[str, Any]:
        """Store a categorized detection record for live graphs and tables."""
        record = {
            "detection_id": str(uuid.uuid4())[:8].upper(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "category": str(detection.get("category", "SUSPICIOUS")).upper(),
            "object_name": str(detection.get("object_name", "unknown")),
            "event_type": str(detection.get("event_type", "DETECTION")),
            "confidence": round(float(detection.get("confidence", 0.0)), 3),
            "cam_id": str(detection.get("cam_id", "CAM-01")),
            "location": str(detection.get("location", "Unknown")),
            "supporting_sensors": list(detection.get("supporting_sensors", [])),
        }

        if self.mode == "MONGODB" and self._detections_col is not None:
            self._detections_col.insert_one(dict(record))
            return record

        with self._lock:
            records = self._read_json(self.detections_fallback_path)
            records.insert(0, record)
            self._write_json(self.detections_fallback_path, records[:500])
        return record

    def get_detections(
        self, limit: int = 100, category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Return recent detections, optionally filtered by category."""
        cat_filter = category.upper() if category and category.upper() != "ALL" else None

        if self.mode == "MONGODB" and self._detections_col is not None:
            query = {"category": cat_filter} if cat_filter else {}
            cursor = (
                self._detections_col.find(query, {"_id": 0})
                .sort("timestamp", -1)
                .limit(limit)
            )
            return list(cursor)

        with self._lock:
            records = self._read_json(self.detections_fallback_path)
        if cat_filter:
            records = [r for r in records if r.get("category") == cat_filter]
        return records[:limit]

    def get_detection_stats(self, recent_limit: int = 250) -> Dict[str, Any]:
        """Aggregate counts by category, weapon/object breakdown, and minute timeline."""
        records = self.get_detections(limit=recent_limit)

        counts = {"WEAPON": 0, "DANGER": 0, "SUSPICIOUS": 0, "NORMAL": 0}
        items_by_category: Dict[str, Counter] = {
            "WEAPON": Counter(),
            "DANGER": Counter(),
            "SUSPICIOUS": Counter(),
        }
        buckets: "OrderedDict[str, Dict[str, int]]" = OrderedDict()

        # Process chronologically so timeline buckets appear oldest -> newest
        for rec in reversed(records):
            cat = str(rec.get("category", "SUSPICIOUS")).upper()
            if cat in counts:
                counts[cat] += 1
            if cat in items_by_category:
                items_by_category[cat][str(rec.get("object_name", "unknown"))] += 1

            ts = str(rec.get("timestamp", ""))
            minute_key = ts[11:16] if len(ts) >= 16 else "00:00"
            if minute_key not in buckets:
                buckets[minute_key] = {"WEAPON": 0, "DANGER": 0, "SUSPICIOUS": 0}
            if cat in buckets[minute_key]:
                buckets[minute_key][cat] += 1

        timeline = [
            {"time": t, **vals} for t, vals in list(buckets.items())[-12:]
        ]

        return {
            "counts": {
                "WEAPON": counts["WEAPON"],
                "DANGER": counts["DANGER"],
                "SUSPICIOUS": counts["SUSPICIOUS"],
                "TOTAL": counts["WEAPON"] + counts["DANGER"] + counts["SUSPICIOUS"],
            },
            "weapons_list": [
                {"name": name, "count": count}
                for name, count in items_by_category["WEAPON"].most_common(10)
            ],
            "danger_list": [
                {"name": name, "count": count}
                for name, count in items_by_category["DANGER"].most_common(10)
            ],
            "suspicious_list": [
                {"name": name, "count": count}
                for name, count in items_by_category["SUSPICIOUS"].most_common(10)
            ],
            "timeline": timeline,
        }

    def log_sensor_event(self, cam_id: str, sensor_type: str, active: bool) -> None:
        """Persist sensor telemetry when connected to MongoDB."""
        if self.mode == "MONGODB" and self._sensors_col is not None:
            self._sensors_col.insert_one(
                {
                    "cam_id": cam_id,
                    "sensor": sensor_type,
                    "active": active,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
