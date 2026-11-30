import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.orm import Session
from backend.config import settings
from backend.models import (
    Vehicle, Guest, Blacklist, AccessEvent, Visit, AuditLog,
    RecordStatus, VehicleClassification, CameraDirection,
    VerificationStatus, VisitStatus
)

def normalize_plate(raw_plate: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", raw_plate.upper())
    # Format standard Indonesian plate: e.g. B1234XYZ -> B 1234 XYZ
    match = re.match(r"^([A-Z]{1,2})(\d{1,4})([A-Z]{0,3})$", cleaned)
    if match:
        parts = [p for p in match.groups() if p]
        return " ".join(parts)
    return raw_plate.strip().upper()

def resolve_classification(db: Session, plate_number: str, now: datetime) -> tuple[VehicleClassification, Optional[str]]:
    # 1. Blacklist check takes top priority for security alerting
    bl = (
        db.query(Blacklist)
        .filter(Blacklist.plate_number == plate_number, Blacklist.status == RecordStatus.ACTIVE)
        .first()
    )
    if bl:
        return VehicleClassification.BLACKLISTED, bl.reason

    # 2. Registered permanent/semi-permanent vehicle
    veh = (
        db.query(Vehicle)
        .filter(Vehicle.plate_number == plate_number, Vehicle.status == RecordStatus.ACTIVE)
        .first()
    )
    if veh:
        return veh.default_classification, None

    # 3. Active Guest pass within valid time window
    guest = (
        db.query(Guest)
        .filter(
            Guest.plate_number == plate_number,
            Guest.status == RecordStatus.ACTIVE,
            Guest.valid_from <= now,
            Guest.valid_until >= now,
        )
        .first()
    )
    if guest:
        return VehicleClassification.GUEST, None

    # 4. Default to UNKNOWN (never permanently binds plate)
    return VehicleClassification.UNKNOWN, None

def is_duplicate_detection(db: Session, plate_number: str, camera_id, direction: CameraDirection, now: datetime) -> bool:
    cutoff = now - timedelta(seconds=settings.DEDUP_COOLDOWN_SECONDS)
    recent = (
        db.query(AccessEvent)
        .filter(
            AccessEvent.plate_number == plate_number,
            AccessEvent.camera_id == camera_id,
            AccessEvent.direction == direction,
            AccessEvent.event_time >= cutoff,
        )
        .first()
    )
    return recent is not None

def pair_visit_for_event(db: Session, event: AccessEvent):
    if event.direction == CameraDirection.IN:
        # Close any stale open visit as INCOMPLETE_EXIT before opening a new INSIDE visit
        open_visit = (
            db.query(Visit)
            .filter(Visit.plate_number == event.plate_number, Visit.status == VisitStatus.INSIDE)
            .first()
        )
        if open_visit:
            open_visit.status = VisitStatus.INCOMPLETE_EXIT

        new_visit = Visit(
            plate_number=event.plate_number,
            entry_event_id=event.id,
            entry_time=event.event_time,
            classification=event.classification,
            status=VisitStatus.INSIDE,
        )
        db.add(new_visit)
    else:
        open_visit = (
            db.query(Visit)
            .filter(Visit.plate_number == event.plate_number, Visit.status == VisitStatus.INSIDE)
            .order_by(Visit.entry_time.desc())
            .first()
        )
        if open_visit:
            open_visit.exit_event_id = event.id
            open_visit.exit_time = event.event_time
            open_visit.status = VisitStatus.COMPLETED
        else:
            orphan_exit = Visit(
                plate_number=event.plate_number,
                exit_event_id=event.id,
                exit_time=event.event_time,
                classification=event.classification,
                status=VisitStatus.INCOMPLETE_ENTRY,
            )
            db.add(orphan_exit)

def log_audit(db: Session, admin_id, action: str, entity_type: str, entity_id: Optional[str] = None, details: Optional[dict] = None):
    entry = AuditLog(
        admin_id=admin_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id else None,
        details=details,
    )
    db.add(entry)
