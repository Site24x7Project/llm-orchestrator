# api/app/auth.py
import time
import logging
from typing import Optional
from fastapi import Depends, HTTPException, status, Request, Response
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
import jwt
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from .config import settings
from .db import get_db_session
from .models import User
from sqlalchemy import select, insert

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

class AuthError(HTTPException):
    pass

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

def create_access_token(subject: str, expires_delta: Optional[int] = None) -> str:
    now = int(time.time())
    exp = now + (expires_delta if expires_delta is not None else settings.JWT_EXP_SECONDS)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": exp,
        "iss": settings.APP_NAME,
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return token

def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM], options={"require_sub": True})
        return payload
    except jwt.ExpiredSignatureError:
        logger.info("JWT expired")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="token_expired")
    except jwt.PyJWTError as exc:
        logger.warning("Invalid JWT: %s", exc)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_token")

async def get_user_by_username(db: AsyncSession, username: str) -> Optional[User]:
    stmt = select(User).where(User.username == username)
    res = await db.execute(stmt)
    user = res.scalars().first()
    return user

async def create_demo_user_if_missing():
    """
    Create a demo user 'demo' with password 'demo' for local dev if not present.
    This is only for convenience in demos; in production seed users differently.
    """
    async for db in get_db_session():
        existing = await get_user_by_username(db, "demo")
        if existing:
            return
        hashed = hash_password("demo")
        stmt = insert(User).values(username="demo", password_hash=hashed)
        await db.execute(stmt)
        await db.commit()
        logger.info("Demo user created (username=demo, password=demo)")

async def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    payload = decode_access_token(token)
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_token_payload")
    # fetch user from DB
    async for db in get_db_session():
        user = await get_user_by_username(db, username)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user_not_found")
        return user

# Cookie helper: set token as HttpOnly cookie for browser clients
def set_access_cookie(response: Response, token: str):
    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=token,
        httponly=settings.ACCESS_COOKIE_HTTPONLY,
        samesite=settings.ACCESS_COOKIE_SAMESITE,
        secure=False,  # set to True in prod with HTTPS
        max_age=settings.JWT_EXP_SECONDS,
    )

# Simple login helper used by routes 
async def authenticate_and_get_token(username: str, password: str, db: AsyncSession):
    user = await get_user_by_username(db, username)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_credentials")
    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_credentials")
    token = create_access_token(subject=user.username)
    return token
