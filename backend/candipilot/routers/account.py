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
from ..models import Document, Preferences, Profile, SiteLevel, SiteRule, SubmitMode, User
from ..security import (COOKIE, current_user, drop_session, hash_password, login_limiter, new_session,
                        verify_password)
from ..services import documents, sites

router = APIRouter(prefix="/api", tags=["compte"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Credentials(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=200)


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=get_settings().secure_cookie,
                    max_age=30 * 24 * 3600, path="/")


@router.post("/auth/signup", status_code=201)
def signup(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    login_limiter.check(request.client.host if request.client else "?")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Adresse e-mail invalide.")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "Un compte existe déjà avec cette adresse.")
    user = User(email=email, password_hash=hash_password(body.password), daily_limit=get_settings().default_daily_limit)
    user.profile, user.preferences = Profile(contact_email=email), Preferences()
    db.add(user)
    db.flush()
    _set_cookie(response, new_session(db, user))
    return {"id": user.id, "email": user.email}


@router.post("/auth/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    login_limiter.check(f"{request.client.host if request.client else '?'}:{body.email.lower()}")
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "E-mail ou mot de passe incorrect.")
    _set_cookie(response, new_session(db, user))
    return {"id": user.id, "email": user.email}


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
    """Jeton à coller dans l'extension (affiché une seule fois)."""
    return {"token": new_session(db, user, kind="extension")}


@router.delete("/me")
def delete_account(response: Response, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    db.delete(user)          # cascade : profil, documents, offres, candidatures, journal
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    p, pr = user.profile, user.preferences
    seen = user.extension_seen_at
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return {"id": user.id, "email": user.email, "submit_mode": user.submit_mode.value, "daily_limit": user.daily_limit,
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


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    from ..services import pipeline
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(user, k, v)
    held = pipeline.hold_queued(db, user) if body.submit_mode == SubmitMode.validate else 0
    return {"ok": True, "held": held}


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
