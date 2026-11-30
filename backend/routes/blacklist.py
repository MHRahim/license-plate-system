from uuid import UUID
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Blacklist, RecordStatus
from backend.schemas import BlacklistCreate, BlacklistUpdate, BlacklistOut
from backend.security import get_current_user, require_admin
from backend.services import normalize_plate, log_audit

router = APIRouter(prefix="/api/blacklist", tags=["Blacklist"])

@router.get("", response_model=List[BlacklistOut])
def list_blacklist(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Blacklist).order_by(Blacklist.created_at.desc()).all()

@router.post("", response_model=BlacklistOut)
def add_blacklist(payload: BlacklistCreate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    norm_plate = normalize_plate(payload.plate_number)
    entry = Blacklist(plate_number=norm_plate, reason=payload.reason, created_by=admin.id, status=RecordStatus.ACTIVE)
    db.add(entry)
    db.flush()
    log_audit(db, admin.id, "ADD_BLACKLIST", "BLACKLIST", entry.id, {"plate_number": norm_plate, "reason": payload.reason})
    db.commit()
    db.refresh(entry)
    return entry

@router.put("/{entry_id}", response_model=BlacklistOut)
def update_blacklist(entry_id: UUID, payload: BlacklistUpdate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    entry = db.query(Blacklist).filter(Blacklist.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Blacklist entry not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(entry, k, v)
    log_audit(db, admin.id, "UPDATE_BLACKLIST", "BLACKLIST", entry.id, {"plate_number": entry.plate_number})
    db.commit()
    db.refresh(entry)
    return entry
