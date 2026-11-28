"""Aides de test sans effet de bord (importables hors pytest)."""


def cv_pdf() -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    import io
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    lines = ["Camille Martin", "Analyste financière", "Expériences", "Analyste, Banque Horizon, 2023-2025",
             "Modélisation financière, reporting, KPI pour la direction", "Stagiaire, Cabinet Delta, 2022",
             "Formation : Master Finance, École Supérieure de Gestion, 2024", "Compétences : Excel, Python, SQL, Bloomberg",
             "Langues : français, anglais courant"]
    y = 800
    for l in lines:
        c.drawString(60, y, l)
        y -= 20
    c.save()
    return buf.getvalue()
