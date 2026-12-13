"""Encrypt integration tokens at rest (Fernet)."""
import base64
import hashlib
import json

from cryptography.fernet import Fernet

from .config import settings


def _fernet() -> Fernet:
    s = settings()
    if s.encryption_key:
        return Fernet(s.encryption_key.encode())
    if s.env != "dev":
        raise RuntimeError("ENCRYPTION_KEY is required outside dev. Generate one with: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"align-dev-only").digest()))


def encrypt(data: dict) -> str:
    return _fernet().encrypt(json.dumps(data).encode()).decode()


def decrypt(blob: str) -> dict:
    return json.loads(_fernet().decrypt(blob.encode()).decode())
