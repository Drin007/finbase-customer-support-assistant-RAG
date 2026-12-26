from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.database import db
from app.services.auth_service import (
    create_access_token,
    hash_password,
    require_authenticated_user,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Authorization"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=80)
    password: str = Field(..., min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=60)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=100)
    role: str = Field(default="basic", pattern="^(basic|business)$")


def _safe_user(u: dict) -> dict:
    return {
        "id": u["id"],
        "username": u["username"],
        "full_name": u["full_name"],
        "role": u["role"],
        "created_at": u["created_at"],
    }


@router.post("/login")
def login(req: LoginRequest):
    user = db.get_user_by_username(req.username.strip())
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _safe_user(user)}


@router.post("/register")
def register(req: RegisterRequest):
    uname = req.username.strip().lower()
    if db.get_user_by_username(uname):
        raise HTTPException(status_code=409, detail=f"Username '{uname}' is already taken.")
    user = db.create_user(
        {
            "username": uname,
            "full_name": req.full_name.strip() or uname,
            "password_hash": hash_password(req.password),
            "role": req.role,
        }
    )
    token = create_access_token(user)
    return {"access_token": token, "token_type": "bearer", "user": _safe_user(user)}


@router.get("/me")
def get_me(user: dict = Depends(require_authenticated_user)):
    return {"user": _safe_user(user)}
