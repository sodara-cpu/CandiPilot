"""Compte, profil, documents, critères, réglages."""
from __future__ import annotations

from datetime import datetime, timezone

import re

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import AuthSession, Document, Preferences, Profile, SiteLevel, SiteRule, SubmitMode, User, now
from ..security import (COOKIE, _h, current_user, drop_session, find_session, hash_password, login_limiter, new_session,
                        reset_limiter, verify_password)
from ..services import documents, i18n, notify, pipeline, sites, userkeys

TERMS_VERSION = "2026-11-29"     # version des conditions et de la politique de confidentialité acceptée à l'inscription

router = APIRouter(prefix="/api", tags=["compte"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Credentials(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=200)


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=get_settings().secure_cookie,
                    max_age=30 * 24 * 3600, path="/")


class TokenIn(BaseModel):
    token: str


class SignupIn(Credentials):
    accept_terms: bool = False
    lang: str = "fr"


def mail_enabled() -> bool:
    s = get_settings()
    return bool(s.brevo_api_key or s.n8n_webhook_url or s.n8n_pull)


def send_verification(db: Session, user: User) -> list[str]:
    """Lien de confirmation de l'adresse de connexion (48 h). Sans canal d'e-mail, rien n'est envoyé."""
    if not mail_enabled():
        return []
    db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.kind == "verify").delete(synchronize_session=False)
    token = new_session(db, user, kind="verify")
    subject, text = i18n.mail("verify_email", user)
    return notify.send(db, user, "verify_email", subject, text, f"{get_settings().public_url}/#/verifier/{token}", account=True)


@router.post("/auth/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    login_limiter.check(request.client.host if request.client else "?")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Adresse e-mail invalide.")
    if not body.accept_terms:
        raise HTTPException(422, "Accepte les conditions d'utilisation et la politique de confidentialité pour créer ton compte.")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Un compte existe déjà avec cette adresse.")
    user = User(email=email, password_hash=hash_password(body.password), daily_limit=get_settings().default_daily_limit,
                lang=body.lang if body.lang in i18n.LANGS else "fr")
    user.profile, user.preferences = Profile(contact_email=email), Preferences()
    db.add(user)
    db.flush()
    pipeline.journal(db, user.id, "consent", "Conditions d'utilisation et politique de confidentialité acceptées",
                     version=TERMS_VERSION)
    send_verification(db, user)
    _set_cookie(response, new_session(db, user))
    return {"id": user.id, "email": user.email}


@router.post("/auth/verify")
def verify_email(body: TokenIn, db: Session = Depends(get_db, scope="function")):
    """Ouvert depuis l'e-mail, connecté ou non (le lien peut être ouvert sur un autre appareil)."""
    s = find_session(db, body.token, "verify")
    if not s:
        raise HTTPException(410, "Ce lien a expiré ou a déjà servi. Renvoie un lien depuis CandiPilot.")
    user = db.get(User, s.user_id)
    user.email_verified_at = now()
    db.delete(s)
    pipeline.journal(db, user.id, "account", "Adresse e-mail confirmée")
    return {"email": user.email}


@router.post("/auth/verify/resend")
def verify_resend(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    reset_limiter.check(f"verify:{user.id}")
    if user.email_verified_at:
        return {"sent": False, "verified": True}
    if not mail_enabled():
        raise HTTPException(503, "L'envoi d'e-mails n'est pas encore activé sur CandiPilot.")
    send_verification(db, user)
    return {"sent": True, "verified": False}


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    login_limiter.check(f"{request.client.host if request.client else '?'}:{body.email.lower()}")
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "E-mail ou mot de passe incorrect.")
    _set_cookie(response, new_session(db, user))
    return {"id": user.id, "email": user.email}


# ---------------------------------------------------------------- mot de passe oublié, sécurité du compte
def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _password_ok(pw: str) -> None:
    if not 8 <= len(pw) <= 200:
        raise HTTPException(422, "Le mot de passe doit contenir 8 caractères au moins.")


class ForgotIn(BaseModel):
    email: str


@router.post("/auth/forgot")
def forgot(body: ForgotIn, request: Request, db: Session = Depends(get_db, scope="function")):
    """Envoie un lien de réinitialisation valable 1 heure. Réponse identique que le compte existe ou non ;
    mail=False signale seulement qu'aucun canal d'e-mail n'est configuré sur le serveur."""
    if not mail_enabled():
        return {"ok": True, "mail": False}
    email = body.email.strip().lower()
    reset_limiter.check(_ip(request))
    reset_limiter.check("mail:" + email)
    user = db.scalar(select(User).where(User.email == email)) if EMAIL.match(email) else None
    if user:
        db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.kind == "reset").delete(synchronize_session=False)
        token = new_session(db, user, kind="reset")
        link = f"{get_settings().public_url}/#/mot-de-passe/{token}"
        subject, text = i18n.mail("password_reset", user)
        sent = notify.send(db, user, "password_reset", subject, text, link, account=True)
        pipeline.journal(db, user.id, "account", "Lien de réinitialisation demandé", channels=sent)
    return {"ok": True, "mail": True}


@router.post("/auth/reset/check")
def reset_check(body: TokenIn, db: Session = Depends(get_db, scope="function")):
    s = find_session(db, body.token, "reset")
    if not s:
        return {"valid": False}
    email = db.get(User, s.user_id).email
    name, dom = email.split("@", 1)
    return {"valid": True, "email": f"{name[:2]}{'•' * max(1, len(name) - 2)}@{dom}"}


class ResetIn(BaseModel):
    token: str
    password: str


@router.post("/auth/reset")
def reset_password(body: ResetIn, response: Response, db: Session = Depends(get_db, scope="function")):
    s = find_session(db, body.token, "reset")
    if not s:
        raise HTTPException(410, "Ce lien a expiré ou a déjà servi. Demande un nouveau lien.")
    _password_ok(body.password)
    user = db.get(User, s.user_id)
    user.password_hash = hash_password(body.password)
    user.email_verified_at = user.email_verified_at or now()     # le lien reçu prouve que l'adresse est la sienne
    # Toutes les sessions web et les liens en cours tombent ; l'extension garde son jeton (révocable dans les réglages).
    db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.kind.in_(("web", "reset"))).delete(synchronize_session=False)
    pipeline.journal(db, user.id, "account", "Mot de passe réinitialisé")
    _set_cookie(response, new_session(db, user))
    return {"id": user.id, "email": user.email}


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/auth/password")
def change_password(body: PasswordIn, request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    login_limiter.check(f"pw:{user.id}")
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(403, "Mot de passe actuel incorrect.")
    _password_ok(body.new)
    user.password_hash = hash_password(body.new)
    mine = _h(request.cookies.get(COOKIE, ""))
    gone = db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.kind.in_(("web", "reset")),
                                        AuthSession.token_hash != mine).delete(synchronize_session=False)
    pipeline.journal(db, user.id, "account", "Mot de passe modifié")
    return {"ok": True, "signed_out": gone}


class EmailIn(BaseModel):
    email: str
    password: str


@router.post("/auth/email")
def change_email(body: EmailIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    login_limiter.check(f"pw:{user.id}")
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(403, "Mot de passe incorrect.")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Adresse e-mail invalide.")
    if email != user.email and db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Un compte existe déjà avec cette adresse.")
    old = user.email
    if email == old:
        return {"email": email, "verification_sent": False}
    if user.profile and user.profile.contact_email in ("", old):
        user.profile.contact_email = email            # l'e-mail de candidature suivait l'ancienne adresse
    user.email = email
    user.email_verified_at = None
    pipeline.journal(db, user.id, "account", "Adresse de connexion modifiée")
    return {"email": email, "verification_sent": bool(send_verification(db, user)) or mail_enabled()}


@router.get("/auth/sessions")
def sessions(request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    mine = _h(request.cookies.get(COOKIE, ""))
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.kind.in_(("web", "extension")))
                      .order_by(AuthSession.last_seen.desc())).all()
    return [{"id": r.id, "kind": r.kind, "created_at": r.created_at.isoformat(), "last_seen": r.last_seen.isoformat(),
             "current": r.token_hash == mine} for r in rows]


@router.delete("/auth/sessions/{sid}")
def end_session(sid: int, request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    s = db.get(AuthSession, sid)
    if not s or s.user_id != user.id or s.kind == "reset":
        raise HTTPException(404, "Session introuvable.")
    if s.token_hash == _h(request.cookies.get(COOKIE, "")):
        raise HTTPException(409, "Pour fermer cette session-ci, utilise « Se déconnecter ».")
    db.delete(s)
    return {"ok": True}


@router.post("/auth/sessions/others")
def end_other_sessions(request: Request, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    n = db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.kind == "web",
                                     AuthSession.token_hash != _h(request.cookies.get(COOKIE, ""))).delete(synchronize_session=False)
    return {"signed_out": n}


@router.get("/auth/session")
def session(request: Request, db: Session = Depends(get_db, scope="function")):
    """Indique si le navigateur a une session ouverte, sans erreur 401 (page d'accueil publique)."""
    from ..security import _user_from_token
    return {"authenticated": _user_from_token(db, request.cookies.get(COOKIE, ""), "web") is not None}


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    drop_session(db, request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.post("/auth/extension-token")
def extension_token(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Jeton à coller dans l'extension (affiché une seule fois). Les anciens jetons inactifs depuis plus d'une heure
    sont retirés : relier de nouveau l'extension remplace sa connexion au lieu d'en empiler une de plus."""
    _drop_idle_extensions(db, user)
    return {"token": new_session(db, user, kind="extension")}


def _drop_idle_extensions(db: Session, user: User, idle_minutes: int = 60) -> int:
    from datetime import timedelta
    old = now() - timedelta(minutes=idle_minutes)
    return db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.kind == "extension",
                                        AuthSession.last_seen < old).delete(synchronize_session=False)


@router.post("/auth/sessions/idle-extensions")
def end_idle_extensions(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Retire les connexions d'extension restées inactives plus d'une heure (anciens jetons)."""
    return {"removed": _drop_idle_extensions(db, user)}


@router.delete("/me")
def delete_account(response: Response, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    db.delete(user)          # cascade : profil, documents, offres, candidatures, journal
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me/export")
def export(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Toutes tes données dans un fichier JSON (portabilité RGPD). Les PDF restent téléchargeables un par un."""
    from ..models import Application, Event, Offer
    from .work import _app, _offer
    data = {"exported_at": now().isoformat(), "account": me(user),
            "sites": [r for r in sites.registry(db, user.id) if r["custom"]],
            "documents": [{"id": d.id, "kind": d.kind, "filename": d.filename, "created_at": d.created_at.isoformat()}
                          for d in db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.id))],
            "offers": [_offer(o) for o in db.scalars(select(Offer).where(Offer.user_id == user.id).order_by(Offer.id))],
            "applications": [{**_app(a), "letter_text": a.letter_text, "proof": a.proof, "error": a.error}
                             for a in db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.id))],
            "history": [{"at": e.created_at.isoformat(), "kind": e.kind, "message": e.message, "application_id": e.application_id}
                        for e in db.scalars(select(Event).where(Event.user_id == user.id, Event.kind != "notify_read").order_by(Event.id))]}
    import json
    return Response(json.dumps(data, ensure_ascii=False, indent=1, default=str), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="candipilot-mes-donnees.json"'})


@router.get("/documents")
def list_documents(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """CV de référence, CV adaptés, lettres et preuves d'envoi, avec la candidature liée."""
    from ..models import Application
    link: dict[int, Application] = {}
    for a in db.scalars(select(Application).where(Application.user_id == user.id)):
        for d in (a.tailored_cv_id, a.letter_id, (a.proof or {}).get("screenshot_id")):
            if d:
                link[d] = a
    ref = user.profile.cv_document_id if user.profile else None
    out = []
    for d in db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.id.desc())):
        if d.kind == "cv" and d.id != ref:
            continue                                   # anciens CV remplacés : plus utilisés
        a = link.get(d.id)
        out.append({"id": d.id, "kind": d.kind, "filename": d.filename, "mime": d.mime, "created_at": d.created_at.isoformat(),
                    "size": len(d.content or b""), "application_id": a.id if a else None,
                    "company": a.offer.company if a else "", "title": a.offer.title if a else ""})
    return out


@router.get("/me")
def me(user: User = Depends(current_user)):
    p, pr = user.profile, user.preferences
    seen = user.extension_seen_at
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return {"id": user.id, "email": user.email, "submit_mode": user.submit_mode.value, "daily_limit": user.daily_limit,
            "email_verified": bool(user.email_verified_at), "mail_enabled": mail_enabled(), "lang": i18n.lang_of(user),
            "admin": pipeline.is_admin(user),
            "claude_key": {"set": bool(user.anthropic_key_enc), "hint": user.anthropic_key_hint,
                           "available": userkeys.enabled(), "shared": userkeys.may_use_shared(user)},
            "tracker": {"configured": bool(user.tracker_url)},
            "extension": {"seen_at": seen.isoformat() if seen else None, "version": user.extension_version or "",
                          "connected": bool(seen and (datetime.now(timezone.utc) - seen).total_seconds() < 330)},
            "paused": user.paused, "notify_email": user.notify_email, "telegram_chat_id": user.telegram_chat_id,
            "profile": {"first_name": p.first_name, "last_name": p.last_name, "contact_email": p.contact_email or user.email,
                        "phone": p.phone, "city": p.city,
                        "linkedin_url": p.linkedin_url, "availability": p.availability, "answers": p.answers or {},
                        "has_cv": bool(p.cv_text), "letter_template": p.letter_template},
            "preferences": {"jobs": pr.jobs, "locations": pr.locations, "contracts": pr.contracts,
                            "exclusions": pr.exclusions, "min_score": pr.min_score, "start_date": pr.start_date}}


class ProfileIn(BaseModel):
    first_name: str = ""
    last_name: str = ""
    contact_email: str = ""
    phone: str = ""
    city: str = ""
    linkedin_url: str = ""
    availability: str = ""
    answers: dict[str, str] = {}
    letter_template: str = ""


@router.put("/profile")
def put_profile(body: ProfileIn, user: User = Depends(current_user)):
    if body.contact_email and not EMAIL.match(body.contact_email.strip()):
        raise HTTPException(422, "E-mail de candidature invalide.")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user.profile, k, v.strip() if isinstance(v, str) else {q.strip(): a.strip() for q, a in v.items() if q.strip()})
    return {"ok": True}


@router.post("/profile/cv")
async def upload_cv(file: UploadFile = File(...), db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    data = await file.read()
    try:
        text = documents.pdf_text(data)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if len(text) < 200:
        raise HTTPException(422, "Texte du CV illisible (PDF scanné ?). Exporte ton CV en PDF texte.")
    doc = Document(user_id=user.id, kind="cv", filename=(file.filename or "CV.pdf")[:250], content=data)
    db.add(doc)
    db.flush()
    p = user.profile
    p.cv_document_id, p.cv_text = doc.id, text
    # Coordonnées reprises du CV pour les champs encore vides : le candidat les vérifie à l'étape suivante.
    found = documents.extract_contact(text)
    filled = {k: v for k, v in found.items() if not getattr(p, k, "")}
    for k, v in filled.items():
        setattr(p, k, v[:300])
    return {"document_id": doc.id, "characters": len(text), "filled_from_cv": filled}


class PrefsIn(BaseModel):
    jobs: list[str] = []
    locations: list[str] = []
    contracts: list[str] = []
    exclusions: list[str] = []
    min_score: int = Field(70, ge=0, le=100)
    start_date: str = ""


@router.put("/preferences")
def put_prefs(body: PrefsIn, user: User = Depends(current_user)):
    clean = lambda xs: [x.strip() for x in xs if x.strip()][:30]   # noqa: E731
    p = user.preferences
    p.jobs, p.locations, p.contracts, p.exclusions = clean(body.jobs), clean(body.locations), [c.lower() for c in clean(body.contracts)], clean(body.exclusions)
    p.min_score, p.start_date = body.min_score, body.start_date
    return {"ok": True}


class SettingsIn(BaseModel):
    submit_mode: SubmitMode | None = None
    daily_limit: int | None = Field(None, ge=1, le=60)
    paused: bool | None = None
    notify_email: bool | None = None
    telegram_chat_id: str | None = None
    lang: str | None = None


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    if body.lang is not None and body.lang not in i18n.LANGS:
        raise HTTPException(422, "Langue non prise en charge.")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(user, k, v)
    held = pipeline.hold_queued(db, user) if body.submit_mode == SubmitMode.validate else 0
    return {"ok": True, "held": held}


class ClaudeKeyIn(BaseModel):
    key: str = Field(min_length=10, max_length=300)


@router.put("/claude-key")
def put_claude_key(body: ClaudeKeyIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Clé Claude personnelle : vérifiée auprès d'Anthropic (gratuit), puis enregistrée chiffrée. Jamais renvoyée."""
    from ..models import Task
    if not userkeys.enabled():
        raise HTTPException(503, "Fonction pas encore activée sur cette plateforme.")
    reset_limiter.check(f"claude-key:{user.id}")
    key = body.key.strip()
    why = userkeys.check(key)
    if why == "format":
        raise HTTPException(422, "Ce n'est pas une clé Claude : elle commence par « sk-ant- ».")
    if why == "refused":
        raise HTTPException(422, "Anthropic refuse cette clé : vérifie-la dans ta console Anthropic.")
    if why:
        raise HTTPException(503, "Anthropic ne répond pas pour l'instant : réessaie dans un moment.")
    user.anthropic_key_enc, user.anthropic_key_hint = userkeys.encrypt(key), userkeys.hint(key)
    # Ce qui attendait une clé repart tout de suite.
    for t in db.scalars(select(Task).where(Task.user_id == user.id, Task.status == "queued")):
        t.run_after = now()
    pipeline.journal(db, user.id, "account", "Clé Claude personnelle enregistrée")
    return {"ok": True, "hint": user.anthropic_key_hint}


@router.delete("/claude-key")
def delete_claude_key(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    user.anthropic_key_enc, user.anthropic_key_hint = "", ""
    pipeline.journal(db, user.id, "account", "Clé Claude personnelle supprimée")
    return {"ok": True}


@router.get("/sites")
def get_sites(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return sites.registry(db, user.id)


class SiteIn(BaseModel):
    domain: str
    level: SiteLevel


@router.put("/sites")
def put_site(body: SiteIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    dom = sites.domain_of(body.domain if "://" in body.domain else "https://" + body.domain)
    if not dom:
        raise HTTPException(422, "Domaine invalide.")
    rule = db.scalar(select(SiteRule).where(SiteRule.user_id == user.id, SiteRule.domain == dom))
    if rule:
        rule.level = body.level
    else:
        db.add(SiteRule(user_id=user.id, domain=dom, level=body.level))
    return {"domain": dom, "level": body.level.value}


@router.delete("/sites/{domain}")
def delete_site(domain: str, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Retire ta règle : le site revient à son réglage par défaut (ou à l'envoi automatique s'il n'en a pas)."""
    rule = db.scalar(select(SiteRule).where(SiteRule.user_id == user.id, SiteRule.domain == domain.lower()))
    if not rule:
        raise HTTPException(404, "Aucune règle personnelle pour ce site.")
    db.delete(rule)
    db.flush()
    return next((r for r in sites.registry(db, user.id) if r["domain"] == domain.lower()), {"domain": domain.lower(), "level": "auto", "custom": False})


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not doc or doc.user_id != user.id:
        raise HTTPException(404, "Document introuvable.")
    return Response(doc.content, media_type=doc.mime, headers={"Content-Disposition": f'inline; filename="{doc.filename}"'})


class TrackerIn(BaseModel):
    url: str = ""


@router.get("/tracker/script")
def tracker_script(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """Script Apps Script à coller dans la Google Sheet du candidat (avec son secret)."""
    import secrets
    from ..services import tracker
    if not user.tracker_secret:
        user.tracker_secret = secrets.token_urlsafe(24)
    return {"script": tracker.APPS_SCRIPT.replace("__SECRET__", user.tracker_secret), "url": user.tracker_url}


@router.put("/tracker")
def tracker_set(body: TrackerIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    url = body.url.strip()
    if url and not url.startswith("https://script.google.com/"):
        raise HTTPException(422, "Colle l'adresse de l'application web Apps Script (elle commence par https://script.google.com/).")
    user.tracker_url = url
    return {"configured": bool(url)}
