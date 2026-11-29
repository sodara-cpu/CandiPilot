"""Suivi personnel du candidat dans sa propre Google Sheet.

Le candidat colle dans sa feuille un petit script Google Apps Script (fourni dans Réglages) et le publie comme
application web ; CandiPilot lui envoie une ligne par candidature confirmée. Si l'offre est déjà dans la feuille
(même lien, ou même entreprise et intitulé), seul le statut change. Rien n'est lu dans la feuille par CandiPilot.
"""
from __future__ import annotations

import logging
import re

import httpx
from sqlalchemy.orm import Session

from ..models import Application, User, now
from . import pipeline, queue

log = logging.getLogger("candipilot.tracker")


def record(db: Session, user: User, app: Application) -> None:
    if user.tracker_url:
        queue.enqueue(db, "tracker", {"application_id": app.id}, user.id, dedupe_key=f"tracker:{app.id}")


def row(app: Application) -> dict:
    o, r = app.offer, (app.offer.score_reasons or {})
    day = (app.submitted_at or now()).date().isoformat()
    return {"date_ajout": o.created_at.date().isoformat() if o.created_at else day,
            "categorie": _category(o.contract, o.title), "entreprise": o.company, "intitule": o.title, "lieu": o.location,
            "debut": "", "deadline": "", "lien": o.url,
            "pourquoi": "; ".join((r.get("reasons") or [])[:2])[:300], "statut": f"Postulé le {day}"}


def _category(contract: str, title: str) -> str:
    """Même vocabulaire que la feuille du candidat (Summer Internship, Stage, Graduate…)."""
    t = f"{contract} {title}".lower()
    if "summer" in t:
        return "Summer Internship"
    if any(w in t for w in ("stage", "intern", "stagiaire")):
        return "Stage"
    if any(w in t for w in ("alternance", "apprenti")):
        return "Alternance"
    if "graduate" in t or re.search(r"\bv\.?i\.?e\b", t):
        return "Graduate"
    return contract or "Offre"


def run(db: Session, user: User, app: Application) -> None:
    """Tâche du worker : envoie la ligne au script de la feuille (nouvel essai automatique en cas d'erreur)."""
    r = httpx.post(user.tracker_url, json={"secret": user.tracker_secret, "row": row(app)}, timeout=20, follow_redirects=True)
    r.raise_for_status()
    pipeline.journal(db, user.id, "tracker", "Ligne ajoutée ou mise à jour dans ta Google Sheet", app.id)


APPS_SCRIPT = r"""// CandiPilot : à coller dans Extensions > Apps Script de ta Google Sheet, puis Déployer > Application web
// (Exécuter en tant que : moi ; Accès : tout le monde). Colle l'URL obtenue dans CandiPilot.
const SECRET = "__SECRET__";
const COLS = ["date_ajout","categorie","entreprise","intitule","lieu","debut","deadline","lien","pourquoi","statut"]; // A à J

function doPost(e) {
  const body = JSON.parse(e.postData.contents);
  if (body.secret !== SECRET) return ContentService.createTextOutput("refusé");
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  const r = body.row, values = sheet.getDataRange().getValues();
  for (let i = 1; i < values.length; i++) {
    const v = values[i];
    const same = (r.lien && v[7] === r.lien) ||
      (String(v[2]).toLowerCase() === String(r.entreprise).toLowerCase() && String(v[3]).toLowerCase() === String(r.intitule).toLowerCase());
    if (same) { sheet.getRange(i + 1, 10).setValue(r.statut); return ContentService.createTextOutput("mis à jour"); }
  }
  sheet.appendRow(COLS.map((k) => r[k] || ""));
  return ContentService.createTextOutput("ajouté");
}
"""
