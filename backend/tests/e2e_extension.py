"""Test de bout en bout RÉEL : vraie extension dans Chrome, vrai serveur, vrai worker, faux site carrières.

    python tests/e2e_extension.py            (cerveau simulé ; avec ANTHROPIC_API_KEY, c'est Claude qui pilote)

Vérifie : l'offre est retenue, CV + lettre préparés, l'extension ouvre l'offre, clique « Postuler », remplit,
joint le CV, envoie, la page de confirmation est lue et une capture de preuve est enregistrée.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BACK = ROOT / "backend"
sys.path.insert(0, str(BACK / "tests"))
from conftest_helpers import cv_pdf  # noqa: E402

SITE, API = 8100, 8765
received: dict = {}

JOB = """<html><body><h1>Analyste financier</h1><p>Acme recrute un analyste financier (modélisation, Excel).</p>
<a href="/apply" class="btn-apply">Postuler</a></body></html>"""
FORM = """<html><body><h1>Candidature : Analyste financier</h1>
<form id="f" method="post" action="/submit" enctype="multipart/form-data">
<label for="fn">Prénom</label><input id="fn" name="first_name" required>
<label for="ln">Nom</label><input id="ln" name="last_name" required>
<label for="em">E-mail</label><input id="em" name="email" type="email" required>
<label for="cv">CV</label><input id="cv" name="resume" type="file" required>
<button type="submit">Submit application</button></form></body></html>"""
JOB2 = """<html><body><h1>Contrôleur de gestion</h1><a href="/login" role="button">Postuler</a></body></html>"""
LOGIN = """<html><body><h1>Connexion à votre espace candidat</h1>
<form method="post" action="/login"><label for="u">E-mail</label><input id="u" name="email" type="email">
<label for="p">Mot de passe</label><input id="p" name="password" type="password"><button type="submit">Se connecter</button></form></body></html>"""
JOB3 = """<html><body style="margin:0"><div onclick="location='/apply'" style="position:fixed;top:0;left:0;width:100%;height:320px;
background:#172A46;color:#fff;font:32px sans-serif;display:flex;align-items:center;justify-content:center;cursor:pointer">Je postule</div>
<p style="margin-top:360px">Bouton sans lien ni rôle : seule une capture d'écran permet de le trouver.</p></body></html>"""
JOB4 = """<html><body><h1>Analyste crédit</h1><button onclick="window.open('/apply')">Postuler</button></body></html>"""
FORM6 = """<html><body><h1>Candidature Boulanger</h1>
<form id="f" method="post" action="/submit" enctype="multipart/form-data">
<label for="fn">Prénom</label><input id="fn" name="first_name" required>
<label for="ln">Nom</label><input id="ln" name="last_name" required>
<label for="em">E-mail</label><input id="em" name="email" type="email" required>
<div><input id="cv" name="resume" type="file" style="display:none">
<button type="button" onclick="document.getElementById('cv').click()">Importer mon CV</button></div>
<button type="submit">Envoyer ma candidature</button></form></body></html>"""
THANKS = "<html><body><h1>Thank you for applying to Acme!</h1><p>Your application has been received.</p></body></html>"


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, html: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode())

    def do_GET(self):
        self._send({"/job": JOB, "/apply": FORM, "/merci": THANKS, "/job2": JOB2, "/login": LOGIN, "/job3": JOB3, "/job4": JOB4, "/apply6": FORM6}.get(self.path, "introuvable"))

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/login":
            received["login"] = body
            self.send_response(303)
            self.send_header("Location", "/apply")
            self.end_headers()
            return
        received["raw"] = body
        self.send_response(303)
        self.send_header("Location", "/merci")
        self.end_headers()


def main() -> int:
    tmp = tempfile.mkdtemp()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp}/e2e.db", "CANDIPILOT_CATALOG_SOURCES": "0",
           "CANDIPILOT_INTERNAL_SCHEDULER": "0", "CANDIPILOT_WORKER_POLL": "0.5", "PYTHONPATH": str(BACK)}
    if not env.get("ANTHROPIC_API_KEY"):
        env["CANDIPILOT_FAKE_LLM"] = "1"
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", SITE), Site).serve_forever, daemon=True).start()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACK, env=env, check=True, capture_output=True)
    procs = [subprocess.Popen([sys.executable, "-m", "uvicorn", "candipilot.main:app", "--port", str(API)], cwd=BACK, env=env,
                              stdout=open(f"{tmp}/api.log", "w"), stderr=subprocess.STDOUT),
             subprocess.Popen([sys.executable, "-m", "candipilot.worker"], cwd=BACK, env=env,
                              stdout=open(f"{tmp}/worker.log", "w"), stderr=subprocess.STDOUT)]
    try:
        c = httpx.Client(base_url=f"http://127.0.0.1:{API}", headers={"X-CandiPilot": "1"}, timeout=30)
        for _ in range(60):
            try:
                if c.get("/healthz").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.3)
        assert c.post("/api/auth/signup", json={"email": "e2e@test.fr", "password": "motdepasse1", "accept_terms": True}).status_code == 201
        c.put("/api/profile", json={"first_name": "Camille", "last_name": "Martin", "phone": "0600000000", "city": "Paris"})
        assert c.post("/api/profile/cv", files={"file": ("CV_Camille.pdf", cv_pdf(), "application/pdf")}).status_code == 200
        c.put("/api/preferences", json={"jobs": ["analyste financier"], "locations": ["Paris"], "min_score": 70})
        o = c.post("/api/offers", json={"url": f"http://127.0.0.1:{SITE}/job", "title": "Analyste financier", "company": "Acme",
                                        "location": "Paris", "description": "Analyste financier, modélisation, Excel"}).json()
        token = c.post("/api/auth/extension-token").json()["token"]
        for _ in range(60):
            apps = c.get("/api/applications").json()
            if apps and apps[0]["status"] == "queued":
                break
            time.sleep(0.5)
        assert apps and apps[0]["status"] == "queued", apps
        print("✓ offre retenue et préparée (CV + lettre)")

        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                f"{tmp}/chrome", executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
                args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
            sw.evaluate("cfg => chrome.storage.local.set(cfg)", {"api": f"http://127.0.0.1:{API}", "token": token})
            sw.evaluate("() => { tick(); return 0; }")
            status = ""
            for _ in range(120):
                a = c.get(f"/api/applications/{apps[0]['id']}").json()
                status = a["status"]
                if status in ("submitted", "failed", "needs_user", "uncertain", "skipped") and (status != "submitted" or a["proof"].get("screenshot_id")):
                    break
                time.sleep(0.5)
            ctx.close()
        print("  étapes :", [(e["message"], e["data"].get("detail") or e["data"].get("state")) for e in a["events"] if e["kind"] in ("agent_step", "status")])
        assert status == "submitted", f"statut final {status} : {a.get('error')}"
        raw = received.get("raw", b"")
        assert b"Camille" in raw and b"e2e@test.fr" in raw and b'filename="CV_' in raw and b"%PDF" in raw
        print("✓ formulaire envoyé par l'extension (prénom, e-mail, CV PDF joint)")
        assert "Thank you" in a["proof"]["confirmation_text"] and a["proof"].get("screenshot_id")
        print("✓ confirmation lue et capture de preuve enregistrée")

        # Scénario 2 : le site exige une connexion. L'e-mail est saisi par CandiPilot, l'utilisateur ne tape que son mot de passe.
        received.clear()
        o2 = c.post("/api/offers", json={"url": f"http://127.0.0.1:{SITE}/job2", "title": "Analyste financier senior", "company": "Bravant",
                                         "location": "Paris", "description": "Analyste financier"}).json()
        for _ in range(60):
            a2 = [x for x in c.get("/api/applications").json() if x["offer"]["company"] == "Bravant"]
            if a2 and a2[0]["status"] == "queued":
                break
            time.sleep(0.5)
        aid = a2[0]["id"]
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                f"{tmp}/chrome", executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
                args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
            sw.evaluate("() => { tick(); return 0; }")
            # Playwright ne voit pas les onglets ouverts par l'extension : on joue l'utilisateur via l'API des onglets.
            find = """async () => {
              const [t] = await chrome.tabs.query({ url: 'http://127.0.0.1/login*' });
              if (!t) return null;
              const [r] = await chrome.scripting.executeScript({ target: { tabId: t.id },
                func: () => ({ u: document.getElementById('u').value, p: document.getElementById('p').value }) });
              return { id: t.id, ...r.result };
            }"""
            state = None
            for _ in range(60):
                if c.get(f"/api/applications/{aid}").json()["status"] == "needs_user":
                    state = sw.evaluate(find)
                    if state and state["u"]:      # l'e-mail est tapé juste après le passage en « action requise »
                        break
                time.sleep(0.5)
            if not state:
                dbg = c.get(f"/api/applications/{aid}").json()
                print("  DEBUG", dbg["status"], dbg.get("needs_user_reason"), [(e["message"][:90], e["data"].get("url", "")[-30:]) for e in dbg["events"]][-8:])
                print("  TABS", sw.evaluate("async () => (await chrome.tabs.query({})).map(t => t.url)"))
            assert state, "la page de connexion n a pas été atteinte"
            assert state["u"] == "e2e@test.fr" and state["p"] == "", state
            print("✓ connexion demandée : e-mail saisi par CandiPilot, mot de passe vide")
            sw.evaluate("""async (id) => { await chrome.scripting.executeScript({ target: { tabId: id }, func: () => {
                document.getElementById('p').value = 'secret-utilisateur'; document.querySelector('form').submit(); } }); return 0; }""", state["id"])
            for _ in range(80):
                a = c.get(f"/api/applications/{aid}").json()
                if a["status"] in ("submitted", "failed", "uncertain"):
                    break
                time.sleep(0.5)
            ctx.close()
        assert a["status"] == "submitted", a["status"]
        assert b"secret-utilisateur" in received.get("login", b"") and b"secret" not in json.dumps(a).encode()
        print("✓ reprise automatique après connexion, candidature envoyée ; le mot de passe n'est jamais passé par CandiPilot")

        # Scénario 3 : le bouton de candidature n'est ni un lien ni un bouton (invisible dans la liste d'éléments).
        # L'agent demande une capture de l'onglet, Claude repère le bouton et clique aux coordonnées.
        received.clear()
        c.post("/api/offers", json={"url": f"http://127.0.0.1:{SITE}/job3", "title": "Analyste financier junior", "company": "Corvel",
                                    "location": "Paris", "description": "Analyste financier"})
        for _ in range(60):
            a3 = [x for x in c.get("/api/applications").json() if x["offer"]["company"] == "Corvel"]
            if a3 and a3[0]["status"] == "queued":
                break
            time.sleep(0.5)
        aid = a3[0]["id"]
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                f"{tmp}/chrome", executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
                args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
            sw.evaluate("() => { tick(); return 0; }")
            for _ in range(120):
                a = c.get(f"/api/applications/{aid}").json()
                if a["status"] in ("submitted", "failed", "uncertain", "needs_user"):
                    break
                time.sleep(0.5)
            ctx.close()
        steps = [e["data"] for e in a["events"] if e["kind"] == "agent_step"]
        print("  étapes :", [(d.get("state"), d.get("next"), d.get("vision")) for d in steps])
        assert any(d.get("vision") for d in steps), "aucune capture demandée"
        assert a["status"] == "submitted", f"statut final {a['status']} : {a.get('error')}"
        print("✓ bouton introuvable dans la page : capture analysée, clic aux coordonnées, candidature envoyée")

        # Scénario 4 : « Postuler » ouvre le formulaire dans un nouvel onglet (window.open) : l'agent le suit.
        received.clear()
        c.post("/api/offers", json={"url": f"http://127.0.0.1:{SITE}/job4", "title": "Analyste financier crédit", "company": "Delmas",
                                    "location": "Paris", "description": "Analyste financier"})
        for _ in range(60):
            a4 = [x for x in c.get("/api/applications").json() if x["offer"]["company"] == "Delmas"]
            if a4 and a4[0]["status"] == "queued":
                break
            time.sleep(0.5)
        aid = a4[0]["id"]
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                f"{tmp}/chrome", executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
                args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
            sw.evaluate("() => { tick(); return 0; }")
            for _ in range(120):
                a = c.get(f"/api/applications/{aid}").json()
                if a["status"] in ("submitted", "failed", "uncertain", "needs_user"):
                    break
                time.sleep(0.5)
            ctx.close()
        assert a["status"] == "submitted" and b"Camille" in received.get("raw", b""), f"statut final {a['status']}"
        print("✓ formulaire ouvert dans un nouvel onglet : suivi par l'agent, candidature envoyée")

        # Scénario 5 : site réglé sur « rempli, envoyé par moi » : tout est rempli, le bouton d'envoi n'est jamais cliqué.
        received.clear()
        assert c.put("/api/sites", json={"domain": "127.0.0.1", "level": "prefill"}).status_code == 200
        c.post("/api/offers", json={"url": f"http://127.0.0.1:{SITE}/job", "title": "Analyste financier FP&A", "company": "Esterel",
                                    "location": "Paris", "description": "Analyste financier"})
        for _ in range(60):
            a5 = [x for x in c.get("/api/applications").json() if x["offer"]["company"] == "Esterel"]
            if a5 and a5[0]["status"] == "queued":
                break
            time.sleep(0.5)
        aid = a5[0]["id"]
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                f"{tmp}/chrome", executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
                args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
            sw.evaluate("() => { tick(); return 0; }")
            filled = None
            for _ in range(120):
                a = c.get(f"/api/applications/{aid}").json()
                if a["status"] in ("prefilled", "submitted", "failed", "uncertain", "needs_user"):
                    time.sleep(4)      # mode texte : le statut change avant que l'extension ait fini de remplir la page
                    filled = sw.evaluate("""async () => { const [t] = await chrome.tabs.query({ url: 'http://127.0.0.1/apply*' });
                      if (!t) return null; const [r] = await chrome.scripting.executeScript({ target: { tabId: t.id },
                      func: () => [document.getElementById('fn').value, document.getElementById('cv').files.length] }); return r.result; }""")
                    break
                time.sleep(0.5)
            ctx.close()
        assert a["status"] == "prefilled" and not received.get("raw"), f"statut final {a['status']}"
        assert filled and filled[0] == "Camille" and filled[1] == 1, filled
        print("✓ site en « rempli, envoyé par moi » : formulaire rempli avec le CV, aucun envoi")

        # Scénario 6 : bouton « Importer mon CV » qui ouvrirait le sélecteur de fichiers de l'ordinateur.
        # Le sélecteur est intercepté et le CV enregistré sur CandiPilot est joint.
        received.clear()
        assert c.put("/api/sites", json={"domain": "127.0.0.1", "level": "auto"}).status_code == 200
        c.post("/api/offers", json={"url": f"http://127.0.0.1:{SITE}/apply6", "title": "Analyste financier contrôle", "company": "Fabre",
                                    "location": "Paris", "description": "Analyste financier"})
        for _ in range(60):
            a6 = [x for x in c.get("/api/applications").json() if x["offer"]["company"] == "Fabre"]
            if a6 and a6[0]["status"] == "queued":
                break
            time.sleep(0.5)
        aid = a6[0]["id"]
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                f"{tmp}/chrome", executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
                args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
            sw.evaluate("() => { tick(); return 0; }")
            for _ in range(120):
                a = c.get(f"/api/applications/{aid}").json()
                if a["status"] in ("submitted", "failed", "uncertain", "needs_user", "prefilled"):
                    break
                time.sleep(0.5)
            ctx.close()
        raw = received.get("raw", b"")
        print("  étapes :", [e["message"][:60] for e in a["events"] if e["kind"] == "agent_step"])
        assert a["status"] == "submitted" and b'filename="CV_' in raw and b"%PDF" in raw, f"statut final {a['status']}"
        print("✓ bouton « Importer mon CV » : sélecteur de l'ordinateur intercepté, CV de CandiPilot joint, envoyée")
        return 0
    finally:
        for pr in procs:
            pr.terminate()


if __name__ == "__main__":
    sys.exit(main())
