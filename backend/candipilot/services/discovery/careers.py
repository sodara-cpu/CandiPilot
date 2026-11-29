"""Sites carrières des grands employeurs (banques) qui n'utilisent pas d'ATS ouvert.

Lecture polie et limitée : une recherche par métier visé et par site, puis la fiche des seules offres
dont le titre correspond. Les fiches publient un bloc schema.org « JobPosting » (le format prévu pour
la diffusion des offres) : on s'appuie dessus plutôt que sur la mise en page.
"""
from __future__ import annotations

import json
import logging
import re
from html.parser import HTMLParser
from urllib.parse import quote, urljoin

import httpx

from . import JobPosting, html_to_text

log = logging.getLogger("candipilot.discovery.careers")
MAX_DETAILS = 15     # fiches lues au plus par site et par recherche
MAX_QUERIES = 6      # recherches au plus par site
HTML = {"Accept": "text/html,application/xhtml+xml"}

SITES = {
    "bnpparibas": {
        "company": "BNP Paribas", "kind": "html",
        "search": "https://group.bnpparibas/emploi-carriere/toutes-offres-emploi?q={q}",
        "link": r"/emploi-carriere/offre-emploi/[\w-]+$",
    },
    "societegenerale": {
        "company": "Société Générale", "kind": "html",
        "search": "https://careers.societegenerale.com/rechercher?query={q}",
        "link": r"/(?:[a-z]{2}/)?(?:job-offers|offres-d-emploi)/[\w-]+$",
    },
    "bpce": {
        "company": "Groupe BPCE (Natixis, Banque Populaire, Caisse d'Epargne)", "kind": "bpce",
        "search": "https://recrutement.bpce.fr/app/wp-json/bpce/v1/search/jobs",
        "detail": "https://recrutement.bpce.fr/app/wp-json/bpce/v1/posts/?lang=fr&_uid=job-{id}",
        "base": "https://recrutement.bpce.fr",
    },
}


class _Links(HTMLParser):
    """Liens <a href> et leur texte visible."""

    def __init__(self):
        super().__init__()
        self.out: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.out.append((self._href, " ".join(" ".join(self._text).split())))
            self._href = None


def links(html: str, base: str, pattern: str) -> list[tuple[str, str]]:
    p = _Links()
    p.feed(html)
    rx, seen, out = re.compile(pattern), set(), []
    for href, text in p.out:
        url = urljoin(base, href).split("#")[0].split("?")[0]
        if rx.search(url) and url not in seen:
            seen.add(url)
            out.append((url, text))
    return out


def job_ld(html: str) -> dict:
    """Premier bloc JSON-LD de type JobPosting d'une page, ou {}."""
    for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html, re.S | re.I):
        try:
            data = json.loads(raw.strip())
        except ValueError:
            continue
        for d in data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []:
            if isinstance(d, dict) and d.get("@type") == "JobPosting":
                return d
    return {}


def _place(ld: dict) -> str:
    locs = ld.get("jobLocation") or []
    out = []
    for loc in locs if isinstance(locs, list) else [locs]:
        a = (loc or {}).get("address") or {}
        if isinstance(a, dict):
            out.append(", ".join(x for x in (a.get("addressLocality"), a.get("addressCountry") if isinstance(a.get("addressCountry"), str)
                                              else (a.get("addressCountry") or {}).get("name")) if x))
    return "; ".join(x for x in out if x)


def _html_site(c: httpx.Client, key: str, cfg: dict, queries: list[str], keep) -> list[JobPosting]:
    found: dict[str, str] = {}
    for q in queries[:MAX_QUERIES]:
        url = cfg["search"].format(q=quote(q))
        r = c.get(url, headers=HTML)
        r.raise_for_status()
        for link, text in links(r.text, url, cfg["link"]):
            if link not in found and keep(text):
                found[link] = text
    out = []
    for link, text in list(found.items())[:MAX_DETAILS]:
        try:
            d = c.get(link, headers=HTML)
            if d.status_code != 200:
                continue
        except httpx.HTTPError:
            continue
        ld = job_ld(d.text)
        title = (ld.get("title") or "").strip() or text
        if not keep(title):
            continue
        out.append(JobPosting(key, link, title[:300], cfg["company"], _place(ld),
                              str(ld.get("employmentType") or "")[:60], False,
                              html_to_text(ld.get("description") or "") or html_to_text(d.text)[:6000],
                              str(ld.get("datePosted") or "")))
    return out


def _bpce(c: httpx.Client, key: str, cfg: dict, queries: list[str], keep) -> list[JobPosting]:
    items: dict[int, dict] = {}
    for q in queries[:MAX_QUERIES]:
        r = c.post(cfg["search"], json={"lang": "fr", "keyword": q})
        r.raise_for_status()
        for it in ((r.json().get("data") or {}).get("items") or []):
            if it.get("post_id") and keep(it.get("title", "")):
                items.setdefault(it["post_id"], it)
    out = []
    for pid, it in list(items.items())[:MAX_DETAILS]:
        desc = ""
        try:
            d = c.get(cfg["detail"].format(id=pid))
            if d.status_code == 200:
                desc = html_to_text((((d.json().get("content") or {}).get("main") or {}).get("text")) or "")
        except (httpx.HTTPError, ValueError):
            pass
        brand = (it.get("brand") or [""])[0]
        out.append(JobPosting(key, cfg["base"] + ((it.get("link") or {}).get("url") or ""), html_to_text(it.get("title", ""))[:300],
                              brand or cfg["company"], it.get("localisation", ""), (it.get("contract") or [""])[0],
                              description=desc, ref=str(pid)))
    return [p for p in out if p.url.startswith("http") and p.title]


def fetch(c: httpx.Client, key: str, queries: list[str], keep) -> list[JobPosting]:
    cfg = SITES[key]
    return (_bpce if cfg["kind"] == "bpce" else _html_site)(c, key, cfg, queries, keep)
