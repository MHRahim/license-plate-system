from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Guest, RecordStatus
from backend.schemas import GuestCreate, GuestUpdate, GuestOut
from backend.security import get_current_user, require_admin
from backend.services import normalize_plate, log_audit

router = APIRouter(prefix="/api/guests", tags=["Guests"])

@router.get("", response_model=List[GuestOut])
def list_guests(plate: Optional[str] = Query(None), user=Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Guest)
    if plate:
        q = q.filter(Guest.plate_number.ilike(f"%{plate.strip()}%"))
    return q.order_by(Guest.created_at.desc()).all()

@router.post("", response_model=GuestOut)
def create_guest(payload: GuestCreate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    if payload.valid_until <= payload.valid_from:
        raise HTTPException(status_code=400, detail="valid_until must be after valid_from.")
    data = payload.model_dump()
    data["plate_number"] = normalize_plate(data["plate_number"])
    guest = Guest(**data)
    db.add(guest)
    db.flush()
    log_audit(db, admin.id, "REGISTER_GUEST", "GUEST", guest.id, {"plate_number": guest.plate_number})
    db.commit()
    db.refresh(guest)
    return guest

@router.put("/{guest_id}", response_model=GuestOut)
def update_guest(guest_id: UUID, payload: GuestUpdate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    guest = db.query(Guest).filter(Guest.id == guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest record not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "plate_number" in updates and updates["plate_number"]:
        updates["plate_number"] = normalize_plate(updates["plate_number"])
    for k, v in updates.items():
        setattr(guest, k, v)
    log_audit(db, admin.id, "UPDATE_GUEST", "GUEST", guest.id)
    db.commit()
    db.refresh(guest)
    return guest

@router.post("/{guest_id}/revoke")
def revoke_guest(guest_id: UUID, admin=Depends(require_admin), db: Session = Depends(get_db)):
    guest = db.query(Guest).filter(Guest.id == guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest record not found.")
    guest.status = RecordStatus.REVOKED
    log_audit(db, admin.id, "REVOKE_GUEST", "GUEST", guest.id, {"plate_number": guest.plate_number})
    db.commit()
    return {"message": "Guest authorization revoked."}
