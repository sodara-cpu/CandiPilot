"""Compteur de consommation de Claude : chaque appel facturé est enregistré (jetons, coût), rattaché à son objet.

Usage :
    with usage.track(db, user.id, "match", offer_id=offer.id):
        brain.match(...)

Le cerveau appelle `usage.record(model, msg.usage)` après chaque réponse ; `track` rattache ces relevés à
l'utilisateur, à la candidature ou à l'offre, et les écrit en base à la sortie du bloc (même si le bloc échoue :
un appel qui a répondu est facturé).
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import LlmUsage

# Tarifs Anthropic en dollars par million de jetons (entrée, sortie), relevés le 29/11/2026.
# Remplaçables sans redéployer le code : CANDIPILOT_PRICES="haiku=0.10/0.50,sonnet=2/10,opus=4/20".
PRICES = {"haiku": (0.10, 0.50), "sonnet": (2.0, 10.0), "opus": (4.0, 20.0)}
CACHE_READ, CACHE_WRITE = 0.1, 1.25     # lecture / écriture du cache de prompt, en multiple du tarif d'entrée

_meter: ContextVar[list | None] = ContextVar("candipilot_meter", default=None)


def prices() -> dict[str, tuple[float, float]]:
    out = dict(PRICES)
    for part in (get_settings().prices or "").split(","):
        name, _, val = part.partition("=")
        inp, _, outp = val.partition("/")
        try:
            out[name.strip().lower()] = (float(inp), float(outp))
        except ValueError:
            continue
    return out


def price_of(model: str) -> tuple[float, float]:
    table, m = prices(), (model or "").lower()
    for family, p in table.items():
        if family in m:
            return p
    return table.get("sonnet", PRICES["sonnet"])     # modèle inconnu : tarif prudent


def cost(model: str, inp: int, out: int, cache_read: int = 0, cache_write: int = 0) -> float:
    pi, po = price_of(model)
    return (inp * pi + out * po + cache_read * pi * CACHE_READ + cache_write * pi * CACHE_WRITE) / 1_000_000


def record(model: str, u) -> None:
    """Relevé d'un appel (objet `usage` de la réponse Anthropic, ou dict). Sans `track` actif : ignoré."""
    meter = _meter.get()
    if meter is None or u is None:
        return
    g = (lambda k: int((u.get(k) if isinstance(u, dict) else getattr(u, k, 0)) or 0))
    inp, out = g("input_tokens"), g("output_tokens")
    cr, cw = g("cache_read_input_tokens"), g("cache_creation_input_tokens")
    meter.append({"model": model, "input_tokens": inp, "output_tokens": out, "cache_read_tokens": cr,
                  "cache_write_tokens": cw, "cost_usd": cost(model, inp, out, cr, cw)})


@contextmanager
def track(db: Session, user_id: int | None, purpose: str, application_id: int | None = None, offer_id: int | None = None):
    token = _meter.set([])     # un bloc imbriqué compte ses propres appels, le bloc englobant ne les voit pas
    try:
        yield
    finally:
        rows = _meter.get() or []
        _meter.reset(token)
        for r in rows:
            db.add(LlmUsage(user_id=user_id, application_id=application_id, offer_id=offer_id, purpose=purpose, **r))


PURPOSE_LABELS = {"match": "Analyse de l'offre", "cv": "CV adapté", "letter": "Lettre", "agent": "Dépôt (texte)",
                  "screen": "Dépôt (écran)", "watch": "Lecture de la confirmation", "terms": "Mots-clés de recherche"}


def for_application(db: Session, app) -> dict:
    """Coût réel d'une candidature : analyse de son offre, préparation des documents et dépôt."""
    rows = db.execute(select(LlmUsage.purpose, LlmUsage.model, func.count(LlmUsage.id), func.sum(LlmUsage.input_tokens),
                             func.sum(LlmUsage.output_tokens), func.sum(LlmUsage.cost_usd))
                      .where((LlmUsage.application_id == app.id) | (LlmUsage.offer_id == app.offer_id))
                      .group_by(LlmUsage.purpose, LlmUsage.model)).all()
    lines = [{"purpose": p, "label": PURPOSE_LABELS.get(p, p), "model": m, "calls": int(n or 0), "input_tokens": int(i or 0),
              "output_tokens": int(o or 0), "cost_usd": round(float(c or 0), 6)} for p, m, n, i, o, c in rows]
    order = list(PURPOSE_LABELS)
    lines.sort(key=lambda x: (order.index(x["purpose"]) if x["purpose"] in order else 99, x["model"]))
    return {"total_usd": round(sum(x["cost_usd"] for x in lines), 6), "lines": lines,
            "path": (app.proof or {}).get("agent_path", [])}


def summary(db: Session, user_id: int | None = None, days: int = 30) -> dict:
    """Consommation sur la période : total, par usage, par modèle, et coût moyen d'une candidature envoyée."""
    from datetime import timedelta

    from ..models import AppStatus, Application, now
    since = now() - timedelta(days=days)
    q = select(LlmUsage.purpose, LlmUsage.model, func.count(LlmUsage.id), func.sum(LlmUsage.cost_usd)).where(LlmUsage.created_at >= since)
    if user_id is not None:
        q = q.where(LlmUsage.user_id == user_id)
    rows = db.execute(q.group_by(LlmUsage.purpose, LlmUsage.model)).all()
    total = sum(float(c or 0) for *_, c in rows)
    by_purpose: dict[str, float] = {}
    by_model: dict[str, float] = {}
    for p, m, _, c in rows:
        by_purpose[p] = by_purpose.get(p, 0) + float(c or 0)
        by_model[m] = by_model.get(m, 0) + float(c or 0)
    sq = select(Application).where(Application.status == AppStatus.submitted, Application.submitted_at >= since)
    if user_id is not None:
        sq = sq.where(Application.user_id == user_id)
    sent = db.scalars(sq).all()
    per = [for_application(db, a)["total_usd"] for a in sent]
    per = [x for x in per if x > 0]
    return {"days": days, "total_usd": round(total, 6),
            "by_purpose": {PURPOSE_LABELS.get(k, k): round(v, 6) for k, v in sorted(by_purpose.items(), key=lambda kv: -kv[1])},
            "by_model": {k: round(v, 6) for k, v in sorted(by_model.items(), key=lambda kv: -kv[1])},
            "submitted": len(sent), "measured": len(per),
            "avg_per_submitted_usd": round(sum(per) / len(per), 6) if per else None}
