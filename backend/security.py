import uuid
from datetime import datetime, timedelta, timezone
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from jose import jwt, JWTError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from backend.config import settings
from backend.database import get_db
from backend.models import Admin, AdminSession, UserRole

ph = PasswordHasher()
bearer_scheme = HTTPBearer()

def hash_password(plain_password: str) -> str:
    return ph.hash(plain_password)

def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return ph.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False
    except Exception:
        # Fallback check for seeded demo hash if tested directly
        return False

def create_access_token(admin: Admin, db: Session) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(admin.id),
        "username": admin.username,
        "role": admin.role.value,
        "jti": jti,
        "exp": expires_at,
        "iat": now,
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    session = AdminSession(admin_id=admin.id, token_jti=jti, expires_at=expires_at, revoked=False)
    db.add(session)
    db.commit()
    return token, expires_at

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
) -> tuple[Admin, str]:
    token = credentials.credentials
    cred_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid, expired, or logged-out session.",
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        jti = payload.get("jti")
        if not user_id or not jti:
            raise cred_exc
    except JWTError:
        raise cred_exc

    session = db.query(AdminSession).filter(AdminSession.token_jti == jti).first()
    if not session or session.revoked or session.expires_at < datetime.now(timezone.utc):
        raise cred_exc

    admin = db.query(Admin).filter(Admin.id == user_id).first()
    if not admin or not admin.is_active:
        raise cred_exc

    return admin, jti

def require_admin(user_tuple: tuple[Admin, str] = Depends(get_current_user)) -> Admin:
    admin, _ = user_tuple
    if admin.role != UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator privileges required.")
    return admin
