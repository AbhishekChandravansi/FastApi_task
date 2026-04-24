
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import verify_password, create_access_token
from app.infrastructure.database.session import get_db
from app.infrastructure.repositories.repositories import UserRepository
from app.schemas.schemas import RegisterRequest, LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    repo = UserRepository(db)

    if repo.get_by_username(payload.username):
        raise HTTPException(status_code=400, detail="Username already taken")

    # PII (name, dob, mobile) encrypted inside repo.create()
    user = repo.create(
        username=payload.username,
        email=payload.email,
        password=payload.password,
        name=payload.name,
        dob=payload.dob,
        mobile=payload.mobile,
    )
    logger.info("User registered: username=%s", payload.username)  # no PII logged

    token = create_access_token(subject=str(user.id))
    return TokenResponse(access_token=token)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    repo = UserRepository(db)
    user = repo.get_by_username(payload.username)

    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    token = create_access_token(subject=str(user.id))
    logger.info("User logged in: username=%s", payload.username)
    return TokenResponse(access_token=token)
