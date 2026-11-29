"""Lance API + worker sur une base de démonstration (données fictives) et garde le tout en marche."""
import os, subprocess, sys, tempfile, time, json
from pathlib import Path
import httpx
HERE = Path(__file__).resolve().parent
BACK = HERE.parents[1] / "backend"
sys.path.insert(0, str(BACK / "tests"))
from conftest_helpers import cv_pdf
tmp = tempfile.mkdtemp()
env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp}/ui.db", "CANDIPILOT_FAKE_LLM": "1", "CANDIPILOT_CATALOG_SOURCES": "0",
       "CANDIPILOT_INTERNAL_SCHEDULER": "0", "CANDIPILOT_WORKER_POLL": "0.3", "PYTHONPATH": str(BACK)}
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACK, env=env, check=True, capture_output=True)
procs = [subprocess.Popen([sys.executable, "-m", "uvicorn", "candipilot.main:app", "--port", "8777"], cwd=BACK, env=env, stdout=open(f"{tmp}/api.log", "w"), stderr=subprocess.STDOUT),
         subprocess.Popen([sys.executable, "-m", "candipilot.worker"], cwd=BACK, env=env, stdout=open(f"{tmp}/w.log", "w"), stderr=subprocess.STDOUT)]
B = "http://127.0.0.1:8777"
c = httpx.Client(base_url=B, headers={"X-CandiPilot": "1"}, timeout=30)
for _ in range(60):
    try:
        c.get("/healthz"); break
    except httpx.HTTPError: time.sleep(0.3)
c.post("/api/auth/signup", json={"email": "camille.martin@exemple.fr", "password": "motdepasse1", "accept_terms": True})
c.put("/api/profile", json={"first_name": "Camille", "last_name": "Martin", "contact_email": "camille.martin@exemple.fr", "phone": "06 12 34 56 78", "city": "Lyon"})
c.post("/api/profile/cv", files={"file": ("CV.pdf", cv_pdf(), "application/pdf")})
c.put("/api/preferences", json={"jobs": ["contrôleur de gestion", "analyste financier"], "locations": ["Lyon", "Télétravail"], "contracts": ["cdi"], "min_score": 70})
offers = [("https://jobs.lever.co/maisonverdier/1", "Contrôleur de gestion", "Maison Verdier", "Lyon"),
          ("https://www.linkedin.com/jobs/view/1", "Analyste financier", "Groupe Arvel", "Lyon"),
          ("https://boards.greenhouse.io/teliora/jobs/2", "Contrôleur de gestion industriel", "Teliora", "Lyon"),
          ("https://careers.nordhal.fr/offres/3", "Analyste financier junior", "Nordhal Énergie", "Lyon"),
          ("https://jobs.ashbyhq.com/plumea/4", "Analyste financier FP&A", "Plumea", "Lyon"),
          ("https://apply.workable.com/sorelia/5", "Contrôleur de gestion", "Sorélia Santé", "Lyon"),
          ("https://jobs.lever.co/kaori/6", "Chef de projet événementiel", "Kaori", "Lyon"),
          ("https://careers.ondine.fr/7", "Contrôleur de gestion", "Ondine Mobilité", "Marseille")]
for url, t, co, loc in offers:
    c.post("/api/offers", json={"url": url, "title": t, "company": co, "location": loc, "description": f"{t} chez {co}. Reporting, budget, Excel."})
for _ in range(80):
    apps = c.get("/api/applications").json()
    if len(apps) >= 6 and all(a["status"] == "queued" for a in apps): break
    time.sleep(0.3)
ext = {"Authorization": "Bearer " + c.post("/api/auth/extension-token").json()["token"]}
form = lambda url, extra=[]: {"url": url, "text": "Postuler", "signals": {}, "elements": [
    {"id": "e1", "tag": "input", "type": "text", "label": "Prénom"}, {"id": "e3", "tag": "input", "type": "email", "label": "E-mail"}] + extra +
    [{"id": "e9", "tag": "button", "type": "submit", "text": "Submit application"}]}
done = {"url": "x", "text": "Thank you for applying! Your application has been received.", "elements": [], "signals": {}}
for _ in range(7):
    j = c.get("/api/agent/next", headers=ext).json()["job"]
    if not j: break
    step = lambda s: c.post("/api/agent/step", headers=ext, json={"application_id": j["application_id"], "snapshot": s}).json()
    co = j["company"]
    if co in ("Maison Verdier", "Teliora"):
        step(form(j["url"])); step(dict(done, url=j["url"] + "/merci"))
    elif co == "Groupe Arvel":
        step(form(j["url"]))
    elif co == "Nordhal Énergie":
        step({"url": "https://careers.nordhal.fr/login", "text": "Connexion", "signals": {"password": True},
              "elements": [{"id": "u", "tag": "input", "type": "email", "label": "E-mail"}, {"id": "p", "tag": "input", "type": "password", "label": "Mot de passe"}]})
    elif co == "Plumea":
        step(form(j["url"], [{"id": "q", "tag": "input", "type": "text", "label": "Quelles sont vos prétentions salariales ?", "required": True}]))
    else:
        break
# Un deuxième compte vide pour les états « nouvel utilisateur ».
c2 = httpx.Client(base_url=B, headers={"X-CandiPilot": "1"}, timeout=30)
c2.post("/api/auth/signup", json={"email": "nouveau@exemple.fr", "password": "motdepasse1", "accept_terms": True})
json.dump({"full": c.cookies.get("cp_session"), "new": c2.cookies.get("cp_session"),
           "sent": [a["id"] for a in c.get("/api/applications").json() if a["status"] == "submitted"][0]}, open(str(Path(__file__).resolve().parent / "cookies.json"), "w"))
print("READY", flush=True)
try:
    while True: time.sleep(5)
finally:
    for p in procs: p.terminate()
