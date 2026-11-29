"""Découverte d'offres par des canaux prévus pour être lus (API officielles et API publiques des ATS).

France Travail et Adzuna ont des API officielles, les ATS (Greenhouse, Lever, Ashby, SmartRecruiters, Workable)
publient leurs offres pour des services tiers, et Welcome to the Jungle publie des sitemaps d'offres. Les sites
carrières sont lus dans le respect de leur robots.txt, fiche par fiche, via le bloc schema.org JobPosting.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx

log = logging.getLogger("candipilot.discovery")
UA = "CandiPilot/2.0 (+https://candipilot.app)"


@dataclass
class JobPosting:
    source: str
    url: str
    title: str
    company: str = ""
    location: str = ""
    contract: str = ""
    remote: bool = False
    description: str = ""
    published_at: str = ""
    ref: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def http() -> httpx.Client:
    """Client HTTP partagé (remplacé dans les tests par un transport simulé)."""
    return httpx.Client(timeout=25, headers={"User-Agent": UA, "Accept": "application/json"}, follow_redirects=True)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(h/f|f/h|m/f|f/m|h-f|\(h/f\)|cdi|cdd|stage|alternance|internship)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def fingerprint(p: JobPosting) -> str:
    """Même entreprise + même intitulé + même ville = même offre, quelle que soit la source."""
    city = norm(p.location).split(" ")[0] if p.location else ""
    key = f"{norm(p.company)}|{norm(p.title)}|{city}"
    return hashlib.sha256(key.encode()).hexdigest()


def html_to_text(h: str) -> str:
    import html as _h
    t = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", _h.unescape(h or ""), flags=re.I)
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", t)).strip()[:8000]


def title_matcher(terms: list[str]):
    """Prédicat « ce titre d'offre correspond-il à un des métiers visés ? ».

    Un terme correspond s'il apparaît tel quel dans le titre normalisé, ou si tous ses mots y figurent.
    Sans terme, tout passe (le tri se fait alors à l'analyse)."""
    phrases = sorted({n for n in (norm(t) for t in terms) if n}, key=len)
    if not phrases:
        return lambda title: True
    token_sets = [set(p.split()) for p in phrases if len(p.split()) > 1]

    def keep(title: str) -> bool:
        t = f" {norm(title)} "
        if any(f" {p} " in t for p in phrases):
            return True
        words = set(t.split())
        return any(ts <= words for ts in token_sets)
    return keep


CATALOG_PATH = Path(__file__).with_name("sources_catalog.json")


def catalog() -> list[dict]:
    try:
        return [s for s in json.loads(CATALOG_PATH.read_text())["sources"] if s.get("platform") in ("greenhouse", "lever", "ashby", "smartrecruiters", "workable")]
    except (OSError, ValueError, KeyError):
        return []


def search_all(prefs: dict, settings, sources: list[dict] | None = None,
               terms: list[str] | None = None, known_urls: set[str] | None = None) -> tuple[list[JobPosting], list[str]]:
    """Toutes les sources actives. Renvoie (offres dédoublonnées, erreurs lisibles). Une source en panne n'arrête pas les autres.

    Les sites carrières publient toutes leurs offres : on ne garde, source par source, que celles dont le titre
    correspond aux métiers visés (`terms`), pour rester léger en mémoire et ne pas faire analyser l'inutile."""
    from . import adzuna, ats, careers, france_travail, wttj

    out: list[JobPosting] = []
    errors: list[str] = []
    runs = []
    if settings.france_travail_client_id and settings.france_travail_client_secret:
        runs.append(("France Travail", lambda c: france_travail.search(c, prefs, settings)))
    if settings.adzuna_app_id and settings.adzuna_app_key:
        runs.append(("Adzuna", lambda c: adzuna.search(c, prefs, settings)))
    srcs = sources if sources is not None else (catalog() if settings.catalog_sources else [])
    keep = title_matcher(terms if terms is not None else (prefs.get("jobs") or []))
    # Ordre = priorité : chaque recherche n'ajoute qu'un nombre limité d'offres nouvelles. Sites carrières et
    # Welcome to the Jungle (surtout des postes en France) passent avant le catalogue d'ATS (beaucoup de postes à l'étranger).
    if getattr(settings, "careers_sites", False) and sources is None:
        queries = [j for j in (prefs.get("jobs") or []) if j.strip()]
        for key in careers.SITES:
            runs.append((f"site:{key}", lambda c, key=key: careers.fetch(c, key, queries, keep)))
    if getattr(settings, "wttj", False) and sources is None:
        runs.append(("Welcome to the Jungle", lambda c: wttj.search(c, prefs, keep, known_urls)))
    for s in srcs:
        runs.append((f"{s['platform']}:{s['token']}", lambda c, s=s: ats.fetch(c, s["platform"], s["token"], s.get("company", ""), keep)))
    with http() as client:
        for name, fn in runs:
            try:
                got = fn(client)
                out.extend(got)
                if got:
                    log.info("source %s : %d offre(s) pertinente(s)", name, len(got))
            except Exception as e:  # noqa: BLE001 — une source en panne est journalisée, pas bloquante
                log.warning("source %s : %s", name, e)
                errors.append(f"{name} : {type(e).__name__}")
    seen, uniq = set(), []
    for p in out:
        fp = fingerprint(p)
        if fp in seen or not p.url or not p.title:
            continue
        seen.add(fp)
        uniq.append(p)
    return uniq, errors
