"""Modèle de données de CandiPilot v2.

Une candidature suit une machine à états unique (Application.status). Chaque changement est tracé dans
Event (journal d'audit). Les tâches de fond passent par Task (file en base, exécutée par un worker séparé).
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, LargeBinary, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


class SubmitMode(str, enum.Enum):
    auto = "auto"            # le système envoie seul sur les sites autorisés
    validate = "validate"    # le système prépare tout, l'utilisateur valide chaque envoi d'un clic


class SiteLevel(str, enum.Enum):
    auto = "auto"            # l'agent peut remplir et envoyer
    prefill = "prefill"      # l'agent remplit, l'utilisateur clique « Envoyer »
    forbidden = "forbidden"  # l'agent n'agit pas sur ce site


class AppStatus(str, enum.Enum):
    matched = "matched"              # offre analysée, au-dessus du seuil
    preparing = "preparing"          # CV et lettre en cours d'adaptation
    awaiting_validation = "awaiting_validation"  # mode « validate » : attend le clic de l'utilisateur
    queued = "queued"                # prête, attend que les « mains » (extension) la prennent
    applying = "applying"            # l'agent remplit le formulaire
    needs_user = "needs_user"        # connexion, CAPTCHA ou question sans réponse : notification envoyée
    prefilled = "prefilled"          # site « prefill » : formulaire rempli, l'utilisateur clique « Envoyer »
    submitted = "submitted"          # envoyée, avec preuve
    uncertain = "uncertain"          # envoi probable mais sans preuve claire
    failed = "failed"
    skipped = "skipped"              # ignorée par l'utilisateur ou site interdit


TERMINAL = {AppStatus.submitted, AppStatus.failed, AppStatus.skipped}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    submit_mode: Mapped[SubmitMode] = mapped_column(Enum(SubmitMode, native_enum=False), default=SubmitMode.auto)
    daily_limit: Mapped[int] = mapped_column(Integer, default=15)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True)
    telegram_chat_id: Mapped[str] = mapped_column(String(64), default="")
    paused: Mapped[bool] = mapped_column(Boolean, default=False)   # interrupteur général de l'automatisation
    extension_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # dernier passage
    extension_version: Mapped[str] = mapped_column(String(20), default="")
    tracker_url: Mapped[str] = mapped_column(String(500), default="")      # Google Sheet (Apps Script) du candidat
    tracker_secret: Mapped[str] = mapped_column(String(64), default="")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lang: Mapped[str] = mapped_column(String(5), default="fr")          # langue de l'interface et des e-mails
    anthropic_key_enc: Mapped[str] = mapped_column(Text, default="")      # clé Claude personnelle, chiffrée (Fernet)
    anthropic_key_hint: Mapped[str] = mapped_column(String(16), default="")  # 4 derniers caractères, pour l'affichage

    profile: Mapped["Profile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    preferences: Mapped["Preferences"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="web")   # web | extension
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Profile(Base):
    __tablename__ = "profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100), default="")
    last_name: Mapped[str] = mapped_column(String(100), default="")
    # E-mail saisi dans les formulaires et sur les pages de connexion des sites (peut différer de l'e-mail du compte).
    contact_email: Mapped[str] = mapped_column(String(320), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    linkedin_url: Mapped[str] = mapped_column(String(300), default="")
    availability: Mapped[str] = mapped_column(String(120), default="")
    # Réponses préparées aux questions fréquentes (« prétentions salariales », « permis de travail », …).
    # Les réponses données par l'utilisateur pendant une candidature y sont ajoutées pour être réutilisées.
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    cv_text: Mapped[str] = mapped_column(Text, default="")        # texte extrait du CV de référence
    cv_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    letter_template: Mapped[str] = mapped_column(Text, default="")  # lettre de référence (ton, structure)

    user: Mapped[User] = relationship(back_populates="profile")


class Preferences(Base):
    __tablename__ = "preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    jobs: Mapped[list] = mapped_column(JSON, default=list)          # métiers ciblés
    locations: Mapped[list] = mapped_column(JSON, default=list)     # villes, régions, « France », « Télétravail »
    contracts: Mapped[list] = mapped_column(JSON, default=list)     # cdi, cdd, stage, alternance, freelance
    exclusions: Mapped[list] = mapped_column(JSON, default=list)    # entreprises ou mots à éviter
    min_score: Mapped[int] = mapped_column(Integer, default=70)
    start_date: Mapped[str] = mapped_column(String(40), default="")

    user: Mapped[User] = relationship(back_populates="preferences")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))        # cv | letter | tailored_cv | proof
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(100), default="application/pdf")
    content: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Offer(Base):
    __tablename__ = "offers"
    __table_args__ = (UniqueConstraint("user_id", "fingerprint", name="uq_offer_user_fp"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(40))       # france_travail | adzuna | greenhouse | lever | manual | …
    ref: Mapped[str] = mapped_column(String(200), default="")
    url: Mapped[str] = mapped_column(String(2000))
    title: Mapped[str] = mapped_column(String(300))
    company: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    contract: Mapped[str] = mapped_column(String(60), default="")
    remote: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[str] = mapped_column(String(40), default="")
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)   # dédoublonnage entre sources
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_reasons: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("offers.id", ondelete="CASCADE"), unique=True)  # une seule par offre
    status: Mapped[AppStatus] = mapped_column(Enum(AppStatus, native_enum=False), default=AppStatus.matched, index=True)
    tailored_cv_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    letter_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    letter_text: Mapped[str] = mapped_column(Text, default="")
    cv_warnings: Mapped[list] = mapped_column(JSON, default=list)   # éléments écartés car absents du CV d'origine
    site_level: Mapped[str] = mapped_column(String(16), default="")
    needs_user_reason: Mapped[str] = mapped_column(String(40), default="")  # login | captcha | question | review
    needs_user_detail: Mapped[str] = mapped_column(Text, default="")
    agent_steps: Mapped[int] = mapped_column(Integer, default=0)
    agent_memory: Mapped[list] = mapped_column(JSON, default=list)   # résumé des étapes précédentes pour Claude
    agent_session: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # mode écran : conversation Claude en cours
    proof: Mapped[dict] = mapped_column(JSON, default=dict)          # url, texte de confirmation, capture
    error: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)

    offer: Mapped[Offer] = relationship()


class Event(Base):
    """Journal d'audit : chaque décision du système et chaque action de l'agent."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LlmUsage(Base):
    """Consommation de Claude : une ligne par appel facturé (jetons et coût en dollars), rattachée à son objet."""
    __tablename__ = "llm_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True, index=True)
    offer_id: Mapped[int | None] = mapped_column(ForeignKey("offers.id", ondelete="CASCADE"), nullable=True, index=True)
    purpose: Mapped[str] = mapped_column(String(20))      # terms | match | cv | letter | agent | screen | watch
    model: Mapped[str] = mapped_column(String(60), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_write_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Task(Base):
    """File de tâches de fond. Exécutée par `python -m candipilot.worker`, jamais dans le processus web."""
    __tablename__ = "tasks"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_task_dedupe"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(30))           # discover | match | prepare
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)   # queued | running | done | failed
    dedupe_key: Mapped[str | None] = mapped_column(String(120), nullable=True)      # idempotence
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SiteRule(Base):
    """Surcharge, par utilisateur, du niveau d'automatisation d'un domaine (registre des sites)."""
    __tablename__ = "site_rules"
    __table_args__ = (UniqueConstraint("user_id", "domain", name="uq_site_rule"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    domain: Mapped[str] = mapped_column(String(200))
    level: Mapped[SiteLevel] = mapped_column(Enum(SiteLevel, native_enum=False))
