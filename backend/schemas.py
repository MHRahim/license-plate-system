from uuid import UUID
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field
from backend.models import (
    UserRole, RecordStatus, VehicleType, VehicleClassification,
    CameraDirection, VerificationStatus, VisitStatus
)

class LoginRequest(BaseModel):
    username: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user_id: UUID
    username: str
    full_name: str
    role: UserRole

class PasswordChangeRequest(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8)

class ResidentCreate(BaseModel):
    full_name: str
    house_number: str
    contact_information: Optional[str] = None

class ResidentOut(BaseModel):
    id: UUID
    full_name: str
    house_number: str
    contact_information: Optional[str]
    created_at: datetime
    class Config:
        from_attributes = True

class VehicleCreate(BaseModel):
    plate_number: str
    vehicle_type: VehicleType = VehicleType.CAR
    brand: Optional[str] = None
    model: Optional[str] = None
    color: Optional[str] = None
    default_classification: VehicleClassification = VehicleClassification.RESIDENT
    owner_id: Optional[UUID] = None
    residential_unit: Optional[str] = None
    status: RecordStatus = RecordStatus.ACTIVE

class VehicleUpdate(BaseModel):
    plate_number: Optional[str] = None
    vehicle_type: Optional[VehicleType] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    color: Optional[str] = None
    default_classification: Optional[VehicleClassification] = None
    owner_id: Optional[UUID] = None
    residential_unit: Optional[str] = None
    status: Optional[RecordStatus] = None

class VehicleOut(BaseModel):
    id: UUID
    plate_number: str
    vehicle_type: VehicleType
    brand: Optional[str]
    model: Optional[str]
    color: Optional[str]
    default_classification: VehicleClassification
    owner_id: Optional[UUID]
    residential_unit: Optional[str]
    status: RecordStatus
    created_at: datetime
    class Config:
        from_attributes = True

class GuestCreate(BaseModel):
    guest_name: str
    plate_number: str
    resident_id: Optional[UUID] = None
    valid_from: datetime
    valid_until: datetime

class GuestUpdate(BaseModel):
    guest_name: Optional[str] = None
    plate_number: Optional[str] = None
    resident_id: Optional[UUID] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    status: Optional[RecordStatus] = None

class GuestOut(BaseModel):
    id: UUID
    guest_name: str
    plate_number: str
    resident_id: Optional[UUID] = None
    valid_from: datetime
    valid_until: datetime
    status: RecordStatus
    created_at: datetime
    class Config:
        from_attributes = True

class BlacklistCreate(BaseModel):
    plate_number: str
    reason: str

class BlacklistUpdate(BaseModel):
    reason: Optional[str] = None
    status: Optional[RecordStatus] = None

class BlacklistOut(BaseModel):
    id: UUID
    plate_number: str
    reason: str
    created_by: Optional[UUID]
    status: RecordStatus
    created_at: datetime
    class Config:
        from_attributes = True

class CameraCreate(BaseModel):
    name: str
    location: str
    rtsp_url: str
    direction: CameraDirection
    status: RecordStatus = RecordStatus.ACTIVE

class CameraUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    rtsp_url: Optional[str] = None
    direction: Optional[CameraDirection] = None
    status: Optional[RecordStatus] = None

class CameraOut(BaseModel):
    id: UUID
    name: str
    location: str
    rtsp_url: str
    direction: CameraDirection
    status: RecordStatus
    created_at: datetime
    class Config:
        from_attributes = True

class DetectionSubmit(BaseModel):
    plate_number: str
    camera_id: UUID
    direction: CameraDirection
    detection_confidence: float
    ocr_confidence: float
    image_path: Optional[str] = None
    cropped_image_path: Optional[str] = None
    auto_confirm: bool = False

class EventManualUpdate(BaseModel):
    plate_number: Optional[str] = None
    classification: Optional[VehicleClassification] = None
    notes: Optional[str] = None

class AccessEventOut(BaseModel):
    id: UUID
    plate_number: str
    camera_id: Optional[UUID]
    direction: CameraDirection
    event_time: datetime
    detection_confidence: float
    ocr_confidence: float
    classification: VehicleClassification
    image_path: Optional[str]
    cropped_image_path: Optional[str]
    verification_status: VerificationStatus
    notes: Optional[str]
    blacklist_reason: Optional[str] = None
    class Config:
        from_attributes = True

class VisitOut(BaseModel):
    id: UUID
    plate_number: str
    entry_event_id: Optional[UUID]
    exit_event_id: Optional[UUID]
    entry_time: Optional[datetime]
    exit_time: Optional[datetime]
    classification: VehicleClassification
    status: VisitStatus
    class Config:
        from_attributes = True

class DashboardStats(BaseModel):
    total_registered_vehicles: int
    entries_today: int
    exits_today: int
    vehicles_currently_inside: int
    active_guests: int
    recent_blacklist_alerts: List[AccessEventOut]
