import uuid
from datetime import datetime, timezone, timedelta
from threading import Lock

_lock = Lock()
_pending: dict[str, dict] = {}
TTL_SECONDS = 300


def _cleanup(now=None):
    now = now or datetime.now(timezone.utc)
    expired = [
        k for k, v in _pending.items()
        if now - v["event_time"] > timedelta(seconds=TTL_SECONDS)
    ]
    for k in expired:
        _pending.pop(k, None)


def add(scan: dict) -> dict:
    now = datetime.now(timezone.utc)
    with _lock:
        _cleanup(now)
        scan_id = str(uuid.uuid4())
        scan = {**scan, "id": scan_id, "pending": True}
        _pending[scan_id] = scan
        return scan


def list_all() -> list[dict]:
    with _lock:
        _cleanup()
        return sorted(_pending.values(), key=lambda x: x["event_time"], reverse=True)


def get(scan_id: str):
    with _lock:
        _cleanup()
        return _pending.get(scan_id)


def remove(scan_id: str):
    with _lock:
        return _pending.pop(scan_id, None)


def is_duplicate(plate_number: str, camera_id, direction, now, cooldown_seconds: int) -> bool:
    cutoff = now - timedelta(seconds=cooldown_seconds)
    cam = str(camera_id) if camera_id else None
    dir_val = direction.value if hasattr(direction, "value") else str(direction)
    with _lock:
        _cleanup(now)
        for s in _pending.values():
            s_cam = str(s.get("camera_id")) if s.get("camera_id") else None
            s_dir = s["direction"].value if hasattr(s["direction"], "value") else str(s["direction"])
            if (
                s["plate_number"] == plate_number
                and s_cam == cam
                and s_dir == dir_val
                and s["event_time"] >= cutoff
            ):
                return True
    return False
