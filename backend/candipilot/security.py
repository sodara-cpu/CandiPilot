"""Mots de passe (scrypt), jetons de session (aléatoires, seul leur hachage est stocké), dépendances FastAPI."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthSession, User, now

COOKIE = "cp_session"
_N, _R, _P = 2 ** 14, 8, 1


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, salt, dk = stored.split("$")
    except ValueError:
        return False
    cand = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=_N, r=_R, p=_P, dklen=32)
    return hmac.compare_digest(cand.hex(), dk)


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(db: Session, user: User, kind: str = "web") -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(user_id=user.id, token_hash=_h(token), kind=kind))
    db.flush()
    return token


def drop_session(db: Session, token: str) -> None:
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == _h(token)))
    if s:
        db.delete(s)


# Durées de vie côté serveur : une session web ou un jeton d'extension inutilisés 30 jours expirent ;
# un lien de réinitialisation vaut 1 heure, un lien de confirmation d'adresse 48 heures.
WEB_IDLE = timedelta(days=30)
RESET_TTL = timedelta(hours=1)
VERIFY_TTL = timedelta(hours=48)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def find_session(db: Session, token: str, kind: str) -> AuthSession | None:
    if not token:
        return None
    s = db.scalar(select(AuthSession).where(AuthSession.token_hash == _h(token), AuthSession.kind == kind))
    if not s:
        return None
    t = now()
    if (kind in ("web", "extension") and t - _aware(s.last_seen) > WEB_IDLE) or (kind == "reset" and t - _aware(s.created_at) > RESET_TTL) \
            or (kind == "verify" and t - _aware(s.created_at) > VERIFY_TTL):
        db.delete(s)
        return None
    return s


def _user_from_token(db: Session, token: str, kind: str) -> User | None:
    s = find_session(db, token, kind)
    if not s:
        return None
    s.last_seen = now()
    return db.get(User, s.user_id)


def current_user(request: Request, db: Session = Depends(get_db, scope="function")) -> User:
    """Utilisateur du site (cookie HttpOnly). Les requêtes qui modifient exigent l'en-tête X-CandiPilot (anti-CSRF)."""
    user = _user_from_token(db, request.cookies.get(COOKIE, ""), "web")
    if not user:
        raise HTTPException(401, "Connexion requise.")
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-candipilot") != "1":
        raise HTTPException(403, "En-tête X-CandiPilot manquant.")
    return user


def extension_user(authorization: str = Header(""), db: Session = Depends(get_db, scope="function")) -> User:
    """Utilisateur de l'extension (jeton « Bearer » dédié, révocable)."""
    token = authorization.removeprefix("Bearer ").strip()
    user = _user_from_token(db, token, "extension")
    if not user:
        raise HTTPException(401, "Jeton d'extension invalide.")
    return user


def hooks_auth(x_candipilot_secret: str = Header("")) -> None:
    """Appels de n8n : secret partagé."""
    from .config import get_settings
    secret = get_settings().hooks_secret
    if not secret or not hmac.compare_digest(secret, x_candipilot_secret):
        raise HTTPException(401, "Secret invalide.")


class RateLimiter:
    """Limite anti-force brute (en mémoire, par processus web : suffisant pour une instance)."""

    def __init__(self, limit: int, window_s: int):
        self.limit, self.window = limit, window_s
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        q, t = self.hits[key], time.time()
        while q and t - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "Trop de tentatives, réessaie dans quelques minutes.")
        q.append(t)


login_limiter = RateLimiter(10, 600)
reset_limiter = RateLimiter(5, 900)      # demandes de lien « mot de passe oublié »
