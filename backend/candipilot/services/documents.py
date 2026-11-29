"""CV et lettres : extraction du texte d'un PDF, garde-fou anti-invention, rendu PDF."""
from __future__ import annotations

import io
import re
import unicodedata

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xml.sax.saxutils import escape

MAX_PDF = 8 * 1024 * 1024


def pdf_text(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        raise ValueError("Le fichier n'est pas un PDF.")
    if len(data) > MAX_PDF:
        raise ValueError("PDF trop lourd (8 Mo maximum).")
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((p.extract_text() or "") for p in reader.pages).strip()


def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()).strip()


def guard_cv(tailored: dict, original: str) -> tuple[dict, list[str]]:
    """Retire du CV adapté toute expérience ou formation dont l'employeur / l'école n'apparaît pas dans l'original."""
    orig = _n(original)
    warnings: list[str] = []
    for key, field in (("experiences", "company"), ("education", "school")):
        kept = []
        for item in tailored.get(key) or []:
            name = _n(item.get(field, ""))
            if name and name in orig:
                kept.append(item)
            else:
                warnings.append(f"Écarté (absent du CV d'origine) : {item.get(field, '?')}")
        tailored[key] = kept
    return tailored, warnings


_BASE = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=13.5, textColor=colors.HexColor("#111418"))
_H1 = ParagraphStyle("h1", parent=_BASE, fontName="Helvetica-Bold", fontSize=18, leading=22)
_H2 = ParagraphStyle("h2", parent=_BASE, fontName="Helvetica-Bold", fontSize=11, textColor=colors.HexColor("#1E4D3A"),
                     spaceBefore=8, spaceAfter=3)
_SMALL = ParagraphStyle("s", parent=_BASE, fontSize=9, textColor=colors.HexColor("#5C6066"))


def _p(t: str, st=_BASE) -> Paragraph:
    return Paragraph(escape(t or "").replace("\n", "<br/>"), st)


def _doc(story) -> bytes:
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=16 * mm).build(story)
    return buf.getvalue()


def render_cv(cv: dict, candidate: dict) -> bytes:
    name = f"{candidate.get('first_name', '')} {candidate.get('last_name', '')}".strip()
    contact = " · ".join(x for x in (candidate.get("email"), candidate.get("phone"), candidate.get("city"),
                                     candidate.get("linkedin_url")) if x)
    story = [_p(name, _H1), _p(cv.get("headline", ""), _H2), _p(contact, _SMALL), Spacer(1, 4)]
    if cv.get("summary"):
        story.append(_p(cv["summary"]))
    if cv.get("experiences"):
        story.append(_p("Expériences", _H2))
        for e in cv["experiences"]:
            story.append(Paragraph(f"<b>{escape(e.get('title', ''))}</b> · {escape(e.get('company', ''))}", _BASE))
            story.append(_p(" · ".join(x for x in (e.get("dates"), e.get("location")) if x), _SMALL))
            for b in e.get("bullets") or []:
                story.append(_p(f"• {b}"))
            story.append(Spacer(1, 3))
    if cv.get("education"):
        story.append(_p("Formation", _H2))
        for e in cv["education"]:
            story.append(Paragraph(f"<b>{escape(e.get('degree', ''))}</b> · {escape(e.get('school', ''))} · {escape(e.get('dates', ''))}", _BASE))
    for key, label in (("skills", "Compétences"), ("languages", "Langues"), ("certifications", "Certifications")):
        if cv.get(key):
            story += [_p(label, _H2), _p(" · ".join(cv[key]))]
    return _doc(story)


def render_letter(text: str, candidate: dict, offer: dict) -> bytes:
    name = f"{candidate.get('first_name', '')} {candidate.get('last_name', '')}".strip()
    head = "\n".join(x for x in (name, candidate.get("email"), candidate.get("phone"), candidate.get("city")) if x)
    story = [_p(head, _SMALL), Spacer(1, 10), _p(f"{offer.get('company', '')}\nObjet : candidature, {offer.get('title', '')}", _BASE),
             Spacer(1, 12)]
    story += [x for para in text.split("\n\n") for x in (_p(para), Spacer(1, 6))]
    return _doc(story)
