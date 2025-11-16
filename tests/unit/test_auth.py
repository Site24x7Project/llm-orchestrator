# tests/unit/test_auth.py
import pytest
from api.app import auth
import time

def test_hash_and_verify_password():
    plain = "secret_password"
    hashed = auth.hash_password(plain)
    assert isinstance(hashed, str) and len(hashed) > 0
    assert auth.verify_password(plain, hashed) is True
    assert auth.verify_password("wrong", hashed) is False

def test_create_and_decode_token():
    subject = "demo_user"
    token = auth.create_access_token(subject, expires_delta=5)
    assert isinstance(token, str) and len(token) > 0

    payload = auth.decode_access_token(token)
    assert payload.get("sub") == subject
    assert "iat" in payload and "exp" in payload

    # expired token should raise HTTPException; create a token that expires immediately
    t = auth.create_access_token(subject, expires_delta=0)
    # small sleep to ensure expiration (some jwt libs may treat 0 as immediate)
    time.sleep(1)
    with pytest.raises(Exception):
        auth.decode_access_token(t)
