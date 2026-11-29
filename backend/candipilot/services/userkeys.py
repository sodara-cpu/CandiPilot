"""Clés Claude personnelles : chacun peut payer sa propre consommation avec sa clé Anthropic.

La clé est chiffrée (Fernet, secret CANDIPILOT_SECRET_KEY) avant d'être enregistrée ; seuls ses 4 derniers
caractères sont gardés en clair pour l'affichage. Elle n'est jamais renvoyée par l'API, ni exportée, ni journalisée.
"""
from __future__ import annotations

import base64
import hashlib
import re

from ..config import get_settings

KEY_FORMAT = re.compile(r"^sk-ant-[A-Za-z0-9_\-]{20,200}$")


class KeysDisabled(RuntimeError):
    pass


def enabled() -> bool:
    return bool(get_settings().secret_key)


def _fernet():
    from cryptography.fernet import Fernet
    secret = get_settings().secret_key
    if not secret:
        raise KeysDisabled("CANDIPILOT_SECRET_KEY absent")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("candipilot-cles:" + secret).encode()).digest()))


def encrypt(key: str) -> str:
    return _fernet().encrypt(key.encode()).decode()


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except Exception:  # noqa: BLE001 — secret changé ou valeur abîmée : la clé est inutilisable, jamais une erreur 500
        return ""


def hint(key: str) -> str:
    return "…" + key[-4:]


def user_key(user) -> str:
    return decrypt(getattr(user, "anthropic_key_enc", "") or "") if user is not None else ""


def is_admin(user) -> bool:
    admins = {e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()}
    return bool(user is not None and user.email.lower() in admins)


def may_use_shared(user) -> bool:
    """La clé de la plateforme est-elle ouverte à ce compte ?"""
    s = get_settings()
    if s.shared_key == "all" or not s.admin_emails.strip():
        return True
    return is_admin(user)


def check(key: str) -> str:
    """Vérifie la clé auprès d'Anthropic (liste des modèles : gratuit). Renvoie "" si elle est valide, sinon la raison."""
    if not KEY_FORMAT.match(key):
        return "format"
    import anthropic
    try:
        anthropic.Anthropic(api_key=key, max_retries=0, timeout=15).models.list(limit=1)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return "refused"
    except anthropic.APIError:
        return "unreachable"
    return ""
