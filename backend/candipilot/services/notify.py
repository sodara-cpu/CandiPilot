"""Notifications. Canal principal : le webhook n8n de l'utilisateur (n8n envoie l'e-mail, Telegram, etc.).

Contrat du webhook (POST JSON) :
  {"event": "needs_user" | "submitted" | "prefilled" | "failed" | "digest" | "password_reset",
   "email": "...", "first_name": "...", "subject": "...", "message": "...", "link": "https://...",
   "application_id": 12, "company": "...", "title": "...", "reason": "login" | "captcha" | "question" | ""}

Mode « relève » (CANDIPILOT_N8N_PULL=1) : la notification reste en attente dans le journal et n8n la récupère
(GET /api/hooks/notifications puis POST /api/hooks/notifications/ack). Idéal pour un n8n qui tourne sur un Mac.

Secours si aucun des deux n'est configuré : e-mail direct via Brevo, puis Telegram si un chat est relié.
Chaque notification est tracée dans le journal (Event kind=notify), même si l'envoi échoue.
"""
from __future__ import annotations

import logging

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Event, User

log = logging.getLogger("candipilot.notify")


def _post(url: str, **kw) -> bool:
    try:
        r = httpx.post(url, timeout=15, **kw)
        return r.status_code < 300
    except httpx.HTTPError as e:
        log.warning("notification %s : %s", url.split("/")[2] if "//" in url else url, e)
        return False


def send(db: Session, user: User, event: str, subject: str, message: str, link: str = "",
         application_id: int | None = None, account: bool = False, **extra) -> list[str]:
    """account=True : message de compte (mot de passe…) envoyé à l'adresse de connexion même si les alertes
    e-mail sont coupées, et dont le lien n'est pas recopié dans le journal (il contient un jeton)."""
    s = get_settings()
    first = user.profile.first_name if user.profile else ""
    payload = {"event": event, "email": user.email, "first_name": first, "subject": subject, "message": message,
               "link": link, "application_id": application_id, **extra}
    sent: list[str] = []
    if s.n8n_pull:
        db.add(Event(user_id=user.id, application_id=application_id, kind="notify", message=subject,
                     data={"event": event, "channels": ["n8n_pull"], "pending": True, "payload": payload}))
        return ["n8n_pull"]
    if s.n8n_webhook_url:
        headers = {"X-CandiPilot-Secret": s.hooks_secret} if s.hooks_secret else {}
        if _post(s.n8n_webhook_url, json=payload, headers=headers):
            sent.append("n8n")
    if not sent and s.brevo_api_key and (user.notify_email or account):
        html = f"<p>{message}</p>" + (f'<p><a href="{link}">Ouvrir CandiPilot</a></p>' if link else "")
        if _post("https://api.brevo.com/v3/smtp/email", headers={"api-key": s.brevo_api_key},
                 json={"sender": {"email": s.mail_from.split("<")[-1].rstrip(">"), "name": "CandiPilot"},
                       "to": [{"email": user.email}], "subject": subject, "htmlContent": html}):
            sent.append("email")
    if not sent and s.telegram_bot_token and user.telegram_chat_id:
        if _post(f"https://api.telegram.org/bot{s.telegram_bot_token}/sendMessage",
                 json={"chat_id": user.telegram_chat_id, "text": f"{subject}\n{message}\n{link}".strip()}):
            sent.append("telegram")
    db.add(Event(user_id=user.id, application_id=application_id, kind="notify", message=subject,
                 data={"event": event, "channels": sent, "text": "" if account else message[:600],
                       "link": "" if account else link, "reason": extra.get("reason", "")}))
    return sent
