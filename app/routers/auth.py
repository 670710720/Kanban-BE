"""Login แบบง่าย: บัญชีผู้ดูแลกระดาน (ADMIN_*) และผู้บริหาร (EXECUTIVE_*) อ่านจาก .env, session เป็น cookie httpOnly ที่เซ็นด้วย SECRET_KEY"""
import base64
import hashlib
import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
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


def _accounts() -> dict[str, tuple[str, str]]:
    """อีเมล -> (รหัสผ่าน, role) ข้ามบัญชีที่ยังไม่ได้ตั้งค่าใน .env"""
    rows = [
        (settings.admin_email, settings.admin_password, "board_manager"),
        (settings.executive_email, settings.executive_password, "executive"),
    ]
    return {e.strip().lower(): (p, role) for e, p, role in rows if e.strip() and p}


def role_of(email: str) -> str | None:
    account = _accounts().get(email.strip().lower())
    return account[1] if account else None


def require(*roles: str):
    """Depends(require("executive")) = ต้องล็อกอิน และ role ต้องอยู่ในรายการ"""
    def check(email: str = Depends(current_user)) -> None:
        if role_of(email) not in roles:
            raise HTTPException(status_code=403, detail="forbidden")
    return check


class LoginBody(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginBody, response: Response):
    email = body.email.strip().lower()
    password, role = _accounts().get(email, ("", None))
    if role is None or not hmac.compare_digest(body.password.encode(), password.encode()):
        raise HTTPException(status_code=401, detail="invalid credentials")
    response.set_cookie(
        COOKIE_NAME, _make_token(email), max_age=MAX_AGE,
        httponly=True, samesite="lax", secure=settings.app_env == "production",
    )
    return {"email": email, "role": role}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request):
    email = current_user(request)
    role = role_of(email)
    if role is None:  # บัญชีถูกเอาออกจาก .env แล้ว
        raise HTTPException(status_code=401, detail="not authenticated")
    return {"email": email, "role": role}
