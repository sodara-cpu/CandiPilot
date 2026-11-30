"""Coût de Claude : compteur par candidature, règles des ATS connus, Haiku d'abord avec Sonnet en secours."""
from types import SimpleNamespace

import pytest

from candipilot import worker
from candipilot.config import get_settings
from candipilot.db import SessionLocal
from candipilot.models import Application, LlmUsage
from candipilot.services import ats_rules, brain, usage

from test_flow import _signup

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"


# ---------------------------------------------------------------- tarifs et compteur

def test_tarifs_et_surcharge(monkeypatch):
    assert usage.cost(HAIKU, 1_000_000, 0) == pytest.approx(0.10)
    assert usage.cost(SONNET, 10_000, 1_000) == pytest.approx(0.02 + 0.01)
    assert usage.cost("claude-opus-5-5", 0, 1_000_000) == pytest.approx(20)
    assert usage.cost(SONNET, 0, 0, cache_read=1_000_000) == pytest.approx(0.2)        # cache relu : 10 % du tarif
    assert usage.cost("modele-inconnu", 1_000_000, 0) == pytest.approx(2)               # inconnu : tarif prudent (Sonnet)
    monkeypatch.setattr(get_settings(), "prices", "haiku=0.2/1")
    assert usage.cost(HAIKU, 1_000_000, 1_000_000) == pytest.approx(1.2)


class _Client:
    """Faux client Anthropic : renvoie la sortie structurée demandée et un relevé de jetons."""

    def __init__(self, outputs):
        self.outputs, self.calls = outputs, []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kw):
        self.calls.append(kw)
        name = kw["tools"][0]["name"]
        block = SimpleNamespace(type="tool_use", input=self.outputs[name])
        return SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=2000, output_tokens=300,
                                                                       cache_read_input_tokens=0, cache_creation_input_tokens=0))


def _claude(outputs):
    b = brain.ClaudeBrain.__new__(brain.ClaudeBrain)
    b.s, b.client = get_settings(), _Client(outputs)
    return b


def test_cout_reel_compte_par_candidature_et_visible_de_l_exploitant(client, sent, monkeypatch, fake_sources):
    from test_flow import _discover
    _signup(client, "cout@test.fr")
    b = _claude({"termes_recherche": {"terms": ["analyste financier"]},
                 "noter_offre": {"score": 88, "reasons": ["ok"], "gaps": [], "dealbreaker": ""},
                 "cv_adapte": {"headline": "Analyste", "summary": "", "experiences": [{"title": "Analyste", "company": "X", "dates": "2024", "bullets": []}],
                               "education": [], "skills": []},
                 "lettre": {"body": "Madame, Monsieur,\nBonjour.\nCamille Martin"}})
    brain.set_brain(b)
    try:
        _discover(client, monkeypatch, fake_sources)
    finally:
        brain.set_brain(None)
    aid = client.get("/api/applications").json()[0]["id"]
    with SessionLocal() as db:
        purposes = sorted(r.purpose for r in db.query(LlmUsage).filter(LlmUsage.user_id.isnot(None)).all()
                          if r.application_id == aid or r.offer_id == db.get(Application, aid).offer_id)
    assert purposes == ["cv", "letter", "match"]
    assert "cost" not in client.get(f"/api/applications/{aid}").json()        # utilisateur ordinaire : rien
    assert client.get("/api/usage").status_code == 403
    monkeypatch.setattr(get_settings(), "admin_emails", "cout@test.fr")
    cost = client.get(f"/api/applications/{aid}").json()["cost"]
    # 3 appels (analyse, CV, lettre) de 2000 jetons d'entrée et 300 de sortie, au tarif du modèle configuré.
    s = get_settings()
    attendu = sum(usage.cost(m, 2000, 300) for m in (s.model_fast, s.model_smart, s.model_smart))
    assert cost["total_usd"] == pytest.approx(attendu, abs=1e-6)
    assert [line["purpose"] for line in cost["lines"]] == ["match", "cv", "letter"]
    s = client.get("/api/usage").json()
    assert s["total_usd"] >= cost["total_usd"] and "Analyse de l'offre" in s["by_purpose"]
    assert client.get("/api/me").json()["admin"] is True


# ---------------------------------------------------------------- règles des ATS connus (sans Claude)

CAND = {"first_name": "Camille", "last_name": "Martin", "email": "camille@test.fr", "phone": "0600000000",
        "city": "Paris", "linkedin_url": "https://linkedin.com/in/camille"}
CTX = {"candidate": CAND, "answers": {"What are your salary expectations?": "45 000 €"}, "files_available": ["cv", "letter"],
       "letter_text": "Lettre"}

LEVER = {"url": "https://jobs.lever.co/acme/1b2c3d4e-0000-0000-0000-000000000000/apply", "text": "Submit your application", "signals": {},
         "elements": [
             {"id": "r", "tag": "input", "type": "file", "label": "Resume/CV ✱", "name": "resume", "required": True},
             {"id": "n", "tag": "input", "type": "text", "label": "Full name ✱", "name": "name", "required": True},
             {"id": "m", "tag": "input", "type": "email", "label": "Email ✱", "name": "email", "required": True},
             {"id": "p", "tag": "input", "type": "text", "label": "Phone", "name": "phone"},
             {"id": "c", "tag": "input", "type": "text", "label": "Current company", "name": "org"},
             {"id": "l", "tag": "input", "type": "text", "label": "LinkedIn URL", "name": "urls[LinkedIn]"},
             {"id": "g", "tag": "select", "label": "Gender", "name": "eeo[gender]",
              "options": ["Select ...", "Male", "Female", "Decline to self-identify"]},
             {"id": "s", "tag": "button", "type": "submit", "text": "Submit application"}]}


def test_regles_lever_remplit_et_envoie_sans_claude():
    d = ats_rules.decide(CTX, LEVER)
    acts = {a["target"]: a for a in d["actions"]}
    assert d["next"] == "submit" and d["submit_target"] == "s"
    assert acts["n"]["value"] == "Camille Martin" and acts["m"]["value"] == "camille@test.fr" and acts["p"]["value"] == "0600000000"
    assert acts["r"] == {"type": "upload", "target": "r", "file": "cv"}
    assert acts["l"]["value"].endswith("/camille")
    assert acts["g"]["value"] == "Decline to self-identify"            # diversité : « préfère ne pas répondre »
    assert "c" not in acts                                               # employeur actuel inconnu : laissé vide (facultatif)


def test_regles_greenhouse_question_memorisee_et_consentement():
    page = {"url": "https://job-boards.greenhouse.io/acme/jobs/42", "text": "Apply for this job", "signals": {}, "elements": [
        {"id": "f", "tag": "input", "type": "text", "label": "First Name*", "name": "first_name", "required": True},
        {"id": "l", "tag": "input", "type": "text", "label": "Last Name*", "name": "last_name", "required": True},
        {"id": "e", "tag": "input", "type": "text", "label": "Email*", "name": "email", "required": True},
        {"id": "cv", "tag": "input", "type": "file", "label": "Resume/CV*", "required": True},
        {"id": "cl", "tag": "input", "type": "file", "label": "Cover Letter"},
        {"id": "q", "tag": "input", "type": "text", "label": "What are your salary expectations?*", "required": True},
        {"id": "k", "tag": "input", "type": "checkbox", "label": "I agree to the processing of my personal data*", "required": True},
        {"id": "nl", "tag": "input", "type": "checkbox", "label": "Send me marketing emails about future jobs"},
        {"id": "go", "tag": "button", "text": "Submit application"}]}
    d = ats_rules.decide(CTX, page)
    acts = {a["target"]: a for a in d["actions"]}
    assert d["next"] == "submit"
    assert acts["f"]["value"] == "Camille" and acts["l"]["value"] == "Martin" and acts["e"]["value"] == "camille@test.fr"
    assert acts["cl"]["file"] == "letter" and acts["q"]["value"] == "45 000 €" and acts["k"]["type"] == "check"
    assert "nl" not in acts                                              # jamais la prospection


def test_regles_passent_la_main_quand_elles_ne_savent_pas():
    page = {**LEVER, "elements": LEVER["elements"][:-1] + [
        {"id": "w", "tag": "textarea", "label": "Why do you want to join Acme? ✱", "required": True}, LEVER["elements"][-1]]}
    d = ats_rules.decide(CTX, page)
    assert d["next"] == "continue" and d["handoff"] and "w" not in {a["target"] for a in d["actions"]}
    combo = {**LEVER, "elements": [{"id": "x", "tag": "input", "type": "text", "role": "combobox", "label": "Country*", "required": True},
                                   LEVER["elements"][-1]]}
    assert ats_rules.decide(CTX, combo) is None                          # rien de sûr à faire : Claude directement
    assert ats_rules.decide(CTX, {**LEVER, "signals": {"password": True}}) is None
    done = ats_rules.decide(CTX, {"url": LEVER["url"], "text": "Application submitted!\nThank you for applying to Acme.", "elements": []})
    assert done["next"] == "done" and done["confirmation_text"] == "Application submitted!"
    job = ats_rules.decide(CTX, {"url": "https://jobs.ashbyhq.com/acme/1", "text": "Analyst",
                                 "elements": [{"id": "a", "tag": "button", "text": "Apply for this Job"}]})
    assert job["actions"] == [{"type": "click", "target": "a"}]
    assert ats_rules.supports("https://jobs.eu.lever.co/x/1") and ats_rules.supports("https://boards.greenhouse.io/x/jobs/1")
    assert not ats_rules.supports("https://careers.acme.fr/job/1")


# ---------------------------------------------------------------- Haiku d'abord, Sonnet en secours

class Tiered(brain.FakeBrain):
    """Haiku « hésite » ou se trompe selon le scénario ; Sonnet suit les règles du cerveau simulé."""

    def __init__(self, haiku):
        self.haiku, self.models = haiku, []

    def next_actions(self, context, snapshot, screenshot="", model=""):
        self.models.append(model)
        if model == get_settings().model_agent and self.haiku:
            return self.haiku(snapshot)
        return super().next_actions(context, snapshot, screenshot, model)


def _careers_job(client, monkeypatch, email, v="3.0.2"):
    # Les niveaux se testent avec deux modèles distincts (en production les deux peuvent être Sonnet).
    monkeypatch.setattr(get_settings(), "model_agent", HAIKU)
    monkeypatch.setattr(get_settings(), "model_smart", SONNET)
    ext = _signup(client, email)
    client.post("/api/offers", json={"url": "https://careers.acme.fr/job/1", "title": "Analyste financier", "company": "Acme",
                                      "location": "Paris", "description": "Analyste financier, Excel"})
    worker.drain()
    job = client.get(f"/api/agent/next?v={v}", headers=ext).json()["job"]
    assert job["mode"] == "text"
    return ext, job["application_id"]


PAGE = {"url": "https://careers.acme.fr/job/1/apply", "text": "Candidature", "signals": {}, "capabilities": ["screenshot"],
        "elements": [{"id": "e1", "tag": "input", "type": "text", "label": "Prénom", "required": True},
                     {"id": "e2", "tag": "input", "type": "text", "label": "Nom", "required": True},
                     {"id": "e3", "tag": "input", "type": "file", "label": "CV", "required": True},
                     {"id": "e4", "tag": "button", "type": "submit", "text": "Envoyer ma candidature"}]}


def _step(client, ext, aid, page):
    return client.post("/api/agent/step", headers=ext, json={"application_id": aid, "snapshot": page}).json()


def test_haiku_suffit_sur_une_page_simple(client, sent, monkeypatch):
    ext, aid = _careers_job(client, monkeypatch, "haiku@test.fr")
    b = Tiered(None)
    brain.set_brain(b)
    try:
        r = _step(client, ext, aid, PAGE)
    finally:
        brain.set_brain(None)
    assert b.models == [get_settings().model_agent]                    # un seul appel, à Haiku
    assert r["actions"][-1] == {"type": "click", "target": "e4"}


@pytest.mark.parametrize("haiku,why", [
    (lambda s: {"page_state": "form", "thought": "?", "actions": [], "next": "need_user", "question_for_user": "Nom ?"}, "hésite"),
    (lambda s: {"page_state": "form", "thought": "envoi", "actions": [{"type": "fill", "target": "e1", "value": "Camille"}],
                "next": "submit", "submit_target": "e4"}, "champ obligatoire"),
    (lambda s: {"page_state": "form", "thought": "x", "actions": [{"type": "click", "target": "e99"}], "next": "continue"}, "introuvable"),
    (lambda s: {"page_state": "confirmation", "thought": "fini", "actions": [], "next": "done",
                "confirmation_text": "Merci pour votre candidature"}, "confirmation non vérifiée"),
])
def test_sonnet_reprend_quand_haiku_hesite_ou_se_trompe(client, sent, monkeypatch, haiku, why):
    ext, aid = _careers_job(client, monkeypatch, f"secours{abs(hash(why)) % 9999}@test.fr")
    b = Tiered(haiku)
    brain.set_brain(b)
    try:
        r = _step(client, ext, aid, PAGE)
        _step(client, ext, aid, dict(PAGE, text="Candidature, étape 2"))
    finally:
        brain.set_brain(None)
    s = get_settings()
    assert b.models[:2] == [s.model_agent, s.model_smart] and b.models[2:] == [s.model_smart]   # puis Sonnet jusqu'au bout
    assert r["actions"][-1] == {"type": "click", "target": "e4"} and r["status"] == "applying"
    a = client.get(f"/api/applications/{aid}").json()
    assert any(why in e["message"] for e in a["events"] if e["kind"] == "agent_step")


def test_page_qui_n_avance_plus_puis_mode_ecran(client, sent, monkeypatch):
    ext, aid = _careers_job(client, monkeypatch, "bloque@test.fr", v="3.1.0")
    stuck = {"url": "https://careers.acme.fr/job/1", "text": "Offre", "signals": {}, "capabilities": ["screenshot"],
             "elements": [{"id": "x", "tag": "a", "text": "En savoir plus"}]}
    b = Tiered(lambda s: {"page_state": "job_description", "thought": "clic", "actions": [{"type": "click", "target": "x"}], "next": "continue"})
    brain.set_brain(b)
    try:
        assert _step(client, ext, aid, stuck)["actions"] == [{"type": "click", "target": "x"}]   # Haiku
        r = _step(client, ext, aid, stuck)               # même page : Haiku n'a rien fait avancer → Sonnet, perdu → capture
        assert r.get("need_screenshot")
        r = _step(client, ext, aid, {**stuck, "screenshot": "data:image/jpeg;base64,AAAA", "screenshot_w": 1280})
        assert r["actions"] == [{"type": "click_at", "x": 640, "y": 120, "w": 1280}]
        r = _step(client, ext, aid, stuck)               # toujours bloqué : mode écran (extension 3.1)
    finally:
        brain.set_brain(None)
    assert r["switch"] == "screen" and not r["stop"]
    with SessionLocal() as db:
        assert db.get(Application, aid).proof["agent_path"] == ["fast", "smart", "screen"]


def test_surveillance_de_confirmation_econome(client, sent, monkeypatch):
    ext = _signup(client, "veille@test.fr")
    client.put("/api/sites", json={"domain": "careers.acme.fr", "level": "prefill"})
    client.post("/api/offers", json={"url": "https://careers.acme.fr/job/1", "title": "Analyste financier", "company": "Acme",
                                      "location": "Paris", "description": "Analyste financier"})
    worker.drain()
    aid = client.get("/api/agent/next", headers=ext).json()["job"]["application_id"]
    assert _step(client, ext, aid, PAGE)["status"] == "prefilled"
    b = Tiered(None)
    brain.set_brain(b)
    try:
        w = lambda p: client.post("/api/agent/watch", headers=ext, json={"application_id": aid, "snapshot": p}).json()
        assert w(PAGE)["wait"] and w(PAGE)["wait"] and w(PAGE)["wait"]
        assert len(b.models) == 1                                        # page inchangée : Claude consulté une fois
        r = w({**PAGE, "text": "Merci pour votre candidature, nous revenons vers vous."})
    finally:
        brain.set_brain(None)
    assert r["status"] == "submitted" and len(b.models) == 1             # confirmation reconnue sans Claude


def test_diagnostic_exploitant(client, sent, monkeypatch):
    _signup(client, "diag@test.fr")
    assert client.get("/api/ops/accounts").status_code == 403
    monkeypatch.setattr(get_settings(), "admin_emails", "diag@test.fr")
    rows = client.get("/api/ops/accounts").json()
    me = next(r for r in rows if r["email"] == "diag@test.fr")
    assert "offers" in me and "motifs_ecartees" in me and "own_key" in me


def test_reanalyse_renvoie_les_offres_notees(client, sent, monkeypatch, fake_sources):
    """Changement de modèle : les offres déjà notées repassent par Claude, les candidatures ne bougent pas."""
    from test_flow import _discover
    _signup(client, "reana@test.fr")
    _discover(client, monkeypatch, fake_sources)
    before = client.get("/api/offers").json()
    scored = [o for o in before if (o["score"] or 0) > 0]
    assert scored
    taken = {a["offer"]["id"] for a in client.get("/api/applications").json()}
    r = client.post("/api/offers/reanalyse").json()
    assert r["queued"] == len([o for o in scored if o["id"] not in taken])
    after = {o["id"]: o for o in client.get("/api/offers").json()}
    for o in scored:
        assert (after[o["id"]]["score"] is None) is (o["id"] not in taken)   # remis à analyser, sauf candidatures
    worker.drain()
    assert all((o["score"] or 0) > 0 for o in client.get("/api/offers").json() if o["id"] in {x["id"] for x in scored})


def test_meme_modele_aux_deux_niveaux_un_seul_appel(client, sent, monkeypatch):
    """Sonnet partout : quand le premier niveau hésiterait, pas de second appel au même modèle."""
    ext, aid = _careers_job(client, monkeypatch, "unseul@test.fr")
    monkeypatch.setattr(get_settings(), "model_agent", SONNET)
    b = Tiered(None)
    brain.set_brain(b)
    try:
        _step(client, ext, aid, PAGE)
    finally:
        brain.set_brain(None)
    assert b.models == [SONNET]
