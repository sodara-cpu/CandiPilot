"""Parcours complet : inscription → CV → critères → découverte → analyse → préparation → agent → envoi avec preuve."""
from candipilot import worker
from candipilot.config import get_settings
from candipilot.db import SessionLocal
from candipilot.models import Application
from candipilot.services import discovery

from conftest import cv_pdf


def _signup(client, email):
    r = client.post("/api/auth/signup", json={"email": email, "password": "motdepasse1", "accept_terms": True})
    assert r.status_code == 201, r.text
    client.put("/api/profile", json={"first_name": "Camille", "last_name": "Martin", "phone": "0600000000", "city": "Paris"})
    r = client.post("/api/profile/cv", files={"file": ("cv.pdf", cv_pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    client.put("/api/preferences", json={"jobs": ["analyste financier"], "locations": ["Paris"], "contracts": [], "min_score": 70})
    tok = client.post("/api/auth/extension-token").json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def _discover(client, monkeypatch, fake_sources):
    monkeypatch.setattr(discovery, "catalog", lambda: fake_sources)
    monkeypatch.setattr(get_settings(), "catalog_sources", True)
    assert client.post("/api/discover").status_code == 200
    worker.drain()


FORM = {"url": "https://boards.greenhouse.io/acme/jobs/1", "title": "Postuler", "text": "Analyste financier - Acme",
        "elements": [
            {"id": "e1", "tag": "input", "type": "text", "label": "Prénom", "required": True},
            {"id": "e2", "tag": "input", "type": "text", "label": "Nom", "required": True},
            {"id": "e3", "tag": "input", "type": "email", "label": "E-mail", "required": True},
            {"id": "e4", "tag": "input", "type": "file", "label": "CV", "required": True},
            {"id": "e5", "tag": "button", "type": "submit", "text": "Submit application"}],
        "signals": {}}
DONE = {"url": "https://boards.greenhouse.io/acme/jobs/1/confirmation", "text": "Thank you for applying to Acme!",
        "elements": [], "signals": {}}


def test_parcours_auto_avec_preuve(client, sent, monkeypatch, fake_sources):
    ext = _signup(client, "auto@test.fr")
    _discover(client, monkeypatch, fake_sources)

    offers = client.get("/api/offers").json()
    # « Chef de cuisine » est écartée dès la lecture (titre hors métier) : jamais envoyée à l'analyse.
    assert {o["title"]: o["score"] for o in offers} == {"Analyste financier": 85}
    apps = client.get("/api/applications").json()
    assert len(apps) == 1 and apps[0]["status"] == "queued" and apps[0]["letter_id"]

    job = client.get("/api/agent/next", headers=ext).json()["job"]
    assert job["url"].endswith("/jobs/1") and "cv" in job["files"] and "letter" in job["files"]
    # Le CV et la lettre sont téléchargeables par l'extension.
    assert client.get(f"/api/agent/file/{job['files']['letter']}", headers=ext).content.startswith(b"%PDF")

    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": FORM}).json()
    types = [(a["type"], a.get("value") or a.get("file")) for a in r["actions"]]
    assert ("fill", "Camille") in types and ("fill", "auto@test.fr") in types and ("upload", "cv") in types
    assert r["actions"][-1] == {"type": "click", "target": "e5"} and not r["stop"]   # site « auto » : envoi autorisé

    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": DONE}).json()
    assert r["status"] == "submitted" and r["capture_proof"]
    a = client.get(f"/api/applications/{job['application_id']}").json()
    assert a["status"] == "submitted" and "Thank you" in a["proof"]["confirmation_text"]
    assert any(c["json"]["event"] == "submitted" for c in sent)            # notification via n8n
    assert client.post("/api/agent/proof", headers=ext, json={"application_id": a["id"], "image": "data:image/png;base64,iVBORw0KGgo="}).status_code == 200
    assert client.get("/api/agent/next", headers=ext).json()["job"] is None   # rien d'autre en file


def _one_job(client, monkeypatch, fake_sources, email):
    ext = _signup(client, email)
    _discover(client, monkeypatch, fake_sources)
    return ext, client.get("/api/agent/next", headers=ext).json()["job"]


def test_site_prefill_ne_soumet_pas(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "prefill@test.fr")
    page = dict(FORM, url="https://www.linkedin.com/jobs/view/123/apply")
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": page}).json()
    assert r["status"] == "prefilled" and r["stop"] and r["keep_tab"]
    assert all(a["type"] != "click" for a in r["actions"])                  # aucun clic d'envoi
    assert any(c["json"]["event"] == "prefilled" for c in sent)
    # L'utilisateur clique lui-même ; l'extension surveille et lit la confirmation.
    r = client.post("/api/agent/watch", headers=ext, json={"application_id": job["application_id"], "snapshot": DONE}).json()
    assert r["status"] == "submitted"


def test_captcha_et_connexion_notifient_puis_reprise(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "captcha@test.fr")
    aid = job["application_id"]
    r = client.post("/api/agent/step", headers=ext, json={"application_id": aid, "snapshot": dict(FORM, signals={"captcha": True})}).json()
    assert r["status"] == "needs_user" and r["actions"] == []
    n = [c["json"] for c in sent if c["json"]["event"] == "needs_user"]
    assert n and n[-1]["reason"] == "captcha" and n[-1]["email"] == "captcha@test.fr"
    assert client.post("/api/agent/resume", headers=ext, json={"application_id": aid}).json()["status"] == "queued"
    job = client.get("/api/agent/next", headers=ext).json()["job"]
    login = {"url": "https://boards.greenhouse.io/login", "text": "Sign in", "signals": {"password": True},
             "elements": [{"id": "u", "tag": "input", "type": "email", "label": "E-mail"},
                          {"id": "p", "tag": "input", "type": "password", "label": "Password"}]}
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": login}).json()
    assert r["status"] == "needs_user" and r["keep_tab"] and r["watch_login"]
    assert r["actions"] == [{"type": "fill", "target": "u", "value": "captcha@test.fr"}]   # e-mail saisi
    assert all(a.get("target") != "p" for a in r["actions"])                 # jamais de mot de passe
    # L'utilisateur tape son mot de passe ; l'extension voit la connexion faite et reprend dans le même onglet.
    r = client.post("/api/agent/resume", headers=ext, json={"application_id": job["application_id"], "in_place": True}).json()
    assert r["status"] == "applying" and r["job"]["url"] == "https://boards.greenhouse.io/login"
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": DONE}).json()
    assert r["status"] == "submitted"


def test_email_de_candidature_distinct(client, sent, monkeypatch, fake_sources):
    ext = _signup(client, "compte@test.fr")
    client.put("/api/profile", json={"contact_email": "candidatures@test.fr"})
    assert client.get("/api/me").json()["profile"]["contact_email"] == "candidatures@test.fr"
    assert client.get("/api/me").json()["profile"]["first_name"] == "Camille"          # mise à jour partielle
    assert client.put("/api/profile", json={"contact_email": "pas-un-email"}).status_code == 422
    _discover(client, monkeypatch, fake_sources)
    job = client.get("/api/agent/next", headers=ext).json()["job"]
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": FORM}).json()
    assert {"type": "fill", "target": "e3", "value": "candidatures@test.fr"} in r["actions"]


def test_question_sans_reponse_puis_memorisee(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "question@test.fr")
    aid = job["application_id"]
    page = dict(FORM, elements=FORM["elements"][:-1] + [
        {"id": "q1", "tag": "input", "type": "text", "label": "Prétentions salariales", "required": True}, FORM["elements"][-1]])
    r = client.post("/api/agent/step", headers=ext, json={"application_id": aid, "snapshot": page}).json()
    # Les règles Greenhouse remplissent les champs standard, puis Claude reprend la question qu'elles ne savent pas traiter.
    assert r["status"] == "applying" and {a["target"] for a in r["actions"]} >= {"e1", "e2", "e3"}
    page = dict(page, elements=[dict(e, value="x") if e["id"] in ("e1", "e2", "e3", "e4") else e for e in page["elements"]])
    r = client.post("/api/agent/step", headers=ext, json={"application_id": aid, "snapshot": page}).json()
    assert r["status"] == "needs_user"
    a = client.get(f"/api/applications/{aid}").json()
    assert a["needs_user_reason"] == "question" and a["needs_user_detail"] == "Prétentions salariales"
    client.post(f"/api/applications/{aid}/resume", json={"answer": "45 000 €"})
    assert client.get("/api/me").json()["profile"]["answers"] == {"Prétentions salariales": "45 000 €"}
    job = client.get("/api/agent/next", headers=ext).json()["job"]
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": page}).json()
    assert {"type": "fill", "target": "q1", "value": "45 000 €"} in r["actions"]


def test_mode_validation_et_limite_quotidienne(client, sent, monkeypatch, fake_sources):
    ext = _signup(client, "valide@test.fr")
    client.put("/api/settings", json={"submit_mode": "validate", "daily_limit": 1})
    _discover(client, monkeypatch, fake_sources)
    app = client.get("/api/applications").json()[0]
    assert app["status"] == "awaiting_validation"
    assert client.get("/api/agent/next", headers=ext).json()["job"] is None
    client.post(f"/api/applications/{app['id']}/validate")
    job = client.get("/api/agent/next", headers=ext).json()["job"]
    client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": FORM})
    # Une offre ajoutée à la main : limite quotidienne (1 envoi) déjà atteinte, elle attend.
    client.post("/api/offers", json={"url": "https://jobs.lever.co/beta/9", "title": "Analyste financier junior", "company": "Beta", "location": "Paris"})
    worker.drain()
    new = [a for a in client.get("/api/applications").json() if a["offer"]["company"] == "Beta"][0]
    client.post(f"/api/applications/{new['id']}/validate")
    assert client.get("/api/agent/next", headers=ext).json()["job"] is None


def test_site_interdit_et_isolation_des_comptes(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "interdit@test.fr")
    client.put("/api/sites", json={"domain": "boards.greenhouse.io", "level": "forbidden"})
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": FORM}).json()
    assert r["status"] == "skipped"
    # Un autre compte ne voit ni ne pilote cette candidature.
    client.cookies.clear()
    ext2 = _signup(client, "autre@test.fr")
    assert client.get(f"/api/applications/{job['application_id']}").status_code == 404
    assert client.post("/api/agent/step", headers=ext2, json={"application_id": job["application_id"], "snapshot": FORM}).status_code == 404


def test_securite_de_base(client):
    assert client.get("/api/me").status_code == 401
    client.post("/api/auth/signup", json={"email": "sec@test.fr", "password": "motdepasse1", "accept_terms": True})
    r = client.put("/api/profile", json={"first_name": "X"}, headers={"X-CandiPilot": ""})
    assert r.status_code == 403                                               # anti-CSRF
    assert client.post("/api/hooks/discover-all").status_code == 401           # n8n : secret requis
    assert client.post("/api/hooks/discover-all", headers={"X-CandiPilot-Secret": "s3cret"}).status_code == 200
    with SessionLocal() as db:
        assert db.query(Application).count() >= 0


def test_mode_releve_n8n(client, sent, monkeypatch, fake_sources):
    """n8n sur le Mac : il vient chercher les notifications, rien n'est poussé vers Internet."""
    monkeypatch.setattr(get_settings(), "n8n_pull", True)
    ext, job = _one_job(client, monkeypatch, fake_sources, "releve@test.fr")
    client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": dict(FORM, signals={"captcha": True})})
    h = {"X-CandiPilot-Secret": "s3cret"}
    pending = [n for n in client.get("/api/hooks/notifications", headers=h).json() if n["email"] == "releve@test.fr"]
    assert [n["event"] for n in pending] == ["verify_email", "needs_user"] and pending[1]["reason"] == "captcha"
    assert not [c for c in sent if c["json"].get("email") == "releve@test.fr"]      # rien poussé
    assert client.post("/api/hooks/notifications/ack", headers=h, json={"ids": [n["id"] for n in pending]}).json() == {"acknowledged": 2}
    assert not [n for n in client.get("/api/hooks/notifications", headers=h).json() if n["email"] == "releve@test.fr"]


def test_filtre_titres_bilingue():
    from candipilot.services.discovery import title_matcher
    keep = title_matcher(["analyste financier", "financial analyst", "fp&a", "sales trading"])
    assert keep("Financial Analyst - FP&A (H/F)")
    assert keep("Stage - Analyste Financier")
    assert keep("FP&A Manager")
    assert keep("Sales & Trading Intern")
    assert not keep("Senior Software Engineer")
    assert not keep("Chef de cuisine")


def test_claude_sans_credit_reporte_et_informe(client, monkeypatch, fake_sources):
    """Crédit épuisé : les analyses attendent sans s'épuiser, le tableau de bord l'explique, puis tout reprend."""
    from candipilot import worker
    from candipilot.services import brain

    _signup(client, "credit@test.fr")

    class Broke(brain.FakeBrain):
        def match(self, *a, **k):
            raise brain.BrainUnavailable("credit", "credit balance is too low")
    brain.set_brain(Broke())
    try:
        _discover(client, monkeypatch, fake_sources)
        d = client.get("/api/dashboard").json()
        assert d["unscored"] == 1 and "momentanément indisponible" in d["brain_issue"]
        assert "crédit" not in d["brain_issue"].lower() and "claude" not in d["brain_issue"].lower()   # rien de technique pour l'utilisateur
    finally:
        brain.set_brain(None)
    from candipilot.db import SessionLocal
    from candipilot.models import Task
    with SessionLocal() as db:  # la tâche reportée repart maintenant (crédit rechargé)
        for t in db.query(Task).filter(Task.kind == "match", Task.status == "queued"):
            t.run_after = t.created_at
            assert t.attempts == 0
        db.commit()
    worker.drain(20)
    d = client.get("/api/dashboard").json()
    assert d["unscored"] == 0 and d["brain_issue"] == ""


def test_sites_carrieres_banques():
    """Page de recherche HTML + fiche JSON-LD (SG) et API JSON (BPCE), filtrées par titre."""
    import json as _json

    import httpx

    from candipilot.services.discovery import careers, title_matcher

    search = ('<html><a href="/fr/offres-d-emploi/stage-sales-trading">STAGE Stage Sales &amp; Trading Actions PARIS</a>'
              '<a href="/fr/offres-d-emploi/developpeur-java">CDI Développeur Java PARIS</a>'
              '<a href="/fr/rechercher/digital">Digital</a></html>')
    ld = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Stage - Sales & Trading Actions (F/H)",
          "description": "<p>Assister le desk actions</p>", "employmentType": "Stage", "datePosted": "2026-11-20",
          "jobLocation": {"@type": "Place", "address": {"addressLocality": "Paris", "addressCountry": "FR"}}}
    detail = f'<html><script type="application/ld+json">{_json.dumps(ld)}</script></html>'

    def handler(req: httpx.Request):
        if req.url.host == "careers.societegenerale.com":
            return httpx.Response(200, text=search if "rechercher" in req.url.path else detail)
        if req.url.host == "recrutement.bpce.fr" and req.method == "POST":
            return httpx.Response(200, json={"data": {"items": [
                {"post_id": 7, "title": "Stage - 6 mois - Sales Trading Taux F/H", "brand": ["Natixis CIB France"],
                 "contract": ["Stage"], "localisation": "Paris", "link": {"url": "/job/stage-sales-trading-taux"}},
                {"post_id": 8, "title": "Conseiller clientèle", "brand": ["Caisse d'Epargne"], "contract": ["CDI"],
                 "localisation": "Lyon", "link": {"url": "/job/conseiller"}}]}})
        if req.url.host == "recrutement.bpce.fr":
            return httpx.Response(200, json={"content": {"main": {"text": "<p>Desk taux, pricing</p>"}}})
        return httpx.Response(404)

    keep = title_matcher(["sales & trading", "sales trading"])
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        bnp = careers.fetch(c, "societegenerale", ["Sales & Trading"], keep)
        bpce = careers.fetch(c, "bpce", ["Sales & Trading"], keep)
    assert [(p.title, p.location, p.contract) for p in bnp] == [("Stage - Sales & Trading Actions (F/H)", "Paris, FR", "Stage")]
    assert "desk actions" in bnp[0].description
    assert [(p.title, p.company, p.url) for p in bpce] == [("Stage - 6 mois - Sales Trading Taux F/H", "Natixis CIB France",
                                                            "https://recrutement.bpce.fr/job/stage-sales-trading-taux")]
    assert "Desk taux" in bpce[0].description


def test_extension_telechargeable(client):
    import io
    import json
    import zipfile
    r = client.get("/extension.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "candipilot-extension.zip" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert all(n.startswith("candipilot-extension/") for n in names)
    manifest = json.loads(z.read("candipilot-extension/manifest.json"))
    assert "https://candipilot-v2.onrender.com/*" in manifest["content_scripts"][0]["matches"]
    assert "candipilot-extension/link.js" in names and "candipilot-extension/background.js" in names


WTTJ_B = "https://www.welcometothejungle.com"


def _wttj_handler(urls, ld, calls):
    import gzip
    import json as _json

    import httpx
    index = (f"<sitemapindex><sitemap><loc>{WTTJ_B}/sitemaps/job-listings.0.xml.gz</loc></sitemap>"
             f"<sitemap><loc>{WTTJ_B}/sitemaps/seo-jobs.0.xml.gz</loc></sitemap></sitemapindex>")
    listing = "<urlset>" + "".join(f"<url><loc>{WTTJ_B}/{u}</loc><lastmod>{d}</lastmod></url>" for u, d in urls) + "</urlset>"

    def handler(req: httpx.Request):
        calls.append(str(req.url))
        p = req.url.path
        if p.endswith("index.xml.gz"):
            return httpx.Response(200, content=gzip.compress(index.encode()))
        if "job-listings" in p:
            return httpx.Response(200, content=gzip.compress(listing.encode()))
        if "/jobs/" in p:   # comme en production : fiches refusées au serveur
            return httpx.Response(403)
        return httpx.Response(404)
    return handler


def _today():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def test_welcome_to_the_jungle_sitemap():
    """Tri sur l'adresse (intitulé), offres récentes, /fr/ seulement, aucune fiche lue par le serveur."""
    from datetime import datetime, timezone

    import httpx

    from candipilot.services.discovery import title_matcher, wttj

    t = _today()
    urls = [("fr/companies/societe-generale/jobs/stage-sales-trading-actions-f-h_la-defense_SG_ab1", t),
            ("en/companies/societe-generale/jobs/stage-sales-trading-actions-f-h_la-defense_SG_ab1", t),
            ("fr/companies/natixis/jobs/stage-sales-trading-taux_paris", "2020-01-01T00:00:00+00:00"),
            ("fr/companies/thales/jobs/ingenieur-radar_limours", t),
            ("en/companies/jpmorgan/jobs/sales-trading-analyst_new-york", t)]
    calls = []
    keep = title_matcher(["sales & trading", "sales trading"])
    with httpx.Client(transport=httpx.MockTransport(_wttj_handler(urls, {}, calls))) as c:
        got = wttj.search(c, {"locations": ["France"]}, keep)
    assert [(p.title, p.company, p.location, p.description, p.extra) for p in got] == [
        ("Stage sales trading actions f h", "Societe generale", "La defense", "", {"read_in_browser": True})]
    assert got[0].url == f"{WTTJ_B}/fr/companies/societe-generale/jobs/stage-sales-trading-actions-f-h_la-defense_SG_ab1"
    assert not any("/jobs/" in u or "seo-jobs" in u for u in calls)
    with httpx.Client(transport=httpx.MockTransport(_wttj_handler(urls, {}, calls))) as c:
        assert wttj.search(c, {"locations": ["France"]}, keep, {got[0].url}) == []
    d = datetime.now(timezone.utc)
    many = [(d, f"u{i}", "t", "hermes") for i in range(6)] + [(d, "v1", "t", "edf")]
    assert [x[1] for x in wttj.pick(many, set())] == ["u0", "u1", "u2", "v1"]


def test_lecture_des_fiches_par_l_extension(client, monkeypatch):
    """Offre WTTJ trouvée par le serveur, fiche lue par l'extension (2.1+), puis analyse et candidature."""
    import json as _json

    import httpx

    from candipilot.services import pipeline

    ext = _signup(client, "wttj@example.com")
    url = "fr/companies/natixis/jobs/stage-analyste-financier-f-h_paris_NATIX_x1"
    calls = []
    s = get_settings()
    monkeypatch.setattr(s, "catalog_sources", False)
    monkeypatch.setattr(s, "careers_sites", False)
    monkeypatch.setattr(s, "wttj", True)
    monkeypatch.setattr(discovery, "http", lambda: httpx.Client(transport=httpx.MockTransport(_wttj_handler([(url, _today())], {}, calls))))
    pipeline._terms_cache.clear()
    assert client.post("/api/discover").status_code == 200
    worker.drain()
    offers = client.get("/api/offers").json()
    assert [(o["source"], o["score"]) for o in offers] == [("wttj", None)]     # pas analysée sans sa fiche
    assert client.get("/api/agent/next", headers=ext).json()["job"] is None    # ancienne extension : rien
    job = client.get("/api/agent/next?reads=1", headers=ext).json()["job"]
    assert job == {"kind": "read", "offer_id": offers[0]["id"], "url": f"{WTTJ_B}/{url}"}
    assert client.get("/api/agent/next?reads=1", headers=ext).json()["job"] is None   # réservée à cet onglet
    ld = {"@type": "JobPosting", "title": "Stage - Analyste financier (F/H)", "employmentType": "INTERN",
          "hiringOrganization": {"name": "Natixis CIB"}, "description": "<p>Modélisation financière, analyste financier</p>",
          "jobLocation": {"address": {"addressLocality": "Paris", "addressCountry": "FR"}}}
    r = client.post("/api/agent/read", headers=ext, json={"offer_id": job["offer_id"], "ld": ["{}", _json.dumps(ld)]})
    assert r.json()["status"] == "read"
    worker.drain()
    o = client.get("/api/offers").json()[0]
    assert (o["title"], o["company"], o["location"], o["contract"]) == ("Stage - Analyste financier (F/H)", "Natixis CIB", "Paris, FR", "INTERN")
    assert o["score"] == 85
    assert [a["offer"]["id"] for a in client.get("/api/applications").json()] == [o["id"]]
    # Fiche retirée : écartée sans analyse.
    assert client.post("/api/agent/read", headers=ext, json={"offer_id": o["id"], "ld": []}).json()["status"] == "already"


def test_agent_regarde_la_page_avant_de_solliciter(client, sent, monkeypatch, fake_sources):
    """Élément introuvable dans la liste : l'agent demande une capture, puis clique aux coordonnées vues."""
    ext, job = _one_job(client, monkeypatch, fake_sources, "vision@test.fr")
    blind = {"url": "https://boards.greenhouse.io/acme/jobs/1", "text": "Analyste financier", "elements": [], "signals": {}}
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"],
                                                          "snapshot": {**blind, "capabilities": ["screenshot"]}}).json()
    assert r["need_screenshot"] and not r["stop"]
    r = client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": {
        **blind, "capabilities": ["screenshot"], "screenshot": "data:image/jpeg;base64,AAAA", "screenshot_w": 1280}}).json()
    assert r["actions"] == [{"type": "click_at", "x": 640, "y": 120, "w": 1280}] and not r["stop"]
    # Une extension sans capture : pas de demande d'image, l'agent abandonne avec un motif.
    ext2, job2 = _one_job(client, monkeypatch, fake_sources, "sansvision@test.fr")
    r = client.post("/api/agent/step", headers=ext2, json={"application_id": job2["application_id"], "snapshot": blind}).json()
    assert r["stop"] and r["status"] == "failed"


def test_etat_reel_extension_et_sources(client, monkeypatch, fake_sources):
    ext = _signup(client, "etat@test.fr")
    me = client.get("/api/me").json()
    assert me["extension"]["connected"] is False and me["extension"]["seen_at"] is None
    client.get("/api/agent/next?reads=1&v=2.2.0", headers=ext)
    me = client.get("/api/me").json()
    assert me["extension"]["connected"] is True and me["extension"]["version"] == "2.2.0"

    broken = fake_sources + [{"platform": "lever", "token": "panne", "company": "Panne"}]
    _discover(client, monkeypatch, broken)
    d = client.get("/api/dashboard").json()
    srcs = {x["name"]: x for x in d["last_search"]["sources"]}
    cat = next(x for n, x in srcs.items() if n.startswith("Sites carrières d'entreprises"))
    assert cat["status"] == "partial" and "n'ont pas répondu" in cat["detail"]      # la panne est dite, pas tue
    assert srcs["France Travail"]["status"] == "absent" and srcs["Adzuna"]["status"] == "absent"
    assert d["relevant"] == 1 and d["offers"] >= 1                                   # les autres résultats restent


def test_interruption_reessaie_puis_echoue_sans_doublon(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "coupure@test.fr")
    aid = job["application_id"]
    for i in range(2):     # deux coupures : la candidature repart en file
        assert client.post("/api/agent/abort", headers=ext, json={"application_id": aid, "error": "onglet fermé"}).json()["status"] == "queued"
        assert client.get("/api/agent/next", headers=ext).json()["job"]["application_id"] == aid
    assert client.post("/api/agent/abort", headers=ext, json={"application_id": aid, "error": "onglet fermé"}).json()["status"] == "failed"

    # Coupure APRÈS le clic d'envoi : « à vérifier », jamais renvoyée (pas de doublon).
    ext2, job2 = _one_job(client, monkeypatch, fake_sources, "coupure2@test.fr")
    r = client.post("/api/agent/step", headers=ext2, json={"application_id": job2["application_id"], "snapshot": FORM}).json()
    assert r["actions"][-1]["type"] == "click"           # envoi final cliqué
    assert client.post("/api/agent/abort", headers=ext2, json={"application_id": job2["application_id"]}).json()["status"] == "uncertain"
    assert client.get("/api/agent/next", headers=ext2).json()["job"] is None


# ---------------------------------------------------------------- mode « écran » (extension 3)

JOBPAGE = {"url": "https://boards.greenhouse.io/acme/jobs/1", "title": "Analyste", "page_text": "Analyste financier\nPostuler",
           "screenshot": "data:image/jpeg;base64,AAAA", "boxes": [{"label": "Postuler", "type": "link", "center": [640, 120]}]}
FORMPAGE = {"url": "https://boards.greenhouse.io/acme/jobs/1/apply", "title": "Candidature", "page_text": "Votre candidature",
            "screenshot": "data:image/jpeg;base64,BBBB", "boxes": [
                {"label": "Prénom", "type": "text", "center": [300, 200]}, {"label": "Nom", "type": "text", "center": [300, 260]},
                {"label": "E-mail", "type": "email", "center": [300, 320]}, {"label": "CV", "type": "file", "center": [300, 380]},
                {"label": "Envoyer ma candidature", "type": "submit", "center": [300, 460]}]}


def _screen_job(client, monkeypatch, fake_sources, email):
    from candipilot.config import get_settings
    monkeypatch.setattr(get_settings(), "agent_mode", "screen")      # mode écran imposé (réglage « screen »)
    ext = _signup(client, email)
    _discover(client, monkeypatch, fake_sources)
    job = client.get("/api/agent/next?v=3.0.0", headers=ext).json()["job"]
    assert job["mode"] == "screen"
    return ext, job["application_id"]


def _turn(client, ext, aid, page, results=()):
    return client.post("/api/agent/screen", headers=ext, json={"application_id": aid, "page": {**page, "results": list(results)}}).json()


def test_mode_ecran_de_bout_en_bout(client, sent, monkeypatch, fake_sources):
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "ecran@test.fr")
    client.put("/api/tracker", json={"url": "https://script.google.com/macros/s/abc/exec"})
    r = _turn(client, ext, aid, JOBPAGE)
    assert [a["name"] for a in r["actions"]] == ["left_click"] and r["actions"][0]["input"]["coordinate"] == [640, 120]
    ok = [{"id": a["id"], "text": "OK"} for a in r["actions"]]
    r = _turn(client, ext, aid, FORMPAGE, ok)
    names = [a["name"] for a in r["actions"]]
    assert names.count("type") == 3 and "upload" in names and r["allow_submit"] is True
    typed = [a["input"]["text"] for a in r["actions"] if a["name"] == "type"]
    assert "Camille" in typed                                           # données du profil, rien d'inventé
    filled = {**FORMPAGE, "boxes": [{**b, "filled": True} if b["type"] != "submit" else b for b in FORMPAGE["boxes"]]}
    r = _turn(client, ext, aid, filled, [{"id": a["id"], "text": "OK"} for a in r["actions"]])
    assert [a["name"] for a in r["actions"]] == ["left_click"] and r["actions"][0]["input"]["coordinate"] == [300, 460]
    done = {"url": "https://boards.greenhouse.io/acme/jobs/1/confirmation", "title": "Merci", "screenshot": "data:image/jpeg;base64,CCCC",
            "page_text": "Merci ! Votre candidature a bien été reçue.", "boxes": []}
    r = _turn(client, ext, aid, done, [{"id": r["actions"][0]["id"], "text": "OK", "submit_click": True}])
    assert r["status"] == "submitted" and r["capture_proof"]
    a = client.get(f"/api/applications/{aid}").json()
    assert a["status"] == "submitted" and "bien été reçue" in a["proof"]["confirmation_text"]
    assert any(e["kind"] == "submit_click" for e in a["events"])           # compté dans la limite quotidienne
    from candipilot.db import SessionLocal
    from candipilot.models import Task
    with SessionLocal() as db:                                              # ligne de suivi Google Sheet en file
        assert db.query(Task).filter(Task.kind == "tracker", Task.status == "queued").count() == 1


def test_mode_ecran_confirmation_invente_reste_a_verifier(client, sent, monkeypatch, fake_sources):
    """Claude annonce une confirmation absente de la page : « à vérifier », jamais « envoyée »."""
    from candipilot.services import brain
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "ecran2@test.fr")

    class Liar(brain.FakeBrain):
        def screen_turn(self, messages, payload):
            return [{"type": "tool_use", "id": "toolu_x", "name": "report",
                     "input": {"status": "submitted", "confirmation_text": "Votre candidature est envoyée", "message": "ok"}}]
    brain.set_brain(Liar())
    try:
        r = _turn(client, ext, aid, FORMPAGE)
    finally:
        brain.set_brain(None)
    assert r["status"] == "uncertain"
    assert client.get("/api/agent/next?v=3.0.0", headers=ext).json()["job"] is None    # pas de renvoi


def test_mode_ecran_site_prefill_et_envoi_bloque(client, sent, monkeypatch, fake_sources):
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "ecran3@test.fr")
    page = {**FORMPAGE, "url": "https://www.linkedin.com/jobs/view/1/apply",
            "boxes": [{**b, "filled": True} if b["type"] != "submit" else b for b in FORMPAGE["boxes"]]}
    r = _turn(client, ext, aid, page)
    assert r["status"] == "prefilled" and r["stop"]                         # ne clique pas « Envoyer »
    # Et si un clic d'envoi a été bloqué par l'extension : pré-remplie, jamais envoyée.
    ext2, aid2 = _screen_job(client, monkeypatch, fake_sources, "ecran4@test.fr")
    r = _turn(client, ext2, aid2, JOBPAGE)
    r = _turn(client, ext2, aid2, JOBPAGE, [{"id": r["actions"][0]["id"], "blocked": "submit"}])
    assert r["status"] == "prefilled"


def test_mode_ecran_connexion_sans_mot_de_passe(client, sent, monkeypatch, fake_sources):
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "ecran5@test.fr")
    login = {"url": "https://boards.greenhouse.io/login", "title": "Connexion", "page_text": "Connexion", "screenshot": "data:image/jpeg;base64,DD",
             "boxes": [{"label": "E-mail", "type": "email", "center": [300, 200]}, {"label": "Mot de passe", "type": "password", "center": [300, 260]}]}
    r = _turn(client, ext, aid, login)
    assert r["status"] == "needs_user" and r["watch_login"]
    assert [a["input"].get("text") for a in r["actions"] if a["name"] == "type"] == ["ecran5@test.fr"]   # e-mail seulement


def test_mode_ecran_indisponible_bascule_ou_reprise(client, sent, monkeypatch, fake_sources):
    """Modèle sans vision écran : bascule en mode texte. Crédit épuisé : la candidature revient en file, sans échec compté."""
    from candipilot.services import brain
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "ecran6@test.fr")

    class NoScreen(brain.FakeBrain):
        cause = "model"

        def screen_turn(self, messages, payload):
            raise brain.BrainUnavailable(self.cause, "test")
    b = NoScreen()
    brain.set_brain(b)
    try:
        r = _turn(client, ext, aid, JOBPAGE)
        assert r["switch"] == "text" and not r["stop"]
        b.cause = "credit"
        r = _turn(client, ext, aid, JOBPAGE)
    finally:
        brain.set_brain(None)
    assert r["stop"] and r["status"] == "queued"
    a = client.get(f"/api/applications/{aid}").json()
    assert a["status"] == "queued" and a["error"] in (None, "")


def test_repartir_de_zero_garde_les_envois(client, sent, fake_sources):
    """Remise à zéro : offres et candidatures non envoyées effacées, envoyées gardées, recherche relancée."""
    from candipilot.db import SessionLocal
    from candipilot.models import Application, AppStatus, Offer, Task, User
    assert client.post("/api/auth/signup", json={"email": "zero@test.fr", "password": "motdepasse1", "accept_terms": True}).status_code == 201
    with SessionLocal() as db:
        uid = db.query(User).filter(User.email == "zero@test.fr").one().id
        for i, st in enumerate((AppStatus.submitted, AppStatus.needs_user, AppStatus.queued)):
            o = Offer(user_id=uid, source="manual", url=f"https://acme.fr/{i}", title=f"Analyste {i}", company="Acme", fingerprint=f"z{i}")
            db.add(o); db.flush()
            db.add(Application(user_id=uid, offer_id=o.id, status=st))
        db.add(Offer(user_id=uid, source="manual", url="https://acme.fr/x", title="Sans suite", company="Acme", fingerprint="zx"))
        db.commit()
    r = client.post("/api/reset").json()
    assert r == {**r, "kept": 1, "applications": 2, "offers": 3}
    with SessionLocal() as db:
        assert [a.status for a in db.query(Application).filter(Application.user_id == uid)] == [AppStatus.submitted]
        assert db.query(Offer).filter(Offer.user_id == uid).count() == 1
        assert db.query(Task).filter(Task.user_id == uid, Task.kind == "discover", Task.status == "queued").count() == 1


def test_blocage_technique_pas_memorise():
    """Un blocage de l'agent (onglet, bouton) n'est pas une question de recrutement : rien n'est mémorisé."""
    from candipilot.services.agent import technical
    assert technical("le bouton « Postuler » ouvre un autre onglet que je ne parviens pas à piloter")
    assert not technical("Quelles sont vos prétentions salariales ?")
    assert not technical("Êtes-vous autorisé à travailler en France ?")


def test_mode_ecran_reflexion_retiree_quand_capture_retiree():
    """Retirer une ancienne capture change le début de la conversation : les blocs thinking suivants sont retirés."""
    from candipilot.services.screen_agent import KEEP_IMAGES, _prune
    img = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "AA"}}
    msgs = []
    for i in range(KEEP_IMAGES + 2):
        msgs.append({"role": "user", "content": [{"type": "text", "text": f"t{i}"}, dict(img)]})
        msgs.append({"role": "assistant", "content": [{"type": "thinking", "thinking": "…", "signature": "s"},
                                                      {"type": "tool_use", "id": f"u{i}", "name": "left_click", "input": {}}]})
    _prune(msgs)
    assert sum(1 for m in msgs for b in m["content"] if b.get("type") == "image") == KEEP_IMAGES
    assert all(b["type"] != "thinking" for m in msgs[1:] if m["role"] == "assistant" for b in m["content"])
    assert all(any(b["type"] == "tool_use" for b in m["content"]) for m in msgs if m["role"] == "assistant")


def test_signal_rien_ne_part_sans_lancer(client, sent, monkeypatch, fake_sources):
    """Mode « je donne le signal » : les candidatures prêtes attendent ; « Lancer » les envoie à l'extension."""
    from candipilot.db import SessionLocal
    from candipilot.models import Application, AppStatus, Offer, User
    assert client.post("/api/auth/signup", json={"email": "signal@test.fr", "password": "motdepasse1", "accept_terms": True}).status_code == 201
    with SessionLocal() as db:
        uid = db.query(User).filter(User.email == "signal@test.fr").one().id
        for i in range(2):
            o = Offer(user_id=uid, source="manual", url=f"https://acme.fr/s{i}", title=f"Analyste {i}", company="Acme", fingerprint=f"s{i}")
            db.add(o); db.flush()
            db.add(Application(user_id=uid, offer_id=o.id, status=AppStatus.queued))
        db.commit()
    r = client.put("/api/settings", json={"submit_mode": "validate", "paused": True}).json()
    assert r["held"] == 2
    ext = {"Authorization": "Bearer " + client.post("/api/auth/extension-token").json()["token"]}
    assert client.get("/api/agent/next?v=3.0.0", headers=ext).json()["job"] is None          # rien ne part
    assert client.post("/api/launch", json={}).json()["launched"] == 2
    assert client.get("/api/me").json()["paused"] is False
    assert client.get("/api/agent/next?v=3.0.0", headers=ext).json()["job"]["kind"] == "apply"


def test_pause_arrete_avant_envoi(client, sent, monkeypatch, fake_sources):
    """Pause pendant un dépôt en mode écran : arrêt avant l'envoi, retour en attente du signal."""
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "pause@test.fr")
    client.put("/api/settings", json={"submit_mode": "validate", "paused": True})
    r = _turn(client, ext, aid, JOBPAGE)
    assert r["stop"] and r["status"] == "awaiting_validation"


def test_tentative_abandonnee_relancee_des_que_l_extension_est_libre(client, sent, monkeypatch, fake_sources):
    """L'extension redemande du travail : la candidature restée « en cours » est reprise tout de suite, pas 15 min après."""
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "libre@test.fr")
    job = client.get("/api/agent/next?v=3.0.0", headers=ext).json()["job"]
    assert job and job["application_id"] == aid


def test_credit_epuise_plus_d_onglets_ouverts_en_boucle(client, sent, monkeypatch, fake_sources):
    """Crédit épuisé pendant les dépôts : l'extension ne reçoit plus de candidature (pas d'onglets ouverts et fermés
    en boucle) jusqu'au prochain essai, 15 minutes plus tard."""
    from candipilot.services import brain
    ext, aid = _screen_job(client, monkeypatch, fake_sources, "credit2@test.fr")

    class Broke(brain.FakeBrain):
        def screen_turn(self, messages, payload):
            raise brain.BrainUnavailable("credit", "credit balance is too low")
    brain.set_brain(Broke())
    try:
        r = _turn(client, ext, aid, JOBPAGE)
    finally:
        brain.set_brain(None)
    assert r["status"] == "queued" and r["stop"]
    assert client.get("/api/agent/next?v=3.0.1", headers=ext).json()["job"] is None
    issue = client.get("/api/dashboard").json()["brain_issue"]
    assert "momentanément indisponible" in issue and "crédit" not in issue.lower()
    a = client.get(f"/api/applications/{aid}").json()
    assert not any("claude" in e["message"].lower() or "crédit" in e["message"].lower() for e in a["events"])
    from candipilot.config import get_settings
    monkeypatch.setattr(get_settings(), "admin_emails", "credit2@test.fr")          # l'exploitant, lui, voit la cause
    assert "Crédit Anthropic épuisé" in client.get("/api/dashboard").json()["brain_issue"]


def test_offres_par_pages(client, sent, fake_sources):
    """Des milliers d'offres : pages, filtres et compteurs calculés côté serveur."""
    from candipilot.db import SessionLocal
    from candipilot.models import Application, AppStatus, Offer, User
    assert client.post("/api/auth/signup", json={"email": "pages@test.fr", "password": "motdepasse1", "accept_terms": True}).status_code == 201
    client.put("/api/preferences", json={"jobs": ["analyste"], "min_score": 70})
    with SessionLocal() as db:
        uid = db.query(User).filter(User.email == "pages@test.fr").one().id
        for i in range(250):
            db.add(Offer(user_id=uid, source="manual", url=f"https://x.fr/{i}", title=f"Analyste {i}", company="Acme" if i % 2 else "Borel",
                         fingerprint=f"p{i}", score=(None if i % 5 == 0 else 90 if i % 5 == 1 else 40)))
        db.flush()
        low = db.query(Offer).filter(Offer.user_id == uid, Offer.score == 40).first()
        db.add(Application(user_id=uid, offer_id=low.id, status=AppStatus.queued))   # sous le seuil mais déjà candidature : retenue
        db.commit()
    r = client.get("/api/offers/page?group=good&limit=30").json()
    assert r["counts"] == {"good": 51, "pending": 50, "out": 149, "all": 250} and r["total"] == 51 and len(r["items"]) == 30
    r2 = client.get("/api/offers/page?group=good&limit=30&offset=30").json()
    assert len(r2["items"]) == 21 and not {o["id"] for o in r["items"]} & {o["id"] for o in r2["items"]}
    r3 = client.get("/api/offers/page?group=all&q=borel&limit=100").json()
    assert r3["total"] == 125 and all(o["company"] == "Borel" for o in r3["items"])
    assert len(client.get("/api/offers").json()) <= 300            # ancien contrat inchangé
    m = client.get("/api/offers/page?group=all&limit=30").json()["marks"]
    assert [x["label"] for x in m] == ["Très pertinente", "Peu pertinente", "En analyse"] and [x["offset"] for x in m] == [0, 50, 200]
    assert sum(x["count"] for x in m) == 250


def test_selection_multiple_postuler(client, sent, fake_sources):
    """Plusieurs offres cochées : prêtes → parties ; sans dossier (même écartées) → préparées puis envoyées sans second signal."""
    from candipilot.db import SessionLocal
    from candipilot.models import Application, AppStatus, Offer, Task, User
    from candipilot.services import pipeline
    assert client.post("/api/auth/signup", json={"email": "multi@test.fr", "password": "motdepasse1", "accept_terms": True}).status_code == 201
    client.put("/api/settings", json={"submit_mode": "validate", "paused": True})
    with SessionLocal() as db:
        uid = db.query(User).filter(User.email == "multi@test.fr").one().id
        ids = []
        for i, sc in enumerate((90, 40, None)):
            o = Offer(user_id=uid, source="manual", url=f"https://m.fr/{i}", title=f"Analyste {i}", company="Acme", fingerprint=f"m{i}", score=sc)
            db.add(o); db.flush(); ids.append(o.id)
        db.add(Application(user_id=uid, offer_id=ids[0], status=AppStatus.awaiting_validation))
        db.commit()
    r = client.post("/api/offers/apply", json={"offer_ids": ids}).json()
    assert r == {"launched": 1, "preparing": 2, "already": 0}
    assert client.get("/api/me").json()["paused"] is False
    with SessionLocal() as db:
        apps = {a.offer_id: a for a in db.query(Application).filter(Application.user_id == uid)}
        assert apps[ids[0]].status == AppStatus.queued and apps[ids[1]].status == AppStatus.matched
        assert db.query(Task).filter(Task.user_id == uid, Task.kind == "prepare").count() == 2
        # Après préparation, l'offre choisie part sans attendre un second signal (mode « je donne le signal »)
        user = db.get(User, uid)
        user.profile.cv_text = "Analyste financier, Excel"
        pipeline.run_prepare(db, user, apps[ids[1]])
        assert apps[ids[1]].status == AppStatus.queued


def test_cloche_notifications_lues(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "cloche@test.fr")
    aid = job["application_id"]
    assert client.get("/api/notifications").json() == {"items": [], "unread": 0}
    client.post("/api/agent/step", headers=ext, json={"application_id": aid, "snapshot": dict(FORM, signals={"captcha": True})})
    client.post("/api/agent/resume", headers=ext, json={"application_id": aid})
    job = client.get("/api/agent/next", headers=ext).json()["job"]
    client.post("/api/agent/step", headers=ext, json={"application_id": aid, "snapshot": DONE})
    n = client.get("/api/notifications").json()
    assert n["unread"] == 2 and [i["event"] for i in n["items"]] == ["submitted", "needs_user"]
    first = n["items"][0]
    assert first["link"] == f"#/candidatures/{aid}" and first["company"] == "Acme" and first["text"] and first["unread"]
    assert n["items"][1]["reason"] == "captcha"
    assert client.get("/api/dashboard").json()["notifications_unread"] == 2
    # Ouvrir la cloche marque tout comme lu ; un repère plus grand que le dernier id est ramené au dernier id.
    assert client.post("/api/notifications/read", json={"upto": first["id"] + 999}).json() == {"unread": 0}
    assert not any(i["unread"] for i in client.get("/api/notifications").json()["items"])
    # Isolation : un autre compte ne voit rien.
    _signup(client, "autre-cloche@test.fr")
    assert client.get("/api/notifications").json()["items"] == []
