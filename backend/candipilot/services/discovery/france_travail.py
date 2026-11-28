"""API officielle France Travail « Offres d'emploi v2 » (francetravail.io)."""
from __future__ import annotations

import re
import threading
import time

import httpx

from . import JobPosting

TOKEN_URL = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=%2Fpartenaire"
SEARCH_URL = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
SCOPE = "api_offresdemploiv2 o2dsoffre"
CONTRACTS = {"CDI": "cdi", "CDD": "cdd", "MIS": "interim", "SAI": "saisonnier"}
_token = {"value": "", "until": 0.0}
_lock = threading.Lock()


def _access_token(c: httpx.Client, s) -> str:
    with _lock:
        if _token["value"] and time.time() < _token["until"] - 60:
            return _token["value"]
        r = c.post(TOKEN_URL, data={"grant_type": "client_credentials", "scope": SCOPE,
                                    "client_id": s.france_travail_client_id, "client_secret": s.france_travail_client_secret})
        r.raise_for_status()
        tok = r.json()
        _token.update(value=tok["access_token"], until=time.time() + int(tok.get("expires_in") or 1400))
        return _token["value"]


def search(c: httpx.Client, prefs: dict, s) -> list[JobPosting]:
    words = [w for w in (re.sub(r"[^\w\s-]", " ", m).strip() for m in prefs.get("jobs") or []) if len(w) >= 3][:6]
    seen, out = set(), []
    for w in words:
        r = c.get(SEARCH_URL, params={"motsCles": w, "range": "0-149", "sort": 1},
                  headers={"Authorization": "Bearer " + _access_token(c, s)})
        if r.status_code == 204:
            continue
        r.raise_for_status()
        for o in r.json().get("resultats", []):
            if o.get("id") in seen:
                continue
            seen.add(o.get("id"))
            lieu = o.get("lieuTravail") or {}
            url = (o.get("origineOffre") or {}).get("urlOrigine") or f"https://candidat.francetravail.fr/offres/recherche/detail/{o.get('id')}"
            contract = "alternance" if o.get("alternance") else CONTRACTS.get(o.get("typeContrat") or "", (o.get("typeContratLibelle") or "").lower())
            out.append(JobPosting("france_travail", url, o.get("intitule") or "", (o.get("entreprise") or {}).get("nom") or "",
                                  lieu.get("libelle") or "", contract, description=(o.get("description") or "")[:8000],
                                  published_at=o.get("dateCreation") or "", ref=str(o.get("id") or "")))
        time.sleep(0.3)   # limite de débit de l'API
    return out
