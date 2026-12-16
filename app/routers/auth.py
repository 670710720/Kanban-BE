"""Login แบบง่าย: 1 บัญชี admin อ่านจาก .env, session เป็น cookie httpOnly ที่เซ็นด้วย SECRET_KEY"""
import base64
import hashlib
import hmac
import time

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter(tags=["Auth"])

COOKIE_NAME = "session"
MAX_AGE = 60 * 60 * 12  # 12 ชั่วโมง


def _sign(payload: str) -> str:
    return hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()


def _make_token(email: str) -> str:
    exp = int(time.time()) + MAX_AGE
    payload = base64.urlsafe_b64encode(f"{email}|{exp}".encode()).decode()
    return f"{payload}.{_sign(payload)}"


def _read_token(token: str | None) -> str | None:
    if not token or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, _sign(payload)):
        return None
    try:
        email, exp = base64.urlsafe_b64decode(payload.encode()).decode().rsplit("|", 1)
        return email if int(exp) > time.time() else None
    except Exception:
        return None


def current_user(request: Request) -> str:
    """ใช้เป็น Depends(current_user) กับ endpoint อื่นที่ต้องล็อกอิน; ได้อีเมลผู้ใช้กลับมา"""
    email = _read_token(request.cookies.get(COOKIE_NAME))
    if not email:
        raise HTTPException(status_code=401, detail="not authenticated")
    return email


class LoginBody(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginBody, response: Response):
    ok_email = hmac.compare_digest(body.email.strip().lower(), settings.admin_email.lower())
    ok_pass = hmac.compare_digest(body.password, settings.admin_password)
    if not (ok_email and ok_pass):
        raise HTTPException(status_code=401, detail="invalid credentials")
    response.set_cookie(
        COOKIE_NAME, _make_token(settings.admin_email), max_age=MAX_AGE,
        httponly=True, samesite="lax", secure=settings.app_env == "production",
    )
    return {"email": settings.admin_email}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request):
    return {"email": current_user(request)}
