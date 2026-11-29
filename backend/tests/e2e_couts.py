"""Test de bout en bout RÉEL des niveaux économiques : vraie extension dans Chrome, vrai serveur, faux sites.

    python tests/e2e_couts.py

1. Imitations des formulaires Lever, Greenhouse et Ashby (mêmes noms de champs, libellés, astérisques, questions
   de diversité, consentement) : remplis et envoyés par les règles, SANS aucun appel à Claude pour le dépôt.
2. Bouton qui ne réagit qu'à un vrai clic de souris : le mode texte échoue, l'agent passe en mode écran et termine.

Aucune vraie candidature : tout se passe sur des pages locales (*.localhost).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import httpx

ROOT = Path(__file__).resolve().parents[2]
BACK = ROOT / "backend"
sys.path.insert(0, str(BACK / "tests"))
from conftest_helpers import cv_pdf  # noqa: E402

SITE, API = 8110, 8775
received: dict[str, bytes] = {}

LEVER_JOB = """<html><body><div class="posting-headline"><h2>Financial Analyst</h2></div>
<div class="section">Acme is hiring a financial analyst (modelling, Excel).</div>
<a class="postings-btn template-btn-submit" href="/apply">Apply for this job</a></body></html>"""
LEVER_FORM = """<html><body><h4>Submit your application</h4>
<form method="post" action="/submit" enctype="multipart/form-data" id="application-form">
<ul><li class="application-question resume"><label><div class="application-label">Resume/CV<span class="required">✱</span></div>
  <div class="application-field"><input type="file" name="resume" required></div></label></li>
<li class="application-question"><label><div class="application-label">Full name<span class="required">✱</span></div>
  <div class="application-field"><input type="text" name="name" required></div></label></li>
<li class="application-question"><label><div class="application-label">Email<span class="required">✱</span></div>
  <div class="application-field"><input type="email" name="email" required></div></label></li>
<li class="application-question"><label><div class="application-label">Phone</div>
  <div class="application-field"><input type="text" name="phone"></div></label></li>
<li class="application-question"><label><div class="application-label">Current location</div>
  <div class="application-field"><input type="text" name="location"></div></label></li>
<li class="application-question"><label><div class="application-label">Current company</div>
  <div class="application-field"><input type="text" name="org"></div></label></li>
<li class="application-question"><label><div class="application-label">LinkedIn URL</div>
  <div class="application-field"><input type="text" name="urls[LinkedIn]"></div></label></li>
<li class="application-question"><label><div class="application-label">Additional information</div>
  <div class="application-field"><textarea name="comments"></textarea></div></label></li>
<li class="application-question"><label><div class="application-label">Gender</div>
  <select name="eeo[gender]"><option value="">Select ...</option><option>Male</option><option>Female</option>
  <option value="decline">Decline to self-identify</option></select></label></li></ul>
<button type="submit" class="template-btn-submit" id="btn-submit">Submit application</button></form></body></html>"""
LEVER_THANKS = "<html><body><h3>Application submitted!</h3><p>Thanks for applying to Acme.</p></body></html>"

GH_JOB = """<html><body><h1 class="app-title">Analyste financier</h1><div id="content">Acme recrute un analyste financier.</div>
<form id="application_form" method="post" action="/submit" enctype="multipart/form-data">
<div class="field"><label for="first_name">First Name<span class="asterisk">*</span></label><input id="first_name" name="first_name" type="text" aria-required="true"></div>
<div class="field"><label for="last_name">Last Name<span class="asterisk">*</span></label><input id="last_name" name="last_name" type="text" aria-required="true"></div>
<div class="field"><label for="email">Email<span class="asterisk">*</span></label><input id="email" name="email" type="text" aria-required="true"></div>
<div class="field"><label for="phone">Phone</label><input id="phone" name="phone" type="tel"></div>
<div class="field"><label for="resume">Resume/CV<span class="asterisk">*</span></label><input id="resume" name="resume" type="file" aria-required="true"></div>
<div class="field"><label for="cover_letter">Cover Letter</label><input id="cover_letter" name="cover_letter" type="file"></div>
<div class="field"><label for="question_1">What are your salary expectations?<span class="asterisk">*</span></label>
  <input id="question_1" name="question_1" type="text" aria-required="true"></div>
<div class="field"><label for="gdpr"><input id="gdpr" name="gdpr" type="checkbox" required> I agree to the processing of my personal data*</label></div>
<div class="field"><label for="mkt"><input id="mkt" name="mkt" type="checkbox"> Send me marketing emails about future jobs</label></div>
<button type="submit">Submit application</button></form></body></html>"""
GH_THANKS = "<html><body><h1>Thank you for applying.</h1><p>Your application has been submitted.</p></body></html>"

ASHBY_JOB = """<html><body><h1>Financial Analyst</h1><p>Paris, full time.</p>
<button onclick="location='/application'">Apply for this Job</button></body></html>"""
ASHBY_FORM = """<html><body><form method="post" action="/submit" enctype="multipart/form-data">
<div class="_fieldEntry"><label for="_systemfield_name" class="_label _required">Name</label>
  <input id="_systemfield_name" name="_systemfield_name" type="text" required></div>
<div class="_fieldEntry"><label for="_systemfield_email" class="_label _required">Email</label>
  <input id="_systemfield_email" name="_systemfield_email" type="email" required></div>
<div class="_fieldEntry"><label for="phone">Phone Number</label><input id="phone" name="phone" type="tel"></div>
<div class="_fieldEntry"><label for="_systemfield_resume" class="_label _required">Resume</label>
  <input id="_systemfield_resume" name="_systemfield_resume" type="file" required></div>
<fieldset class="_fieldEntry"><legend>What gender do you identify as?</legend>
  <label><input type="radio" name="gender" value="f"> Female</label><label><input type="radio" name="gender" value="m"> Male</label>
  <label><input type="radio" name="gender" value="x"> I don't wish to answer</label></fieldset>
<button type="submit">Submit Application</button></form></body></html>"""
ASHBY_THANKS = "<html><body><h2>Thanks for applying!</h2><p>Your application was successfully submitted.</p></body></html>"

# Bouton « maison » qui ne réagit qu'au vrai appui de la souris (mousedown), pas à un clic simulé par script.
MOUSE_JOB = """<html><body style="margin:0"><h1>Analyste crédit</h1>
<div id="go" style="margin:40px;padding:24px;width:240px;background:#172A46;color:#fff;cursor:pointer;font:20px sans-serif">Je postule</div>
<script>document.getElementById('go').addEventListener('mousedown', () => location = '/form');</script></body></html>"""
MOUSE_FORM = """<html><body><h1>Candidature</h1><form method="post" action="/submit" enctype="multipart/form-data">
<label for="fn">Prénom</label><input id="fn" name="first_name" required>
<label for="ln">Nom</label><input id="ln" name="last_name" required>
<label for="em">E-mail</label><input id="em" name="email" type="email" required>
<label for="cv">CV</label><input id="cv" name="resume" type="file" required>
<button type="submit">Envoyer ma candidature</button></form></body></html>"""
MOUSE_THANKS = "<html><body><h1>Merci pour votre candidature</h1><p>Nous revenons vers vous rapidement.</p></body></html>"

PAGES = {
    "lever": {"/job": LEVER_JOB, "/apply": LEVER_FORM, "/merci": LEVER_THANKS},
    "greenhouse": {"/job": GH_JOB, "/merci": GH_THANKS},
    "ashby": {"/job": ASHBY_JOB, "/application": ASHBY_FORM, "/merci": ASHBY_THANKS},
    "souris": {"/job": MOUSE_JOB, "/form": MOUSE_FORM, "/merci": MOUSE_THANKS},
}


class Site(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _site(self) -> str:
        return (self.headers.get("Host") or "").split(".")[0]

    def do_GET(self):
        html = PAGES.get(self._site(), {}).get(self.path.split("?")[0], "introuvable")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode())

    def do_POST(self):
        received[self._site()] = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(303)
        self.send_header("Location", "/merci")
        self.end_headers()


def run_chrome(c, token, aid, done=("submitted", "failed", "uncertain", "needs_user", "prefilled", "skipped")):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            tempfile.mkdtemp(), executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), headless=True,
            args=[f"--disable-extensions-except={ROOT / 'extension'}", f"--load-extension={ROOT / 'extension'}", "--no-sandbox"])
        sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
        sw.evaluate("cfg => chrome.storage.local.set(cfg)", {"api": f"http://127.0.0.1:{API}", "token": token})
        sw.evaluate("() => { tick(); return 0; }")
        a = {}
        for _ in range(160):
            a = c.get(f"/api/applications/{aid}").json()
            if a["status"] in done and (a["status"] != "submitted" or a["proof"].get("screenshot_id")):
                break
            time.sleep(0.5)
        ctx.close()
    return a


def wait_queued(c, company):
    for _ in range(80):
        apps = [x for x in c.get("/api/applications").json() if x["offer"]["company"] == company]
        if apps and apps[0]["status"] == "queued":
            return apps[0]["id"]
        time.sleep(0.5)
    raise AssertionError(f"{company} : candidature non prête")


def main() -> int:
    tmp = tempfile.mkdtemp()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp}/e2e.db", "CANDIPILOT_CATALOG_SOURCES": "0",
           "CANDIPILOT_INTERNAL_SCHEDULER": "0", "CANDIPILOT_WORKER_POLL": "0.5", "PYTHONPATH": str(BACK),
           "CANDIPILOT_FAKE_LLM": "1", "CANDIPILOT_AGENT_MODE": "auto", "CANDIPILOT_ADMIN_EMAILS": "couts@test.fr",
           "CANDIPILOT_RULES_HOSTS": "lever.localhost,greenhouse.localhost,ashby.localhost"}
    env.pop("ANTHROPIC_API_KEY", None)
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
        assert c.post("/api/auth/signup", json={"email": "couts@test.fr", "password": "motdepasse1", "accept_terms": True}).status_code == 201
        c.put("/api/profile", json={"first_name": "Camille", "last_name": "Martin", "phone": "0600000000", "city": "Paris",
                                    "linkedin_url": "https://www.linkedin.com/in/camille-martin",
                                    "answers": {"What are your salary expectations?": "45 000 €"}})
        assert c.post("/api/profile/cv", files={"file": ("CV_Camille.pdf", cv_pdf(), "application/pdf")}).status_code == 200
        c.put("/api/preferences", json={"jobs": ["analyste financier", "financial analyst", "analyste crédit"], "locations": ["Paris"], "min_score": 70})
        token = c.post("/api/auth/extension-token").json()["token"]

        checks = {
            "lever": [b"Camille Martin", b"couts@test.fr", b"0600000000", b"linkedin.com/in/camille-martin", b"decline", b'filename="CV_'],
            "greenhouse": [b"Camille", b"Martin", b"45 000", b'name="gdpr"', b'filename="CV_', b'filename="Lettre_'],
            "ashby": [b"Camille Martin", b"couts@test.fr", b'name="gender"\r\n\r\nx', b'filename="CV_'],
        }
        for site, needles in checks.items():
            company = f"Acme {site}"
            c.post("/api/offers", json={"url": f"http://{site}.localhost:{SITE}/job", "title": "Analyste financier", "company": company,
                                        "location": "Paris", "description": "Analyste financier, modélisation, Excel"})
            aid = wait_queued(c, company)
            a = run_chrome(c, token, aid)
            raw = received.get(site, b"")
            tiers = [e["data"].get("tier") for e in a["events"] if e["kind"] == "agent_step"]
            print(f"  {site} : étapes {[(e['message'][:50], e['data'].get('tier')) for e in a['events'] if e['kind'] == 'agent_step']}")
            assert a["status"] == "submitted", f"{site} : statut {a['status']} ({a.get('error')})"
            missing = [n for n in needles if n not in raw]
            assert not missing, f"{site} : absent du formulaire envoyé : {missing}"
            assert b'name="mkt"' not in raw, "case de prospection cochée"
            assert tiers and all(t == "rules" for t in tiers), f"{site} : Claude consulté pendant le dépôt ({tiers})"
            cost = a["cost"]
            assert all(line["purpose"] != "agent" for line in cost["lines"])
            print(f"✓ {site} : rempli et envoyé par les règles, aucun appel à Claude pour le dépôt (parcours {cost['path']})")

        company = "Corvel souris"
        c.post("/api/offers", json={"url": f"http://souris.localhost:{SITE}/job", "title": "Analyste crédit", "company": company,
                                    "location": "Paris", "description": "Analyste crédit"})
        aid = wait_queued(c, company)
        a = run_chrome(c, token, aid)
        path = a["cost"]["path"]
        print("  souris : étapes", [(e["message"][:50], e["data"].get("tier") or e["data"].get("state")) for e in a["events"] if e["kind"] == "agent_step"])
        assert a["status"] == "submitted" and b"Camille" in received.get("souris", b""), f"statut {a['status']} ({a.get('error')})"
        assert path[-1] == "screen", path
        print(f"✓ bouton réservé à la vraie souris : mode texte bloqué, passage en mode écran, candidature envoyée (parcours {path})")
        return 0
    finally:
        for pr in procs:
            pr.terminate()


if __name__ == "__main__":
    sys.exit(main())
