from uuid import UUID
from typing import List
import cv2
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.database import get_db
from backend.models import Camera
from backend.schemas import CameraCreate, CameraUpdate, CameraOut
from backend.security import get_current_user, require_admin
from backend.services import log_audit

router = APIRouter(prefix="/api/cameras", tags=["Cameras"])

@router.get("", response_model=List[CameraOut])
def list_cameras(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Camera).order_by(Camera.name).all()

@router.post("", response_model=CameraOut)
def create_camera(payload: CameraCreate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    cam = Camera(**payload.model_dump())
    db.add(cam)
    db.flush()
    log_audit(db, admin.id, "CREATE_CAMERA", "CAMERA", cam.id, {"name": cam.name})
    db.commit()
    db.refresh(cam)
    return cam

@router.put("/{camera_id}", response_model=CameraOut)
def update_camera(camera_id: UUID, payload: CameraUpdate, admin=Depends(require_admin), db: Session = Depends(get_db)):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cam, k, v)
    log_audit(db, admin.id, "UPDATE_CAMERA", "CAMERA", cam.id, {"name": cam.name})
    db.commit()
    db.refresh(cam)
    return cam

@router.delete("/{camera_id}")
def delete_camera(camera_id: UUID, admin=Depends(require_admin), db: Session = Depends(get_db)):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    db.delete(cam)
    log_audit(db, admin.id, "DELETE_CAMERA", "CAMERA", camera_id)
    db.commit()
    return {"message": "Camera removed."}

@router.post("/{camera_id}/test")
def test_camera_connection(camera_id: UUID, user=Depends(get_current_user), db: Session = Depends(get_db)):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found.")
    source = int(cam.rtsp_url) if cam.rtsp_url.isdigit() else cam.rtsp_url
    cap = cv2.VideoCapture(source)
    ok = cap.isOpened()
    if ok:
        ret, _ = cap.read()
        ok = bool(ret)
    cap.release()
    return {"camera_id": str(cam.id), "connected": ok}
