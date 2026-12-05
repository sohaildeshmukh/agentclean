"""Structured application events that omit payloads, credentials, and traceback text."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from uuid import UUID

LOGGER = logging.getLogger("agentclean")
_ALLOWED = {"stage", "status", "duration_ms", "error_code", "rows", "columns"}


class EventFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Never interpolate the arbitrary message/args or exception text.
        return json.dumps({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            **getattr(record, "safe_fields", {"event": "unstructured_log_omitted"}),
        }, allow_nan=False)


def configure_logging() -> None:
    if not LOGGER.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(EventFormatter())
        LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False


def log_event(event: str, run_id: str | None = None, **fields) -> None:
    """Emit only internal event codes, UUIDs, counters and internal stage labels."""
    payload = {"event": event}
    if run_id is not None:
        try:
            payload["run_id"] = str(UUID(run_id))
        except ValueError:
            payload["run_id"] = "legacy-session"
    payload.update({key: value for key, value in fields.items() if key in _ALLOWED})
    LOGGER.info("", extra={"safe_fields": payload})
