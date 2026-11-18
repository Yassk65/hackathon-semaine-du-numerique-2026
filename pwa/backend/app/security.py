"""Mots de passe (Argon2id), jetons d'accès (JWT HS256) et refresh tokens opaques."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # Argon2id, paramètres par défaut d'argon2-cffi (RFC 9106 low-memory)
# Hash factice pour égaliser le temps de réponse quand l'identifiant n'existe pas.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

JWT_ALG = "HS256"
JWT_ISSUER = "laabal-signaler"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


@dataclass(frozen=True)
class AccessClaims:
    agent_id: str
    device_id: str
    role: str


def create_access_token(secret: str, agent_id: str, device_id: str, role: str, now_s: int, ttl_s: int) -> str:
    payload = {
        "iss": JWT_ISSUER,
        "sub": agent_id,
        "did": device_id,
        "role": role,
        "typ": "access",
        "iat": now_s,
        "exp": now_s + ttl_s,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALG)


def decode_access_token(secret: str, token: str) -> AccessClaims:
    """Lève jwt.PyJWTError si le jeton est invalide ou expiré."""
    data = jwt.decode(
        token,
        secret,
        algorithms=[JWT_ALG],
        issuer=JWT_ISSUER,
        options={"require": ["exp", "iat", "sub", "iss"]},
        leeway=30,
    )
    if data.get("typ") != "access" or not data.get("did"):
        raise jwt.InvalidTokenError("type de jeton inattendu")
    return AccessClaims(agent_id=data["sub"], device_id=data["did"], role=data.get("role", "agent"))


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    # Jeton aléatoire de 256 bits : un SHA-256 suffit (pas besoin d'un hash lent).
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
