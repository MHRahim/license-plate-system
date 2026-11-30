from uuid import UUID
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Vehicle, Resident, AccessEvent, RecordStatus
from backend.schemas import VehicleCreate, VehicleUpdate, VehicleOut, ResidentCreate, ResidentOut, AccessEventOut
from backend.security import get_current_user, require_admin
from backend.services import normalize_plate, log_audit

router = APIRouter(prefix="/api", tags=["Vehicles & Residents"])

@router.get("/residents", response_model=List[ResidentOut])
def list_residents(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Resident).order_by(Resident.house_number).all()

@router.post("/residents", response_model=ResidentOut)
def create_resident(payload: ResidentCreate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    res = Resident(**payload.model_dump())
    db.add(res)
    db.flush()
    log_audit(db, admin.id, "CREATE_RESIDENT", "RESIDENT", res.id, payload.model_dump())
    db.commit()
    db.refresh(res)
    return res

@router.get("/vehicles", response_model=List[VehicleOut])
def list_vehicles(plate: Optional[str] = Query(None), user=Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Vehicle)
    if plate:
        q = q.filter(Vehicle.plate_number.ilike(f"%{plate.strip()}%"))
    return q.order_by(Vehicle.created_at.desc()).all()

@router.post("/vehicles", response_model=VehicleOut)
def create_vehicle(payload: VehicleCreate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    norm_plate = normalize_plate(payload.plate_number)
    if db.query(Vehicle).filter(Vehicle.plate_number == norm_plate).first():
        raise HTTPException(status_code=400, detail="Vehicle with this license plate is already registered.")
    data = payload.model_dump()
    data["plate_number"] = norm_plate
    veh = Vehicle(**data)
    db.add(veh)
    db.flush()
    log_audit(db, admin.id, "REGISTER_VEHICLE", "VEHICLE", veh.id, {"plate_number": norm_plate})
    db.commit()
    db.refresh(veh)
    return veh

@router.put("/vehicles/{vehicle_id}", response_model=VehicleOut)
def update_vehicle(vehicle_id: UUID, payload: VehicleUpdate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    veh = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not veh:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "plate_number" in updates and updates["plate_number"]:
        updates["plate_number"] = normalize_plate(updates["plate_number"])
    for k, v in updates.items():
        setattr(veh, k, v)
    log_audit(db, admin.id, "UPDATE_VEHICLE", "VEHICLE", veh.id, {"plate_number": veh.plate_number})
    db.commit()
    db.refresh(veh)
    return veh

@router.delete("/vehicles/{vehicle_id}")
def deactivate_vehicle(vehicle_id: UUID, admin=Depends(require_admin), db: Session = Depends(get_db)):
    veh = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not veh:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    veh.status = RecordStatus.INACTIVE
    log_audit(db, admin.id, "DEACTIVATE_VEHICLE", "VEHICLE", veh.id, {"plate_number": veh.plate_number})
    db.commit()
    return {"message": "Vehicle deactivated."}

@router.get("/vehicles/{plate_number}/history", response_model=List[AccessEventOut])
def vehicle_history(plate_number: str, user=Depends(get_current_user), db: Session = Depends(get_db)):
    norm = normalize_plate(plate_number)
    return (
        db.query(AccessEvent)
        .filter(AccessEvent.plate_number == norm)
        .order_by(AccessEvent.event_time.desc())
        .limit(100)
        .all()
    )
