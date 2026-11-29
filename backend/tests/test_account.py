"""Compte : mot de passe oublié, changement de mot de passe et d'e-mail, sessions, export, CRUD."""
import re

from fastapi.testclient import TestClient

from candipilot.main import app
from test_flow import DONE, _discover, _one_job, _signup


def _link(sent):
    m = [c["json"] for c in sent if c["json"]["event"] == "password_reset"]
    assert m, "aucun e-mail de réinitialisation"
    return re.search(r"#/mot-de-passe/(.+)$", m[-1]["link"]).group(1)


def _other():
    c = TestClient(app)
    c.headers["X-CandiPilot"] = "1"
    return c


def test_mot_de_passe_oublie(client, sent):
    _signup(client, "oubli@test.fr")
    # Même réponse pour une adresse inconnue : on ne révèle pas qui a un compte.
    assert client.post("/api/auth/forgot", json={"email": "inconnu@test.fr"}).json() == {"ok": True, "mail": True}
    assert not [c for c in sent if c["json"]["event"] == "password_reset"]
    assert client.post("/api/auth/forgot", json={"email": " Oubli@Test.fr "}).json() == {"ok": True, "mail": True}
    token = _link(sent)
    assert sent[-1]["json"]["email"] == "oubli@test.fr"
    chk = client.post("/api/auth/reset/check", json={"token": token}).json()
    assert chk["valid"] and chk["email"].startswith("ou") and chk["email"].endswith("@test.fr")
    assert client.post("/api/auth/reset/check", json={"token": "faux"}).json() == {"valid": False}
    # Le jeton de réinitialisation n'ouvre pas de session web.
    assert _other().get("/api/me", cookies={"cp_session": token}).status_code == 401
    assert client.post("/api/auth/reset", json={"token": token, "password": "court"}).status_code == 422
    r = client.post("/api/auth/reset", json={"token": token, "password": "nouveaumdp1"})
    assert r.status_code == 200 and client.get("/api/me").json()["email"] == "oubli@test.fr"   # reconnecté
    assert client.post("/api/auth/reset", json={"token": token, "password": "encoreun1"}).status_code == 410  # usage unique
    o = _other()
    assert o.post("/api/auth/login", json={"email": "oubli@test.fr", "password": "motdepasse1"}).status_code == 401
    assert o.post("/api/auth/login", json={"email": "oubli@test.fr", "password": "nouveaumdp1"}).status_code == 200
    # Le lien n'est pas recopié dans le journal.
    n = [e for e in client.get("/api/notifications").json()["items"]]
    assert not n


def test_lien_expire(client, sent, monkeypatch):
    from datetime import timedelta
    from candipilot import security
    _signup(client, "expire@test.fr")
    client.post("/api/auth/forgot", json={"email": "expire@test.fr"})
    token = _link(sent)
    monkeypatch.setattr(security, "RESET_TTL", timedelta(seconds=-1))
    assert client.post("/api/auth/reset/check", json={"token": token}).json() == {"valid": False}


def test_changer_mot_de_passe_et_sessions(client):
    _signup(client, "secu@test.fr")
    autre = _other()
    autre.post("/api/auth/login", json={"email": "secu@test.fr", "password": "motdepasse1"})
    ss = client.get("/api/auth/sessions").json()
    assert sum(s["kind"] == "web" for s in ss) == 2 and sum(s["current"] for s in ss) == 1
    assert any(s["kind"] == "extension" for s in ss)
    assert client.post("/api/auth/password", json={"current": "mauvais00", "new": "nouveau123"}).status_code == 403
    r = client.post("/api/auth/password", json={"current": "motdepasse1", "new": "nouveau123"}).json()
    assert r["signed_out"] == 1
    assert autre.get("/api/me").status_code == 401                   # l'autre appareil est déconnecté
    assert client.get("/api/me").status_code == 200                  # cette session reste ouverte
    ext = next(s for s in client.get("/api/auth/sessions").json() if s["kind"] == "extension")
    assert client.delete(f"/api/auth/sessions/{ext['id']}").json() == {"ok": True}
    cur = next(s for s in client.get("/api/auth/sessions").json() if s["current"])
    assert client.delete(f"/api/auth/sessions/{cur['id']}").status_code == 409
    autre.post("/api/auth/login", json={"email": "secu@test.fr", "password": "nouveau123"})
    assert client.post("/api/auth/sessions/others").json() == {"signed_out": 1}


def test_changer_email(client):
    _signup(client, "avant@test.fr")
    _other().post("/api/auth/signup", json={"email": "pris@test.fr", "password": "motdepasse1", "accept_terms": True})
    assert client.post("/api/auth/email", json={"email": "pris@test.fr", "password": "motdepasse1"}).status_code == 409
    assert client.post("/api/auth/email", json={"email": "apres@test.fr", "password": "faux0000"}).status_code == 403
    assert client.post("/api/auth/email", json={"email": "Apres@Test.fr", "password": "motdepasse1"}).json()["email"] == "apres@test.fr"
    me = client.get("/api/me").json()
    assert me["email"] == "apres@test.fr" and me["profile"]["contact_email"] == "apres@test.fr"
    assert _other().post("/api/auth/login", json={"email": "apres@test.fr", "password": "motdepasse1"}).status_code == 200


def test_export_documents_sites_et_retrait_d_offre(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "crud@test.fr")
    docs = client.get("/api/documents").json()
    kinds = {d["kind"] for d in docs}
    assert "cv" in kinds and "letter" in kinds and any(d["company"] == "Acme" for d in docs)
    r = client.get("/api/me/export")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["account"]["email"] == "crud@test.fr" and data["offers"] and data["applications"] and data["history"]
    # Règles de site : ajout, retrait (retour au réglage par défaut).
    client.put("/api/sites", json={"domain": "jobs.exemple.fr", "level": "forbidden"})
    assert client.delete("/api/sites/jobs.exemple.fr").json()["custom"] is False
    assert client.delete("/api/sites/jobs.exemple.fr").status_code == 404
    # Retrait d'une offre non envoyée : candidature et documents effacés, l'offre ne revient pas.
    oid = client.get(f"/api/applications/{job['application_id']}").json()["offer"]["id"]
    assert client.delete(f"/api/offers/{oid}").status_code == 409    # en cours d'envoi (l'extension l'a prise)
    client.post("/api/agent/abort", headers=ext, json={"application_id": job["application_id"], "reason": "test"})
    assert client.delete(f"/api/offers/{oid}").json() == {"ok": True}
    assert client.get(f"/api/applications/{job['application_id']}").status_code == 404
    assert not any(d["kind"] == "letter" for d in client.get("/api/documents").json())
    _discover(client, monkeypatch, fake_sources)
    assert client.get("/api/offers").json() == []                     # pas réimportée
    # Isolation entre comptes.
    o = _other(); o.post("/api/auth/signup", json={"email": "intrus@test.fr", "password": "motdepasse1", "accept_terms": True})
    assert o.delete(f"/api/offers/{oid}").status_code == 404


def test_offre_envoyee_ne_se_retire_pas(client, sent, monkeypatch, fake_sources):
    ext, job = _one_job(client, monkeypatch, fake_sources, "garde@test.fr")
    client.post("/api/agent/step", headers=ext, json={"application_id": job["application_id"], "snapshot": DONE})
    oid = client.get(f"/api/applications/{job['application_id']}").json()["offer"]["id"]
    assert client.delete(f"/api/offers/{oid}").status_code == 409


def test_mot_de_passe_oublie_sans_canal_e_mail(client, monkeypatch):
    from candipilot.config import get_settings
    _signup(client, "sanscanal@test.fr")
    monkeypatch.setattr(get_settings(), "n8n_webhook_url", "")
    assert client.post("/api/auth/forgot", json={"email": "sanscanal@test.fr"}).json() == {"ok": True, "mail": False}


def test_inscription_consentement_et_verification(client, sent):
    r = client.post("/api/auth/signup", json={"email": "verif@test.fr", "password": "motdepasse1"})
    assert r.status_code == 422 and "conditions" in r.json()["detail"]
    r = client.post("/api/auth/signup", json={"email": "verif@test.fr", "password": "motdepasse1", "accept_terms": True, "lang": "en"})
    assert r.status_code == 201
    me = client.get("/api/me").json()
    assert me["email_verified"] is False and me["mail_enabled"] and me["lang"] == "en"
    m = [c["json"] for c in sent if c["json"]["event"] == "verify_email"][-1]
    assert m["subject"].startswith("CandiPilot: confirm")               # e-mail dans la langue du compte
    token = re.search(r"#/verifier/(.+)$", m["link"]).group(1)
    assert _other().post("/api/auth/verify", json={"token": token}).json() == {"email": "verif@test.fr"}   # sans session
    assert client.get("/api/me").json()["email_verified"] is True
    assert client.post("/api/auth/verify", json={"token": token}).status_code == 410
    assert client.post("/api/auth/verify/resend").json() == {"sent": False, "verified": True}
    # Changer d'adresse : à confirmer de nouveau.
    assert client.post("/api/auth/email", json={"email": "verif2@test.fr", "password": "motdepasse1"}).json()["verification_sent"]
    assert client.get("/api/me").json()["email_verified"] is False
    assert [c["json"] for c in sent if c["json"]["event"] == "verify_email"][-1]["email"] == "verif2@test.fr"
    # Langue de l'interface.
    assert client.put("/api/settings", json={"lang": "de"}).status_code == 422
    client.put("/api/settings", json={"lang": "fr"})
    assert client.get("/api/me").json()["lang"] == "fr"
    hist = client.get("/api/me/export").json()["history"]
    assert any(h["kind"] == "consent" for h in hist)


def test_anciens_jetons_d_extension_retires(client):
    from datetime import timedelta
    from candipilot.db import SessionLocal
    from candipilot.models import AuthSession, now
    _signup(client, "jetons@test.fr")
    with SessionLocal() as db:                      # le jeton du _signup devient ancien
        for s in db.query(AuthSession).filter(AuthSession.kind == "extension").all():
            s.last_seen = now() - timedelta(hours=3)
        db.commit()
    client.post("/api/auth/extension-token")
    exts = [s for s in client.get("/api/auth/sessions").json() if s["kind"] == "extension"]
    assert len(exts) == 1                           # relier remplace l'ancienne connexion
    with SessionLocal() as db:
        db.query(AuthSession).filter(AuthSession.kind == "extension").update({"last_seen": now() - timedelta(hours=2)})
        db.commit()
    assert client.post("/api/auth/sessions/idle-extensions").json()["removed"] >= 1
