"""Clé Claude personnelle : chaque compte peut payer sa propre consommation avec sa clé Anthropic."""
import pytest

from candipilot.config import get_settings
from candipilot.db import SessionLocal
from candipilot.models import Event, User
from candipilot.services import brain, pipeline, userkeys

from test_flow import _signup

KEY = "sk-ant-api03-" + "A1b2C3d4" * 6 + "-zZ9q"


@pytest.fixture
def real_brains(monkeypatch):
    """Comme en production : pas de cerveau simulé, une clé de plateforme, un exploitant déclaré."""
    s = get_settings()
    monkeypatch.setattr(s, "fake_llm", False)
    monkeypatch.setattr(s, "anthropic_api_key", "sk-ant-plateforme-" + "x" * 30)
    monkeypatch.setattr(s, "admin_emails", "chef@test.fr")
    monkeypatch.setattr(s, "shared_key", "admins")
    brain._user_brains.clear()
    brain.set_brain(None)
    yield s
    brain.set_brain(None)
    brain._user_brains.clear()


def test_cle_desactivee_sans_secret(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", "")
    _signup(client, "sanssecret@test.fr")
    assert client.put("/api/claude-key", json={"key": KEY}).status_code == 503
    assert client.get("/api/me").json()["claude_key"]["available"] is False


def test_enregistrer_verifier_supprimer(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", "secret-de-test")
    monkeypatch.setattr(userkeys, "check", lambda k: "" if userkeys.KEY_FORMAT.match(k) else "format")
    _signup(client, "cle@test.fr")
    r = client.put("/api/claude-key", json={"key": "pas-une-cle-du-tout"})
    assert r.status_code == 422 and "sk-ant-" in r.json()["detail"]
    r = client.put("/api/claude-key", json={"key": KEY})
    assert r.status_code == 200 and r.json()["hint"] == "…" + KEY[-4:]
    me = client.get("/api/me").json()
    assert me["claude_key"] == {"set": True, "hint": "…" + KEY[-4:], "available": True, "shared": True}
    assert KEY not in str(me) and KEY not in client.get("/api/me/export").text          # jamais renvoyée ni exportée
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="cle@test.fr").one()
        assert u.anthropic_key_enc and KEY not in u.anthropic_key_enc                      # chiffrée en base
        assert userkeys.user_key(u) == KEY
        assert not any(KEY in (e.message or "") for e in db.query(Event).filter_by(user_id=u.id))
    assert client.delete("/api/claude-key").json()["ok"]
    assert client.get("/api/me").json()["claude_key"]["set"] is False
    monkeypatch.setattr(get_settings(), "secret_key", "autre-secret")                    # secret changé : clé inutilisable,
    assert userkeys.decrypt(userkeys.encrypt(KEY)) == KEY and userkeys.decrypt("abime") == ""   # jamais d'erreur


def test_refus_anthropic(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", "secret-de-test")
    monkeypatch.setattr(userkeys, "check", lambda k: "refused")
    _signup(client, "refus@test.fr")
    r = client.put("/api/claude-key", json={"key": KEY})
    assert r.status_code == 422 and "refuse" in r.json()["detail"]
    assert client.get("/api/me").json()["claude_key"]["set"] is False


def test_qui_paie(client, monkeypatch, real_brains):
    monkeypatch.setattr(real_brains, "secret_key", "secret-de-test")
    with SessionLocal() as db:
        ami = User(email="ami@test.fr", password_hash="x", anthropic_key_enc=userkeys.encrypt(KEY))
        sans = User(email="sanscle@test.fr", password_hash="x")
        chef = User(email="chef@test.fr", password_hash="x")
        b = brain.brain_for(ami)
        assert b.own_key and b.client.api_key == KEY                                        # l'ami paie avec sa clé
        assert brain.brain_for(ami) is b                                                    # un seul client par clé
        assert brain.brain_for(chef).client.api_key == real_brains.anthropic_api_key        # l'exploitant : clé plateforme
        with pytest.raises(brain.BrainUnavailable) as e:
            brain.brain_for(sans)                                                           # les autres : ajouter leur clé
        assert e.value.cause == "nokey"
        monkeypatch.setattr(real_brains, "shared_key", "all")
        assert brain.brain_for(sans).client.api_key == real_brains.anthropic_api_key
        monkeypatch.setattr(real_brains, "shared_key", "admins")
        monkeypatch.setattr(real_brains, "admin_emails", "")                                # aucun exploitant : comme avant
        assert brain.brain_for(sans).client.api_key == real_brains.anthropic_api_key
        db.rollback()


def test_compte_sans_cle_prevenu_et_pas_d_onglet(client, monkeypatch, real_brains):
    ext = _signup(client, "attend@test.fr")
    assert client.get("/api/me").json()["claude_key"]["shared"] is False
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="attend@test.fr").one()
        pipeline.flag_brain_issue(db, u.id, "nokey")
        db.commit()
        assert not db.query(Event).filter_by(kind="ops_alert", user_id=u.id).count()       # pas l'affaire de l'exploitant
    assert "Clé Claude" in client.get("/api/dashboard").json()["brain_issue"]
    assert client.get("/api/agent/next?v=3.1.0", headers=ext).json()["job"] is None


def test_cle_ajoutee_efface_le_blocage(client, monkeypatch, real_brains):
    """Compte bloqué faute de clé : dès que la clé est enregistrée, l'accueil n'affiche plus le blocage."""
    monkeypatch.setattr(real_brains, "secret_key", "secret-de-test")
    monkeypatch.setattr(userkeys, "check", lambda k: "")
    _signup(client, "debloque@test.fr")
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="debloque@test.fr").one()
        pipeline.flag_brain_issue(db, u.id, "nokey")
        db.commit()
    assert client.get("/api/dashboard").json()["brain_issue"]
    assert client.put("/api/claude-key", json={"key": KEY}).status_code == 200
    assert client.get("/api/dashboard").json()["brain_issue"] == ""
