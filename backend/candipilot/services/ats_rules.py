"""Remplissage programmé des formulaires des ATS connus (Lever, Greenhouse, Ashby), sans appel à Claude.

Ces sites ont des formulaires stables : prénom, nom, e-mail, téléphone, LinkedIn, CV, lettre, questions de
diversité facultatives. Les règles ci-dessous les remplissent à partir des données du candidat, comme le ferait
Claude, mais gratuitement et à l'identique à chaque fois.

Principe de prudence : les règles ne devinent jamais. Un champ obligatoire qu'elles ne savent pas remplir avec
certitude (question propre à l'employeur, liste déroulante « maison », bouton radio) est laissé à Claude, qui
reprend la main sur cette page. Les garde-fous de l'agent (mot de passe, envoi final, confirmation) s'appliquent
à leurs décisions comme à celles de Claude.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from ..config import get_settings

HOSTS = re.compile(r"(^|\.)(jobs(\.eu)?\.lever\.co|boards(\.eu)?\.greenhouse\.io|job-boards(\.eu)?\.greenhouse\.io|jobs\.ashbyhq\.com)$")


def supports(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    extra = {h.strip().lower() for h in get_settings().rules_hosts.split(",") if h.strip()}
    return bool(HOSTS.search(host)) or host in extra


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


CONFIRM = re.compile(r"(thank(s| you) for (applying|your (application|interest))|application (has been |was )?(successfully )?"
                     r"(submitted|received)|we('ve| have) received your application|candidature (a bien ete|a ete) "
                     r"(envoyee|recue|transmise)|merci (pour|de) (votre|ta) candidature)")

# Champ → clé du candidat. Ordre important : le premier motif reconnu l'emporte.
FIELDS = [
    ("first_name", re.compile(r"^(first ?name|given name|prenom|firstname)\b|\bfirst_name\b|\[first_name\]")),
    ("full_name", re.compile(r"^(full ?name|name|your name|nom complet|nom et prenom|prenom et nom)$|^_systemfield_name$")),
    ("last_name", re.compile(r"^(last ?name|family name|surname|nom de famille|lastname|nom)$|\blast_name\b|\[last_name\]")),
    ("email", re.compile(r"\b(e ?mail|courriel)\b|_systemfield_email")),
    ("phone", re.compile(r"\b(phone|telephone|mobile|portable)\b|_systemfield_phone")),
    ("linkedin_url", re.compile(r"linkedin")),
    ("city", re.compile(r"^(current )?(location|city|ville)\b")),
]
EEO = re.compile(r"\b(gender|genre|sexe|race|ethnic|ethnicity|origine|veteran|disability|handicap|hispanic|latino|"
                 r"sexual orientation|pronoun|transgender)\b")
DECLINE = re.compile(r"(decline|prefer not|don t wish|do not wish|not to (answer|say|disclose)|rather not|"
                     r"ne (souhaite|veux) pas|prefere ne pas|choose not)")
CONSENT = re.compile(r"(privacy|data (protection|processing)|personal data|consent|gdpr|rgpd|donnees personnelles|"
                     r"politique de confidentialite|i (agree|accept|acknowledge|confirm)|j accepte|traitement)")
MARKETING = re.compile(r"(newsletter|marketing|promotion|offres commerciales|future (job|opportunit)|talent (pool|community)|"
                       r"keep me (informed|updated)|other (roles|positions))")
APPLY = re.compile(r"^(apply|apply now|apply for this job|postuler|je postule|candidater)\b")
SUBMIT = re.compile(r"^(submit( application| your application)?|send application|envoyer( ma candidature)?|"
                    r"soumettre( ma candidature)?|postuler)$")
FIELD_TAGS = {"input", "textarea", "select"}


def _text(e: dict) -> str:
    return norm(f"{e.get('label', '')}")


def _key(e: dict) -> str:
    label, name = _text(e), (e.get("name") or "").lower()
    if e.get("type") == "email":
        return "email"
    if e.get("type") == "tel":
        return "phone"
    for key, rx in FIELDS:
        if rx.search(label) or rx.search(name):
            return key
    return ""


def _required(e: dict) -> bool:
    return bool(e.get("required")) or (e.get("label") or "").rstrip().endswith(("*", "✱"))


def _answer(label: str, answers: dict) -> str:
    """Réponse mémorisée du candidat pour cette question : même question, au mot près (normalisé)."""
    n = norm(label).rstrip(" *")
    for q, a in (answers or {}).items():
        nq = norm(q)
        if nq and a and (nq == n or (len(nq) > 12 and (nq in n or n in nq) and min(len(n), len(nq)) / max(len(n), len(nq)) > 0.8)):
            return str(a)
    return ""


def _option(options: list[str], want: str) -> str:
    w = norm(want)
    for o in options or []:
        if norm(o) == w:
            return o
    for o in options or []:
        if w and (w in norm(o) or norm(o) in w) and norm(o):
            return o
    return ""


def decide(context: dict, snapshot: dict) -> dict | None:
    """Décision sur la page, ou None si la page sort de ce que les règles savent faire (Claude prend la main).
    Une décision partielle (`handoff=True`) remplit les champs sûrs puis laisse Claude finir la page."""
    els = snapshot.get("elements") or []
    text = norm(snapshot.get("text") or "")
    sig = snapshot.get("signals") or {}
    if sig.get("captcha") or sig.get("password"):
        return None
    m = CONFIRM.search(text)
    if m:
        raw = snapshot.get("text") or ""
        line = next((l.strip() for l in raw.splitlines() if CONFIRM.search(norm(l))), m.group(0))
        return {"page_state": "confirmation", "thought": "Page de confirmation reconnue", "actions": [], "next": "done",
                "confirmation_text": line[:300]}

    cand, answers = context.get("candidate") or {}, context.get("answers") or {}
    full = f"{cand.get('first_name', '')} {cand.get('last_name', '')}".strip()
    values = {**cand, "full_name": full}
    fields = [e for e in els if e.get("tag") in FIELD_TAGS and e.get("type") not in ("submit", "button", "hidden", "password")]
    buttons = [e for e in els if e.get("tag") in ("button", "a") or e.get("type") == "submit" or e.get("role") == "button"]

    if not fields:
        go = next((b for b in buttons if APPLY.search(norm(b.get("text") or b.get("label") or ""))), None)
        if go:
            return {"page_state": "job_description", "thought": "Ouverture du formulaire", "actions": [{"type": "click", "target": go["id"]}],
                    "next": "continue"}
        return None

    actions, left = [], []
    groups: dict[str, list[dict]] = {}
    for e in fields:
        t = e.get("type") or ""
        if t in ("radio",):
            groups.setdefault(e.get("name") or e["id"], []).append(e)
            continue
        if e.get("value") and t != "file":
            continue
        label = _text(e)
        if t == "file":
            if e.get("value"):
                continue
            what = "letter" if re.search(r"cover|lettre|motivation", f"{label} {(e.get('name') or '').lower()}") else "cv"
            if what == "letter" and "letter" not in (context.get("files_available") or []):
                if _required(e):
                    left.append(e)
                continue
            actions.append({"type": "upload", "target": e["id"], "file": what})
            continue
        if t == "checkbox":
            if _required(e) and CONSENT.search(label) and not MARKETING.search(label):
                actions.append({"type": "check", "target": e["id"]})
            elif _required(e):
                left.append(e)
            continue
        if e.get("role") == "combobox":            # liste « maison » (React) : Claude sait mieux faire
            if _required(e):
                left.append(e)
            continue
        if e.get("tag") == "select":
            opts = e.get("options") or []
            pick = ""
            if EEO.search(label) or EEO.search(norm(e.get("name") or "")):
                pick = next((o for o in opts if DECLINE.search(norm(o))), "")
            if not pick:
                pick = _option(opts, _answer(e.get("label") or "", answers))
            if pick:
                actions.append({"type": "select", "target": e["id"], "value": pick})
            elif _required(e):
                left.append(e)
            continue
        key = _key(e)
        val = values.get(key) if key else ""
        if not val:
            val = _answer(e.get("label") or "", answers)
        if not val and e.get("tag") == "textarea" and re.search(r"cover letter|lettre de motivation", label):
            val = context.get("letter_text") or ""
        if val:
            actions.append({"type": "fill", "target": e["id"], "value": str(val)})
        elif _required(e):
            left.append(e)

    for name, radios in groups.items():
        if any(r.get("value") for r in radios):
            continue
        about = f"{_text(radios[0])} {norm(name)}"
        pick = next((r for r in radios if EEO.search(about) and DECLINE.search(_text(r))), None)
        if pick:
            actions.append({"type": "check", "target": pick["id"]})
        elif any(_required(r) for r in radios):
            left.append(radios[0])

    if left:
        if not actions:
            return None
        return {"page_state": "form", "thought": f"Champs standard remplis ; {len(left)} question(s) laissée(s) à Claude",
                "actions": actions, "next": "continue", "handoff": True}
    sub = next((b for b in buttons if SUBMIT.search(norm(b.get("text") or b.get("label") or ""))), None)
    if not sub:
        return None if not actions else {"page_state": "form", "thought": "Champs remplis ; suite laissée à Claude",
                                         "actions": actions, "next": "continue", "handoff": True}
    return {"page_state": "form", "thought": "Formulaire rempli par les règles", "actions": actions, "next": "submit",
            "submit_target": sub["id"]}
