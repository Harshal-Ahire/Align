"""Supabase JWT verification. In local dev (AUTH_DISABLED) every request is the demo user."""
import jwt
from fastapi import Header, HTTPException

from .config import settings

DEMO_USER = {"id": "demo-user", "email": "demo@align.local"}
_jwks = None


def _decode(token: str) -> dict:
    s = settings()
    header = jwt.get_unverified_header(token)
    if header.get("alg") == "HS256":
        return jwt.decode(token, s.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
    global _jwks
    if _jwks is None:  # newer Supabase projects sign with asymmetric keys published at a JWKS URL
        _jwks = jwt.PyJWKClient(f"{s.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json")
    key = _jwks.get_signing_key_from_jwt(token).key
    return jwt.decode(token, key, algorithms=[header["alg"]], audience="authenticated")


def current_user(authorization: str = Header(default="")) -> dict:
    if settings().auth_disabled:
        return DEMO_USER
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in to continue.")
    try:
        claims = _decode(authorization.split(" ", 1)[1])
    except Exception:
        raise HTTPException(401, "Your session expired. Sign in again.")
    return {"id": claims["sub"], "email": claims.get("email", "")}
