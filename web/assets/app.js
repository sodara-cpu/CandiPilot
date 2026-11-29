"use strict";
// CandiPilot : interface. Une seule page, sans dépendance. Routage par l'adresse (#/a-faire, #/candidatures/12…).

const $app = document.getElementById("app");
const S = { me: null, apps: [], offers: [], sites: [] };

// ---------------------------------------------------------------- outils
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
const day = (iso) => iso ? new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : "";
const clock = (iso) => iso ? new Date(iso).toLocaleString("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";

async function api(path, { method = "GET", body, form } = {}) {
  const opt = { method, headers: { "X-CandiPilot": "1" }, credentials: "same-origin" };
  if (form) opt.body = form;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, opt);
  if (r.status === 401 && !path.startsWith("/api/auth/")) { S.me = null; go("connexion"); throw new Error("Session expirée."); }
  const data = r.headers.get("content-type")?.includes("json") ? await r.json() : null;
  if (!r.ok) {
    const d = data?.detail;
    throw new Error(Array.isArray(d) ? "Vérifie les champs du formulaire." : d || `Erreur ${r.status}`);
  }
  return data;
}

function toast(msg) {
  document.querySelector(".toast")?.remove();
  const t = document.createElement("div");
  t.className = "toast"; t.textContent = msg; t.setAttribute("role", "status");
  document.body.append(t);
  setTimeout(() => t.remove(), 2600);
}
const go = (route) => { location.hash = "#/" + route; };

// Statuts du moteur regroupés en quatre états lisibles.
const GROUP = {
  matched: "run", preparing: "run", queued: "run", applying: "run",
  needs_user: "you", prefilled: "you", awaiting_validation: "you", uncertain: "you",
  submitted: "sent", failed: "off", skipped: "off",
};
const GROUP_LABEL = { run: "En cours", you: "À toi", sent: "Envoyées", off: "Écartées" };
function statusLabel(a) {
  if (a.status === "needs_user") return { login: "Connexion requise", captcha: "Vérification requise", question: "Question" }[a.needs_user_reason] || "Intervention";
  return { matched: "Retenue", preparing: "Préparation", queued: "Prête à partir", applying: "Envoi en cours", prefilled: "À envoyer par toi",
           awaiting_validation: "À valider", uncertain: "À vérifier", submitted: "Envoyée", failed: "Échec", skipped: "Écartée" }[a.status] || a.status;
}
const statusTag = (a) => `<span class="status ${GROUP[a.status]}">${esc(statusLabel(a))}</span>`;
const onboarded = () => S.me && S.me.profile.has_cv && S.me.profile.first_name && S.me.preferences.jobs.length;

// ---------------------------------------------------------------- coque
const NAV = [["a-faire", "À faire"], ["candidatures", "Candidatures"], ["offres", "Offres"], ["reglages", "Réglages"]];
function shell(current, inner) {
  const todo = S.apps.filter((a) => GROUP[a.status] === "you").length;
  return `<div class="shell">
    <nav class="rail" aria-label="Navigation principale">
      <a class="brand" href="#/a-faire"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
      <div class="nav">${NAV.map(([r, l]) => `<a href="#/${r}" ${current === r ? 'aria-current="page"' : ""}>
        <span>${l}</span>${r === "a-faire" && todo ? `<span class="count" aria-label="${todo} à traiter">${todo}</span>` : ""}</a>`).join("")}</div>
      <div class="rail-foot">${esc(S.me.email)}</div>
    </nav>
    <main id="main">${inner}</main></div>`;
}

function pilot() {
  const sent = S.dash?.sent_last_24h ?? 0, limit = S.me.daily_limit;
  return `<label class="pilot">
    <span class="switch"><input type="checkbox" id="pilot" ${S.me.paused ? "" : "checked"} aria-describedby="pilot-sub"><span></span></span>
    <span><b>${S.me.paused ? "Pilote en pause" : "Pilote actif"}</b>
    <small id="pilot-sub">${sent} envoyée${sent > 1 ? "s" : ""} sur ${limit} autorisées par jour</small></span></label>`;
}
function bindPilot() {
  document.getElementById("pilot")?.addEventListener("change", async (e) => {
    await api("/api/settings", { method: "PUT", body: { paused: !e.target.checked } });
    S.me.paused = !e.target.checked;
    toast(S.me.paused ? "Pilote mis en pause." : "Pilote relancé.");
    render();
  });
}

async function load() {
  const [me, apps, dash] = await Promise.all([api("/api/me"), api("/api/applications"), api("/api/dashboard")]);
  Object.assign(S, { me, apps, dash });
}

// ---------------------------------------------------------------- connexion / inscription
function viewAuth(mode) {
  const signup = mode === "inscription";
  $app.innerHTML = `<div class="auth">
    <section class="auth-side">
      <a class="brand" href="#/connexion"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
      <div>
        <h1 class="claim">Tes candidatures partent sans toi.</h1>
        <p class="claim-sub">CandiPilot trouve les offres qui te correspondent, adapte ton CV et ta lettre, puis remplit les formulaires.
          Tu n'interviens que pour saisir un mot de passe ou répondre à une question.</p>
      </div>
      <div class="proof-row">
        <p><b>Sources officielles</b>France Travail, Adzuna, sites carrières</p>
        <p><b>Ton mot de passe reste à toi</b>Il n'est jamais enregistré</p>
        <p><b>Preuve d'envoi</b>Chaque candidature tamponnée</p>
      </div>
    </section>
    <section class="auth-form">
      <form id="auth" class="stack" novalidate>
        <h2>${signup ? "Créer ton compte" : "Connexion"}</h2>
        <label class="field"><span>E-mail</span><input type="email" name="email" autocomplete="email" required></label>
        <label class="field"><span>Mot de passe</span><input type="password" name="password" autocomplete="${signup ? "new-password" : "current-password"}" minlength="8" required>
          ${signup ? "<small>8 caractères minimum.</small>" : ""}</label>
        <p class="error" id="auth-err" role="alert"></p>
        <button class="btn" type="submit">${signup ? "Créer mon compte" : "Me connecter"}</button>
        <p class="small muted">${signup ? 'Déjà un compte ? <a href="#/connexion">Me connecter</a>' : 'Pas encore de compte ? <a href="#/inscription">Créer un compte</a>'}</p>
      </form>
    </section></div>`;
  document.getElementById("auth").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target), err = document.getElementById("auth-err");
    if (!f.get("email") || String(f.get("password")).length < 8) { err.textContent = "Saisis ton e-mail et un mot de passe de 8 caractères minimum."; return; }
    try {
      await api(signup ? "/api/auth/signup" : "/api/auth/login", { method: "POST", body: { email: f.get("email"), password: f.get("password") } });
      await load();
      go(onboarded() ? "a-faire" : "demarrer");
    } catch (x) { err.textContent = x.message; }
  });
}

// ---------------------------------------------------------------- champs à étiquettes (métiers, lieux)
function tagsField(name, label, values, placeholder, hint) {
  return `<div class="field"><span id="${name}-l">${label}</span>
    <div class="tags" data-tags="${name}">${values.map((v) => tagHtml(v)).join("")}
    <input type="text" aria-labelledby="${name}-l" placeholder="${esc(placeholder)}"></div>${hint ? `<small>${hint}</small>` : ""}</div>`;
}
const tagHtml = (v) => `<span class="tag" data-v="${esc(v)}">${esc(v)}<button type="button" aria-label="Retirer ${esc(v)}">×</button></span>`;
function bindTags(root) {
  root.querySelectorAll("[data-tags]").forEach((box) => {
    const input = box.querySelector("input");
    const add = () => {
      input.value.split(",").map((x) => x.trim()).filter(Boolean).forEach((v) => input.insertAdjacentHTML("beforebegin", tagHtml(v)));
      input.value = "";
    };
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); }
      if (e.key === "Backspace" && !input.value) input.previousElementSibling?.remove();
    });
    input.addEventListener("blur", add);
    box.addEventListener("click", (e) => { if (e.target.matches(".tag button")) e.target.parentElement.remove(); else input.focus(); });
  });
}
const readTags = (root, name) => [...root.querySelectorAll(`[data-tags="${name}"] .tag`)].map((t) => t.dataset.v);

const CONTRACTS = [["cdi", "CDI"], ["cdd", "CDD"], ["stage", "Stage"], ["alternance", "Alternance"], ["freelance", "Freelance"]];
function prefsForm(p) {
  return `${tagsField("jobs", "Métiers recherchés", p.jobs, "Ex. contrôleur de gestion, puis Entrée", "Un métier par étiquette. CandiPilot cherche chacun séparément.")}
    ${tagsField("locations", "Lieux", p.locations, "Ex. Paris, Lyon, Télétravail", "« France » pour tout le pays.")}
    <div class="field"><span id="ct-l">Contrats</span><div class="choices" role="group" aria-labelledby="ct-l">
      ${CONTRACTS.map(([v, l]) => `<label class="choice"><input type="checkbox" name="contracts" value="${v}" ${p.contracts.includes(v) ? "checked" : ""}><span>${l}</span></label>`).join("")}
    </div><small>Aucun choix : tous les contrats.</small></div>
    <div class="grid-2">
      <label class="field"><span>Exigence</span><select name="min_score">
        ${[[60, "Large : je veux du volume"], [70, "Équilibrée"], [80, "Stricte : seulement les meilleures"]].map(([v, l]) =>
          `<option value="${v}" ${Number(p.min_score) === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <small>Note minimale qu'une offre doit obtenir pour recevoir ta candidature.</small></label>
      <label class="field"><span>Disponible à partir de</span><input type="text" name="start_date" value="${esc(p.start_date)}" placeholder="Ex. mars 2027"></label>
    </div>
    ${tagsField("exclusions", "Entreprises ou mots à éviter", p.exclusions, "Ex. une entreprise où tu as déjà postulé")}`;
}
const readPrefs = (f) => ({
  jobs: readTags(f, "jobs"), locations: readTags(f, "locations"), exclusions: readTags(f, "exclusions"),
  contracts: [...f.querySelectorAll("[name=contracts]:checked")].map((c) => c.value),
  min_score: Number(f.min_score.value), start_date: f.start_date.value,
});

function identityForm(p) {
  return `<div class="grid-2">
      <label class="field"><span>Prénom</span><input type="text" name="first_name" value="${esc(p.first_name)}" autocomplete="given-name" required></label>
      <label class="field"><span>Nom</span><input type="text" name="last_name" value="${esc(p.last_name)}" autocomplete="family-name" required></label>
    </div>
    <label class="field"><span>E-mail de candidature</span><input type="email" name="contact_email" value="${esc(p.contact_email)}" autocomplete="email" required>
      <small>Saisi dans chaque formulaire et sur les pages de connexion des sites. Quand un site demande de se connecter, tu n'as que ton mot de passe à taper.</small></label>
    <div class="grid-2">
      <label class="field"><span>Téléphone</span><input type="tel" name="phone" value="${esc(p.phone)}" autocomplete="tel"></label>
      <label class="field"><span>Ville</span><input type="text" name="city" value="${esc(p.city)}" autocomplete="address-level2"></label>
    </div>
    <div class="grid-2">
      <label class="field"><span>Profil LinkedIn</span><input type="url" name="linkedin_url" value="${esc(p.linkedin_url)}" placeholder="https://www.linkedin.com/in/…"></label>
      <label class="field"><span>Disponibilité</span><input type="text" name="availability" value="${esc(p.availability)}" placeholder="Ex. immédiate, préavis d'un mois"></label>
    </div>`;
}
const readIdentity = (f) => Object.fromEntries(["first_name", "last_name", "contact_email", "phone", "city", "linkedin_url", "availability"].map((k) => [k, f[k].value.trim()]));

function cvDrop(has) {
  return `<label class="drop" id="drop"><input type="file" accept="application/pdf" id="cv" class="hidden">
    <span class="doc-ico" aria-hidden="true"></span>
    <b>${has ? "Remplacer mon CV" : "Déposer mon CV"}</b><span class="small muted">PDF, 8 Mo maximum. Il sert de base à chaque CV adapté.</span></label>
    <p class="error" id="cv-err" role="alert"></p>`;
}
function bindCv(onDone) {
  const drop = document.getElementById("drop"), input = document.getElementById("cv");
  const send = async (file) => {
    const err = document.getElementById("cv-err");
    err.textContent = "";
    if (!file || file.type !== "application/pdf") { err.textContent = "Choisis un fichier PDF."; return; }
    const form = new FormData(); form.append("file", file);
    drop.querySelector("b").textContent = "Lecture du CV…";
    try { await api("/api/profile/cv", { method: "POST", form }); S.me.profile.has_cv = true; onDone(); }
    catch (x) { err.textContent = x.message; drop.querySelector("b").textContent = "Déposer mon CV"; }
  };
  input.addEventListener("change", () => send(input.files[0]));
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); send(e.dataTransfer.files[0]); });
}

// ---------------------------------------------------------------- extension
const hasExtension = () => !!document.documentElement.dataset.candipilotExtension;
async function linkExtension() {
  if (!hasExtension()) { toast("Installe d'abord l'extension CandiPilot dans Chrome."); return false; }
  const { token } = await api("/api/auth/extension-token", { method: "POST" });
  return new Promise((resolve) => {
    const on = (e) => {
      if (e.source !== window || e.data?.source !== "candipilot-extension" || e.data.type !== "linked") return;
      window.removeEventListener("message", on); toast("Extension reliée."); resolve(true);
    };
    window.addEventListener("message", on);
    window.postMessage({ source: "candipilot-web", type: "link", token }, location.origin);
    setTimeout(() => { window.removeEventListener("message", on); resolve(false); }, 4000);
  });
}
function extensionBlock() {
  const ok = hasExtension();
  return `<div class="stack">
    <p>${ok ? "L'extension est installée dans ce navigateur. Relie-la à ton compte : elle ouvrira les offres et remplira les formulaires avec tes sessions."
             : "L'extension CandiPilot ouvre les offres dans Chrome et remplit les formulaires avec tes sessions. Ton ordinateur doit rester allumé, Chrome ouvert."}</p>
    ${ok ? "" : `<ol class="small muted" style="margin:0;padding-left:18px">
      <li>Ouvre <b>chrome://extensions</b> et active le mode développeur.</li>
      <li>Clique « Charger l'extension non empaquetée » et choisis le dossier <b>extension</b> de CandiPilot.</li>
      <li>Recharge cette page.</li></ol>`}
    <div><button class="btn ${ok ? "" : "quiet"}" type="button" id="link-ext">Relier l'extension</button></div></div>`;
}

// ---------------------------------------------------------------- démarrage (séquence de 4 étapes)
const START = ["Ton CV", "Tes coordonnées", "Ta recherche", "L'extension"];
function startStep() {
  const p = S.me.profile;
  if (!p.has_cv) return 0;
  if (!p.first_name) return 1;
  if (!S.me.preferences.jobs.length) return 2;
  return 3;
}
function viewStart(step = startStep()) {
  const p = S.me.profile;
  const bar = `<ol class="steps">${START.map((l, i) => `<li ${i === step ? 'aria-current="step"' : ""} class="${i < step ? "done" : ""}"><b>${i < step ? "✓" : i + 1}</b><span>${l}</span></li>`).join("")}</ol>`;
  const bodies = [
    () => `<h1>Commence par ton CV</h1><p class="muted" style="margin:8px 0 24px">CandiPilot en tire ton parcours. Il ne s'en écarte jamais : aucun poste ni diplôme n'est ajouté.</p>${cvDrop(false)}`,
    () => `<h1>Tes coordonnées</h1><p class="muted" style="margin:8px 0 24px">Elles sont reprises telles quelles dans les formulaires.</p>
      <form id="f" class="stack sheet sheet-pad">${identityForm(p)}<p class="error" id="f-err" role="alert"></p><div><button class="btn">Continuer</button></div></form>`,
    () => `<h1>Ce que tu cherches</h1><p class="muted" style="margin:8px 0 24px">Ces critères filtrent les offres avant toute candidature.</p>
      <form id="f" class="stack sheet sheet-pad">${prefsForm(S.me.preferences)}<p class="error" id="f-err" role="alert"></p><div><button class="btn">Continuer</button></div></form>`,
    () => `<h1>Relie l'extension</h1><p class="muted" style="margin:8px 0 24px">C'est elle qui dépose les candidatures sur les sites.</p>
      <div class="sheet sheet-pad stack">${extensionBlock()}</div>
      <div class="row" style="margin-top:24px"><button class="btn" id="launch">Lancer la première recherche</button><button class="btn link" id="later">Plus tard</button></div>`,
  ];
  $app.innerHTML = `<main style="margin:0 auto;max-width:720px;padding-top:32px"><a class="brand" href="#/demarrer" style="margin-bottom:28px"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
    <div style="height:24px"></div>${bar}${bodies[step]()}</main>`;
  if (step === 0) bindCv(() => viewStart(1));
  const f = document.getElementById("f");
  if (f) {
    bindTags(f);
    f.addEventListener("submit", async (e) => {
      e.preventDefault();
      const err = document.getElementById("f-err");
      try {
        if (step === 1) {
          const body = readIdentity(f);
          if (!body.first_name || !body.last_name || !body.contact_email) { err.textContent = "Prénom, nom et e-mail de candidature sont nécessaires."; return; }
          await api("/api/profile", { method: "PUT", body }); Object.assign(S.me.profile, body);
        } else {
          const body = readPrefs(f);
          if (!body.jobs.length) { err.textContent = "Ajoute au moins un métier (valide avec Entrée)."; return; }
          await api("/api/preferences", { method: "PUT", body }); Object.assign(S.me.preferences, body);
        }
        viewStart(step + 1);
      } catch (x) { err.textContent = x.message; }
    });
  }
  document.getElementById("link-ext")?.addEventListener("click", linkExtension);
  document.getElementById("launch")?.addEventListener("click", async () => { await api("/api/discover", { method: "POST" }); toast("Recherche lancée."); go("a-faire"); });
  document.getElementById("later")?.addEventListener("click", () => go("a-faire"));
}

// ---------------------------------------------------------------- À faire
function todoItem(a) {
  const o = a.offer, where = host(o.url), contact = S.me.profile.contact_email;
  const head = (kind) => `<p class="todo-kind">${kind}</p><p class="todo-title">${esc(o.company)} <span>${esc(o.title)}</span></p>`;
  const docs = `<div class="row">${a.tailored_cv_id ? `<a class="btn quiet" href="/api/documents/${a.tailored_cv_id}" target="_blank" rel="noopener">CV adapté</a>` : ""}
    ${a.letter_id ? `<a class="btn quiet" href="/api/documents/${a.letter_id}" target="_blank" rel="noopener">Lettre</a>` : ""}
    <a class="btn link" href="#/candidatures/${a.id}">Voir le détail</a></div>`;
  if (a.status === "needs_user" && a.needs_user_reason === "question") {
    return `<article class="todo"><div class="todo-body">${head("Une question sans réponse")}
      <form class="stack" data-answer="${a.id}"><label class="field"><span>${esc(a.needs_user_detail)}</span>
        <input type="text" name="answer" required><small>Ta réponse est gardée : cette question ne te sera plus posée.</small></label>
        <p class="error" role="alert"></p>
        <div class="row"><button class="btn">Enregistrer et reprendre</button><button class="btn link" type="button" data-act="skip" data-id="${a.id}">Écarter cette offre</button></div></form></div></article>`;
  }
  if (a.status === "needs_user") {
    const login = a.needs_user_reason === "login";
    return `<article class="todo"><div class="todo-body">${head(login ? `Mot de passe à saisir sur ${esc(where)}` : `Vérification à faire sur ${esc(where)}`)}
      <p class="muted">${login ? `L'onglet est ouvert dans Chrome, ton e-mail ${esc(contact)} est déjà saisi. Tape ton mot de passe : la candidature reprend dès que tu es connecté.`
                              : "L'onglet est ouvert dans Chrome. Fais la vérification demandée par le site : la candidature reprend ensuite toute seule."}</p>
      <div class="row"><button class="btn quiet" data-act="resume" data-id="${a.id}">Relancer la candidature</button><button class="btn link" data-act="skip" data-id="${a.id}">Écarter</button></div></div></article>`;
  }
  if (a.status === "prefilled") {
    return `<article class="todo"><div class="todo-body">${head(`Formulaire prêt sur ${esc(where)}`)}
      <p class="muted">Ce site n'autorise pas l'envoi automatique. Tout est rempli dans l'onglet ouvert : vérifie, puis clique « Envoyer » sur le site. CandiPilot lit la confirmation.</p>
      <div class="row"><button class="btn quiet" data-act="sent" data-id="${a.id}">C'est envoyé</button><button class="btn link" data-act="resume" data-id="${a.id}">Rouvrir l'onglet</button></div></div></article>`;
  }
  if (a.status === "uncertain") {
    return `<article class="todo"><div class="todo-body">${head("Envoi à vérifier")}
      <p class="muted">Le formulaire est parti mais aucune confirmation n'a pu être lue. Regarde sur le site ou dans tes e-mails.</p>
      <div class="row"><button class="btn quiet" data-act="sent" data-id="${a.id}">Confirmer l'envoi</button><button class="btn link" data-act="resume" data-id="${a.id}">Recommencer</button></div></div></article>`;
  }
  return `<article class="todo validate"><div class="todo-body">${head(`À valider, note ${o.score ?? "?"} sur 100`)}${docs}
    <div class="row"><button class="btn" data-act="validate" data-id="${a.id}">Valider l'envoi</button><button class="btn link" data-act="skip" data-id="${a.id}">Écarter</button></div></div></article>`;
}

function viewTodo() {
  const mine = S.apps.filter((a) => GROUP[a.status] === "you");
  const count = (g) => S.apps.filter((a) => GROUP[a.status] === g).length;
  const d = S.dash;
  const figures = `<div class="figures" style="margin-top:28px">
    <div><b>${d.sent_last_24h}</b><span>envoyées sur 24 h</span></div>
    <div><b>${count("sent")}</b><span>envoyées au total</span></div>
    <div><b>${count("run")}</b><span>en préparation</span></div>
    <div><b>${d.offers}</b><span>offres analysées</span></div></div>`;
  const body = mine.length ? mine.map(todoItem).join("") : `<div class="sheet empty"><h2>Rien ne t'attend</h2>
    <p>${S.me.paused ? "Le pilote est en pause : relance-le pour reprendre les candidatures." : "Le pilote cherche et postule. Tu seras prévenu par e-mail si un site te demande quelque chose."}</p></div>`;
  $app.innerHTML = shell("a-faire", `<header class="page-head"><div><h1>À faire</h1>
    <p>${mine.length ? `${mine.length} candidature${mine.length > 1 ? "s attendent" : " attend"} ton intervention.` : "Aucune intervention en attente."}</p></div>${pilot()}</header>
    ${body}${figures}`);
  bindPilot(); bindActions();
}

function bindActions() {
  const after = async (msg) => { toast(msg); await load(); render(); };
  $app.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", async () => {
    const id = b.dataset.id, act = b.dataset.act;
    b.disabled = true;
    try {
      if (act === "resume") { await api(`/api/applications/${id}/resume`, { method: "POST", body: {} }); await after("Candidature relancée."); }
      if (act === "skip") { await api(`/api/applications/${id}/skip`, { method: "POST" }); await after("Offre écartée."); }
      if (act === "validate") { await api(`/api/applications/${id}/validate`, { method: "POST" }); await after("Envoi validé."); }
      if (act === "sent") { await api(`/api/applications/${id}/confirm-sent`, { method: "POST" }); await after("Envoi enregistré."); }
    } catch (x) { toast(x.message); b.disabled = false; }
  }));
  $app.querySelectorAll("[data-answer]").forEach((f) => f.addEventListener("submit", async (e) => {
    e.preventDefault();
    const answer = f.answer.value.trim();
    if (!answer) { f.querySelector(".error").textContent = "Saisis une réponse."; return; }
    try { await api(`/api/applications/${f.dataset.answer}/resume`, { method: "POST", body: { answer } }); await after("Réponse enregistrée, candidature relancée."); }
    catch (x) { f.querySelector(".error").textContent = x.message; }
  }));
}

// ---------------------------------------------------------------- candidatures
let appFilter = "all";
function appRow(a) {
  const o = a.offer;
  return `<a class="item" href="#/candidatures/${a.id}"><div class="item-main"><b>${esc(o.company)}, ${esc(o.title)}</b>
    <span>${esc(o.location || host(o.url))}${a.submitted_at ? `, envoyée le ${day(a.submitted_at)}` : `, mise à jour le ${day(a.updated_at)}`}</span></div>
    <span class="score">${o.score ?? "–"}<small>/100</small></span>
    ${a.status === "submitted" ? `<span class="status sent"><span class="stamp-mini" aria-hidden="true"></span>Envoyée</span>` : statusTag(a)}</a>`;
}
function viewApps() {
  const groups = ["all", "you", "run", "sent", "off"];
  const n = (g) => g === "all" ? S.apps.length : S.apps.filter((a) => GROUP[a.status] === g).length;
  const rows = S.apps.filter((a) => appFilter === "all" || GROUP[a.status] === appFilter);
  $app.innerHTML = shell("candidatures", `<header class="page-head"><div><h1>Candidatures</h1><p>Chaque offre retenue, de la préparation à la preuve d'envoi.</p></div></header>
    <div class="filters" role="group" aria-label="Filtrer">${groups.map((g) => `<button type="button" data-f="${g}" aria-pressed="${appFilter === g}">
      ${g === "all" ? "Toutes" : GROUP_LABEL[g]}<em>${n(g)}</em></button>`).join("")}</div>
    ${rows.length ? `<div class="list">${rows.map(appRow).join("")}</div>` : `<div class="sheet empty"><h2>Aucune candidature ici</h2>
      <p>Les offres qui dépassent ton exigence apparaissent dès qu'elles sont analysées.</p></div>`}`);
  $app.querySelectorAll("[data-f]").forEach((b) => b.addEventListener("click", () => { appFilter = b.dataset.f; viewApps(); }));
}

async function viewApp(id) {
  const a = await api(`/api/applications/${id}`), o = a.offer, r = o.score_reasons || {};
  const events = a.events.filter((e) => e.kind === "status" || e.kind === "blocked");
  const stamp = a.status === "submitted" ? `<div class="stamp" role="img" aria-label="Envoyée le ${clock(a.submitted_at)}">
      <strong>ENVOYÉE</strong><span>${clock(a.submitted_at)}</span><span>${a.proof.declared_by_user ? "déclarée par toi" : esc(host(a.proof.url || o.url))}</span></div>` : statusTag(a);
  $app.innerHTML = shell("candidatures", `<p><a class="btn link" href="#/candidatures">Toutes les candidatures</a></p>
    <header class="page-head"><div><h1>${esc(o.company)}</h1><p>${esc(o.title)}${o.location ? `, ${esc(o.location)}` : ""}</p></div>${stamp}</header>
    <div class="detail"><div class="stack">
      ${GROUP[a.status] === "you" ? todoItem(a) : ""}
      ${a.proof?.confirmation_text ? `<section class="sheet sheet-pad"><h2>Confirmation du site</h2><p class="muted" style="margin-top:8px">« ${esc(a.proof.confirmation_text)} »</p>
        ${a.proof.screenshot_id ? `<p style="margin-top:12px"><a href="/api/documents/${a.proof.screenshot_id}" target="_blank" rel="noopener">Voir la capture de la page</a></p>` : ""}</section>` : ""}
      <section class="sheet sheet-pad"><h2>Pourquoi cette offre</h2>
        ${(r.reasons || []).length ? `<ul class="reasons" style="margin-top:10px">${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
        ${(r.gaps || []).length ? `<p class="small muted" style="margin-top:12px">Points faibles : ${r.gaps.map(esc).join(" ; ")}</p>` : ""}</section>
      ${a.letter_text ? `<section class="sheet sheet-pad"><h2>Lettre envoyée</h2><div class="letter" style="margin-top:12px">${esc(a.letter_text)}</div></section>` : ""}
      <section class="sheet sheet-pad"><h2>Historique</h2><ol class="timeline" style="margin-top:10px">
        ${events.map((e) => `<li><time datetime="${e.at}">${clock(e.at)}</time><span>${esc(e.message)}</span></li>`).join("")}</ol></section>
    </div>
    <aside class="stack">
      <section class="sheet sheet-pad"><dl class="facts">
        <div><dt>Note</dt><dd><b>${o.score ?? "–"}</b> sur 100</dd></div>
        <div><dt>Site</dt><dd>${esc(host(o.url))}</dd></div>
        <div><dt>Source</dt><dd>${esc({ france_travail: "France Travail", adzuna: "Adzuna", manual: "Ajoutée par toi" }[o.source] || "Site carrières de l'entreprise")}</dd></div>
        <div><dt>Offre</dt><dd><a href="${esc(o.url)}" target="_blank" rel="noopener">Ouvrir l'annonce</a></dd></div></dl></section>
      <section class="sheet sheet-pad"><h3 style="margin-bottom:10px">Documents</h3><div class="docs">
        ${a.tailored_cv_id ? `<a class="doc" href="/api/documents/${a.tailored_cv_id}" target="_blank" rel="noopener"><span class="doc-ico" aria-hidden="true"></span>CV adapté</a>` : `<p class="small muted">CV d'origine utilisé.</p>`}
        ${a.letter_id ? `<a class="doc" href="/api/documents/${a.letter_id}" target="_blank" rel="noopener"><span class="doc-ico" aria-hidden="true"></span>Lettre de motivation</a>` : ""}</div>
        ${(a.cv_warnings || []).length ? `<p class="small muted" style="margin-top:10px">${a.cv_warnings.map(esc).join("<br>")}</p>` : ""}</section>
      ${GROUP[a.status] !== "sent" && a.status !== "skipped" ? `<button class="btn danger" data-act="skip" data-id="${a.id}">Écarter cette offre</button>` : ""}
    </aside></div>`);
  bindActions();
}

// ---------------------------------------------------------------- offres
async function viewOffers() {
  S.offers = await api("/api/offers");
  const appByOffer = Object.fromEntries(S.apps.map((a) => [a.offer.id, a]));
  const row = (o) => {
    const a = appByOffer[o.id];
    return `<${a ? `a href="#/candidatures/${a.id}"` : "div"} class="item"><div class="item-main"><b>${esc(o.company)}, ${esc(o.title)}</b>
      <span>${esc(o.location || host(o.url))}${o.score_reasons?.dealbreaker ? `, ${esc(o.score_reasons.dealbreaker)}` : ""}</span></div>
      <span class="score">${o.score ?? "…"}<small>/100</small></span>
      ${a ? statusTag(a) : `<span class="status off">${o.score === null ? "En analyse" : "Non retenue"}</span>`}</${a ? "a" : "div"}>`;
  };
  $app.innerHTML = shell("offres", `<header class="page-head"><div><h1>Offres</h1><p>Toutes les offres trouvées, notées sur 100 face à ton profil.</p></div>
      <button class="btn" id="search">Rechercher maintenant</button></header>
    ${S.offers.length ? `<div class="list">${S.offers.map(row).join("")}</div>` : `<div class="sheet empty"><h2>Pas encore d'offre</h2><p>Lance une recherche ou ajoute une annonce trouvée ailleurs.</p></div>`}
    <section class="section"><h2>Ajouter une annonce</h2><p class="hint">Une offre vue ailleurs ? Colle son lien : elle suit le même circuit.</p>
      <form id="add" class="sheet sheet-pad stack"><label class="field"><span>Lien de l'annonce</span><input type="url" name="url" required placeholder="https://"></label>
        <div class="grid-2"><label class="field"><span>Intitulé du poste</span><input type="text" name="title" required></label>
        <label class="field"><span>Entreprise</span><input type="text" name="company"></label></div>
        <label class="field"><span>Description</span><textarea name="description" placeholder="Colle le texte de l'annonce : la note sera plus juste."></textarea></label>
        <p class="error" role="alert"></p><div><button class="btn">Ajouter l'annonce</button></div></form></section>`);
  document.getElementById("search").addEventListener("click", async () => { await api("/api/discover", { method: "POST" }); toast("Recherche lancée. Les offres arrivent dans quelques minutes."); });
  document.getElementById("add").addEventListener("submit", async (e) => {
    e.preventDefault(); const f = e.target;
    try {
      await api("/api/offers", { method: "POST", body: { url: f.url.value.trim(), title: f.title.value.trim(), company: f.company.value.trim(), description: f.description.value } });
      toast("Annonce ajoutée."); viewOffers();
    } catch (x) { f.querySelector(".error").textContent = x.message; }
  });
}

// ---------------------------------------------------------------- réglages
const TABS = [["profil", "Profil"], ["recherche", "Recherche"], ["envoi", "Envoi"], ["reponses", "Réponses"], ["sites", "Sites"], ["extension", "Extension"], ["compte", "Compte"]];
const LEVELS = [["auto", "Envoi automatique"], ["prefill", "Rempli, envoyé par moi"], ["forbidden", "Ne jamais postuler"]];

async function viewSettings(tab = "profil") {
  if (tab === "sites") S.sites = await api("/api/sites");
  const p = S.me.profile;
  const save = `<p class="error" role="alert"></p><div><button class="btn">Enregistrer</button></div>`;
  const bodies = {
    profil: () => `<form id="f" class="sheet sheet-pad stack">${identityForm(p)}${save}</form>
      <section class="section"><h2>CV de référence</h2><p class="hint">${p.has_cv ? "Ton CV est enregistré. Tu peux le remplacer à tout moment." : "Aucun CV pour l'instant."}</p>${cvDrop(p.has_cv)}</section>
      <section class="section"><h2>Lettre de référence</h2><p class="hint">Colle une lettre dont tu es content : chaque nouvelle lettre en reprendra le ton et la structure.</p>
        <form id="lt" class="sheet sheet-pad stack"><textarea name="letter_template" aria-label="Lettre de référence">${esc(p.letter_template)}</textarea>${save}</form></section>`,
    recherche: () => `<form id="f" class="sheet sheet-pad stack">${prefsForm(S.me.preferences)}${save}</form>`,
    envoi: () => `<form id="f" class="sheet sheet-pad stack">
      <div class="field"><span id="m-l">Mode d'envoi</span><div class="choices" role="radiogroup" aria-labelledby="m-l">
        <label class="choice"><input type="radio" name="submit_mode" value="auto" ${S.me.submit_mode === "auto" ? "checked" : ""}><span>Automatique</span></label>
        <label class="choice"><input type="radio" name="submit_mode" value="validate" ${S.me.submit_mode === "validate" ? "checked" : ""}><span>Je valide chaque envoi</span></label></div>
        <small>En automatique, les candidatures partent dès qu'elles sont prêtes. Sinon, elles t'attendent dans « À faire ».</small></div>
      <label class="field"><span>Candidatures par jour au maximum</span><input type="number" name="daily_limit" min="1" max="60" value="${S.me.daily_limit}" style="max-width:140px">
        <small>Un rythme modéré évite d'être pris pour un robot par les sites.</small></label>${save}</form>`,
    reponses: () => `<form id="f" class="sheet sheet-pad"><p class="muted" style="margin-bottom:16px">Les réponses données aux questions des formulaires. Elles sont réutilisées à chaque fois que la même question revient.</p>
      <div id="qa">${Object.entries(p.answers).map(([q, a]) => qaRow(q, a)).join("") || ""}</div>
      <div class="row" style="margin-top:14px"><button type="button" class="btn quiet" id="qa-add">Ajouter une réponse</button></div>
      <div class="stack" style="margin-top:20px">${save}</div></form>`,
    sites: () => `<div class="sheet sheet-pad"><p class="muted">Ce que CandiPilot a le droit de faire sur chaque site. Les sites absents de la liste, comme les sites carrières des entreprises, sont en envoi automatique.</p>
      ${S.sites.map((s) => `<div class="site-row"><span>${esc(s.domain)}</span><select data-site="${esc(s.domain)}" aria-label="Règle pour ${esc(s.domain)}">
        ${LEVELS.map(([v, l]) => `<option value="${v}" ${s.level === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>`).join("")}
      <form id="site-add" class="site-row"><input type="text" name="domain" placeholder="Ajouter un site, ex. jobs.exemple.fr" aria-label="Nouveau site">
        <button class="btn quiet">Ajouter en « Ne jamais postuler »</button></form></div>`,
    extension: () => `<div class="sheet sheet-pad">${extensionBlock()}</div>`,
    compte: () => `<div class="sheet sheet-pad stack"><p>Connecté en tant que <b>${esc(S.me.email)}</b>.</p>
      <div class="row"><button class="btn quiet" id="logout">Me déconnecter</button></div></div>
      <section class="section"><h2>Supprimer mon compte</h2><p class="hint">Efface ton profil, tes documents, tes offres et l'historique de tes candidatures. Irréversible.</p>
      <button class="btn danger" id="delete">Supprimer mon compte</button></section>`,
  };
  $app.innerHTML = shell("reglages", `<header class="page-head"><div><h1>Réglages</h1></div></header>
    <nav class="settings-nav" aria-label="Sections des réglages">${TABS.map(([t, l]) => `<a href="#/reglages/${t}" ${t === tab ? 'aria-current="page"' : ""}>${l}</a>`).join("")}</nav>
    ${(bodies[tab] || bodies.profil)()}`);

  const f = document.getElementById("f");
  if (f) bindTags(f);
  const done = async (form, fn) => {
    const err = form.querySelector(".error");
    try { err.textContent = ""; await fn(); S.me = await api("/api/me"); toast("Modifications enregistrées."); }
    catch (x) { err.textContent = x.message; }
  };
  f?.addEventListener("submit", (e) => {
    e.preventDefault();
    done(f, async () => {
      if (tab === "profil") await api("/api/profile", { method: "PUT", body: readIdentity(f) });
      if (tab === "recherche") {
        const body = readPrefs(f);
        if (!body.jobs.length) throw new Error("Garde au moins un métier.");
        await api("/api/preferences", { method: "PUT", body });
      }
      if (tab === "envoi") await api("/api/settings", { method: "PUT", body: { submit_mode: f.querySelector("[name=submit_mode]:checked").value, daily_limit: Number(f.daily_limit.value) } });
      if (tab === "reponses") {
        const answers = {};
        f.querySelectorAll(".qa").forEach((r) => { const [q, a] = r.querySelectorAll("input"); if (q.value.trim() && a.value.trim()) answers[q.value.trim()] = a.value.trim(); });
        await api("/api/profile", { method: "PUT", body: { answers } });
      }
    });
  });
  const lt = document.getElementById("lt");
  lt?.addEventListener("submit", (e) => { e.preventDefault(); done(lt, () => api("/api/profile", { method: "PUT", body: { letter_template: lt.letter_template.value } })); });
  if (tab === "profil") bindCv(() => { toast("CV remplacé."); viewSettings("profil"); });
  document.getElementById("qa-add")?.addEventListener("click", () => document.getElementById("qa").insertAdjacentHTML("beforeend", qaRow("", "")));
  document.getElementById("qa")?.addEventListener("click", (e) => { if (e.target.matches("[data-rm]")) e.target.closest(".qa").remove(); });
  $app.querySelectorAll("[data-site]").forEach((sel) => sel.addEventListener("change", async () => {
    await api("/api/sites", { method: "PUT", body: { domain: sel.dataset.site, level: sel.value } }); toast("Règle enregistrée.");
  }));
  document.getElementById("site-add")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await api("/api/sites", { method: "PUT", body: { domain: e.target.domain.value.trim(), level: "forbidden" } }); viewSettings("sites"); }
    catch (x) { toast(x.message); }
  });
  document.getElementById("link-ext")?.addEventListener("click", linkExtension);
  document.getElementById("logout")?.addEventListener("click", async () => { await api("/api/auth/logout", { method: "POST" }); S.me = null; go("connexion"); });
  document.getElementById("delete")?.addEventListener("click", async () => {
    if (!confirm("Supprimer définitivement ton compte et toutes tes données ?")) return;
    await api("/api/me", { method: "DELETE" }); S.me = null; go("inscription");
  });
}
const qaRow = (q, a) => `<div class="qa"><input type="text" value="${esc(q)}" placeholder="Question, ex. Prétentions salariales" aria-label="Question">
  <input type="text" value="${esc(a)}" placeholder="Réponse" aria-label="Réponse"><button type="button" class="btn link" data-rm>Retirer</button></div>`;

// ---------------------------------------------------------------- routage
async function render() {
  const [route, arg] = location.hash.replace(/^#\/?/, "").split("/");
  if (route === "connexion" || route === "inscription") return viewAuth(route);
  if (!S.me) {
    try { await load(); } catch { return; }
  }
  if (route === "demarrer" || (!onboarded() && route !== "reglages")) return viewStart();
  if (route === "candidatures" && arg) return viewApp(arg);
  if (route === "candidatures") return viewApps();
  if (route === "offres") return viewOffers();
  if (route === "reglages") return viewSettings(arg);
  return viewTodo();
}
window.addEventListener("hashchange", () => render().catch((x) => { console.error(x); toast(x.message); }));
document.addEventListener("visibilitychange", async () => { if (!document.hidden && S.me && /a-faire|candidatures|^$/.test(location.hash.slice(2))) { await load(); render(); } });
fetch("/api/me", { credentials: "same-origin" }).then(async (r) => {
  if (r.ok) { await load(); return render(); }
  if (!/connexion|inscription/.test(location.hash)) go("connexion"); else render();
});
