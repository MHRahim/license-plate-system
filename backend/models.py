import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Boolean, Integer, DateTime, ForeignKey,
    Numeric, Text, Enum as SAEnum, JSON
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from backend.database import Base

def utcnow():
    return datetime.now(timezone.utc)

class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    GUARD = "GUARD"

class RecordStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"

class VehicleType(str, enum.Enum):
    CAR = "CAR"
    MOTORCYCLE = "MOTORCYCLE"
    TRUCK = "TRUCK"
    VAN = "VAN"
    OTHER = "OTHER"

class VehicleClassification(str, enum.Enum):
    RESIDENT = "RESIDENT"
    RESIDENT_FAMILY = "RESIDENT_FAMILY"
    GUEST = "GUEST"
    COURIER = "COURIER"
    RIDE_HAILING = "RIDE_HAILING"
    CONTRACTOR = "CONTRACTOR"
    UNKNOWN = "UNKNOWN"
    BLACKLISTED = "BLACKLISTED"

class CameraDirection(str, enum.Enum):
    IN = "IN"
    OUT = "OUT"

class VerificationStatus(str, enum.Enum):
    AUTO_CONFIRMED = "AUTO_CONFIRMED"
    NEEDS_VERIFICATION = "NEEDS_VERIFICATION"
    MANUALLY_VERIFIED = "MANUALLY_VERIFIED"
    CORRECTED = "CORRECTED"

class VisitStatus(str, enum.Enum):
    INSIDE = "INSIDE"
    COMPLETED = "COMPLETED"
    INCOMPLETE_EXIT = "INCOMPLETE_EXIT"
    INCOMPLETE_ENTRY = "INCOMPLETE_ENTRY"

class Admin(Base):
    __tablename__ = "admins"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    full_name = Column(String(120), nullable=False)
    role = Column(SAEnum(UserRole, name="user_role"), nullable=False, default=UserRole.ADMIN)
    is_active = Column(Boolean, nullable=False, default=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

class AdminSession(Base):
    __tablename__ = "admin_sessions"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    admin_id = Column(UUID(as_uuid=True), ForeignKey("admins.id", ondelete="CASCADE"), nullable=False)
    token_jti = Column(String(64), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

class Resident(Base):
    __tablename__ = "residents"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    full_name = Column(String(120), nullable=False)
    house_number = Column(String(32), unique=True, nullable=False)
    contact_information = Column(String(120))
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    vehicles = relationship("Vehicle", back_populates="owner")

class Vehicle(Base):
    __tablename__ = "vehicles"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plate_number = Column(String(20), unique=True, nullable=False, index=True)
    vehicle_type = Column(SAEnum(VehicleType, name="vehicle_type"), nullable=False, default=VehicleType.CAR)
    brand = Column(String(64))
    model = Column(String(64))
    color = Column(String(32))
    default_classification = Column(
        SAEnum(VehicleClassification, name="vehicle_classification"),
        nullable=False,
        default=VehicleClassification.RESIDENT
    )
    owner_id = Column(UUID(as_uuid=True), ForeignKey("residents.id", ondelete="SET NULL"), nullable=True)
    residential_unit = Column(String(32))
    status = Column(SAEnum(RecordStatus, name="record_status"), nullable=False, default=RecordStatus.ACTIVE)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    owner = relationship("Resident", back_populates="vehicles")

class Guest(Base):
    __tablename__ = "guests"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    guest_name = Column(String(120), nullable=False)
    plate_number = Column(String(20), nullable=False, index=True)
    resident_id = Column(UUID(as_uuid=True), ForeignKey("residents.id", ondelete="CASCADE"), nullable=False)
    valid_from = Column(DateTime(timezone=True), nullable=False)
    valid_until = Column(DateTime(timezone=True), nullable=False)
    status = Column(SAEnum(RecordStatus, name="record_status"), nullable=False, default=RecordStatus.ACTIVE)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resident = relationship("Resident")

class Blacklist(Base):
    __tablename__ = "blacklist"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plate_number = Column(String(20), nullable=False, index=True)
    reason = Column(Text, nullable=False)
    created_by = Column(UUID(as_uuid=True), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    status = Column(SAEnum(RecordStatus, name="record_status"), nullable=False, default=RecordStatus.ACTIVE)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

class Camera(Base):
    __tablename__ = "cameras"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(100), nullable=False)
    location = Column(String(120), nullable=False)
    rtsp_url = Column(Text, nullable=False)
    direction = Column(SAEnum(CameraDirection, name="camera_direction"), nullable=False)
    status = Column(SAEnum(RecordStatus, name="record_status"), nullable=False, default=RecordStatus.ACTIVE)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

class AccessEvent(Base):
    __tablename__ = "access_events"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plate_number = Column(String(20), nullable=False, index=True)
    camera_id = Column(UUID(as_uuid=True), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    direction = Column(SAEnum(CameraDirection, name="camera_direction"), nullable=False)
    event_time = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    detection_confidence = Column(Numeric(5, 4), nullable=False, default=0.0)
    ocr_confidence = Column(Numeric(5, 4), nullable=False, default=0.0)
    classification = Column(
        SAEnum(VehicleClassification, name="vehicle_classification"),
        nullable=False,
        default=VehicleClassification.UNKNOWN
    )
    image_path = Column(Text)
    cropped_image_path = Column(Text)
    verification_status = Column(
        SAEnum(VerificationStatus, name="verification_status"),
        nullable=False,
        default=VerificationStatus.AUTO_CONFIRMED
    )
    notes = Column(Text)
    camera = relationship("Camera")

class Visit(Base):
    __tablename__ = "visits"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plate_number = Column(String(20), nullable=False, index=True)
    entry_event_id = Column(UUID(as_uuid=True), ForeignKey("access_events.id", ondelete="SET NULL"), nullable=True)
    exit_event_id = Column(UUID(as_uuid=True), ForeignKey("access_events.id", ondelete="SET NULL"), nullable=True)
    entry_time = Column(DateTime(timezone=True), nullable=True)
    exit_time = Column(DateTime(timezone=True), nullable=True)
    classification = Column(
        SAEnum(VehicleClassification, name="vehicle_classification"),
        nullable=False,
        default=VehicleClassification.UNKNOWN
    )
    status = Column(SAEnum(VisitStatus, name="visit_status"), nullable=False, default=VisitStatus.INSIDE)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    admin_id = Column(UUID(as_uuid=True), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(64), nullable=True)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
