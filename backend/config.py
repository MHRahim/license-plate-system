import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "Residential Vehicle Monitoring System (ANPR)"
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://anpr_user:anpr_secret_password@localhost:5432/anpr_db"
    )
    SECRET_KEY: str = os.getenv("SECRET_KEY", "super-secret-anpr-jwt-key-change-me")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    MAX_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15
    CAPTURE_DIR: str = os.getenv("CAPTURE_DIR", "captures")
    YOLO_MODEL_PATH: str = os.getenv("YOLO_MODEL_PATH", "models/yolov8_plate_id.pt")
    OCR_CONFIDENCE_THRESHOLD: float = float(os.getenv("OCR_CONFIDENCE_THRESHOLD", "0.78"))
    DEDUP_COOLDOWN_SECONDS: int = int(os.getenv("DEDUP_COOLDOWN_SECONDS", "20"))

    class Config:
        env_file = ".env"

settings = Settings()
os.makedirs(settings.CAPTURE_DIR, exist_ok=True)
