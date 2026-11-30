"""Configuration de CandiPilot v2, lue dans les variables d'environnement (préfixe CANDIPILOT_ sauf clés tierces)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Base de données : PostgreSQL en production, SQLite en local et en test.
    database_url: str = Field("sqlite:///./candipilot.db", alias="DATABASE_URL")
    public_url: str = Field("http://127.0.0.1:8000", alias="CANDIPILOT_PUBLIC_URL")
    secure_cookie: bool = Field(False, alias="CANDIPILOT_SECURE_COOKIE")

    # Claude : le cerveau. Sans clé (ou avec CANDIPILOT_FAKE_LLM=1), un cerveau simulé déterministe est utilisé.
    anthropic_api_key: str = Field("", alias="ANTHROPIC_API_KEY")
    fake_llm: bool = Field(False, alias="CANDIPILOT_FAKE_LLM")
    # Sonnet partout : la qualité de la notation et du dépôt prime. Haiku reste possible par variable
    # d'environnement pour qui veut réduire le coût (il note par paliers et trouve de faux écarts).
    model_fast: str = Field("claude-sonnet-5-5", alias="CANDIPILOT_MODEL_FAST")    # analyse des offres
    model_smart: str = Field("claude-sonnet-5-5", alias="CANDIPILOT_MODEL_SMART")  # CV, lettre, agent en secours
    model_agent: str = Field("claude-sonnet-5-5", alias="CANDIPILOT_MODEL_AGENT")  # agent texte : premier essai
    prices: str = Field("", alias="CANDIPILOT_PRICES")
    # Clés Claude personnelles : chiffrées avec ce secret (sans lui, la fonction est désactivée).
    secret_key: str = Field("", alias="CANDIPILOT_SECRET_KEY")
    # Qui peut utiliser la clé de la plateforme (ANTHROPIC_API_KEY) : « admins » (exploitants seulement ; les autres
    # comptes ajoutent leur propre clé) ou « all » (tout le monde). Sans exploitant déclaré : tout le monde.
    shared_key: str = Field("admins", alias="CANDIPILOT_SHARED_KEY")   # surcharge des tarifs, ex. « haiku=0.10/0.50,sonnet=2/10 »

    # Sources d'offres (API officielles).
    france_travail_client_id: str = Field("", alias="FRANCE_TRAVAIL_CLIENT_ID")
    france_travail_client_secret: str = Field("", alias="FRANCE_TRAVAIL_CLIENT_SECRET")
    adzuna_app_id: str = Field("", alias="ADZUNA_APP_ID")
    adzuna_app_key: str = Field("", alias="ADZUNA_APP_KEY")
    # Lire les portails ATS du catalogue d'entreprises (désactivé en test : pas de réseau).
    catalog_sources: bool = Field(True, alias="CANDIPILOT_CATALOG_SOURCES")
    # auto : règles des ATS connus, puis Claude Haiku en mode texte, puis Sonnet, puis mode écran si besoin (le moins cher).
    # screen : toujours le mode écran (captures, Sonnet). text : mode texte sans passage au mode écran.
    agent_mode: str = Field("auto", alias="CANDIPILOT_AGENT_MODE")
    # Domaines supplémentaires traités par les règles des ATS (ex. page carrières qui reprend un formulaire Lever).
    rules_hosts: str = Field("", alias="CANDIPILOT_RULES_HOSTS")
    model_screen: str = Field("claude-sonnet-5-5", alias="CANDIPILOT_MODEL_SCREEN")
    model_screen_fallback: str = Field("claude-opus-5-5", alias="CANDIPILOT_MODEL_SCREEN_FALLBACK")
    careers_sites: bool = Field(True, alias="CANDIPILOT_CAREERS_SITES")   # sites carrières des banques
    wttj: bool = Field(True, alias="CANDIPILOT_WTTJ")                     # Welcome to the Jungle (sitemaps)

    # Notifications.
    brevo_api_key: str = Field("", alias="CANDIPILOT_BREVO_API_KEY")
    mail_from: str = Field("CandiPilot <no-reply@candipilot.app>", alias="CANDIPILOT_MAIL_FROM")
    admin_emails: str = Field("", alias="CANDIPILOT_ADMIN_EMAILS")   # exploitants : voient les causes techniques, reçoivent les alertes
    telegram_bot_token: str = Field("", alias="CANDIPILOT_TELEGRAM_BOT_TOKEN")
    n8n_webhook_url: str = Field("", alias="CANDIPILOT_N8N_WEBHOOK_URL")
    # Mode « relève » : n8n (par exemple sur le Mac, non joignable depuis Internet) vient chercher les
    # notifications en attente toutes les quelques minutes (GET /api/hooks/notifications). Pas de webhook à exposer.
    n8n_pull: bool = Field(False, alias="CANDIPILOT_N8N_PULL")
    hooks_secret: str = Field("", alias="CANDIPILOT_HOOKS_SECRET")   # secret partagé avec n8n

    # Garde-fous de l'agent.
    agent_max_steps: int = Field(25, alias="CANDIPILOT_AGENT_MAX_STEPS")
    default_daily_limit: int = Field(15, alias="CANDIPILOT_DAILY_LIMIT")
    llm_daily_matches: int = Field(300, alias="CANDIPILOT_LLM_DAILY_MATCHES")  # plafond d'analyses d'offres par utilisateur
    worker_poll_seconds: float = Field(2.0, alias="CANDIPILOT_WORKER_POLL")
    discovery_every_hours: float = Field(6.0, alias="CANDIPILOT_DISCOVERY_EVERY_HOURS")
    # Planification interne de la découverte. À désactiver si le workflow n8n « découverte » appelle /api/hooks/discover-all.
    internal_scheduler: bool = Field(True, alias="CANDIPILOT_INTERNAL_SCHEDULER")

    @property
    def use_fake_llm(self) -> bool:
        return self.fake_llm or not self.anthropic_api_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
