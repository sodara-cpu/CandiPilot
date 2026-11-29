"""Registre des sites : niveau d'automatisation autorisé par domaine.

- auto      : l'agent remplit et envoie (formulaires d'ATS publics et sites carrières d'entreprise).
- prefill   : l'agent remplit, l'utilisateur clique lui-même « Envoyer » (sites dont les conditions
              d'utilisation interdisent les robots, ou pas encore vérifiées).
- forbidden : l'agent n'agit pas.

Ces niveaux par défaut sont prudents ; ce ne sont PAS des vérifications juridiques. Chaque utilisateur
peut les surcharger domaine par domaine (table site_rules).
"""
from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import SiteLevel, SiteRule

DEFAULTS: list[tuple[str, SiteLevel]] = [
    # ATS publics : formulaires de l'employeur, généralement sans compte.
    ("greenhouse.io", SiteLevel.auto), ("lever.co", SiteLevel.auto), ("ashbyhq.com", SiteLevel.auto),
    ("smartrecruiters.com", SiteLevel.auto), ("workable.com", SiteLevel.auto), ("recruitee.com", SiteLevel.auto),
    ("teamtailor.com", SiteLevel.auto), ("breezy.hr", SiteLevel.auto), ("jobs.personio.de", SiteLevel.auto),
    ("personio.com", SiteLevel.auto), ("bamboohr.com", SiteLevel.auto),
    # Plateformes dont les conditions interdisent ou encadrent l'automatisation : pré-remplissage seulement.
    ("linkedin.com", SiteLevel.prefill), ("indeed.com", SiteLevel.prefill), ("indeed.fr", SiteLevel.prefill),
    ("myworkdayjobs.com", SiteLevel.prefill), ("workday.com", SiteLevel.prefill), ("jobteaser.com", SiteLevel.prefill),
    ("welcometothejungle.com", SiteLevel.prefill), ("hellowork.com", SiteLevel.prefill), ("apec.fr", SiteLevel.prefill),
    ("taleo.net", SiteLevel.prefill), ("successfactors.com", SiteLevel.prefill), ("successfactors.eu", SiteLevel.prefill),
    ("glassdoor.com", SiteLevel.prefill), ("glassdoor.fr", SiteLevel.prefill), ("monster.fr", SiteLevel.prefill),
    ("francetravail.fr", SiteLevel.prefill),
]
UNKNOWN_DEFAULT = SiteLevel.auto   # site carrières d'une entreprise


def domain_of(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _matches(host: str, dom: str) -> bool:
    return host == dom or host.endswith("." + dom)


def level_for(db: Session | None, user_id: int | None, url: str) -> SiteLevel:
    host = domain_of(url)
    if not host:
        return SiteLevel.forbidden
    if db is not None and user_id is not None:
        rules = db.scalars(select(SiteRule).where(SiteRule.user_id == user_id)).all()
        for r in sorted(rules, key=lambda r: -len(r.domain)):
            if _matches(host, r.domain):
                return r.level
    for dom, lvl in sorted(DEFAULTS, key=lambda d: -len(d[0])):
        if _matches(host, dom):
            return lvl
    return UNKNOWN_DEFAULT


def registry(db: Session, user_id: int) -> list[dict]:
    custom = {r.domain: r.level for r in db.scalars(select(SiteRule).where(SiteRule.user_id == user_id))}
    out = []
    for d, l in DEFAULTS:
        is_custom = d in custom
        out.append({"domain": d, "level": custom.pop(d, l).value, "custom": is_custom, "default": l.value})
    out += [{"domain": d, "level": l.value, "custom": True, "default": ""} for d, l in custom.items()]
    return out
