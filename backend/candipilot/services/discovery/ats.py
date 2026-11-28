"""API publiques des ATS (offres publiées par les employeurs pour être diffusées)."""
from __future__ import annotations

import re

import httpx

from . import JobPosting, html_to_text

API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{t}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{t}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{t}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{t}/postings?limit=100",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{t}",
}
PATTERNS = [
    ("greenhouse", r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)"),
    ("lever", r"jobs(?:\.eu)?\.lever\.co/([\w.-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([\w.%-]+)"),
    ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)"),
    ("workable", r"apply\.workable\.com/([\w-]+)"),
]


def detect(url: str) -> tuple[str, str] | None:
    """(plateforme, identifiant) d'une adresse de page carrières, pour ajouter une entreprise suivie."""
    for platform, pat in PATTERNS:
        m = re.search(pat, url or "", re.I)
        if m:
            return platform, m.group(1).strip("/")
    return None


def fetch(c: httpx.Client, platform: str, token: str, company: str = "") -> list[JobPosting]:
    r = c.get(API[platform].format(t=token))
    r.raise_for_status()
    data = r.json()
    co = company or token
    out: list[JobPosting] = []
    if platform == "greenhouse":
        for j in data.get("jobs", []):
            out.append(JobPosting("greenhouse", j.get("absolute_url", ""), j.get("title", ""), co,
                                  (j.get("location") or {}).get("name", ""), description=html_to_text(j.get("content", "")),
                                  published_at=j.get("updated_at", ""), ref=str(j.get("id", ""))))
    elif platform == "lever":
        for j in data if isinstance(data, list) else []:
            cat = j.get("categories") or {}
            out.append(JobPosting("lever", j.get("hostedUrl", ""), j.get("text", ""), co, cat.get("location", ""),
                                  cat.get("commitment", ""), j.get("workplaceType") == "remote",
                                  (j.get("descriptionPlain") or "")[:8000], str(j.get("createdAt", "")), j.get("id", "")))
    elif platform == "ashby":
        for j in data.get("jobs", []):
            out.append(JobPosting("ashby", j.get("jobUrl", ""), j.get("title", ""), co, j.get("location", ""),
                                  j.get("employmentType", ""), bool(j.get("isRemote")),
                                  (j.get("descriptionPlain") or "")[:8000], j.get("publishedAt", ""), j.get("id", "")))
    elif platform == "smartrecruiters":
        for j in data.get("content", []):
            loc = j.get("location") or {}
            out.append(JobPosting("smartrecruiters", f"https://jobs.smartrecruiters.com/{token}/{j.get('id')}", j.get("name", ""),
                                  (j.get("company") or {}).get("name") or co,
                                  ", ".join(x for x in (loc.get("city"), (loc.get("country") or "").upper()) if x),
                                  (j.get("typeOfEmployment") or {}).get("label", ""), bool(loc.get("remote")),
                                  published_at=j.get("releasedDate", ""), ref=j.get("id", "")))
    elif platform == "workable":
        for j in data.get("jobs", []):
            out.append(JobPosting("workable", j.get("url") or j.get("application_url") or "", j.get("title", ""),
                                  data.get("name") or co, ", ".join(x for x in (j.get("city"), j.get("country")) if x),
                                  j.get("employment_type", ""), bool(j.get("telecommuting")),
                                  published_at=j.get("published_on", ""), ref=j.get("shortcode", "")))
    return [p for p in out if p.url and p.title]
