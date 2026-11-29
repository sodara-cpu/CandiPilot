"""Captures de toutes les pages à 6 largeurs. Usage : shoot.py <dossier> [largeurs…]"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
widths = [int(w) for w in sys.argv[2:]] or [360, 390, 768, 1024, 1440, 1920]
B = "http://127.0.0.1:8777"
ck = json.load(open(str(Path(__file__).resolve().parent / "cookies.json")))
if "new2" not in ck:
    import httpx, sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "tests"))
    from conftest_helpers import cv_pdf
    c3 = httpx.Client(base_url=B, headers={"X-CandiPilot": "1"})
    c3.post("/api/auth/signup", json={"email": "lea.roux@exemple.fr", "password": "motdepasse1", "accept_terms": True})
    c3.put("/api/profile", json={"first_name": "Léa", "last_name": "Roux"})
    c3.post("/api/profile/cv", files={"file": ("CV.pdf", cv_pdf(), "application/pdf")})
    c3.put("/api/preferences", json={"jobs": ["chargée de communication"], "locations": ["Nantes"]})
    ck["new2"] = c3.cookies.get("cp_session"); json.dump(ck, open(str(Path(__file__).resolve().parent / "cookies.json"), "w"))
pages = [("accueil", None, "/"), ("connexion", None, "/#/connexion"), ("demarrage", "new", "/#/demarrer"),
         ("tableau", "full", "/#/accueil"), ("autorisations", "full", "/#/reglages/autorisations"), ("nouveau", "new2", "/#/accueil"), ("candidatures", "full", "/#/candidatures"), ("detail", "full", f"/#/candidatures/{ck['sent']}"),
         ("offres", "full", "/#/offres"), ("reglages", "full", "/#/reglages/profil")]
errors = []
with sync_playwright() as p:
    br = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for w in widths:
        for name, who, path in pages:
            ctx = br.new_context(viewport={"width": w, "height": 900 if w > 500 else 800}, device_scale_factor=1)
            if who:
                ctx.add_cookies([{"name": "cp_session", "value": ck[who], "url": B}])
            pg = ctx.new_page(); pg.add_init_script("localStorage.setItem('cp-lang','fr')")
            pg.on("console", lambda m, n=name, w=w: errors.append(f"{w} {n}: {m.text}") if m.type == "error" else None)
            pg.on("pageerror", lambda e, n=name, w=w: errors.append(f"{w} {n}: {e}"))
            pg.goto(B + path); pg.wait_for_timeout(700)
            over = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
            if over: errors.append(f"{w} {name}: DÉBORDEMENT HORIZONTAL")
            pg.screenshot(path=str(out / f"{w}_{name}.png"), full_page=True)
            ctx.close()
    br.close()
print("\n".join(errors) or "aucune erreur")
