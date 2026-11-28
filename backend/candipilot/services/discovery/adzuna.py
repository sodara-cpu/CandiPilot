"""Agrégateur Adzuna (API officielle, developer.adzuna.com). Les conditions demandent de citer « via Adzuna »."""
from __future__ import annotations

import re

import httpx

from . import JobPosting

SEARCH_URL = "https://api.adzuna.com/v1/api/jobs/fr/search/1"
CONTRACTS = {"permanent": "cdi", "contract": "cdd"}


def search(c: httpx.Client, prefs: dict, s) -> list[JobPosting]:
    contracts = [x.lower() for x in prefs.get("contracts") or []]
    extra = {"stage": "stage", "alternance": "alternance"}.get(contracts[0], "") if len(contracts) == 1 else ""
    zones = [z for z in prefs.get("locations") or [] if z.lower() not in ("france", "télétravail", "teletravail", "remote")]
    words = [w for w in (re.sub(r"[^\w\s&-]", " ", m).strip() for m in prefs.get("jobs") or []) if len(w) >= 2][:6]
    seen, out = set(), []
    for w in words:
        params = {"app_id": s.adzuna_app_id, "app_key": s.adzuna_app_key, "what": f"{w} {extra}".strip(),
                  "results_per_page": 50, "sort_by": "date"}
        if len(zones) == 1:
            params["where"] = zones[0]
        r = c.get(SEARCH_URL, params=params)
        r.raise_for_status()
        for o in r.json().get("results", []):
            if o.get("id") in seen:
                continue
            seen.add(o.get("id"))
            out.append(JobPosting("adzuna", o.get("redirect_url") or "", re.sub(r"<[^>]+>", "", o.get("title") or ""),
                                  (o.get("company") or {}).get("display_name") or "", (o.get("location") or {}).get("display_name") or "",
                                  CONTRACTS.get(o.get("contract_type") or "", ""),
                                  description=re.sub(r"<[^>]+>", "", o.get("description") or "")[:8000],
                                  published_at=o.get("created") or "", ref=str(o.get("id") or ""), extra={"via": "Adzuna"}))
    return out
