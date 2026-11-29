"""Parcourt l'application en anglais (serveur de démonstration tools/ui/serve.py) et liste les textes restés en français.
Usage : python3 tools/i18n/coverage.py [--shots dossier]"""
import json, re, sys
import httpx
from playwright.sync_api import sync_playwright
B = "http://127.0.0.1:8777"
FRW = re.compile(r"(?i)(?:\b(?:le|la|les|des|du|une|un|ton|ta|tes|et|pour|avec|sur|dans|est|sont|pas|ou|qui|que|à|aux|au|en|ce|cette|ces|ne|vos|tu|te|toi|mes|mon|ma)\b.*){2}|[éèêàçùôî]")
shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
SKIP = re.compile(r"^(CandiPilot|LinkedIn|Welcome to the Jungle|France Travail|Adzuna|Chrome|Google Sheet|Apps Script|PDF|JSON|CV)$")
c = httpx.Client(base_url=B, headers={"X-CandiPilot": "1"})
c.post("/api/auth/login", json={"email": "camille.martin@exemple.fr", "password": "motdepasse1"})
full = c.cookies.get("cp_session")
n = httpx.Client(base_url=B, headers={"X-CandiPilot": "1"})
import random
n.post("/api/auth/signup", json={"email": f"cov{random.randint(1, 99999)}@exemple.fr", "password": "motdepasse1", "accept_terms": True, "lang": "en"})
new = n.cookies.get("cp_session")
apps = c.get("/api/applications").json()
JS = """() => { const out = new Set(); const w = document.createTreeWalker(document.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let x = w.currentNode; x; x = w.nextNode()) {
    if (x.nodeType === 1) { if (x.closest('[translate=no],script,style,textarea,pre,code')) continue;
      for (const a of ['aria-label','placeholder','title','alt']) if (x.hasAttribute(a)) out.add(x.getAttribute(a)); continue; }
    if (x.parentElement && x.parentElement.closest('[translate=no],script,style,textarea,pre,code')) continue;
    const t = x.nodeValue.replace(/\\s+/g, ' ').trim(); if (t) out.add(t); }
  out.add(document.title); return [...out]; }"""
pages = [(None, "/"), (None, "/#/connexion"), (None, "/#/inscription"), (None, "/#/mot-de-passe-oublie"), (None, "/#/mot-de-passe/x"),
         (None, "/#/mentions-legales"), (None, "/#/confidentialite"), (None, "/#/conditions"), (None, "/#/verifier/x"),
         (new, "/#/demarrer"), (full, "/#/accueil"), (full, "/#/candidatures"), (full, "/#/offres")]
pages += [(full, f"/#/candidatures/{a['id']}") for a in apps]
pages += [(full, f"/#/reglages/{t}") for t in ["profil", "recherche", "autorisations", "reponses", "extension", "suivi", "documents", "donnees"]]
found = {}
with sync_playwright() as p:
    br = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    for who, path in pages:
        ctx = br.new_context(viewport={"width": 1280, "height": 900}, locale="en-GB")
        ctx.add_init_script("localStorage.setItem('cp-lang','en')")
        if who: ctx.add_cookies([{"name": "cp_session", "value": who, "url": B}])
        pg = ctx.new_page(); pg.goto(B + path); pg.wait_for_timeout(1300)
        texts = pg.evaluate(JS)
        extra = []
        if path == "/#/accueil":
            for sel in ["[data-bell]", ".chip-user"]:
                pg.click(sel); pg.wait_for_timeout(700); extra += pg.evaluate(JS)
                pg.keyboard.press("Escape")
        if path == "/#/offres":
            for g in ["pending", "out", "all"]:
                b = pg.query_selector(f"[data-group='{g}'], [data-og='{g}']")
                if b: b.click(); pg.wait_for_timeout(700); extra += pg.evaluate(JS)
            d = pg.query_selector("details.offer summary")
            if d: d.click(); pg.wait_for_timeout(300); extra += pg.evaluate(JS)
        if path == "/#/demarrer":
            for _ in range(5):
                btn = pg.query_selector("button.btn:has-text('Continue'), button.btn:has-text('Continuer')")
                extra += pg.evaluate(JS)
                if not btn: break
                btn.click(); pg.wait_for_timeout(600)
        if shots: pg.screenshot(path=f"{shots}/{re.sub(r'[^a-z0-9]+', '_', path) or 'home'}.png", full_page=True)
        for t in texts + extra:
            if t and FRW.search(t) and not SKIP.match(t): found.setdefault(t, path)
        ctx.close()
    br.close()
for t, where in sorted(found.items(), key=lambda x: x[1]):
    print(f"{where}\t{t}")
print(len(found), "textes en français", file=sys.stderr)
