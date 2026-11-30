from uuid import UUID
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.config import settings
from backend.database import get_db
from backend.models import (
    AccessEvent, Visit, Vehicle, Guest,
    VehicleClassification, CameraDirection, VerificationStatus, VisitStatus, RecordStatus
)
from backend.schemas import DetectionSubmit, EventManualUpdate, AccessEventOut, VisitOut, DashboardStats
from backend.security import get_current_user
from backend.services import (
    normalize_plate, resolve_classification, is_duplicate_detection, log_audit
)
from backend.websocket_manager import ws_manager
from backend import pending_scans

router = APIRouter(prefix="/api", tags=["Events, Visits & Dashboard"])

def _event_to_out(event: AccessEvent, blacklist_reason: Optional[str] = None) -> AccessEventOut:
    out = AccessEventOut.model_validate(event)
    out.blacklist_reason = blacklist_reason
    return out


def _persist_confirmed_scan(db: Session, scan: dict, admin_id=None) -> tuple[AccessEvent, Optional[str]]:
    classification, bl_reason = resolve_classification(db, scan["plate_number"], scan["event_time"])
    if scan.get("classification"):
        classification = scan["classification"]
    ver_status = scan.get("verification_status") or VerificationStatus.AUTO_CONFIRMED
    event = AccessEvent(
        plate_number=scan["plate_number"],
        camera_id=scan.get("camera_id"),
        direction=scan["direction"],
        event_time=scan["event_time"],
        detection_confidence=scan.get("detection_confidence", 0.0),
        ocr_confidence=scan.get("ocr_confidence", 0.0),
        classification=classification,
        image_path=scan.get("image_path"),
        cropped_image_path=scan.get("cropped_image_path"),
        verification_status=ver_status,
    )
    db.add(event)
    db.flush()
    if admin_id:
        log_audit(db, admin_id, "CONFIRM_SCAN", "ACCESS_EVENT", event.id, {
            "plate_number": event.plate_number,
            "classification": event.classification.value,
            "direction": event.direction.value,
        })
    db.commit()
    db.refresh(event)
    return event, bl_reason


@router.post("/detections")
async def submit_detection(payload: DetectionSubmit, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    norm_plate = normalize_plate(payload.plate_number)

    if is_duplicate_detection(db, norm_plate, payload.camera_id, payload.direction, now):
        return None
    if pending_scans.is_duplicate(norm_plate, payload.camera_id, payload.direction, now, settings.DEDUP_COOLDOWN_SECONDS):
        return None

    low_conf = payload.ocr_confidence < settings.OCR_CONFIDENCE_THRESHOLD
    classification, bl_reason = resolve_classification(db, norm_plate, now)
    ver_status = VerificationStatus.NEEDS_VERIFICATION if low_conf and classification != VehicleClassification.BLACKLISTED else VerificationStatus.AUTO_CONFIRMED

    scan = {
        "plate_number": norm_plate,
        "camera_id": payload.camera_id,
        "direction": payload.direction,
        "event_time": now,
        "detection_confidence": payload.detection_confidence,
        "ocr_confidence": payload.ocr_confidence,
        "classification": classification,
        "image_path": payload.image_path,
        "cropped_image_path": payload.cropped_image_path,
        "verification_status": ver_status,
        "blacklist_reason": bl_reason,
    }

    if payload.auto_confirm:
        event, bl_reason = _persist_confirmed_scan(db, scan)
        out = _event_to_out(event, bl_reason)
        await ws_manager.broadcast_json({
            "type": "NEW_DETECTION",
            "event": out.model_dump(mode="json"),
            "is_blacklisted": event.classification == VehicleClassification.BLACKLISTED,
            "blacklist_reason": bl_reason,
        })
        return out

    pending = pending_scans.add(scan)
    pending_out = {
        **{k: (v.isoformat() if hasattr(v, "isoformat") else str(v) if k in ("camera_id",) and v else v) for k, v in pending.items()},
        "direction": pending["direction"].value if hasattr(pending["direction"], "value") else pending["direction"],
        "classification": pending["classification"].value if hasattr(pending["classification"], "value") else pending["classification"],
        "verification_status": pending["verification_status"].value if hasattr(pending["verification_status"], "value") else pending["verification_status"],
        "event_time": pending["event_time"].isoformat(),
        "camera_id": str(pending["camera_id"]) if pending.get("camera_id") else None,
    }
    await ws_manager.broadcast_json({
        "type": "PENDING_DETECTION",
        "scan": pending_out,
        "is_blacklisted": classification == VehicleClassification.BLACKLISTED,
        "blacklist_reason": bl_reason,
    })
    return {"pending": True, "scan": pending_out}

@router.get("/pending-detections")
def list_pending_detections(user=Depends(get_current_user)):
    scans = pending_scans.list_all()
    out = []
    for s in scans:
        out.append({
            "id": s["id"],
            "plate_number": s["plate_number"],
            "camera_id": str(s["camera_id"]) if s.get("camera_id") else None,
            "direction": s["direction"].value if hasattr(s["direction"], "value") else s["direction"],
            "event_time": s["event_time"].isoformat(),
            "detection_confidence": float(s.get("detection_confidence", 0)),
            "ocr_confidence": float(s.get("ocr_confidence", 0)),
            "classification": s["classification"].value if hasattr(s["classification"], "value") else s["classification"],
            "image_path": s.get("image_path"),
            "cropped_image_path": s.get("cropped_image_path"),
            "verification_status": s["verification_status"].value if hasattr(s["verification_status"], "value") else s["verification_status"],
            "blacklist_reason": s.get("blacklist_reason"),
        })
    return out


@router.post("/pending-detections/{scan_id}/confirm", response_model=AccessEventOut)
async def confirm_pending_detection(scan_id: str, user_tuple=Depends(get_current_user), db: Session = Depends(get_db)):
    admin, _ = user_tuple
    scan = pending_scans.remove(scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Pending scan not found or expired.")
    event, bl_reason = _persist_confirmed_scan(db, scan, admin_id=admin.id)
    out = _event_to_out(event, bl_reason)
    await ws_manager.broadcast_json({
        "type": "PENDING_REMOVED",
        "scan_id": scan_id,
        "reason": "CONFIRMED",
    })
    await ws_manager.broadcast_json({
        "type": "NEW_DETECTION",
        "event": out.model_dump(mode="json"),
        "is_blacklisted": event.classification == VehicleClassification.BLACKLISTED,
        "blacklist_reason": bl_reason,
    })
    return out


@router.post("/pending-detections/{scan_id}/dismiss")
async def dismiss_pending_detection(scan_id: str, user_tuple=Depends(get_current_user)):
    admin, _ = user_tuple
    scan = pending_scans.remove(scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Pending scan not found or expired.")
    await ws_manager.broadcast_json({
        "type": "PENDING_REMOVED",
        "scan_id": scan_id,
        "reason": "DISMISSED",
    })
    return {"message": "Pending scan dismissed.", "scan_id": scan_id}


@router.patch("/events/{event_id}", response_model=AccessEventOut)
async def manually_verify_or_classify_event(
    event_id: UUID,
    payload: EventManualUpdate,
    user_tuple=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    admin, _ = user_tuple
    event = db.query(AccessEvent).filter(AccessEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Access event not found.")

    if payload.plate_number:
        event.plate_number = normalize_plate(payload.plate_number)
        event.verification_status = VerificationStatus.CORRECTED
    else:
        event.verification_status = VerificationStatus.MANUALLY_VERIFIED

    if payload.classification:
        event.classification = payload.classification

    if payload.notes is not None:
        event.notes = payload.notes

    log_audit(
        db,
        admin.id,
        "MANUAL_EVENT_UPDATE",
        "ACCESS_EVENT",
        event.id,
        {"plate_number": event.plate_number, "classification": event.classification.value},
    )
    db.commit()
    db.refresh(event)

    out = AccessEventOut.model_validate(event)
    await ws_manager.broadcast_json({"type": "EVENT_UPDATED", "event": out.model_dump(mode="json")})
    return out

@router.get("/events", response_model=List[AccessEventOut])
def list_events(
    plate: Optional[str] = Query(None),
    direction: Optional[CameraDirection] = Query(None),
    classification: Optional[VehicleClassification] = Query(None),
    verification_status: Optional[VerificationStatus] = Query(None),
    camera_id: Optional[UUID] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    limit: int = Query(100, le=500),
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    q = db.query(AccessEvent)
    if plate:
        q = q.filter(AccessEvent.plate_number.ilike(f"%{plate.strip()}%"))
    if direction:
        q = q.filter(AccessEvent.direction == direction)
    if classification:
        q = q.filter(AccessEvent.classification == classification)
    if verification_status:
        q = q.filter(AccessEvent.verification_status == verification_status)
    if camera_id:
        q = q.filter(AccessEvent.camera_id == camera_id)
    if date_from:
        q = q.filter(AccessEvent.event_time >= date_from)
    if date_to:
        q = q.filter(AccessEvent.event_time <= date_to)
    return q.order_by(AccessEvent.event_time.desc()).limit(limit).all()

@router.get("/visits", response_model=List[VisitOut])
def list_visits(
    plate: Optional[str] = Query(None),
    status: Optional[VisitStatus] = Query(None),
    limit: int = Query(100, le=500),
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    q = db.query(Visit)
    if plate:
        q = q.filter(Visit.plate_number.ilike(f"%{plate.strip()}%"))
    if status:
        q = q.filter(Visit.status == status)
    return q.order_by(Visit.created_at.desc()).limit(limit).all()

@router.get("/dashboard", response_model=DashboardStats)
def get_dashboard(user=Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)

    total_vehicles = db.query(Vehicle).filter(Vehicle.status == RecordStatus.ACTIVE).count()
    entries_today = (
        db.query(AccessEvent)
        .filter(AccessEvent.event_time >= start_of_day)
        .count()
    )
    active_guests = (
        db.query(Guest)
        .filter(Guest.status == RecordStatus.ACTIVE, Guest.valid_from <= now, Guest.valid_until >= now)
        .count()
    )
    bl_events = (
        db.query(AccessEvent)
        .filter(AccessEvent.classification == VehicleClassification.BLACKLISTED)
        .order_by(AccessEvent.event_time.desc())
        .limit(10)
        .all()
    )
    return DashboardStats(
        total_registered_vehicles=total_vehicles,
        entries_today=entries_today,
        exits_today=0,
        vehicles_currently_inside=0,
        active_guests=active_guests,
        recent_blacklist_alerts=[AccessEventOut.model_validate(e) for e in bl_events],
    )
