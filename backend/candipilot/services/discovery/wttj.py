"""Welcome to the Jungle : toutes les offres publiées sur la plateforme, y compris celles des grands groupes
(Société Générale, BNP Paribas, Crédit Agricole CIB, Natixis...).

Le serveur lit seulement les sitemaps d'offres (publiés pour les moteurs de recherche, autorisés par robots.txt).
L'adresse de chaque offre contient son intitulé, son entreprise et sa ville : le tri par métier se fait dessus.
Le site refuse les fiches aux serveurs (403) : c'est l'extension, dans le navigateur de l'utilisateur, qui lit
ensuite chaque fiche retenue (bloc schema.org « JobPosting ») et l'envoie à l'analyse (voir agent.read_job).
"""
from __future__ import annotations

import gzip
import logging
import re
from datetime import datetime, timedelta, timezone

import httpx

from . import JobPosting, html_to_text
from .careers import HTML, _place

log = logging.getLogger("candipilot.discovery.wttj")
BASE = "https://www.welcometothejungle.com"
INDEX = f"{BASE}/sitemaps/index.xml.gz"
MAX_DETAILS = 50     # fiches lues au plus par recherche (les plus récentes d'abord)
PER_COMPANY = 3      # au plus par entreprise et par recherche, pour varier les employeurs
MAX_AGE_DAYS = 45    # offres modifiées depuis plus longtemps : ignorées
_LOC = re.compile(r"<loc>(https://www\.welcometothejungle\.com/(fr|en)/companies/([^/<]+)/jobs/([^<]+))</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?")


def _text(r: httpx.Response) -> str:
    b = r.content
    return gzip.decompress(b).decode("utf-8", "replace") if b[:2] == b"\x1f\x8b" else r.text


def _date(s: str) -> datetime | None:
    try:
        d = datetime.fromisoformat((s or "").replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def slug_title(slug: str) -> tuple[str, str]:
    """« fp-a-analyst-h-f_lyon_AGIC_x1 » → (« fp a analyst h f », « lyon »)."""
    parts = slug.split("_")
    return parts[0].replace("-", " "), (parts[1].replace("-", " ") if len(parts) > 1 else "")


def candidates(c: httpx.Client, keep, langs: tuple[str, ...] = ("fr",), now: datetime | None = None) -> list[tuple[datetime, str, str, str]]:
    """(date, url, intitulé tiré de l'adresse, entreprise) des offres récentes dont l'intitulé correspond, plus récentes d'abord."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    idx = c.get(INDEX, headers=HTML)
    idx.raise_for_status()
    maps = [u for u in re.findall(r"<loc>([^<]+)</loc>", _text(idx)) if "/job-listings." in u]
    if not maps:
        raise RuntimeError("sitemaps d'offres introuvables")
    seen: dict[str, tuple[datetime, str, str, str]] = {}
    for m in maps:
        r = c.get(m, headers=HTML)
        if r.status_code != 200:
            log.warning("sitemap %s : HTTP %s", m, r.status_code)
            continue
        for url, lang, company, slug, lastmod in _LOC.findall(_text(r)):
            if lang not in langs:
                continue
            d = _date(lastmod)
            if d is None or d < cutoff:
                continue
            title, _city = slug_title(slug)
            if not keep(title):
                continue
            key = f"{company}/{slug}"
            if key not in seen or (lang == "fr" and "/en/" in seen[key][1]):
                seen[key] = (d, url, title, company)
        del r
    return sorted(seen.values(), key=lambda x: x[0], reverse=True)


def pick(cands: list[tuple[datetime, str, str, str]], skip: set[str]) -> list[tuple[datetime, str, str, str]]:
    """Offres à lire cette fois : pas déjà connues, PER_COMPANY au plus par entreprise, MAX_DETAILS au total."""
    per: dict[str, int] = {}
    out = []
    for cand in cands:
        if cand[1] in skip or per.get(cand[3], 0) >= PER_COMPANY:
            continue
        per[cand[3]] = per.get(cand[3], 0) + 1
        out.append(cand)
        if len(out) >= MAX_DETAILS:
            break
    return out


def _pretty(slug_part: str) -> str:
    t = re.sub(r"\s+", " ", slug_part.replace("-", " ")).strip()
    return t[:1].upper() + t[1:]


def search(c: httpx.Client, prefs: dict, keep, skip: set[str] | None = None) -> list[JobPosting]:
    """Offres retenues sur leur adresse, sans fiche (description vide) : l'extension la lira.
    `skip` : adresses déjà connues du compte, pour qu'une nouvelle recherche aille plus loin."""
    locs = [l.lower() for l in prefs.get("locations") or []]
    # Les offres en France ont une adresse /fr/ ; les adresses /en/ seules sont surtout des postes à l'étranger.
    langs = ("fr",) if not locs or locs == ["france"] else ("fr", "en")
    out: list[JobPosting] = []
    for d, url, slug_t, company in pick(candidates(c, keep, langs), skip or set()):
        slug = url.rsplit("/", 1)[-1]
        _t, city = slug_title(slug)
        out.append(JobPosting("wttj", url, _pretty(slug_t), _pretty(company), _pretty(city),
                              published_at=d.date().isoformat(), extra={"read_in_browser": True}))
    return out


def from_page(ld: dict) -> dict:
    """Champs d'une offre tirés du bloc JobPosting de sa fiche (lu par l'extension)."""
    org = ld.get("hiringOrganization") or {}
    emp = ld.get("employmentType") or ""
    return {"title": (ld.get("title") or "").strip()[:300],
            "company": ((org.get("name") if isinstance(org, dict) else "") or "")[:200],
            "location": _place(ld)[:200],
            "contract": (", ".join(emp) if isinstance(emp, list) else str(emp))[:60],
            "remote": str(ld.get("jobLocationType") or "").upper() == "TELECOMMUTE",
            "description": html_to_text(ld.get("description") or "")[:6000],
            "published_at": str(ld.get("datePosted") or "")[:40],
            "valid_through": str(ld.get("validThrough") or "")}
