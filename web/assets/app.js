"use strict";
// CandiPilot : interface. Une page, sans dépendance ni étape de build.
// Routes : "" (accueil public), #/connexion, #/inscription, #/demarrer, #/accueil, #/candidatures[/id], #/offres, #/reglages[/section]

const $app = document.getElementById("app");
const S = { me: null, apps: [], dash: null };
// ================================================================ langue : français (texte source) ou anglais
// L'interface est écrite en français ; en anglais, chaque texte affiché est traduit à la volée à partir de
// window.I18N_EN (assets/i18n-en.js). Les zones marquées translate="no" (données, textes déjà traduits) sont ignorées.
const LANGS = ["fr", "en"];
let LANG = (() => {
  try { const l = localStorage.getItem("cp-lang"); if (LANGS.includes(l)) return l; } catch { /* stockage indisponible */ }
  return /^fr\b/i.test(navigator.language || "fr") ? "fr" : "en";
})();
const LOC = () => (LANG === "en" ? "en-GB" : "fr-FR");
const I18N = { exact: new Map(), tpl: [], ready: false };
function i18nCompile() {
  const esc = (x) => x.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
  for (const [k, v] of Object.entries(window.I18N_EN || {})) {
    if (!k.includes("{}")) { I18N.exact.set(k, v); continue; }
    const body = k.split("{}").map(esc).join("([\\s\\S]+?)");
    I18N.tpl.push({ re: new RegExp(`^${body}$`), out: v, weight: k.replace(/\{\}/g, "").length });
  }
  I18N.tpl.sort((a, b) => b.weight - a.weight);          // les gabarits les plus précis d'abord
  I18N.ready = true;
}
function tr(text, depth = 0) {
  if (LANG !== "en" || !I18N.ready || !text || depth > 4) return text;
  const m = /^(\s*)([\s\S]*?)(\s*)$/.exec(text), core = m[2].replace(/\s+/g, " ");
  if (!/[A-Za-zÀ-ÿ]/.test(core)) return text;
  let out = I18N.exact.get(core);
  if (out == null && /^[a-zà-ÿ]/.test(core)) {            // « Pilote : analyse en pause » (libellé mis en minuscules)
    const up = I18N.exact.get(core[0].toUpperCase() + core.slice(1));
    if (up) out = up[0].toLowerCase() + up.slice(1);
  }
  if (out == null) {                                      // « 3 offres trouvées » : nombre + texte connu
    const n = /^([\d\u202f\u00a0 .,]+)\s(.+)$/.exec(core);
    if (n && I18N.exact.has(n[2])) out = `${n[1]} ${I18N.exact.get(n[2])}`;
  }
  if (out == null) {
    for (const t of I18N.tpl) {
      const g = t.re.exec(core);
      if (!g) continue;
      const parts = g.slice(1).map((x) => tr(x, depth + 1));
      let i = 0;
      out = t.out.replace(/\{(\d*)\}/g, (_, d) => (d ? parts[d - 1] : parts[i++]) ?? "");
      break;
    }
  }
  return out == null ? text : m[1] + out + m[3];
}
const I18N_ATTRS = ["aria-label", "placeholder", "title", "alt"];
function trTree(root) {
  if (LANG !== "en" || !I18N.ready || !root) return;
  if (root.nodeType === 3) { if (!skipNode(root.parentElement)) { const t = tr(root.nodeValue); if (t !== root.nodeValue) root.nodeValue = t; } return; }
  if (root.nodeType !== 1 || skipNode(root)) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.nodeType === 1 && skipNode(n) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
  for (let n = root; n; n = w.nextNode()) {
    if (n.nodeType === 3) { const t = tr(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t; continue; }
    for (const a of I18N_ATTRS) if (n.hasAttribute(a)) { const v = n.getAttribute(a), t = tr(v); if (t !== v) n.setAttribute(a, t); }
  }
}
function skipNode(el) {
  return !!el && (/^(SCRIPT|STYLE|TEXTAREA|CODE|PRE)$/.test(el.tagName) || el.closest?.("[translate=no]"));
}
let i18nObs = null;
function i18nWatch() {
  if (i18nObs || LANG !== "en") return;
  const run = (records) => {
    i18nObs.disconnect();
    for (const r of records) {
      if (r.type === "childList") r.addedNodes.forEach(trTree);
      else if (r.type === "characterData") trTree(r.target);
      else if (r.type === "attributes") { const v = r.target.getAttribute(r.attributeName); const t = v && !skipNode(r.target) ? tr(v) : v; if (t !== v) r.target.setAttribute(r.attributeName, t); }
    }
    observe();
  };
  const observe = () => i18nObs.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: I18N_ATTRS });
  i18nObs = new MutationObserver(run);
  observe();
}
async function i18nStart() {
  document.documentElement.lang = LANG;
  if (LANG === "en") {
    if (!window.I18N_EN) { try { await loadScript("/assets/i18n-en.js"); } catch { /* reste en français */ } }
    if (!I18N.ready) i18nCompile();
    trTree(document.documentElement);
    document.title = tr(document.title);
    i18nWatch();
  }
  document.documentElement.classList.remove("i18n-wait");
}
async function setLang(l, { save = true } = {}) {
  if (!LANGS.includes(l) || l === LANG) return;
  try { localStorage.setItem("cp-lang", l); } catch { /* stockage indisponible */ }
  if (save && S.me) { try { await api("/api/settings", { method: "PUT", body: { lang: l } }); } catch { /* préférence locale gardée */ } }
  location.reload();                                         // repart d'une page propre dans la nouvelle langue
}
const langToggle = (cls = "btn text") => `<button type="button" class="${cls} lang-toggle" data-lang="${LANG === "en" ? "fr" : "en"}" translate="no" lang="${LANG === "en" ? "fr" : "en"}">${LANG === "en" ? "Français" : "English"}</button>`;
document.addEventListener("click", (e) => { const b = e.target.closest("[data-lang]"); if (b) setLang(b.dataset.lang); });
const UI = { appQuery: "", appGroup: "all", appSort: "recent", offerQuery: "", offerGroup: "good", offerSort: "score" };

// ================================================================ outils
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const lcFirst = (t) => t.charAt(0).toLowerCase() + t.slice(1);   // « Clé Claude à ajouter » → « clé Claude à ajouter »
const icon = (n, cls = "") => `<svg class="ico ${cls}" aria-hidden="true"><use href="#i-${n}"/></svg>`;
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
const day = (iso) => iso ? new Date(iso).toLocaleDateString(LOC(), { day: "numeric", month: "long" }) : "";
const when = (iso) => {
  if (!iso) return "";
  const d = new Date(iso), now = new Date(), y = new Date(now); y.setDate(now.getDate() - 1);
  const hm = d.toLocaleTimeString(LOC(), { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return `aujourd'hui, ${hm}`;
  if (d.toDateString() === y.toDateString()) return `hier, ${hm}`;
  return `${d.toLocaleDateString(LOC(), { day: "numeric", month: "short" })}, ${hm}`;
};
const plural = (n, one, many) => `${n} ${n > 1 ? many : one}`;
const store = { get(k) { try { return localStorage.getItem(k); } catch { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch { /* navigation privée */ } } };
const go = (route) => { location.hash = "#/" + route; };

async function api(path, { method = "GET", body, form } = {}) {
  const opt = { method, headers: { "X-CandiPilot": "1" }, credentials: "same-origin" };
  if (form) opt.body = form;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(path, opt); } catch { throw new Error("Connexion au serveur impossible. Vérifie ta connexion Internet."); }
  if (r.status === 401 && !path.startsWith("/api/auth/")) { S.me = null; go("connexion"); throw new Error("Ta session a expiré. Reconnecte-toi."); }
  const data = r.headers.get("content-type")?.includes("json") ? await r.json() : null;
  if (!r.ok) {
    const d = data?.detail;
    throw new Error(Array.isArray(d) ? "Certains champs sont invalides." : d || `Le serveur a répondu par une erreur (${r.status}).`);
  }
  return data;
}

function toast(msg, kind = "ok") {
  const box = document.getElementById("toasts");
  const t = document.createElement("div");
  t.className = `toast ${kind === "error" ? "error" : ""}`;
  t.innerHTML = `${icon(kind === "error" ? "alert" : "check")}<span>${esc(msg)}</span>`;
  box.append(t);
  setTimeout(() => t.remove(), kind === "error" ? 6000 : 3200);
}

// Bouton occupé pendant une action : retour visuel immédiat, pas de double clic.
async function busy(btn, fn) {
  if (btn) { btn.setAttribute("aria-busy", "true"); btn.disabled = true; }
  try { return await fn(); }
  finally { if (btn && btn.isConnected) { btn.removeAttribute("aria-busy"); btn.disabled = false; } }
}

// Fenêtre de confirmation (modale native : focus piégé, Échap pour fermer).
function confirmDialog({ title, body, confirm, danger = false }) {
  const d = document.getElementById("dialog");
  d.innerHTML = `<form method="dialog"><div class="dialog-body"><h2 id="dialog-title">${esc(title)}</h2><p>${esc(body)}</p></div>
    <div class="dialog-foot"><button class="btn secondary" value="non">Annuler</button><button class="btn ${danger ? "danger" : ""}" value="oui">${esc(confirm)}</button></div></form>`;
  d.returnValue = "";
  d.showModal();
  return new Promise((resolve) => d.addEventListener("close", () => resolve(d.returnValue === "oui"), { once: true }));
}

function tip(text, align = "", label = "En savoir plus") {
  const id = "tip-" + Math.random().toString(36).slice(2, 8);
  return `<span class="tip ${align}"><button type="button" aria-label="${esc(label)}" aria-describedby="${id}">${icon("info", "ico-s")}</button><span role="tooltip" id="${id}">${esc(text)}</span></span>`;
}

// Menus déroulants : un seul ouvert, fermeture par Échap ou clic extérieur.
document.addEventListener("click", (e) => {
  const trigger = e.target.closest("[aria-haspopup=menu]");
  document.querySelectorAll(".menu [role=menu]").forEach((m) => {
    if (!trigger || m.previousElementSibling !== trigger) { m.hidden = true; m.previousElementSibling?.setAttribute("aria-expanded", "false"); }
  });
  if (trigger) {
    const m = trigger.nextElementSibling, open = m.hidden;
    m.hidden = !open; trigger.setAttribute("aria-expanded", String(open));
    if (open) m.querySelector("[role=menuitem]")?.focus();
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const open = [...document.querySelectorAll(".menu [role=menu]")].find((m) => !m.hidden);
  if (open) { open.hidden = true; open.previousElementSibling.setAttribute("aria-expanded", "false"); open.previousElementSibling.focus(); }
});

// ================================================================ vocabulaire du produit
const GROUP = {
  matched: "run", preparing: "run", queued: "run", applying: "run",
  needs_user: "you", prefilled: "you", awaiting_validation: "you", uncertain: "you",
  submitted: "sent", failed: "off", skipped: "off",
};
const GROUP_LABEL = { all: "Toutes", you: "À toi", run: "En cours", sent: "Confirmées", off: "Écartées" };
function statusLabel(a) {
  if (a.status === "needs_user") return { login: "Connexion requise", captcha: "Vérification requise", question: "Question", blocked: "Bloquée" }[a.needs_user_reason] || "Intervention";
  // offre retenue → dossier en préparation → dossier prêt → candidature en cours → candidature confirmée
  return { matched: "Offre retenue", preparing: "Dossier en préparation", queued: "Dossier prêt", applying: "Candidature en cours", prefilled: "À envoyer par toi",
           awaiting_validation: "Attend ton signal", uncertain: "Envoi à vérifier", submitted: "Confirmée", failed: "Échec", skipped: "Écartée" }[a.status] || a.status;
}
const statusTag = (a) => `<span class="status ${GROUP[a.status]}">${esc(statusLabel(a))}</span>`;
// La note de Claude est traduite en un niveau lisible, toujours accompagné de ses raisons.
function fitOf(score) {
  if (score === null || score === undefined) return { level: 0, label: "En analyse" };
  if (score >= 85) return { level: 3, label: "Très pertinente" };
  if (score >= 70) return { level: 2, label: "Pertinente" };
  if (score >= 50) return { level: 1, label: "Possible" };
  return { level: 0, label: "Peu pertinente" };
}
const fitTag = (score) => { const f = fitOf(score); return `<span class="fit" data-level="${f.level}"><i aria-hidden="true"><b></b><b></b><b></b></i>${f.label}</span>`; };
const SOURCE = { france_travail: "France Travail", adzuna: "Adzuna (agrégateur)", manual: "Ajoutée par toi", wttj: "Welcome to the Jungle",
  societegenerale: "Site carrières Société Générale", bpce: "Site carrières du groupe BPCE", bnpparibas: "Site carrières BNP Paribas",
  greenhouse: "Site carrières (Greenhouse)", lever: "Site carrières (Lever)", ashby: "Site carrières (Ashby)",
  smartrecruiters: "Site carrières (SmartRecruiters)", workable: "Site carrières (Workable)" };
const onboarded = () => S.me && S.me.profile.has_cv && S.me.profile.first_name && S.me.preferences.jobs.length;
const consentKey = () => `cp-consent-${S.me?.id}`;
const hasExtension = () => !!document.documentElement.dataset.candipilotExtension;
const EXT_MIN = [3, 0, 2];   // 3.0 : mode écran ; 3.0.1 : sélecteur de fichiers intercepté ; 3.0.2 : mise à jour automatique
const extOutdated = () => { const v = (document.documentElement.dataset.candipilotExtension || "0").split(".").map(Number);
  for (let i = 0; i < 3; i++) { if ((v[i] || 0) !== EXT_MIN[i]) return (v[i] || 0) < EXT_MIN[i]; } return false; };
const isTouch = () => matchMedia("(pointer: coarse)").matches;

// État réel du pilote, calculé à partir du serveur (pas de ce navigateur) : c'est ce que l'utilisateur doit savoir d'abord.
function pilotState() {
  const ext = S.me.extension || {}, d = S.dash || {}, p = S.me.profile, pr = S.me.preferences;
  const ready = (d.applications?.queued || 0) + (d.applications?.awaiting_validation || 0);
  if (S.me.paused) return { key: "paused", tone: "off", label: "En pause", detail: "Aucune recherche ni candidature ne part tant que le pilote est en pause." };
  if (!p.has_cv || !pr.jobs.length) return { key: "setup", tone: "you", label: "Profil incomplet", detail: !p.has_cv ? "Ajoute ton CV pour que les offres puissent être analysées." : "Indique au moins un métier recherché.", href: !p.has_cv ? "#/reglages/profil" : "#/reglages/recherche", cta: "Compléter" };
  const ck = S.me.claude_key || {};
  if (!ck.set && !ck.shared) return ck.available
    ? { key: "nokey", tone: "you", label: "Clé Claude à ajouter", detail: "Ajoute ta clé Claude pour lancer l'analyse des offres et les candidatures : c'est elle qui paie ta consommation.", href: "#/reglages/cle", cta: "Ajouter ma clé" }
    : { key: "nokey", tone: "you", label: "Compte en attente", detail: "Ton compte attend son activation : aucune analyse ni candidature ne part pour l'instant." };
  if (d.brain_issue) return { key: "brain", tone: "you", label: "Analyse en pause", detail: d.brain_issue };
  if (!ext.connected) return { key: "noext", tone: "you", label: "En attente de l'extension",
    detail: `${ext.seen_at ? `Extension vue pour la dernière fois ${when(ext.seen_at)}.` : "L'extension n'a encore jamais contacté CandiPilot."} Les dépôts se font depuis Chrome, sur ton ordinateur : ouvre Chrome avec l'extension reliée${ready ? ` pour envoyer ${plural(ready, "candidature prête", "candidatures prêtes")}` : ""}.`,
    href: "#/reglages/extension", cta: "Voir l'extension" };
  if (d.search_running) return { key: "search", tone: "run", label: "Recherche en cours", detail: "CandiPilot parcourt les sources d'offres." };
  return { key: "on", tone: "sent", label: "Actif", detail: `Extension connectée${ext.version ? ` (version ${ext.version})` : ""}. Les candidatures autorisées partent sans toi.` };
}

async function load() {
  const [me, apps, dash] = await Promise.all([api("/api/me"), api("/api/applications"), api("/api/dashboard")]);
  Object.assign(S, { me, apps, dash });
  let local = null; try { local = localStorage.getItem("cp-lang"); } catch { /* stockage indisponible */ }
  if (!local && me.lang && me.lang !== LANG) setLang(me.lang, { save: false });   // choix fait sur un autre appareil
}

// ================================================================ coque de l'application
const NAV = [["accueil", "Accueil", "home"], ["candidatures", "Candidatures", "list"], ["offres", "Offres", "search"], ["reglages", "Réglages", "sliders"]];
function accountMenu(up) {
  return `<div class="menu ${up ? "up" : ""}">
    <button type="button" aria-haspopup="menu" aria-expanded="false" ${up ? "" : 'class="icon-btn" aria-label="Mon compte"'}>${icon("user")}${up ? `<span>${esc(S.me.email)}</span>` : ""}</button>
    <div role="menu" hidden><p class="menu-head">${esc(S.me.email)}</p>
      <a role="menuitem" href="#/reglages/profil">${icon("user")}Mon profil</a>
      <a role="menuitem" href="#/reglages/donnees">${icon("shield")}Compte et sécurité</a>
      <button role="menuitem" type="button" data-lang="${LANG === "en" ? "fr" : "en"}" translate="no" lang="${LANG === "en" ? "fr" : "en"}">${icon("globe")}${LANG === "en" ? "Français" : "English"}</button>
      <button role="menuitem" type="button" data-logout>${icon("logout")}Se déconnecter</button></div></div>`;
}
const initials = () => (((S.me.profile.first_name || S.me.email)[0] || "") + ((S.me.profile.last_name || "")[0] || "")).toUpperCase();
const PAGE_NAME = { accueil: "Accueil", candidatures: "Candidatures", offres: "Offres", reglages: "Réglages" };
function shell(current, inner) {
  const todo = S.apps.filter((a) => GROUP[a.status] === "you").length;
  const p = S.me.profile, ps = pilotState();
  return `<div class="shell">
    <nav class="rail" aria-label="Navigation principale">
      <a class="brand" href="#/accueil"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
      <div class="nav">${NAV.map(([r, l, i]) => `<a href="#/${r}" ${current === r ? 'aria-current="page"' : ""}>${icon(i)}<span>${l}</span>
        ${r === "accueil" && todo ? `<span class="count"><span class="sr-only">, </span>${todo}<span class="sr-only"> à traiter</span></span>` : ""}</a>`).join("")}</div>
      <a class="rail-status" href="${ps.href || "#/reglages/autorisations"}"><span class="row"><b>Pilote</b><span class="status ${ps.tone}" style="padding:2px 6px">${esc(ps.label)}</span></span>
        <span class="caption">${S.me.submit_mode === "validate" ? "Envoi à ton signal" : "Envoi automatique"}, ${S.me.daily_limit} par jour au plus</span></a>
    </nav>
    <div class="workspace">
      <header class="topbar">
        <a class="brand brand-m" href="#/accueil"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
        <p class="crumbs">CandiPilot ${icon("arrow-left", "ico-s")}<b>${PAGE_NAME[current] || ""}</b></p>
        <form class="search-pill" role="search" data-search><label class="sr-only" for="top-q">Rechercher une candidature</label>${icon("search", "ico-s")}<input id="top-q" type="search" placeholder="Rechercher une entreprise, un poste…"></form>
        <div class="top-actions">
          <div class="menu notif"><button type="button" class="icon-btn bell" aria-haspopup="menu" aria-expanded="false" data-bell aria-label="${esc(bellLabel(todo))}">${icon("bell")}${bellDot(todo)}</button>
            <div role="menu" hidden class="notif-panel" aria-label="Notifications"><p class="menu-head">Notifications</p><div data-notif-list><p class="notif-empty">Chargement…</p></div></div></div>
          <div class="menu"><button type="button" class="chip-user" aria-haspopup="menu" aria-expanded="false" aria-label="Mon compte"><span class="avatar" aria-hidden="true">${esc(initials())}</span>
            <span><b>${esc(p.first_name ? `${p.first_name} ${p.last_name}`.trim() : S.me.email)}</b><span>Pilote : ${esc(lcFirst(ps.label))}</span></span></button>
            <div role="menu" hidden><p class="menu-head">${esc(S.me.email)}</p>
              <a role="menuitem" href="#/reglages/profil">${icon("user")}Mon profil</a>
              <a role="menuitem" href="#/reglages/autorisations">${icon("sliders")}Autorisations</a>
              <a role="menuitem" href="#/reglages/donnees">${icon("shield")}Compte et sécurité</a>
              <button role="menuitem" type="button" data-lang="${LANG === "en" ? "fr" : "en"}" translate="no" lang="${LANG === "en" ? "fr" : "en"}">${icon("globe")}${LANG === "en" ? "Français" : "English"}</button>
              <button role="menuitem" type="button" data-logout>${icon("logout")}Se déconnecter</button></div></div>
        </div>
      </header>
      <main class="app" id="contenu" tabindex="-1">${inner}</main>
    </div></div>`;
}
function bindShell() {
  $app.querySelector("[data-search]")?.addEventListener("submit", (e) => {
    e.preventDefault(); UI.appQuery = e.target.querySelector("input").value; UI.appGroup = "all";
    if (location.hash === "#/candidatures") viewApps(); else go("candidatures");
  });
  $app.querySelector("[data-bell]")?.addEventListener("click", (e) => {
    const btn = e.currentTarget;
    setTimeout(() => { if (!btn.nextElementSibling.hidden) openNotifs(btn); });   // après l'ouverture par le gestionnaire des menus
  });
  $app.querySelectorAll("[data-logout]").forEach((b) => b.addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" }); S.me = null; location.href = "/";
  }));
}
// ================================================================ cloche : notifications
const unreadN = () => S.dash?.notifications_unread || 0;
function bellLabel(todo) {
  const u = unreadN();
  return `Notifications${u ? `, ${plural(u, "non lue", "non lues")}` : ""}${todo ? `, ${plural(todo, "intervention en attente", "interventions en attente")}` : ""}`;
}
function bellDot(todo) {
  const u = unreadN();
  return u ? `<span class="dot" aria-hidden="true">${u > 9 ? "9+" : u}</span>` : todo ? `<span class="dot sm" aria-hidden="true"></span>` : "";
}
function notifView(n) {
  const c = n.company ? esc(n.company) : "";
  const needs = { login: ["key", "Connexion requise"], captcha: ["alert", "Vérification requise"], question: ["question", "Question à trancher"], blocked: ["alert", "Candidature bloquée"] }[n.reason] || ["bell", "Action requise"];
  const [ico, tone, title] = {
    needs_user: [needs[0], "amber", c ? `${needs[1]} chez ${c}` : needs[1]],
    prefilled: ["send", "amber", c ? `À envoyer par toi : ${c}` : "À envoyer par toi"],
    submitted: ["check", "green", c ? `Candidature confirmée chez ${c}` : "Candidature confirmée"],
    failed: ["x", "", c ? `Candidature écartée : ${c}` : "Candidature écartée"],
    ops_alert: ["shield", "blue", "Alerte exploitant"],
  }[n.event] || ["bell", "", esc(n.subject)];
  return `<a role="menuitem" class="notif-item ${n.unread ? "unread" : ""}" href="${esc(n.link || "#/candidatures")}">
    <span class="tile ${tone}" aria-hidden="true">${icon(ico, "ico-s")}</span>
    <span class="notif-body"><b>${title}${n.unread ? '<span class="sr-only">, non lue</span>' : ""}</b>${n.text ? `<span class="notif-text" translate="no">${esc(n.text)}</span>` : ""}<span class="notif-when">${esc(when(n.at))}</span></span></a>`;
}
async function openNotifs(btn) {
  const box = btn.nextElementSibling.querySelector("[data-notif-list]");
  const todo = S.apps.filter((a) => GROUP[a.status] === "you").length;
  let n;
  try { n = await api("/api/notifications?limit=15"); } catch { box.innerHTML = `<p class="notif-empty">Notifications indisponibles pour le moment. Réessaie dans un instant.</p>`; return; }
  const waiting = todo ? `<a role="menuitem" class="notif-todo" href="#/accueil">${icon("bell", "ico-s")}<span>${plural(todo, "intervention t'attend", "interventions t'attendent")}</span><span class="notif-go">Traiter</span></a>` : "";
  box.innerHTML = waiting + (n.items.length
    ? `<div class="notif-list">${n.items.map(notifView).join("")}</div><a role="menuitem" class="notif-all" href="#/candidatures">Voir toutes les candidatures</a>`
    : `<p class="notif-empty">Rien pour l'instant. Tu seras prévenu ici quand une candidature est confirmée ou attend ton action.</p>`);
  if (!btn.nextElementSibling.hidden) box.querySelector("[role=menuitem]")?.focus();
  if (n.unread) {
    try { await api("/api/notifications/read", { method: "POST", body: { upto: n.items[0].id } }); } catch { return; }
    if (S.dash) S.dash.notifications_unread = 0;
    btn.querySelector(".dot")?.remove();
    btn.insertAdjacentHTML("beforeend", bellDot(todo));
    btn.setAttribute("aria-label", bellLabel(todo));
  }
}

function skeleton() {
  const line = (w, h = 14) => `<span class="sk" style="width:${w};height:${h}px"></span>`;
  return `<div class="shell"><nav class="rail" aria-hidden="true"><span class="brand"><span class="brand-mark"></span>CandiPilot</span></nav>
    <main class="app" aria-busy="true"><span class="sr-only">Chargement</span><div class="stack-l">${line("220px", 28)}${line("380px")}
    <div class="panel panel-pad stack">${line("40%")}${line("90%")}${line("70%")}</div><div class="panel panel-pad stack">${line("35%")}${line("85%")}</div></div></main></div>`;
}

function pilot() {
  const sent = S.dash?.sent_last_24h ?? 0, on = !S.me.paused;
  return `<div class="pilot ${on ? "on" : ""}">
    <span class="live" aria-hidden="true"></span>
    <div class="pilot-text"><b id="pilot-l">${on ? "Pilote actif" : "Pilote en pause"}</b>
      <span id="pilot-d">${on ? `${plural(sent, "envoyée", "envoyées")} sur les 24 dernières heures, ${S.me.daily_limit} au plus` : "Aucune candidature ne part tant que le pilote est en pause."}</span></div>
    <span class="switch"><input type="checkbox" id="pilot" role="switch" ${on ? "checked" : ""} aria-labelledby="pilot-l" aria-describedby="pilot-d"><span></span></span></div>`;
}
function bindPilot() {
  document.getElementById("pilot")?.addEventListener("change", async (e) => {
    const paused = !e.target.checked;
    try {
      await api("/api/settings", { method: "PUT", body: { paused } });
      S.me.paused = paused; toast(paused ? "Pilote mis en pause." : "Pilote relancé."); render();
    } catch (x) { e.target.checked = !e.target.checked; toast(x.message, "error"); }
  });
}

// ================================================================ connexion et inscription
// ================================================================ compte : connexion, création, mot de passe oublié
const AUTH_HEAD = {
  inscription: "Quelques minutes de réglage, puis tes candidatures avancent.",
  connexion: "Content de te revoir.",
  oubli: "Pas de panique : un lien suffit pour choisir un nouveau mot de passe.",
  reset: "Choisis un nouveau mot de passe, puis tu reprends là où tu en étais.",
};
function authFrame(mode, inner) {
  $app.innerHTML = `<div class="auth">
    <aside class="auth-aside">
      <a class="brand" href="/"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
      <img class="auth-photo" src="/assets/img/connexion-cabinet.webp" width="780" height="1040" alt="" decoding="async">
      <div class="stack-l"><h2>${AUTH_HEAD[mode]}</h2>
        <ul class="facts-list">
          <li>${icon("shield")}<p><b>Ton mot de passe reste à toi</b><span>Celui des sites d'emploi n'est jamais saisi ni enregistré par CandiPilot.</span></p></li>
          <li>${icon("eye")}<p><b>Tout est visible</b><span>Chaque offre retenue est expliquée, chaque envoi a sa preuve.</span></p></li>
          <li>${icon("sliders")}<p><b>Tu décides du rythme</b><span>Validation de chaque envoi ou envoi automatique, limite par jour, pause.</span></p></li>
        </ul></div>
      <p class="caption">Tu peux supprimer ton compte et toutes tes données à tout moment.<br>${legalLinks()}</p>
    </aside>
    <main class="auth-main" id="contenu"><div class="auth-top"><a class="brand" href="/"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>${langToggle("btn text")}</div><div class="auth-body">${inner}</div></main></div>`;
}
const emailField = (value = "") => `<div class="field"><label class="label" for="a-email">E-mail</label>
  <input id="a-email" type="email" name="email" autocomplete="email" required aria-describedby="a-email-err" value="${esc(value)}"><span class="err" id="a-email-err"></span></div>`;
function pwField({ id = "a-pw", name = "password", label = "Mot de passe", auto = "current-password", hint = "", extra = "" } = {}) {
  const lab = `<label class="label" for="${id}">${label}</label>`;
  return `<div class="field">${extra ? `<div class="spread">${lab}${extra}</div>` : lab}
    <div class="pw-wrap"><input id="${id}" type="password" name="${name}" autocomplete="${auto}" minlength="8" required aria-describedby="${id}-hint ${id}-err">
      <button type="button" class="icon-btn" data-show="${id}" aria-label="Afficher le mot de passe" aria-pressed="false">${icon("eye")}</button></div>
    <span class="hint" id="${id}-hint">${hint}</span><span class="err" id="${id}-err"></span></div>`;
}
function bindShowPw(root = $app) {
  root.querySelectorAll("[data-show]").forEach((b) => b.addEventListener("click", () => {
    const pw = document.getElementById(b.dataset.show), show = pw.type === "password";
    pw.type = show ? "text" : "password";
    b.setAttribute("aria-pressed", String(show));
    b.setAttribute("aria-label", show ? "Masquer le mot de passe" : "Afficher le mot de passe");
  }));
}
const validEmail = (v) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v.trim());
function checkFields(pairs) {
  let ok = true;
  for (const [el, msg] of pairs) {
    el.setAttribute("aria-invalid", msg ? "true" : "false");
    document.getElementById(`${el.id}-err`).textContent = msg;
    if (msg) ok = false;
  }
  if (!ok) pairs.find(([, m]) => m)[0].focus();
  return ok;
}
const pwMsg = (v) => v.length >= 8 ? "" : "Le mot de passe doit contenir 8 caractères au moins.";
const lastEmail = () => { try { return sessionStorage.getItem("cp-email") || ""; } catch { return ""; } };
const keepEmail = (v) => { try { sessionStorage.setItem("cp-email", v); } catch { /* navigation privée */ } };

function viewAuth(mode) {
  const signup = mode === "inscription";
  authFrame(mode, `<form id="auth" class="stack" novalidate>
      <div><h1>${signup ? "Créer ton compte" : "Connexion"}</h1>
        <p class="muted" style="margin-top:6px">${signup ? "Ton e-mail sert à te connecter et à recevoir les alertes." : "Avec l'e-mail de ton compte CandiPilot."}</p></div>
      ${emailField(lastEmail())}
      ${pwField({ auto: signup ? "new-password" : "current-password", hint: signup ? "8 caractères au moins." : "",
        extra: signup ? "" : `<a class="caption" href="#/mot-de-passe-oublie" data-forgot>Mot de passe oublié ?</a>` })}
      ${signup ? `<div class="field"><label class="terms"><input type="checkbox" id="a-terms" name="terms" aria-describedby="a-terms-err">
        <span>J'accepte les <a href="#/conditions" target="_blank">conditions d'utilisation</a> et j'ai lu la <a href="#/confidentialite" target="_blank">politique de confidentialité</a>.</span></label><span class="err" id="a-terms-err"></span></div>` : ""}
      <p class="form-error" id="a-err" role="alert"></p>
      <button class="btn lg" type="submit">${signup ? "Créer mon compte" : "Me connecter"}</button>
      <p class="caption">${signup ? 'Déjà un compte ? <a href="#/connexion">Me connecter</a>' : 'Pas encore de compte ? <a href="#/inscription">Créer un compte</a>'}</p>
    </form>`);
  const f = document.getElementById("auth");
  bindShowPw();
  f.querySelector("[data-forgot]")?.addEventListener("click", () => keepEmail(f.email.value.trim()));
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    document.getElementById("a-err").textContent = "";
    const checks = [[f.email, validEmail(f.email.value) ? "" : "Saisis une adresse e-mail valide."], [f.password, pwMsg(f.password.value)]];
    if (signup) checks.push([f.terms, f.terms.checked ? "" : "Accepte les conditions d'utilisation pour créer ton compte."]);
    if (!checkFields(checks)) return;
    busy(f.querySelector("button[type=submit]"), async () => {
      try {
        await api(signup ? "/api/auth/signup" : "/api/auth/login", { method: "POST", body: signup
          ? { email: f.email.value.trim(), password: f.password.value, accept_terms: true, lang: LANG }
          : { email: f.email.value.trim(), password: f.password.value } });
        keepEmail("");
        await load();
        go(onboarded() ? "accueil" : "demarrer");
      } catch (x) {
        document.getElementById("a-err").innerHTML = esc(x.message) + (!signup && /incorrect/.test(x.message) ? ` <a href="#/mot-de-passe-oublie">Recevoir un lien pour le changer</a>` : "");
        keepEmail(f.email.value.trim());
      }
    });
  });
  (f.email.value ? f.password : f.email).focus();
}

// ================================================================ pages légales, confirmation d'adresse
const LEGAL_PAGES = [["mentions-legales", "Mentions légales"], ["confidentialite", "Confidentialité"], ["conditions", "Conditions d'utilisation"]];
const legalLinks = (sep = ", ") => LEGAL_PAGES.map(([k, l]) => `<a href="#/${k}">${l}</a>`).join(sep);
function loadScript(src) {
  return new Promise((ok, ko) => { const el = document.createElement("script"); el.src = src; el.onload = ok; el.onerror = ko; document.head.append(el); });
}
async function viewLegal(key) {
  if (!window.LEGAL) { try { await loadScript("/assets/legal.js"); } catch { toast("Page indisponible pour le moment.", "error"); return; } }
  const L = window.LEGAL, page = (L[LANG] || L.fr)[key];
  document.title = `${page.title} | CandiPilot`;
  $app.innerHTML = `<div class="legal-page">
    <header class="legal-head"><a class="brand" href="/"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
      <span class="row">${langToggle("btn text")}<a class="btn text" href="${S.me ? "#/accueil" : "/"}">${icon("arrow-left", "ico-s")}${S.me ? "Retour à mon espace" : "Retour à l'accueil"}</a></span></header>
    <main id="contenu" class="legal" translate="no"><h1>${page.title}</h1><p class="caption">Mise à jour : ${L.updated[LANG] || L.updated.fr}</p>${page.html}</main>
    <footer class="legal-foot"><nav aria-label="Documents légaux">${LEGAL_PAGES.map(([k, l]) => `<a href="#/${k}" ${k === key ? 'aria-current="page"' : ""}>${l}</a>`).join("")}</nav></footer></div>`;
  window.scrollTo(0, 0);
}
async function viewVerify(token) {
  history.replaceState(null, "", "#/verifier");
  authFrame("verify", `<div class="stack" aria-busy="true"><span class="sk" style="width:60%;height:28px"></span></div>`);
  const box = $app.querySelector(".auth-body");
  let session = false;
  try { session = (await (await fetch("/api/auth/session", { credentials: "same-origin" })).json()).authenticated; } catch { /* hors ligne */ }
  try {
    const r = await api("/api/auth/verify", { method: "POST", body: { token: token || "" } });
    box.innerHTML = `<div class="stack" id="auth"><span class="tile green" aria-hidden="true">${icon("check")}</span><h1>Adresse confirmée</h1>
      <p class="muted"><b>${esc(r.email)}</b> est bien la tienne : les alertes et les liens de mot de passe arriveront ici.</p>
      <div><a class="btn lg" href="${session ? "#/accueil" : "#/connexion"}">${session ? "Ouvrir mon espace" : "Me connecter"}</a></div></div>`;
    if (S.me) S.me.email_verified = true;
  } catch (x) {
    box.innerHTML = `<div class="stack" id="auth"><span class="tile amber" aria-hidden="true">${icon("clock")}</span><h1>Ce lien n'est plus valable</h1>
      <p class="muted">${esc(x.message)}</p><div><a class="btn lg" href="${session ? "#/reglages/donnees" : "#/connexion"}">${session ? "Renvoyer un lien" : "Me connecter"}</a></div></div>`;
  }
}
function verifyNotice() {
  if (!S.me?.mail_enabled || S.me.email_verified) return "";
  return `<div class="notice info"><span class="tile blue" aria-hidden="true">${icon("send")}</span><div><b>Confirme ton adresse e-mail</b>
    <p class="muted">Un lien a été envoyé à ${esc(S.me.email)}. Il garantit que tes alertes et tes liens de mot de passe arrivent au bon endroit.</p>
    <div class="row"><button class="btn secondary" type="button" data-resend-verify>Renvoyer le lien</button></div></div></div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-resend-verify]");
  if (!b) return;
  busy(b, async () => {
    try {
      const r = await api("/api/auth/verify/resend", { method: "POST" });
      if (r.verified) { S.me.email_verified = true; toast("Ton adresse est déjà confirmée."); render(); }
      else toast(`Lien envoyé à ${S.me.email}.`);
    } catch (x) { toast(x.message, "error"); }
  });
});
AUTH_HEAD.verify = "Une adresse confirmée, ce sont des alertes qui arrivent au bon endroit.";

function viewForgot() {
  authFrame("oubli", `<form id="auth" class="stack" novalidate>
      <div><h1>Mot de passe oublié</h1>
        <p class="muted" style="margin-top:6px">Saisis l'e-mail de ton compte : tu reçois un lien pour choisir un nouveau mot de passe. Il est valable 1 heure.</p></div>
      ${emailField(lastEmail())}
      <p class="form-error" id="a-err" role="alert"></p>
      <button class="btn lg" type="submit">Recevoir le lien</button>
      <p class="caption"><a href="#/connexion">Retour à la connexion</a></p>
    </form>`);
  const f = document.getElementById("auth");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!checkFields([[f.email, validEmail(f.email.value) ? "" : "Saisis une adresse e-mail valide."]])) return;
    const email = f.email.value.trim();
    busy(f.querySelector("button[type=submit]"), async () => {
      try {
        const r = await api("/api/auth/forgot", { method: "POST", body: { email } });
        keepEmail(email);
        if (r.mail === false) {
          document.getElementById("a-err").textContent = "L'envoi d'e-mails n'est pas encore activé sur CandiPilot : le lien ne peut pas partir. Écris au support pour récupérer ton accès.";
          return;
        }
        f.outerHTML = `<div class="stack" id="auth" tabindex="-1"><span class="tile green" aria-hidden="true">${icon("send")}</span>
          <h1>Regarde ta boîte mail</h1>
          <p class="muted">Si un compte existe pour <b>${esc(email)}</b>, un lien vient de partir. Il est valable 1 heure et ne sert qu'une fois.</p>
          <p class="caption">Rien reçu après quelques minutes ? Vérifie les courriers indésirables, puis <button type="button" class="btn text inline" id="again">renvoie le lien</button>.</p>
          <p class="caption"><a href="#/connexion">Retour à la connexion</a></p></div>`;
        const done = document.getElementById("auth"); done.focus();
        document.getElementById("again").addEventListener("click", () => viewForgot());
      } catch (x) { document.getElementById("a-err").textContent = x.message; }
    });
  });
  f.email.focus();
}

async function viewReset(token) {
  // Le jeton ne reste pas dans l'historique du navigateur.
  history.replaceState(null, "", "#/mot-de-passe");
  if (!token) { token = UI.resetToken; } else { UI.resetToken = token; }
  authFrame("reset", `<div class="stack" aria-busy="true"><span class="sk" style="width:60%;height:28px"></span><span class="sk" style="width:90%;height:14px"></span></div>`);
  let chk = { valid: false };
  try { if (token) chk = await api("/api/auth/reset/check", { method: "POST", body: { token } }); } catch { /* traité comme lien invalide */ }
  const main = $app.querySelector(".auth-body");
  if (!chk.valid) {
    main.innerHTML = `<div class="stack" id="auth"><span class="tile amber" aria-hidden="true">${icon("clock")}</span><h1>Ce lien n'est plus valable</h1>
      <p class="muted">Un lien de réinitialisation dure 1 heure et ne sert qu'une fois. Demande un nouveau lien : il arrive en quelques secondes.</p>
      <div><a class="btn lg" href="#/mot-de-passe-oublie">Demander un nouveau lien</a></div><p class="caption"><a href="#/connexion">Retour à la connexion</a></p></div>`;
    return;
  }
  main.innerHTML = `<form id="auth" class="stack" novalidate>
      <div><h1>Nouveau mot de passe</h1><p class="muted" style="margin-top:6px">Pour le compte <b>${esc(chk.email)}</b>.</p></div>
      ${pwField({ id: "a-pw", auto: "new-password", label: "Nouveau mot de passe", hint: "8 caractères au moins." })}
      ${pwField({ id: "a-pw2", name: "password2", auto: "new-password", label: "Confirme-le" })}
      <p class="form-error" id="a-err" role="alert"></p>
      <button class="btn lg" type="submit">Enregistrer et me connecter</button>
      <p class="caption">Les autres navigateurs connectés à ton compte seront déconnectés.</p>
    </form>`;
  const f = document.getElementById("auth");
  bindShowPw(main);
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    document.getElementById("a-err").textContent = "";
    if (!checkFields([[f.password, pwMsg(f.password.value)], [f.password2, f.password2.value === f.password.value ? "" : "Les deux mots de passe ne sont pas identiques."]])) return;
    busy(f.querySelector("button[type=submit]"), async () => {
      try {
        await api("/api/auth/reset", { method: "POST", body: { token, password: f.password.value } });
        UI.resetToken = null; keepEmail("");
        await load();
        toast("Mot de passe changé. Tu es connecté.");
        go(onboarded() ? "accueil" : "demarrer");
      } catch (x) { document.getElementById("a-err").innerHTML = `${esc(x.message)} <a href="#/mot-de-passe-oublie">Nouveau lien</a>`; }
    });
  });
  f.password.focus();
}

// ================================================================ champs intelligents
// Liste de suggestions accessible (combobox ARIA) : flèches, Entrée, Échap ; la frappe libre reste toujours possible.
const fold = (x) => x.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
let suggestSeq = 0;
function attachSuggest(input, source, onPick) {
  const id = `sg-${++suggestSeq}`, list = document.createElement("ul");
  list.id = id; list.className = "suggest"; list.setAttribute("role", "listbox"); list.hidden = true;
  (input.closest(".tags") || input).insertAdjacentElement("afterend", list);
  Object.assign(input, { autocomplete: "off" });
  input.setAttribute("role", "combobox"); input.setAttribute("aria-autocomplete", "list"); input.setAttribute("aria-controls", id); input.setAttribute("aria-expanded", "false");
  let items = [], active = -1, t, seq = 0;
  const close = () => { list.hidden = true; active = -1; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); };
  const paint = () => {
    list.innerHTML = items.map((it, i) => `<li role="option" id="${id}-${i}" aria-selected="${i === active}"><span>${esc(it.label)}</span>${it.hint ? `<small>${esc(it.hint)}</small>` : ""}</li>`).join("");
    const anchor = input.closest(".tags") || input;   // juste sous le champ (le conteneur est une grille)
    list.style.top = `${anchor.offsetTop + anchor.offsetHeight + 4}px`;
    list.hidden = !items.length; input.setAttribute("aria-expanded", String(!!items.length));
    if (active >= 0) input.setAttribute("aria-activedescendant", `${id}-${active}`); else input.removeAttribute("aria-activedescendant");
  };
  const pick = (i) => { const it = items[i]; if (!it) return; close(); onPick(it.value ?? it.label); };
  input.addEventListener("input", () => {
    clearTimeout(t); const q = input.value.trim(), my = ++seq;
    if (q.length < 1) { items = []; close(); return; }
    t = setTimeout(async () => { const r = await source(q); if (my !== seq) return; items = r.slice(0, 8); active = -1; paint(); }, 120);
  });
  input.addEventListener("keydown", (e) => {
    if (list.hidden) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); active = (active + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length; paint(); }
    else if (e.key === "Enter" && active >= 0) { e.preventDefault(); e.stopImmediatePropagation(); pick(active); }
    else if (e.key === "Escape") { e.stopPropagation(); close(); }
  }, true);
  list.addEventListener("mousedown", (e) => { e.preventDefault(); const li = e.target.closest("li"); if (li) pick([...list.children].indexOf(li)); });
  input.addEventListener("blur", () => setTimeout(close, 120));
}
const ranked = (pool, q) => { const f = fold(q); return pool.filter((x) => fold(x.label).includes(f)).sort((a, b) => (fold(a.label).indexOf(f) > 0) - (fold(b.label).indexOf(f) > 0)); };
// Lieux : grandes villes, régions et places financières d'abord (hors ligne), puis toutes les communes de France (API publique geo.api.gouv.fr).
const PLACES = ["France", "Télétravail", "Île-de-France", "Paris", "La Défense", "Lyon", "Marseille", "Toulouse", "Nice", "Nantes", "Strasbourg", "Montpellier", "Bordeaux", "Lille",
  "Rennes", "Reims", "Toulon", "Grenoble", "Dijon", "Angers", "Nîmes", "Clermont-Ferrand", "Aix-en-Provence", "Le Mans", "Brest", "Tours", "Amiens", "Limoges", "Annecy", "Metz",
  "Besançon", "Orléans", "Rouen", "Mulhouse", "Caen", "Nancy", "Saint-Étienne", "Le Havre", "Poitiers", "Pau", "La Rochelle", "Avignon", "Boulogne-Billancourt", "Neuilly-sur-Seine",
  "Nanterre", "Courbevoie", "Puteaux", "Issy-les-Moulineaux", "Saint-Denis", "Montrouge", "Levallois-Perret", "Rueil-Malmaison", "Versailles", "Massy", "Lesquin", "Sophia Antipolis",
  "Auvergne-Rhône-Alpes", "Hauts-de-France", "Provence-Alpes-Côte d'Azur", "Occitanie", "Nouvelle-Aquitaine", "Grand Est", "Bretagne", "Normandie", "Pays de la Loire",
  "Centre-Val de Loire", "Bourgogne-Franche-Comté", "Corse", "Monaco", "Luxembourg", "Genève", "Zurich", "Bruxelles", "Londres", "Francfort", "Amsterdam", "Milan", "Madrid",
  "Dublin", "New York", "Singapour", "Hong Kong", "Dubaï", "Montréal", "Abidjan", "Dakar", "Casablanca", "Tunis"].map((label) => ({ label }));
const geoCache = new Map();
async function placeSource(q) {
  const local = ranked(PLACES, q);
  if (q.length < 2 || local.length >= 8) return local;
  if (!geoCache.has(q)) geoCache.set(q, fetch(`https://geo.api.gouv.fr/communes?nom=${encodeURIComponent(q)}&fields=nom,codeDepartement,population&boost=population&limit=20`)
    .then((r) => r.ok ? r.json() : []).catch(() => []));
  const seen = new Set(local.map((x) => fold(x.label)));
  const far = (await geoCache.get(q)).filter((c) => !seen.has(fold(c.nom))).sort((a, b) => (b.population || 0) - (a.population || 0))
    .map((c) => ({ label: c.nom, hint: c.codeDepartement ? `${c.codeDepartement}` : "" }));
  return local.concat(far);
}
let JOB_POOL_ = null;
const jobPool = () => JOB_POOL_ || (JOB_POOL_ = [...new Set([...JOB_IDEAS.flatMap(([, xs]) => xs), "Analyste financier junior", "Analyste M&A", "Analyste crédit corporate", "Analyste risques", "Analyste quantitatif",
  "Trader", "Assistant trader", "Sales actions", "Sales taux", "Structureur", "Gérant de portefeuille", "Analyste ESG", "Contrôleur financier", "Contrôleur de gestion industriel",
  "Business Partner Finance", "Responsable FP&A", "Trésorier", "Consolidation", "Comptable", "Auditeur financier", "Auditeur interne", "Consultant finance", "Consultant en stratégie",
  "Chargé d'affaires entreprises", "Analyste private equity", "Analyste venture capital", "Data analyst finance", "Business analyst", "Chef de projet finance", "Middle office", "Back office"])].map((label) => ({ label })));
const QUESTIONS = ["Prétentions salariales", "Date de disponibilité", "Durée du stage souhaitée", "Autorisation de travail en France", "Besoin d'un visa ou d'un sponsor",
  "Permis de conduire", "Mobilité géographique", "Niveau d'anglais", "Profil LinkedIn", "Comment avez-vous connu l'offre ?", "Rythme d'alternance", "Diplôme le plus élevé",
  "École et promotion", "Années d'expérience", "Préavis", "Télétravail souhaité"].map((label) => ({ label }));
const companyPool = () => [...new Set((S.apps || []).map((a) => a.offer.company).filter(Boolean))].map((label) => ({ label }));
// Dates : la saisie libre d'hier (« mars 2027 », « 15 avril 2027 », « 15/04/2027 ») est convertie pour le calendrier.
const MONTHS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"];
function toIsoDate(v) {
  const x = fold(String(v || "").trim()); if (!x) return "";
  if (/^\d{4}-\d{2}-\d{2}$/.test(x)) return x;
  let m = x.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/); if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
  m = x.match(/^(?:(\d{1,2})(?:er)?\s+)?([a-z]+)\s+(\d{4})$/); if (m && MONTHS.indexOf(m[2]) >= 0) return `${m[3]}-${String(MONTHS.indexOf(m[2]) + 1).padStart(2, "0")}-${(m[1] || "1").padStart(2, "0")}`;
  return "";
}
const frDate = (iso) => iso ? new Date(`${iso}T12:00:00`).toLocaleDateString(LOC(), { day: "numeric", month: "long", year: "numeric" }).replace(/^1 /, LANG === "fr" ? "1er " : "1 ") : "";
// Téléphone : « 0612345678 » devient « 06 12 34 56 78 » ; « 33612… » devient « +33 6 12 34 56 78 ».
function tidyPhone(v) {
  const d = v.replace(/[^\d+]/g, "");
  if (/^0\d{9}$/.test(d)) return d.replace(/(\d{2})(?=\d)/g, "$1 ").trim();
  const m = d.match(/^(?:\+|00)33(\d{9})$/); if (m) return `+33 ${m[1][0]} ${m[1].slice(1).replace(/(\d{2})(?=\d)/g, "$1 ").trim()}`;
  return v.trim();
}
function tidyLinkedin(v) {
  const x = v.trim(); if (!x) return "";
  const m = x.match(/(?:https?:\/\/)?(?:[a-z]{2,3}\.)?linkedin\.com\/(in|pub)\/([^/?#\s]+)/i);
  return m ? `https://www.linkedin.com/${m[1].toLowerCase()}/${m[2]}` : x;
}
// Entreprise devinée depuis le lien d'une annonce (sites carrières courants).
function companyFromUrl(u) {
  try {
    const url = new URL(u), h = url.hostname, seg = url.pathname.split("/").filter(Boolean);
    const slug = /greenhouse\.io|lever\.co|ashbyhq\.com|workable\.com|smartrecruiters\.com|recruitee\.com|teamtailor\.com/.test(h) ? seg[0]
      : /welcometothejungle\.com/.test(h) ? seg[seg.indexOf("companies") + 1] : h.replace(/^(www|jobs|careers|carrieres|recrutement)\./, "").split(".")[0];
    return slug ? slug.replace(/[-_]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) : "";
  } catch { return ""; }
}
function bindSmart(root) {
  root.querySelectorAll("[data-suggest]:not([data-smart])").forEach((input) => {
    input.dataset.smart = "1";
    const src = { places: placeSource, jobs: async (q) => ranked(jobPool(), q), questions: async (q) => ranked(QUESTIONS, q), companies: async (q) => ranked(companyPool(), q) }[input.dataset.suggest];
    if (!src) return;
    const box = input.closest("[data-tags]");
    attachSuggest(input, src, (v) => {
      if (box) { input.value = v; input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true })); }
      else { input.value = v; input.dispatchEvent(new Event("change", { bubbles: true })); }
      input.focus();
    });
  });
  root.querySelectorAll("input[name=phone]").forEach((i) => i.addEventListener("blur", () => { i.value = tidyPhone(i.value); }));
  root.querySelectorAll("input[name=linkedin_url]").forEach((i) => i.addEventListener("blur", () => { i.value = tidyLinkedin(i.value); }));
  root.querySelectorAll("input[type=date][data-pretty]").forEach((i) => {
    const out = root.querySelector(`#${i.dataset.pretty}`), show = () => { if (out) out.textContent = i.value ? `Soit le ${frDate(i.value)}.` : out.dataset.empty || ""; };
    i.addEventListener("change", show); show();
  });
}

// ================================================================ champs réutilisables
const tagHtml = (v) => `<span class="tag" data-v="${esc(v)}">${esc(v)}<button type="button" aria-label="Retirer ${esc(v)}">${icon("x", "ico-s")}</button></span>`;
function tagsField(name, label, values, placeholder, hint, suggest = "") {
  return `<div class="field suggest-host"><span class="label" id="${name}-l">${label}</span>
    <div class="tags" data-tags="${name}">${values.map(tagHtml).join("")}<input type="text" aria-labelledby="${name}-l" aria-describedby="${name}-h" placeholder="${esc(placeholder)}" ${suggest ? `data-suggest="${suggest}"` : ""}></div>
    <span class="hint" id="${name}-h">${hint}</span></div>`;
}
function bindTags(root) {
  setTimeout(() => bindSmart(root));       // suggestions, calendrier, mise en forme : après le rendu
  root.querySelectorAll("[data-tags]").forEach((box) => {
    const input = box.querySelector("input");
    const add = () => {
      const seen = new Set([...box.querySelectorAll(".tag")].map((t) => t.dataset.v.toLowerCase()));
      input.value.split(",").map((x) => x.trim()).filter((v) => v && !seen.has(v.toLowerCase())).forEach((v) => input.insertAdjacentHTML("beforebegin", tagHtml(v)));
      input.value = "";
    };
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); }
      if (e.key === "Backspace" && !input.value) input.previousElementSibling?.remove();
    });
    input.addEventListener("blur", add);
    box.addEventListener("click", (e) => { const b = e.target.closest(".tag button"); if (b) { b.parentElement.remove(); input.focus(); } else if (e.target === box) input.focus(); });
  });
}
const readTags = (root, name) => [...root.querySelectorAll(`[data-tags="${name}"] .tag`)].map((t) => t.dataset.v);
function fieldError(form, msg, focusSel) {
  const box = form.querySelector(".form-error"); if (box) box.textContent = msg;
  if (focusSel) form.querySelector(focusSel)?.focus();
}

const CONTRACTS = [["cdi", "CDI"], ["cdd", "CDD"], ["stage", "Stage"], ["alternance", "Alternance"], ["freelance", "Freelance"]];
const LEVELS_OF_FIT = [[60, "Large", "Postuler aussi aux offres possibles. Plus de volume, moins de précision."], [70, "Équilibrée", "Les offres pertinentes et très pertinentes."], [80, "Stricte", "Seulement les offres très proches de ton profil."]];
// Métiers proposés en un clic (cliquer ajoute ou retire l'étiquette ; on peut toujours taper un autre métier).
const JOB_IDEAS = [
  ["Finance de marché", ["Sales & Trading", "Marchés de capitaux", "Structuration", "Gestion d'actifs", "Risque de marché"]],
  ["Finance d'entreprise", ["Contrôle de gestion", "FP&A", "Analyste financier", "CFO Advisory", "Trésorerie"]],
  ["Conseil et transactions", ["Transaction Services", "M&A", "Évaluation financière", "Business Analyst", "Audit financier"]],
  ["Banque", ["Analyste crédit", "Financements structurés", "Banque de financement", "Conformité", "Private Equity"]],
];
const ideasHtml = (jobs) => {
  const on = new Set(jobs.map((j) => j.toLowerCase()));
  return `<details class="field ideas" data-ideas="jobs" ${jobs.length ? "" : "open"}><summary><span class="label">Choisis tes métiers en un clic</span>${icon("arrow-left", "ico-s chev")}</summary>
    ${JOB_IDEAS.map(([g, xs]) => `<div class="idea-group"><span class="caption">${g}</span><div class="chips">${xs.map((x) =>
      `<button type="button" class="chip-btn" data-idea="${esc(x)}" aria-pressed="${on.has(x.toLowerCase())}">${esc(x)}</button>`).join("")}</div></div>`).join("")}</details>`;
};
function bindIdeas(root) {
  root.querySelectorAll("[data-ideas]").forEach((box) => {
    const tags = root.querySelector(`[data-tags="${box.dataset.ideas}"]`);
    const sync = () => { const on = new Set([...tags.querySelectorAll(".tag")].map((t) => t.dataset.v.toLowerCase()));
      box.querySelectorAll("[data-idea]").forEach((b) => b.setAttribute("aria-pressed", on.has(b.dataset.idea.toLowerCase()))); };
    box.addEventListener("click", (e) => {
      const b = e.target.closest("[data-idea]"); if (!b) return;
      const v = b.dataset.idea, t = [...tags.querySelectorAll(".tag")].find((x) => x.dataset.v.toLowerCase() === v.toLowerCase());
      if (t) t.remove(); else tags.querySelector("input").insertAdjacentHTML("beforebegin", tagHtml(v));
      sync();
    });
    new MutationObserver(sync).observe(tags, { childList: true });
  });
}
function prefsFields(p) {
  return `<p class="caption" style="margin:0">Métiers, lieux, contrats et mots à éviter sont <b>obligatoires</b> : une offre qui sort de ces critères n'est jamais retenue. La date de disponibilité et l'exigence guident le classement.</p>
    ${tagsField("jobs", "Métiers recherchés", p.jobs, "Ex. contrôleur de gestion, puis Entrée", "Un métier par étiquette : chacun fait l'objet de sa propre recherche.", "jobs")}
    ${ideasHtml(p.jobs)}
    ${tagsField("locations", "Lieux", p.locations, "Ex. Lyon, Télétravail", "Commence à taper : villes, régions, « France » pour tout le pays, « Télétravail ».", "places")}
    <fieldset class="field" style="border:0;padding:0;margin:0"><legend class="label" style="margin-bottom:6px">Contrats</legend><div class="chips">
      ${CONTRACTS.map(([v, l]) => `<label class="chip"><input type="checkbox" name="contracts" value="${v}" ${p.contracts.includes(v) ? "checked" : ""}><span>${l}</span></label>`).join("")}
    </div><span class="hint">Sans choix, tous les contrats sont pris en compte.</span></fieldset>
    <fieldset class="field" style="border:0;padding:0;margin:0"><legend class="label" style="margin-bottom:6px">Exigence ${tip("Seules les offres au moins à ce niveau de pertinence reçoivent une candidature. Le niveau est évalué à partir de ton CV et de tes critères.", "start")}</legend>
      <div class="options">${LEVELS_OF_FIT.map(([v, l, d]) => `<label class="option"><input type="radio" name="min_score" value="${v}" ${Number(p.min_score) === v ? "checked" : ""}><span><b>${l}</b><span>${d}</span></span></label>`).join("")}</div></fieldset>
    <div class="grid-2"><div class="field"><label class="label" for="p-start">Disponible à partir de</label><input id="p-start" type="date" name="start_date" value="${esc(toIsoDate(p.start_date))}" min="${new Date().toISOString().slice(0, 10)}" data-pretty="p-start-v" aria-describedby="p-start-v p-start-h"><span class="hint" id="p-start-v" data-empty="${toIsoDate(p.start_date) || !p.start_date ? "" : esc(`Valeur actuelle : « ${p.start_date} ». Choisis la date dans le calendrier.`)}"></span><span class="hint" id="p-start-h">Une offre qui démarre clairement avant cette date est écartée.</span></div></div>
    ${tagsField("exclusions", "Entreprises ou mots à éviter", p.exclusions, "Ex. une entreprise où tu as déjà postulé", "Une offre contenant l'un de ces mots dans son titre ou son entreprise est écartée.", "companies")}`;
}
const readPrefs = (f) => ({
  jobs: readTags(f, "jobs"), locations: readTags(f, "locations"), exclusions: readTags(f, "exclusions"),
  contracts: [...f.querySelectorAll("[name=contracts]:checked")].map((c) => c.value),
  min_score: Number(f.querySelector("[name=min_score]:checked")?.value || 70),
  start_date: f.start_date.value || (toIsoDate(S.me?.preferences?.start_date) ? "" : (S.me?.preferences?.start_date || "")),
});

function identityFields(p) {
  const fld = (id, label, name, val, type = "text", ac = "", extra = "", hint = "") => `<div class="field"><label class="label" for="${id}">${label}</label>
    <input id="${id}" type="${type}" name="${name}" value="${esc(val)}" ${ac ? `autocomplete="${ac}"` : ""} ${extra} ${hint ? `aria-describedby="${id}-h"` : ""}>${hint ? `<span class="hint" id="${id}-h">${hint}</span>` : ""}</div>`;
  return `<div class="grid-2">${fld("i-fn", "Prénom", "first_name", p.first_name, "text", "given-name", "required")}${fld("i-ln", "Nom", "last_name", p.last_name, "text", "family-name", "required")}</div>
    ${fld("i-em", "E-mail de candidature", "contact_email", p.contact_email, "email", "email", "required", "Saisi dans les formulaires et sur les pages de connexion des sites. Quand un site te demande de te connecter, tu n'as plus que ton mot de passe à taper.")}
    <div class="grid-2">${fld("i-ph", "Téléphone", "phone", p.phone, "tel", "tel", "", "Donné aux recruteurs dans les formulaires.")}${fld("i-ci", "Ville", "city", p.city, "text", "address-level2", 'data-suggest="places"')}</div>
    <div class="grid-2">${fld("i-li", "Profil LinkedIn", "linkedin_url", p.linkedin_url, "url", "url", 'placeholder="https://www.linkedin.com/in/…"', "Facultatif.")}${fld("i-av", "Disponibilité", "availability", p.availability, "text", "", 'placeholder="Ex. immédiate, préavis d&#39;un mois" list="av-list"')}</div>
    <datalist id="av-list"><option value="Immédiate"><option value="Préavis d'un mois"><option value="Préavis de deux mois"><option value="Préavis de trois mois"><option value="Après mes examens"><option value="Stage de fin d'études, 6 mois"></datalist>`;
}
const readIdentity = (f) => Object.fromEntries(["first_name", "last_name", "contact_email", "phone", "city", "linkedin_url", "availability"].map((k) => [k, f[k].value.trim()]));
function checkIdentity(f, body) {
  f.querySelectorAll("[aria-invalid]").forEach((x) => x.removeAttribute("aria-invalid"));
  for (const [k, msg] of [["first_name", "Ton prénom est nécessaire."], ["last_name", "Ton nom est nécessaire."]]) {
    if (!body[k]) { f[k].setAttribute("aria-invalid", "true"); fieldError(f, msg, `[name=${k}]`); return false; }
  }
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(body.contact_email)) { f.contact_email.setAttribute("aria-invalid", "true"); fieldError(f, "Saisis un e-mail de candidature valide.", "[name=contact_email]"); return false; }
  return true;
}

function cvDrop(has) {
  return `<label class="drop" id="drop">${icon("upload")}<b>${has ? "Remplacer mon CV" : "Choisir mon CV"}</b>
    <span class="caption">Fichier PDF de 8 Mo au plus. Tu peux aussi le glisser ici.</span>
    <input type="file" accept="application/pdf" id="cv" class="sr-only"></label><p class="form-error" id="cv-err" role="alert"></p>`;
}
function bindCv(onDone) {
  const drop = document.getElementById("drop"), input = document.getElementById("cv");
  const send = async (file) => {
    const err = document.getElementById("cv-err"), label = drop.querySelector("b"), before = label.textContent;
    err.textContent = "";
    if (!file || file.type !== "application/pdf") { err.textContent = "Choisis un fichier PDF."; return; }
    label.textContent = "Lecture du CV…"; drop.setAttribute("aria-busy", "true");
    try {
      const form = new FormData(); form.append("file", file);
      const r = await api("/api/profile/cv", { method: "POST", form });
      Object.assign(S.me.profile, r.filled_from_cv || {}, { has_cv: true });
      UI.fromCv = Object.keys(r.filled_from_cv || {});
      onDone();
    }
    catch (x) { err.textContent = x.message; label.textContent = before; drop.removeAttribute("aria-busy"); }
  };
  input.addEventListener("change", () => send(input.files[0]));
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); send(e.dataTransfer.files[0]); });
}

// Autorisations : ce que l'utilisateur confie, dit clairement. Aucun choix n'est présélectionné.
function consentFields() {
  const m = store.get(consentKey()) ? S.me.submit_mode : "";
  return `<fieldset class="field" style="border:0;padding:0;margin:0"><legend class="label" style="margin-bottom:8px">Mode d'envoi</legend><div class="options">
      <label class="option"><input type="radio" name="submit_mode" value="validate" ${m === "validate" ? "checked" : ""}><span><b>Je donne le signal</b>
        <span>CandiPilot trouve les offres et prépare CV et lettre. Rien ne part tant que tu n'as pas cliqué « Lancer » dans l'accueil (toutes d'un coup, ou une par une). Conseillé pour commencer.</span></span></label>
      <label class="option"><input type="radio" name="submit_mode" value="auto" ${m === "auto" ? "checked" : ""}><span><b>Envoi automatique</b>
        <span>Les candidatures partent dès qu'elles sont prêtes, sur les sites autorisés. Tu peux mettre en pause à tout moment.</span></span></label></div></fieldset>
    <div class="grid-2"><div class="field"><label class="label" for="c-limit">Candidatures par jour, au plus</label>
      <select id="c-limit" name="daily_limit" aria-describedby="c-limit-h">${[5, 10, 15, 25, 40].map((n) => `<option ${S.me.daily_limit === n ? "selected" : ""}>${n}</option>`).join("")}</select>
      <span class="hint" id="c-limit-h">Un rythme modéré évite d'être pris pour un robot par les sites.</span></div></div>
    <div class="consent">
      <div class="panel panel-pad"><h3>CandiPilot pourra</h3><ul class="facts-list" style="margin-top:12px">
        <li>${icon("check")}<span>Remplir les formulaires avec ton profil et tes réponses</span></li>
        <li>${icon("check")}<span>Joindre ton CV adapté et ta lettre</span></li>
        <li>${icon("check")}<span>Envoyer sur les sites autorisés, réglables un par un</span></li></ul></div>
      <div class="panel panel-pad"><h3>Il ne fera jamais</h3><ul class="facts-list" style="margin-top:12px">
        <li class="no">${icon("x")}<span>Saisir ou garder ton mot de passe</span></li>
        <li class="no">${icon("x")}<span>Contourner une vérification anti-robot</span></li>
        <li class="no">${icon("x")}<span>Ajouter une expérience absente de ton CV</span></li></ul></div></div>`;
}
async function saveConsent(f) {
  const mode = f.querySelector("[name=submit_mode]:checked")?.value;
  if (!mode) { fieldError(f, "Choisis un mode d'envoi.", "[name=submit_mode]"); return false; }
  await api("/api/settings", { method: "PUT", body: { submit_mode: mode, daily_limit: Number(f.daily_limit.value) } });
  Object.assign(S.me, { submit_mode: mode, daily_limit: Number(f.daily_limit.value) });
  store.set(consentKey(), new Date().toISOString());
  return true;
}

// Extension : liaison en un clic (message au script de l'extension présent sur la page).
async function linkExtension(btn) {
  if (!hasExtension()) { toast("L'extension n'est pas détectée dans ce navigateur. Installe-la puis recharge la page.", "error"); return false; }
  return busy(btn, async () => {
    const { token } = await api("/api/auth/extension-token", { method: "POST" });
    const ok = await new Promise((resolve) => {
      const on = (e) => { if (e.source === window && e.data?.source === "candipilot-extension" && e.data.type === "linked") { window.removeEventListener("message", on); resolve(true); } };
      window.addEventListener("message", on);
      window.postMessage({ source: "candipilot-web", type: "link", token }, location.origin);
      setTimeout(() => { window.removeEventListener("message", on); resolve(false); }, 4000);
    });
    store.set(`cp-ext-${S.me.id}`, ok ? "1" : "");
    toast(ok ? "Extension reliée à ton compte." : "L'extension n'a pas répondu. Recharge la page et réessaie.", ok ? "ok" : "error");
    return ok;
  });
}
// Prérequis réels avant le premier envoi : ce qui est prêt, ce qui manque, et pourquoi.
function readiness() {
  const p = S.me.profile, pr = S.me.preferences, ext = S.me.extension || {};
  const items = [
    [p.has_cv && p.first_name, "Profil et CV", p.has_cv ? "CV importé, coordonnées renseignées." : "CV manquant : les offres ne peuvent pas être analysées."],
    [pr.jobs.length > 0, "Recherche", pr.jobs.length ? `${pr.jobs.join(", ")}${pr.locations.length ? `, à ${pr.locations.join(", ")}` : ""}.` : "Aucun métier indiqué."],
    [!!store.get(consentKey()), "Autorisations", S.me.submit_mode === "validate" ? "Rien ne part sans ton signal." : `Envoi automatique, ${S.me.daily_limit} par jour au plus.`],
    [true, "Sources d'offres", "Sites carrières (dont Société Générale et le groupe BPCE) et Welcome to the Jungle. France Travail et Adzuna ne sont pas branchés."],
    [ext.connected || hasExtension(), "Extension Chrome", ext.connected ? `Connectée${ext.version ? `, version ${ext.version}` : ""}.`
      : hasExtension() ? "Installée dans ce navigateur : relie-la ci-dessous." : "Pas encore installée : c'est elle qui dépose les candidatures."],
  ];
  return `<section class="panel panel-pad stack" aria-labelledby="h-ready"><h2 id="h-ready" style="font-size:16px">Ce qui est prêt</h2>
    <ul class="src-list">${items.map(([ok, t, d]) => `<li><span><b>${t}</b><span class="caption">${esc(d)}</span></span><span class="status ${ok ? "sent" : "you"}">${ok ? "Prêt" : "À faire"}</span></li>`).join("")}</ul>
    <p class="caption">Les candidatures partent de Chrome, sur ton ordinateur, quand il est allumé et l'extension reliée. Ton téléphone sert à suivre l'avancement et à répondre aux questions.</p></section>`;
}

function extensionBlock() {
  const ok = hasExtension(), linked = store.get(`cp-ext-${S.me.id}`);
  return `<div class="stack">
    <p>L'extension CandiPilot pour Chrome ouvre les offres et remplit les formulaires, dans ton navigateur et avec tes sessions. Pendant les envois, ton ordinateur doit rester allumé et Chrome ouvert.</p>
    ${ok && extOutdated() ? `<p class="row">${icon("alert")}<span><b>Mets à jour l'extension</b> : télécharge la dernière version, remplace le dossier, puis clique sur ↻ dans chrome://extensions. Sans elle, les offres Welcome to the Jungle ne peuvent pas être lues.</span></p>` : ""}
    ${ok ? `<p class="row">${icon("check")}<span>${linked ? "Extension installée et reliée à ton compte." : "Extension installée dans ce navigateur."}</span></p>`
         : `<ol style="margin:0;padding-left:20px;display:grid;gap:6px">
             <li>Télécharge l'extension ci-dessous et décompresse le fichier .zip.</li>
             <li>Ouvre <b>chrome://extensions</b> et active le <b>mode développeur</b> (en haut à droite).</li>
             <li>Clique sur « Charger l'extension non empaquetée » et choisis le dossier <b>candipilot-extension</b>.</li>
             <li>Recharge cette page, puis clique sur « Relier l'extension ».</li></ol>`}
    <div class="row">${ok ? "" : `<a class="btn" href="/extension.zip" download>${icon("download", "ico-s")}<span>Télécharger l'extension</span></a>`}
      <button class="btn ${ok ? "" : "secondary"}" type="button" data-link-ext>${linked ? "Relier à nouveau" : "Relier l'extension"}</button>
      ${ok ? `<a class="btn ${extOutdated() ? "" : "text"}" href="/extension.zip" download>Télécharger la dernière version</a>` : ""}</div></div>`;
}

// Installation avec mise à jour automatique : une commande, puis plus jamais de réinstallation.
function autoUpdateBlock() {
  const base = location.origin, win = /Windows/i.test(navigator.userAgent);
  const cmd = (os) => os === "win" ? `irm ${base}/install/windows.ps1 | iex` : `curl -fsSL ${base}/install/mac.sh | bash`;
  const box = (os, label, how) => `<div class="stack" style="min-width:0"><p><b>${label}</b> : ${how}</p>
      <div class="row" style="align-items:stretch"><code style="flex:1;min-width:0;padding:10px 12px;border:1px solid var(--line-2);border-radius:var(--r2);background:var(--surface-2);font-size:13px;overflow-x:auto;white-space:nowrap">${esc(cmd(os))}</code>
      <button class="btn secondary" type="button" data-copy="${esc(cmd(os))}">Copier</button></div></div>`;
  return `<section class="section"><div class="section-head"><h2>Mises à jour automatiques</h2></div><div class="panel panel-pad stack">
    <p class="muted">Installe l'extension une dernière fois avec cette commande : elle se mettra ensuite à jour toute seule (vérification toutes les 30 minutes, rechargement entre deux candidatures).</p>
    ${win ? box("win", "Windows", "ouvre PowerShell, colle la commande, Entrée") + box("mac", "Mac", "ouvre Terminal, colle la commande, Entrée")
          : box("mac", "Mac", "ouvre Terminal, colle la commande, Entrée") + box("win", "Windows", "ouvre PowerShell, colle la commande, Entrée")}
    <ol style="margin:0;padding-left:20px;display:grid;gap:6px">
      <li>La commande installe l'extension dans le dossier <b>CandiPilot</b> de ton dossier personnel et l'ouvre.</li>
      <li>Dans <b>chrome://extensions</b>, garde le <b>mode développeur</b> activé, retire l'ancienne CandiPilot, puis « Charger l'extension non empaquetée » et choisis <b>CandiPilot › extension</b>.</li>
      <li>C'est tout : ne déplace pas ce dossier, les nouvelles versions y arrivent seules.</li></ol></div></section>`;
}

// ================================================================ démarrage
const START = [["cv", "Ton CV"], ["profil", "Tes coordonnées"], ["recherche", "Ta recherche"], ["autorisations", "Ce que tu autorises"], ["extension", "L'extension"]];
function firstStep() {
  const p = S.me.profile;
  if (!p.has_cv) return 0;
  if (!p.first_name) return 1;
  if (!S.me.preferences.jobs.length) return 2;
  if (!store.get(consentKey())) return 3;
  return 4;
}
function viewStart(step = firstStep()) {
  const [, title] = START[step];
  const intro = [
    "CandiPilot s'en sert pour juger les offres et préparer un CV adapté à chacune. Il n'y ajoute jamais rien.",
    "Ces informations sont reprises telles quelles dans les formulaires de candidature.",
    "Ces critères écartent les offres qui ne te conviennent pas, avant toute candidature.",
    "Tu choisis ce que CandiPilot peut faire en ton nom. Tout se modifie ensuite dans les réglages.",
    "Dernière étape : l'extension dépose les candidatures depuis ton navigateur.",
  ][step];
  const body = [
    () => cvDrop(false),
    () => `${(UI.fromCv || []).length ? `<p class="notice info" style="margin:0"><span class="tile blue" aria-hidden="true">${icon("file")}</span><span><b>Repris de ton CV</b><br><span class="muted">${UI.fromCv.map((k) => ({ first_name: "prénom", last_name: "nom", contact_email: "e-mail", phone: "téléphone", linkedin_url: "LinkedIn" }[k] || k)).join(", ")}. Vérifie-les : ils seront saisis tels quels dans les formulaires.</span></span></p>` : ""}${identityFields(S.me.profile)}`,
    () => prefsFields(S.me.preferences),
    () => consentFields(),
    () => `${readiness()}<div class="panel panel-pad">${extensionBlock()}</div>`,
  ][step]();
  const next = ["", "Continuer", "Continuer", "J'autorise ces actions", "Lancer ma première recherche"][step];
  $app.innerHTML = `<div class="onb">
    <header class="onb-head"><a class="brand" href="/"><span class="brand-mark" aria-hidden="true"></span>CandiPilot</a>
      <button class="btn text" type="button" data-logout>Se déconnecter</button></header>
    <main class="onb-main" id="contenu" tabindex="-1">
      <div class="progress"><p class="caption">Étape ${step + 1} sur ${START.length}</p>
        <div class="progress-bar" role="progressbar" aria-label="Progression" aria-valuemin="1" aria-valuemax="${START.length}" aria-valuenow="${step + 1}"><span style="width:${((step + 1) / START.length) * 100}%"></span></div></div>
      <h1>${title}</h1><p class="intro">${intro}</p>
      <form id="f" class="stack-l" novalidate>${body}<p class="form-error" role="alert"></p>
        ${step === 0 ? "" : `<div class="onb-foot">${step > 0 ? `<button class="btn text" type="button" data-back>${icon("arrow-left")}Retour</button>` : "<span></span>"}
          <div class="row">${step === 4 ? `<button class="btn text" type="button" data-finish>Terminer sans lancer</button>` : ""}${next ? `<button class="btn" type="submit">${next}</button>` : ""}</div></div>`}
      </form></main></div>`;
  const f = document.getElementById("f");
  bindTags(f); bindIdeas(f);
  bindShell();
  document.getElementById("contenu").focus();
  if (step === 0) bindCv(() => viewStart(1));
  f.querySelector("[data-back]")?.addEventListener("click", () => viewStart(step - 1));
  f.querySelector("[data-link-ext]")?.addEventListener("click", (e) => linkExtension(e.currentTarget));
  f.querySelector("[data-finish]")?.addEventListener("click", () => go("accueil"));
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    fieldError(f, "");
    busy(f.querySelector("button[type=submit]"), async () => {
      try {
        if (step === 1) {
          const body = readIdentity(f);
          if (!checkIdentity(f, body)) return;
          await api("/api/profile", { method: "PUT", body }); Object.assign(S.me.profile, body);
        } else if (step === 2) {
          const body = readPrefs(f);
          if (!body.jobs.length) { fieldError(f, "Ajoute au moins un métier, puis appuie sur Entrée.", "[data-tags=jobs] input"); return; }
          await api("/api/preferences", { method: "PUT", body }); Object.assign(S.me.preferences, body);
        } else if (step === 3) {
          if (!(await saveConsent(f))) return;
        } else if (step === 4) {
          await api("/api/discover", { method: "POST" }); toast("Recherche lancée. Les premières offres arrivent dans quelques minutes.");
          await load(); go("accueil"); return;
        }
        viewStart(step + 1);
      } catch (x) { fieldError(f, x.message); }
    });
  });
}

// ================================================================ interventions (accueil et fiche)
function todoItem(a) {
  const o = a.offer, where = host(o.url), contact = S.me.profile.contact_email;
  const head = (ico, kind) => `<p class="todo-kind">${icon(ico, "ico-s")}${kind}</p><p class="todo-title"><a href="#/candidatures/${a.id}"><b>${esc(o.company)}</b></a> <span>${esc(o.title)}</span></p>`;
  const tileOf = { question: ["question", "amber"], blocked: ["alert", "amber"], login: ["key", "amber"], captcha: ["alert", "amber"] }[a.needs_user_reason]
    || { prefilled: ["send", "amber"], uncertain: ["alert", "amber"], awaiting_validation: ["file", ""] }[a.status] || ["file", ""];
  const wrap = (inner, calm) => `<article class="todo ${calm ? "calm" : ""}" id="todo-${a.id}" aria-label="${esc(o.company)}"><span class="tile ${tileOf[1]}" aria-hidden="true">${icon(tileOf[0])}</span><div class="todo-body">${inner}</div></article>`;
  if (a.status === "needs_user" && a.needs_user_reason === "question") {
    return wrap(`${head("question", "Une question sans réponse")}
      <form class="stack" data-answer="${a.id}" novalidate><div class="field"><label class="label" for="ans-${a.id}" translate="no">${esc(a.needs_user_detail)}</label>
        <input id="ans-${a.id}" type="text" name="answer" aria-describedby="ans-h-${a.id}"><span class="hint" id="ans-h-${a.id}">Ta réponse est gardée : cette question ne te sera plus posée.</span></div>
        <p class="form-error" role="alert"></p>
        <div class="row"><button class="btn">Enregistrer et reprendre</button><button class="btn text" type="button" data-act="skip" data-id="${a.id}">Écarter l'offre</button></div></form>`);
  }
  if (a.status === "needs_user" && a.needs_user_reason === "blocked") {
    return wrap(`${head("alert", `Blocage sur ${esc(where)}`)}
      <p class="why" translate="no">${esc(a.needs_user_detail)}</p>
      <p class="caption">Rien à répondre : réessaie (l'extension 3.0 voit la page et suit les nouveaux onglets) ou écarte l'offre.</p>
      <div class="row"><button class="btn secondary" data-act="resume" data-id="${a.id}">Réessayer</button><button class="btn text" data-act="skip" data-id="${a.id}">Écarter l'offre</button></div>`);
  }
  if (a.status === "needs_user") {
    const login = a.needs_user_reason === "login";
    return wrap(`${head(login ? "key" : "alert", login ? `Mot de passe à saisir sur ${esc(where)}` : `Vérification à faire sur ${esc(where)}`)}
      <p class="why">${login ? `L'onglet est ouvert dans Chrome et ton e-mail ${esc(contact)} y est déjà saisi. Tape ton mot de passe : la candidature reprend dès que tu es connecté.`
                              : "L'onglet est ouvert dans Chrome. Fais la vérification demandée par le site : la candidature reprend ensuite d'elle-même."}</p>
      <div class="row"><button class="btn secondary" data-act="resume" data-id="${a.id}">Relancer la candidature</button><button class="btn text" data-act="skip" data-id="${a.id}">Écarter l'offre</button></div>`);
  }
  if (a.status === "prefilled") {
    return wrap(`${head("send", `Formulaire prêt sur ${esc(where)}`)}
      <p class="why">Ce site n'autorise pas l'envoi automatique. Tout est rempli dans l'onglet ouvert : vérifie, puis clique sur « Envoyer » sur le site. CandiPilot lit ensuite la confirmation.</p>
      <div class="row"><button class="btn secondary" data-act="sent" data-id="${a.id}">J'ai envoyé</button><button class="btn text" data-act="resume" data-id="${a.id}">Rouvrir l'onglet</button></div>`);
  }
  if (a.status === "uncertain") {
    return wrap(`${head("alert", "Envoi à vérifier")}
      <p class="why">Le formulaire est parti, mais aucune confirmation n'a pu être lue. Regarde sur le site ou dans ta boîte mail.</p>
      <div class="row"><button class="btn secondary" data-act="sent" data-id="${a.id}">Confirmer l'envoi</button><button class="btn text" data-act="resume" data-id="${a.id}">Recommencer</button></div>`);
  }
  const reason = (o.score_reasons?.reasons || [])[0];
  return wrap(`${head("file", "Dossier prêt, attend ton signal")}
    <p class="why">${fitOf(o.score).label}.${reason ? ` ${esc(reason)}.` : ""}</p>
    <div class="row">${a.tailored_cv_id ? `<a class="btn secondary" href="/api/documents/${a.tailored_cv_id}" target="_blank" rel="noopener">${icon("file")}CV adapté</a>` : ""}
      ${a.letter_id ? `<a class="btn secondary" href="/api/documents/${a.letter_id}" target="_blank" rel="noopener">${icon("file")}Lettre</a>` : ""}</div>
    <div class="row"><button class="btn" data-act="validate" data-id="${a.id}">Lancer celle-ci</button><button class="btn text" data-act="skip" data-id="${a.id}">Écarter l'offre</button></div>`, true);
}

function bindActions(root = $app) {
  const refresh = async (msg) => { toast(msg); await load(); render(); };
  root.querySelectorAll("[data-act]").forEach((b) => b.addEventListener("click", async () => {
    const id = b.dataset.id, act = b.dataset.act;
    if (act === "skip" && !(await confirmDialog({ title: "Écarter cette offre ?", body: "CandiPilot ne postulera pas à cette offre. Elle restera visible dans tes candidatures, avec le statut « Écartée ».", confirm: "Écarter l'offre" }))) return;
    busy(b, async () => {
      try {
        if (act === "resume") { await api(`/api/applications/${id}/resume`, { method: "POST", body: {} }); await refresh("Candidature relancée."); }
        if (act === "skip") { await api(`/api/applications/${id}/skip`, { method: "POST" }); await refresh("Offre écartée."); }
        if (act === "validate") { await api(`/api/applications/${id}/validate`, { method: "POST" }); await refresh("Candidature lancée : elle part au prochain passage de l'extension."); }
        if (act === "sent") { await api(`/api/applications/${id}/confirm-sent`, { method: "POST" }); await refresh("Envoi enregistré."); }
      } catch (x) { toast(x.message, "error"); }
    });
  }));
  root.querySelectorAll("[data-answer]").forEach((f) => f.addEventListener("submit", (e) => {
    e.preventDefault();
    const answer = f.answer.value.trim();
    if (!answer) { f.answer.setAttribute("aria-invalid", "true"); fieldError(f, "Saisis une réponse.", "[name=answer]"); return; }
    busy(f.querySelector("button:not([type=button])"), async () => {
      try { await api(`/api/applications/${f.dataset.answer}/resume`, { method: "POST", body: { answer } }); await refresh("Réponse enregistrée, la candidature reprend."); }
      catch (x) { fieldError(f, x.message); }
    });
  }));
  root.querySelectorAll("[data-discover]").forEach((b) => b.addEventListener("click", () => busy(b, async () => {
    try { await api("/api/discover", { method: "POST" }); toast("Recherche lancée. Les nouvelles offres arrivent dans quelques minutes."); }
    catch (x) { toast(x.message, "error"); }
  })));
  root.querySelectorAll("[data-link-ext]").forEach((b) => b.addEventListener("click", async () => { if (await linkExtension(b)) render(); }));
}

// ================================================================ accueil : le centre de pilotage
function activityLine(a) {
  const text = { applying: ["send", "Envoi en cours"], queued: ["clock", "Prête, part au prochain passage de l'extension"],
                 preparing: ["file", "Préparation du CV et de la lettre"], matched: ["check", "Retenue, préparation à venir"] }[a.status];
  return `<li><span class="tile ${a.status === "applying" ? "blue" : ""}" aria-hidden="true">${icon(text[0])}</span><p><a href="#/candidatures/${a.id}"><b>${esc(a.offer.company)}</b></a> <span class="muted" style="display:inline">${esc(a.offer.title)}</span><span>${text[1]}</span></p></li>`;
}
function viewHome() {
  const you = S.apps.filter((a) => GROUP[a.status] === "you"), run = S.apps.filter((a) => GROUP[a.status] === "run");
  const sent = S.apps.filter((a) => a.status === "submitted").sort((a, b) => (b.submitted_at || "").localeCompare(a.submitted_at || ""));
  const off = S.apps.filter((a) => GROUP[a.status] === "off");
  const pr = S.me.preferences, isNew = !S.apps.length && !S.dash.offers;
  const ps = pilotState();
  const status = ps.key === "noext" ? "Les candidatures partent depuis Chrome, sur ton ordinateur : l'extension n'est pas connectée en ce moment."
    : ps.key !== "on" && ps.key !== "search" ? ps.detail
    : you.length ? `${plural(you.length, "candidature attend", "candidatures attendent")} ton intervention.`
    : isNew ? "Ta recherche est prête. Il ne reste qu'à lancer la première recherche d'offres."
    : S.dash.unscored && !run.length ? "Les offres trouvées sont en cours d'analyse. Seules celles qui atteignent ton niveau d'exigence deviennent des candidatures."
    : "Tout avance sans toi. Tu seras prévenu par e-mail si un site te demande quelque chose.";
  const notices = [];
  if (verifyNotice()) notices.push(verifyNotice());
  if (S.dash.brain_issue && ps.key !== "nokey") notices.push(`<div class="notice"><span class="tile amber" aria-hidden="true">${icon("alert")}</span><div><b>L'analyse des offres est en pause</b><p class="muted">${esc(S.dash.brain_issue)} ${S.dash.unscored ? `${plural(S.dash.unscored, "offre trouvée attend", "offres trouvées attendent")} et ` : "Les offres "}seront analysées automatiquement dès que le service répond de nouveau.</p></div></div>`);
  else if (S.dash.unscored) notices.push(`<div class="notice info"><span class="tile blue" aria-hidden="true">${icon("search")}</span><div><b>Analyse en cours</b><p class="muted">${plural(S.dash.unscored, "offre trouvée est", "offres trouvées sont")} en cours d'analyse. Les plus pertinentes apparaîtront ici.</p></div></div>`);
  const alreadyRunning = S.apps.some((x) => ["applying", "submitted", "uncertain", "prefilled"].includes(x.status));
  if (!store.get(consentKey()) && !alreadyRunning) notices.push(`<div class="notice"><span class="tile amber" aria-hidden="true">${icon("sliders")}</span><div><b>Confirme ce que CandiPilot peut faire en ton nom</b><p class="muted">Mode d'envoi et limite par jour, à vérifier une fois.</p>
    <div class="row"><a class="btn secondary" href="#/reglages/autorisations">Vérifier mes autorisations</a></div></div></div>`);
  if (ps.key === "noext" || ps.key === "setup") notices.push(`<div class="notice"><span class="tile amber" aria-hidden="true">${icon(ps.key === "noext" ? "plug" : "user")}</span><div><b>${esc(ps.label)}</b>
    <p class="muted">${esc(ps.detail)}${ps.key === "noext" && isTouch() ? " Depuis ton téléphone, tu suis l'avancement et tu réponds aux questions ; les envois partent de l'ordinateur." : ""}</p>
    <div class="row"><a class="btn secondary" href="${ps.href}">${esc(ps.cta)}</a></div></div></div>`);
  const failedSources = (S.dash.last_search?.sources || []).filter((x) => x.status === "error" || x.status === "partial");
  if (failedSources.length) notices.push(`<div class="notice info"><span class="tile blue" aria-hidden="true">${icon("alert")}</span><div><b>${plural(failedSources.length, "source d'offres n'a pas répondu", "sources d'offres n'ont pas répondu")} à la dernière recherche</b>
    <p class="muted">${failedSources.map((x) => `${esc(x.name)} : ${esc(x.detail)}`).join(" ")} Les offres des autres sources sont bien là.</p></div></div>`);

  const main = `
    ${notices.length ? `<div class="stack">${notices.join("")}</div>` : ""}
    ${isNew ? `<section class="section" aria-labelledby="h-first"><h2 id="h-first">Ta première recherche</h2><div class="panel panel-pad stack">
        <p>CandiPilot va chercher les offres de <b>${esc(pr.jobs.join(", "))}</b>${pr.locations.length ? ` à <b>${esc(pr.locations.join(", "))}</b>` : ""}, puis :</p>
        <ol style="margin:0;padding-left:20px;display:grid;gap:6px"><li>juger chacune face à ton profil et t'expliquer pourquoi ;</li><li>préparer un CV et une lettre pour celles qui le méritent ;</li>
          <li>${S.me.submit_mode === "validate" ? "te les présenter ici pour validation" : "les déposer via l'extension, dans la limite que tu as fixée"}.</li></ol>
        <div><button class="btn" data-discover>${icon("search")}Lancer la recherche</button></div></div></section>` : ""}
    ${isNew ? "" : `<section class="section" aria-labelledby="h-you"><div class="section-head"><h2 id="h-you">À toi de jouer</h2></div>
      ${you.length ? `<div>${you.map(todoItem).join("")}</div>` : `<div class="panel empty">${icon("check")}<h3>Rien ne t'attend</h3><p>Quand un site demandera ton mot de passe, une vérification ou une réponse, ce sera ici, et tu recevras un e-mail.</p></div>`}</section>`}
    ${isNew ? "" : `<section class="section" aria-labelledby="h-now"><div class="section-head"><h2 id="h-now">En ce moment</h2><button class="btn text" data-discover>${icon("search")}Chercher de nouvelles offres</button></div>
      <div class="panel">${run.length ? `<ul class="activity">${run.slice(0, 6).map(activityLine).join("")}</ul>${run.length > 6 ? `<p class="caption" style="padding:12px 24px">Et ${run.length - 6} autres. <a href="#/candidatures">Tout voir</a></p>` : ""}`
        : `<div class="empty" style="padding:32px 24px"><p>Aucune candidature en préparation. Les nouvelles offres sont recherchées automatiquement plusieurs fois par jour.</p></div>`}</div></section>
    <section class="section" aria-labelledby="h-sent"><div class="section-head"><h2 id="h-sent">Dernières candidatures confirmées</h2>${sent.length ? `<a class="btn text" href="#/candidatures">Toutes les candidatures</a>` : ""}</div>
      ${sent.length ? `<ul class="list">${sent.slice(0, 5).map((a) => `<li>${appRow(a)}</li>`).join("")}</ul>` : `<div class="panel empty"><p>Aucune candidature confirmée pour l'instant. Chaque envoi confirmé par le site apparaîtra ici, avec sa preuve.</p></div>`}</section>`}`;

  const side = `
    ${sourcesPanel()}
    <section class="panel" aria-labelledby="h-set"><div class="panel-head"><h2 id="h-set" style="font-size:16px">Réglages actifs</h2><a class="btn text" href="#/reglages/recherche">Modifier</a></div>
      <div class="panel-pad set-jobs">${pr.jobs.length ? pr.jobs.map((j) => `<span class="mini-tag">${esc(j)}</span>`).join("") : `<span class="caption">Aucun métier</span>`}</div>
      <dl class="kv compact panel-pad" style="padding-top:0">
        <div><dt>Lieux</dt><dd>${esc(pr.locations.join(", ") || "Partout")}</dd></div>
        <div><dt>Contrats</dt><dd>${esc(pr.contracts.map((c) => (CONTRACTS.find((x) => x[0] === c) || [c, c])[1]).join(", ") || "Tous")}</dd></div>
        <div><dt>Exigence</dt><dd>${esc((LEVELS_OF_FIT.find((l) => l[0] === Number(pr.min_score)) || [0, "Personnalisée"])[1])}</dd></div>
        <div><dt>Envoi</dt><dd><a href="#/reglages/autorisations" class="set-link">${S.me.submit_mode === "validate" ? "À ton signal" : "Automatique"}, ${S.me.daily_limit} par jour</a></dd></div></dl></section>`;

  const first = you[0], sentDay = S.dash.sent_last_24h, lim = S.me.daily_limit, ready = S.dash.applications?.awaiting_validation || 0;
  const nextTitle = first ? ({ login: `Saisis ton mot de passe sur ${host(first.offer.url)}`, captcha: `Une vérification t'attend sur ${host(first.offer.url)}`,
      question: `${first.offer.company} te pose une question`, blocked: `Candidature bloquée chez ${first.offer.company}` }[first.needs_user_reason]
      || { prefilled: `Le formulaire ${first.offer.company} est prêt à partir`, uncertain: `Vérifie l'envoi chez ${first.offer.company}`,
           awaiting_validation: ready > 1 ? `${ready} candidatures prêtes attendent ton signal` : `Ta candidature chez ${first.offer.company} attend ton signal` }[first.status] || first.offer.company)
    : isNew ? "Lance ta première recherche" : S.me.paused ? "Le pilote est en pause" : ps.key === "brain" ? "Service momentanément indisponible"
    : ps.key === "noext" ? "Ouvre Chrome pour envoyer tes candidatures"
    : S.dash.unscored && !run.length ? "Tri des offres en cours" : "Tout avance sans toi";
  const nextMeta = first ? `<span>${icon("file")}${esc(first.offer.title)}</span>${first.offer.location ? `<span>${icon("home")}${esc(first.offer.location)}</span>` : ""}`
    : isNew ? `<span>${icon("search")}${esc(pr.jobs.join(", "))}</span>${pr.locations.length ? `<span>${icon("home")}${esc(pr.locations.join(", "))}</span>` : ""}`
    : `<span>${icon("clock")}${plural(run.length, "dossier en cours", "dossiers en cours")}</span><span>${icon("check")}${plural(sent.length, "candidature confirmée", "candidatures confirmées")} au total</span>`;
  const nextBtns = first?.status === "awaiting_validation" && ready
    ? `<button class="btn" data-launch>${icon("send")}Lancer ${ready > 1 ? `les ${ready} candidatures` : "la candidature"}</button><a class="btn ghost" href="#todo-${first.id}" data-jump="${first.id}">Les voir une par une</a>`
    : first ? `<a class="btn" href="#todo-${first.id}" data-jump="${first.id}">Traiter maintenant${you.length > 1 ? ` <span class="count-in">${you.length}</span>` : ""}</a><a class="btn ghost" href="#/candidatures/${first.id}">Voir la candidature</a>`
    : isNew ? `<button class="btn" data-discover>${icon("search")}Lancer la recherche</button><a class="btn ghost" href="#/reglages/recherche">Ajuster mes critères</a>`
    : S.me.paused ? `<button class="btn" type="button" data-pilot-on>Reprendre le pilote</button><a class="btn ghost" href="#/candidatures">Voir mes candidatures</a>`
    : ps.key === "noext" ? `<a class="btn" href="#/reglages/extension">${icon("plug")}Relier l'extension</a><a class="btn ghost" href="#/candidatures">Voir mes candidatures</a>`
    : `<a class="btn" href="#/candidatures">Voir mes candidatures</a><button class="btn ghost" data-discover>${icon("search")}Chercher de nouvelles offres</button>`;
  const hero = `<section class="next" aria-labelledby="next-t"><div class="next-main">
      <p class="next-kicker">${icon(first ? "bell" : "check", "ico-s")}${first ? `À toi de jouer${you.length > 1 ? `, ${you.length} en attente` : ""}` : isNew ? "Prochaine étape" : `Ton pilote : ${esc(lcFirst(ps.label))}`}</p>
      <h2 id="next-t">${esc(nextTitle)}</h2><p class="next-meta">${nextMeta}</p><div class="row">${nextBtns}</div></div>
    <aside class="next-side" aria-label="Aujourd'hui"><p class="caption">Envoyées sur 24 h</p><p class="big">${sentDay}<small> / ${lim}</small></p>
      <div class="quota" role="progressbar" aria-label="Limite quotidienne" aria-valuemin="0" aria-valuemax="${lim}" aria-valuenow="${sentDay}"><span style="width:${Math.min(100, (sentDay / lim) * 100)}%"></span></div>
      <div class="row"><span id="pilot-l">${S.me.paused ? "Pilote en pause" : `Pilote : ${esc(lcFirst(ps.label))}`}</span>
        <span class="switch"><input type="checkbox" id="pilot" role="switch" ${S.me.paused ? "" : "checked"} aria-labelledby="pilot-l"><span></span></span></div></aside></section>`;
  $app.innerHTML = shell("accueil", `<header class="page-head greet"><img class="greet-photo" src="/assets/img/tableau-facade.webp" srcset="/assets/img/tableau-facade-720.webp 720w, /assets/img/tableau-facade.webp 1280w" sizes="(max-width: 900px) 100vw, 640px" width="1280" height="720" alt="" decoding="async"><div><h1>Bonjour ${esc(S.me.profile.first_name)}</h1><p>${status}</p></div></header>
    <div class="dash-journey">${journey()}</div>
    <div class="dash"><div class="dash-main enter">${hero}${main}</div><aside class="dash-side enter" aria-label="Résumé">${side}</aside></div>`);
  $app.querySelector("[data-pilot-on]")?.addEventListener("click", () => { const sw = document.getElementById("pilot"); if (sw && !sw.checked) sw.click(); });
  $app.querySelector("[data-launch]")?.addEventListener("click", (e) => launchAll(e.currentTarget, ready, () => load().then(viewHome)));
  const jr = $app.querySelector(".journey"), cur = jr?.querySelector("[aria-current=step]")?.parentElement;
  if (jr && cur && jr.scrollWidth > jr.clientWidth) jr.scrollLeft = Math.max(0, cur.offsetLeft - 24);   // mobile : l'étape en cours visible
  $app.querySelector("[data-jump]")?.addEventListener("click", (e) => { e.preventDefault(); const t = document.getElementById(`todo-${e.currentTarget.dataset.jump}`); t?.scrollIntoView({ behavior: "smooth", block: "center" }); t?.querySelector("input, button")?.focus({ preventScroll: true }); });
  $app.querySelectorAll("[data-og-link]").forEach((a) => a.addEventListener("click", () => { UI.offerGroup = a.dataset.ogLink; }));
  $app.querySelectorAll("[data-g-link]").forEach((a) => a.addEventListener("click", () => { UI.appGroup = a.dataset.gLink; }));
  bindShell(); bindPilot(); bindActions();
}

// Le parcours, de gauche à droite : ce qui est fait (vert), où l'on en est (cobalt), ce qui vient. Chiffres réels, cliquables.
function journey() {
  const a = S.dash.applications || {}, p = S.me.profile, pr = S.me.preferences;
  const prep = (a.matched || 0) + (a.preparing || 0), ready = (a.queued || 0) + (a.awaiting_validation || 0);
  const live = (a.applying || 0) + (a.needs_user || 0) + (a.prefilled || 0) + (a.uncertain || 0), done = a.submitted || 0;
  const steps = [
    { key: "profil", label: "Profil", ok: p.has_cv && p.first_name, n: p.has_cv && p.first_name ? "Complet" : "À compléter", sub: p.has_cv ? "CV et coordonnées" : "CV à ajouter", href: "#/reglages/profil" },
    { key: "criteres", label: "Critères", ok: pr.jobs.length > 0, n: pr.jobs.length, sub: pr.jobs.length > 1 ? "métiers ciblés" : "métier ciblé", href: "#/reglages/recherche" },
    { key: "offres", label: "Offres retenues", ok: S.dash.relevant > 0, n: S.dash.relevant, sub: `sur ${plural(S.dash.offers, "trouvée", "trouvées")}${S.dash.unscored ? `, ${S.dash.unscored} en analyse` : ""}`, href: "#/offres", og: "good" },
    { key: "dossiers", label: "Dossiers prêts", ok: ready + live + done > 0, n: ready, sub: prep ? `${prep} en préparation` : a.awaiting_validation ? "attendent ton signal" : "CV et lettre adaptés", href: "#/candidatures", g: "run" },
    { key: "encours", label: "En cours", ok: done > 0 && !live, n: live, sub: a.needs_user || a.prefilled || a.uncertain ? `${(a.needs_user || 0) + (a.prefilled || 0) + (a.uncertain || 0)} à toi` : "dépôt par l'extension", href: "#/candidatures", g: live && (a.needs_user || a.prefilled || a.uncertain) ? "you" : "run" },
    { key: "confirmees", label: "Confirmées", ok: done > 0, n: done, sub: done ? "avec preuve d'envoi" : "aucune pour l'instant", href: "#/candidatures", g: "sent" },
  ];
  // Étape en cours : la première à faire ; sinon là où se trouve le travail (signal attendu, dépôts en cours).
  let now = steps.findIndex((x) => !x.ok);
  if (now < 0) now = a.awaiting_validation || (ready && !live) ? 3 : live ? 4 : -1;
  return `<nav aria-label="Ton parcours"><ol class="journey glass">${steps.map((x, i) => {
    const state = i === now ? "now" : x.ok ? "done" : "todo";
    return `<li data-state="${state}"><a href="${x.href}" ${x.og ? `data-og-link="${x.og}"` : ""} ${x.g ? `data-g-link="${x.g}"` : ""} ${state === "now" ? 'aria-current="step"' : ""}>
      <span class="j-top"><span class="j-dot" aria-hidden="true">${state === "done" ? icon("check") : ""}</span>${x.label}</span>
      <b class="${typeof x.n === "number" ? "" : "j-word"}">${x.n}</b><span class="j-sub">${esc(x.sub)}</span><span class="sr-only">${state === "done" ? " (fait)" : state === "now" ? " (étape en cours)" : ""}</span></a></li>`; }).join("")}</ol></nav>`;
}

// Dernière recherche et état de chaque source : configurée, en panne (avec la raison), ou pas encore branchée.
function sourcesPanel(strip = false) {
  // Ce qui compte : d'où viennent les offres et combien. Les sources non branchées tiennent sur une ligne, les incidents sont dits clairement.
  const ls = S.dash.last_search, fmt = (n) => (n || 0).toLocaleString(LOC());
  const SHORT = { "Groupe BPCE (Natixis, Banque Populaire, Caisse d'Epargne)": "Groupe BPCE" };
  const state = S.dash.search_running ? (S.dash.brain_issue ? "En attente du service" : "Recherche en cours…") : ls ? `${when(ls.at)}` : "";
  const live = (ls?.sources || []).filter((x) => x.status !== "absent").sort((a, b) => (b.found || 0) - (a.found || 0));
  const off = (ls?.sources || []).filter((x) => x.status === "absent").map((x) => x.name);
  const dot = { ok: "ok", partial: "warn", error: "bad" };
  const detail = (x) => x.status === "partial" ? x.detail.replace("site(s) sur", "sites sur").replace(/^1 sites sur (\d+) n'ont/, "1 site sur $1 n'a") : x.status === "error" ? x.detail : "";
  if (strip) {          // page Offres : une ligne de résumé, le détail des sources à la demande
    const bad = live.filter((x) => x.status !== "ok").length;
    const rows = `<ul class="src-rows">${live.map((x) => `<li><span class="src-dot ${dot[x.status] || ""}" aria-hidden="true"></span>
        <span class="src-name" title="${esc(x.name)}">${esc(SHORT[x.name] || x.name)}${detail(x) ? `<small>${esc(detail(x))}</small>` : ""}</span>
        <span class="src-n">${x.status === "error" ? "en panne" : `${fmt(x.found)} ${x.found > 1 ? "offres" : "offre"}`}</span></li>`).join("")}</ul>`;
    return `<details class="srcstrip"><summary><span class="srcstrip-ico" aria-hidden="true">${icon("search", "ico-s")}</span>
        <span class="srcstrip-text">${S.dash.search_running ? `<b>${esc(state)}</b>` : ls ? `Dernière recherche ${esc(when(ls.at))} : <b>${fmt(ls.found)}</b> ${ls.found > 1 ? "offres trouvées" : "offre trouvée"}, dont <b>${fmt(ls.new)}</b> ${ls.new > 1 ? "nouvelles" : "nouvelle"}` : "Aucune recherche pour l'instant."}</span>
        ${bad ? `<span class="status you">${bad > 1 ? `${bad} sources incomplètes` : "1 source incomplète"}</span>` : ""}
        ${ls ? `<span class="srcstrip-more">${plural(live.length, "source", "sources")}${icon("arrow-left", "ico-s chev")}</span>` : ""}</summary>
      ${ls ? `<div class="srcstrip-body">${rows}${off.length ? `<p class="caption src-off">Non branchées : ${esc(off.join(", "))}.</p>` : ""}</div>` : ""}</details>`;
  }
  return `<section class="panel" aria-labelledby="h-src"><div class="panel-head"><h2 id="h-src" style="font-size:16px">Sources d'offres</h2>${state ? `<span class="caption">${esc(state)}</span>` : ""}</div>
    ${ls ? `<p class="caption panel-pad" style="padding-bottom:0">Dernière recherche : <b>${fmt(ls.found)}</b> ${ls.found > 1 ? "offres trouvées" : "offre trouvée"}, dont <b>${fmt(ls.new)}</b> ${ls.new > 1 ? "nouvelles" : "nouvelle"}.</p>
      <ul class="src-rows panel-pad">${live.map((x) => `<li><span class="src-dot ${dot[x.status] || ""}" aria-hidden="true"></span>
          <span class="src-name" title="${esc(x.name)}">${esc(SHORT[x.name] || x.name)}${detail(x) ? `<small>${esc(detail(x))}</small>` : ""}</span>
          <span class="src-n">${x.status === "error" ? "en panne" : `${fmt(x.found)} ${x.found > 1 ? "offres" : "offre"}`}</span></li>`).join("")}</ul>
      ${off.length ? `<p class="caption src-off">Non branchées : ${esc(off.join(", "))}.</p>` : ""}`
      : `<p class="caption panel-pad">Aucune recherche pour l'instant.</p>`}</section>`;
}

// ================================================================ candidatures
// Pastille d'entreprise : initiales sur une teinte stable (repère visuel quand les logos manquent).
function mono(name, cls = "") {
  const clean = String(name || "?").replace(/\(.*?\)/g, "").trim();
  const words = clean.split(/[\s\-'’]+/).filter((w) => /[A-Za-zÀ-ÿ0-9]/.test(w));
  const ini = ((words[0] || "?")[0] + (words.length > 1 ? words[1][0] : (words[0] || "")[1] || "")).toUpperCase();
  let h = 0; for (const c of clean.toLowerCase()) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return `<span class="mono m${h % 5} ${cls}" aria-hidden="true">${esc(ini)}</span>`;
}
// L'action utile d'une candidature, directement sur sa ligne.
function rowAction(a) {
  const btn = (act, label, cls = "") => `<button type="button" class="btn sm ${cls}" data-act="${act}" data-id="${a.id}">${label}</button>`;
  const link = (label, cls = "secondary") => `<a class="btn sm ${cls}" href="#/candidatures/${a.id}">${label}</a>`;
  return { awaiting_validation: () => btn("validate", "Lancer"), needs_user: () => link("Traiter"), prefilled: () => btn("sent", "J'ai envoyé", "secondary"),
    uncertain: () => link("Vérifier"), failed: () => btn("resume", "Réessayer", "secondary") }[a.status]?.() || "";
}
function appRow(a) {
  const o = a.offer;
  const date = a.submitted_at ? `confirmée le ${day(a.submitted_at)}` : `mise à jour ${when(a.updated_at)}`;
  return `<article class="arow g-${GROUP[a.status]}">${mono(o.company)}
    <div class="arow-main"><a class="arow-link" href="#/candidatures/${a.id}"><b>${esc(o.company)}</b></a>
      <span class="arow-title">${esc(o.title)}</span>
      <span class="arow-meta">${o.location ? `<span translate="no">${esc(o.location)}</span>` : ""}<span>${date}</span></span></div>
    <div class="arow-fit">${fitTag(o.score)}</div><div class="arow-state">${statusTag(a)}</div><div class="arow-act">${rowAction(a)}</div></article>`;
}
function filteredApps() {
  const q = UI.appQuery.toLowerCase().trim();
  const rows = S.apps.filter((a) => (UI.appGroup === "all" || GROUP[a.status] === UI.appGroup)
    && (!q || `${a.offer.company} ${a.offer.title} ${a.offer.location}`.toLowerCase().includes(q)));
  const by = { recent: (a, b) => (b.submitted_at || b.updated_at).localeCompare(a.submitted_at || a.updated_at),
               fit: (a, b) => (b.offer.score ?? -1) - (a.offer.score ?? -1), company: (a, b) => a.offer.company.localeCompare(b.offer.company, "fr") };
  return rows.sort(by[UI.appSort]);
}
const GROUP_ORDER = ["you", "run", "sent", "off"];
const GROUP_HEAD = { you: "À toi", run: "En cours", sent: "Confirmées", off: "Écartées" };
function viewApps() {
  const n = (g) => g === "all" ? S.apps.length : S.apps.filter((a) => GROUP[a.status] === g).length;
  const waiting = S.apps.filter((a) => a.status === "awaiting_validation").length;
  const lim = S.me.daily_limit;
  $app.innerHTML = shell("candidatures", `<header class="page-head greet"><img class="greet-photo" src="/assets/img/candidatures-dossiers.webp" style="object-position:60% 55%" width="800" height="452" alt="" decoding="async"><div><h1>Candidatures</h1><p>Chaque offre retenue pour toi, de la préparation à la preuve d'envoi.</p></div></header>
    ${waiting ? `<section class="launchbar" aria-labelledby="lb-t"><span class="tile amber" aria-hidden="true">${icon("send")}</span>
      <div><b id="lb-t">${waiting > 1 ? `${waiting} candidatures prêtes attendent ton signal` : "Une candidature prête attend ton signal"}</b>
        <span class="caption">CV et lettre sont prêts. L'extension les dépose ensuite, ${lim} par jour au plus.</span></div>
      <button class="btn" type="button" data-launch-all>${icon("send")}${waiting > 1 ? `Lancer les ${waiting}` : "Lancer"}</button></section>` : ""}
    ${S.apps.length ? `<div class="toolbar" role="search">
      <div class="with-icon">${icon("search")}<label class="sr-only" for="q">Rechercher une entreprise ou un poste</label><input id="q" type="search" placeholder="Entreprise, poste, ville" value="${esc(UI.appQuery)}"></div>
      <label class="sr-only" for="sort">Trier</label><select id="sort"><option value="recent">Plus récentes</option><option value="fit">Plus pertinentes</option><option value="company">Entreprise, de A à Z</option></select></div>
    <div class="chips" role="group" aria-label="Filtrer par état">${["all", "you", "run", "sent", "off"].map((g) => `<button type="button" class="chip-btn" data-g="${g}" aria-pressed="${UI.appGroup === g}">${GROUP_LABEL[g]} <em>${n(g)}</em></button>`).join("")}</div>
    <p class="result-count" id="count" aria-live="polite"></p><div id="results" class="agroups"></div>`
    : `<div class="panel empty">${icon("list")}<h2>Aucune candidature pour l'instant</h2><p>Dès qu'une offre correspond à ton exigence, elle apparaît ici avec son CV, sa lettre et son historique.</p><div class="row"><a class="btn secondary" href="#/offres">Voir les offres analysées</a></div></div>`}`);
  bindShell();
  $app.querySelector("[data-launch-all]")?.addEventListener("click", (e) => launchAll(e.currentTarget, waiting, () => { load().then(viewApps); }));
  if (!S.apps.length) return;
  document.getElementById("sort").value = UI.appSort;
  const draw = () => {
    const rows = filteredApps(), box = document.getElementById("results");
    document.getElementById("count").textContent = plural(rows.length, "candidature", "candidatures");
    if (!rows.length) { box.innerHTML = `<div class="panel empty-row"><p>Aucune candidature ne correspond à cette recherche.</p></div>`; return; }
    // « Toutes » : regroupées par ce qu'elles attendent, ce qui demande une action en premier.
    const groups = UI.appGroup === "all" ? GROUP_ORDER.map((g) => [g, rows.filter((a) => GROUP[a.status] === g)]).filter(([, xs]) => xs.length) : [[UI.appGroup, rows]];
    box.innerHTML = groups.map(([g, xs]) => `<section class="agroup" aria-labelledby="ag-${g}">
      ${UI.appGroup === "all" ? `<h2 class="agroup-h" id="ag-${g}"><span class="gdot g-${g}" aria-hidden="true"></span>${GROUP_HEAD[g]} <em>${xs.length}</em></h2>` : ""}
      <ul class="list">${xs.map((a) => `<li>${appRow(a)}</li>`).join("")}</ul></section>`).join("");
    bindActions(box);
  };
  draw();
  document.getElementById("q").addEventListener("input", (e) => { UI.appQuery = e.target.value; draw(); });
  document.getElementById("sort").addEventListener("change", (e) => { UI.appSort = e.target.value; draw(); });
  $app.querySelectorAll("[data-g]").forEach((b) => b.addEventListener("click", () => {
    UI.appGroup = b.dataset.g;
    $app.querySelectorAll("[data-g]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    draw();
  }));
}
// Lancer toutes les candidatures prêtes (même confirmation que sur l'accueil).
async function launchAll(btn, ready, after) {
  const lim = S.me.daily_limit;
  if (!(await confirmDialog({ title: `Lancer ${plural(ready, "candidature", "candidatures")} ?`, body: `L'extension va déposer ${ready > 1 ? "ces candidatures" : "cette candidature"} dans Chrome, ${lim} par jour au plus. Tu peux mettre le pilote en pause à tout moment : il s'arrête avant l'envoi.${S.me.extension?.connected ? "" : " L'extension n'est pas connectée en ce moment : les envois partiront dès que Chrome sera ouvert avec l'extension reliée."}`, confirm: "Lancer" }))) return;
  busy(btn, async () => {
    try { const r = await api("/api/launch", { method: "POST", body: {} }); S.me.paused = false; toast(`${plural(r.launched, "candidature lancée", "candidatures lancées")}.`); after(); }
    catch (x) { toast(x.message, "error"); }
  });
}

async function viewApp(id) {
  $app.innerHTML = shell("candidatures", `<div class="stack-l" aria-busy="true"><span class="sk" style="width:240px;height:30px"></span><div class="panel panel-pad stack"><span class="sk" style="width:60%;height:14px"></span><span class="sk" style="width:80%;height:14px"></span></div></div>`);
  bindShell();
  const main = $app.querySelector("main");
  let a;
  try { a = await api(`/api/applications/${id}`); }
  catch (x) { main.innerHTML = `<div class="panel empty">${icon("alert")}<h2>Candidature introuvable</h2><p>${esc(x.message)}</p><a class="btn secondary" href="#/candidatures">Toutes les candidatures</a></div>`; return; }
  const o = a.offer, r = o.score_reasons || {}, fit = fitOf(o.score);
  const events = a.events.filter((e) => e.kind === "status" || e.kind === "blocked");
  const stamp = a.status === "submitted" ? `<div class="stamp press" role="img" aria-label="Confirmée ${when(a.submitted_at)}">
      <strong>CONFIRMÉE</strong><span>${when(a.submitted_at)}</span><span>${a.proof.declared_by_user ? "confirmée par toi" : esc(host(a.proof.url || o.url))}</span></div>` : "";
  main.innerHTML = `<a class="btn text back" href="#/candidatures">${icon("arrow-left")}Candidatures</a>
    <header class="detail-head"><div class="detail-id">${mono(o.company, "lg")}<div><h1>${esc(o.company)}</h1><p class="muted" style="margin-top:6px">${esc(o.title)}${o.location ? `, ${esc(o.location)}` : ""}</p>
      <p class="row" style="margin-top:12px">${statusTag(a)}${fitTag(o.score)}</p></div></div>${stamp}</header>
    <div class="detail"><div class="detail-main">
      ${GROUP[a.status] === "you" ? todoItem(a) : ""}
      ${a.error && a.status === "failed" ? `<div class="notice">${icon("alert")}<div><b>La candidature n'a pas pu être déposée</b><p class="muted">${esc(a.error)}</p></div></div>` : ""}
      ${a.proof?.confirmation_text ? `<section class="panel panel-pad stack" aria-labelledby="h-proof"><h2 id="h-proof">Preuve d'envoi</h2>
        <blockquote style="margin:0;padding-left:16px;border-left:2px solid var(--ok)" class="muted" translate="no">${esc(a.proof.confirmation_text)}</blockquote>
        ${a.proof.screenshot_id ? `<div><a class="btn secondary" href="/api/documents/${a.proof.screenshot_id}" target="_blank" rel="noopener">${icon("eye")}Voir la capture de la page</a></div>` : ""}</section>` : ""}
      <section class="panel panel-pad stack" aria-labelledby="h-why"><div class="spread"><h2 id="h-why">Pourquoi cette offre</h2>${tip("Le niveau de pertinence est établi à partir de ton CV et de tes critères, puis comparé à ton exigence avant toute candidature.", "end")}</div>
        <p class="muted">${fit.label}.${r.dealbreaker ? ` ${esc(r.dealbreaker)}` : ""}</p>
        ${(r.reasons || []).length ? `<ul class="reasons">${r.reasons.map((x) => `<li>${icon("check")}<span>${esc(x)}</span></li>`).join("")}</ul>` : ""}
        ${(r.gaps || []).length ? `<ul class="reasons gaps">${r.gaps.map((x) => `<li>${icon("alert")}<span>${esc(x)}</span></li>`).join("")}</ul>` : ""}</section>
      ${a.letter_text ? `<section class="panel panel-pad stack" aria-labelledby="h-letter"><h2 id="h-letter">${a.status === "submitted" ? "Lettre envoyée" : "Lettre préparée"}</h2><div class="letter" translate="no">${esc(a.letter_text)}</div></section>` : ""}
      <section class="panel panel-pad stack" aria-labelledby="h-hist"><h2 id="h-hist">Historique</h2><ol class="timeline">
        ${events.map((e) => `<li><time datetime="${e.at}">${when(e.at)}</time><span>${esc(e.message)}</span></li>`).join("")}</ol></section>
    </div>
    <aside class="stack" aria-label="Informations">
      <section class="panel panel-pad"><dl class="kv">
        <div><dt>Site de candidature</dt><dd>${esc(host(o.url))}</dd></div>
        <div><dt>Source de l'offre</dt><dd>${esc(SOURCE[o.source] || "Site carrières de l'entreprise")}</dd></div>
        <div><dt>Envoi sur ce site</dt><dd>${{ auto: "Automatique", prefill: "Rempli, envoyé par toi", forbidden: "Interdit" }[a.site_level] || "Selon tes autorisations"}</dd></div>
        <div><dt>Annonce</dt><dd><a href="${esc(o.url)}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;gap:4px">Ouvrir l'annonce ${icon("external", "ico-s")}</a></dd></div></dl></section>
      <section class="panel panel-pad stack" aria-labelledby="h-docs"><h3 id="h-docs">Documents</h3><div class="docs">
        ${a.tailored_cv_id ? `<a class="doc" href="/api/documents/${a.tailored_cv_id}" target="_blank" rel="noopener">${icon("file")}CV adapté à l'offre</a>` : `<p class="caption">Ton CV de référence est utilisé tel quel.</p>`}
        ${a.letter_id ? `<a class="doc" href="/api/documents/${a.letter_id}" target="_blank" rel="noopener">${icon("file")}Lettre de motivation</a>` : ""}</div>
        ${(a.cv_warnings || []).length ? `<p class="caption">Retiré du CV adapté car absent de ton CV : ${a.cv_warnings.map((w) => esc(w.replace(/^.*?: /, ""))).join(", ")}.</p>` : ""}</section>
      ${!["sent", "off", "you"].includes(GROUP[a.status]) ? `<button class="btn secondary" data-act="skip" data-id="${a.id}">Écarter l'offre</button>` : ""}
    </aside></div>`;
  bindActions();
}

// ================================================================ offres
// Retirer une offre : elle disparaît de la liste (et sa candidature non envoyée) et ne revient pas aux recherches suivantes.
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-remove-offer]");
  if (!b) return;
  if (!(await confirmDialog({ title: "Retirer cette offre ?", body: `${b.dataset.label}. Elle disparaît de tes offres, sa candidature non envoyée et ses documents sont effacés, et les prochaines recherches ne la proposeront plus.`, confirm: "Retirer l'offre", danger: true }))) return;
  busy(b, async () => {
    try {
      await api(`/api/offers/${b.dataset.removeOffer}`, { method: "DELETE" });
      const wasPicked = UI.picked?.delete(Number(b.dataset.removeOffer));
      b.closest("li")?.remove();
      toast("Offre retirée.");
      if (wasPicked) render(); else load().catch(() => {});
    } catch (x) { toast(x.message, "error"); }
  });
});
async function viewOffers() {
  $app.innerHTML = shell("offres", `<div class="stack-l" aria-busy="true"><span class="sk" style="width:160px;height:30px"></span><div class="panel panel-pad stack"><span class="sk" style="width:70%;height:14px"></span><span class="sk" style="width:50%;height:14px"></span></div></div>`);
  bindShell();
  // Candidatures relues ici : celles créées depuis le dernier passage sur l'accueil doivent compter comme retenues.
  if (!["score", "recent"].includes(UI.offerSort)) UI.offerSort = "score";
  const qs = (offset) => `/api/offers/page?group=${UI.offerGroup || "good"}&q=${encodeURIComponent(UI.offerQuery || "")}&sort=${UI.offerSort}&offset=${offset}&limit=30`;
  const [page, apps, dash] = await Promise.all([api(qs(0)), api("/api/applications"), api("/api/dashboard")]);
  Object.assign(S, { apps, dash });
  let offers = page.items, total = page.total, counts = page.counts, marks = page.marks || [], start = 0;
  const appBy = Object.fromEntries(S.apps.map((a) => [a.offer.id, a]));
  const min = Number(S.me.preferences.min_score) || 70;
  const LABEL = { good: "Retenues", pending: "En analyse", out: "Écartées", all: "Toutes" };
  if (!LABEL[UI.offerGroup]) UI.offerGroup = "good";
  const count = (g) => (counts[g] ?? 0).toLocaleString(LOC());
  $app.querySelector("main").innerHTML = `<header class="page-head greet"><img class="greet-photo" src="/assets/img/offres-fichier.webp" style="object-position:70% 35%" width="800" height="452" alt="" decoding="async"><div><h1>Offres</h1><p>Chaque offre trouvée est analysée face à ton profil : celles qui atteignent ton exigence sont retenues et deviennent des dossiers de candidature.</p>
      <div class="greet-act">${S.dash.search_running && S.dash.brain_issue ? `<span class="status you" title="${esc(S.dash.brain_issue)}">Recherche en attente du service</span>`
        : `<button class="btn" data-discover ${S.dash.search_running ? "disabled" : ""}>${icon("search")}${S.dash.search_running ? "Recherche en cours…" : "Chercher de nouvelles offres"}</button>`}</div></div></header>
    ${sourcesPanel(true)}
    <div class="offers-main">
    ${counts.all || UI.offerQuery ? `<div class="toolbar" role="search"><div class="with-icon">${icon("search")}<label class="sr-only" for="oq">Rechercher une offre</label><input id="oq" type="search" placeholder="Entreprise, poste, ville" value="${esc(UI.offerQuery)}"></div>
        <label class="sr-only" for="osort">Trier</label><select id="osort"><option value="score" ${UI.offerSort === "score" ? "selected" : ""}>Plus pertinentes</option><option value="recent" ${UI.offerSort === "recent" ? "selected" : ""}>Plus récentes</option></select></div>
      <div class="chips" role="group" aria-label="Filtrer">${Object.keys(LABEL).map((g) => `<button type="button" class="chip-btn" data-og="${g}" aria-pressed="${UI.offerGroup === g}">${LABEL[g]} <em>${count(g)}</em></button>`).join("")}</div>
      <div class="list-head"><p class="result-count" id="ocount" aria-live="polite"></p></div>
      <div class="olist"><div class="olist-main"><div class="more-row" id="oprev"></div><ul class="list" id="oresults"></ul><div class="more-row" id="omore"></div></div>
        <nav class="lift" id="lift" aria-label="Aller dans la liste"></nav></div>`
    : `<div class="panel empty">${icon("search")}<h2>${S.dash.search_running ? "Recherche en cours" : "Pas encore d'offre"}</h2><p>${S.dash.search_running ? "Les premières offres arrivent dans quelques minutes." : "Lance une recherche : CandiPilot interroge les sources listées à droite, puis analyse chaque offre."}</p></div>`}
    </div>
    <section class="section"><details class="panel"><summary class="panel-pad spread" style="cursor:pointer;list-style:none"><span><b>Ajouter une annonce trouvée ailleurs</b><br><span class="caption">Elle suit le même circuit : analyse, préparation, envoi.</span></span>${icon("upload")}</summary>
      <form id="add" class="stack" style="padding:0 24px 24px" novalidate>
        <div class="field"><label class="label" for="ad-url">Lien de l'annonce</label><input id="ad-url" type="url" name="url" placeholder="https://"></div>
        <div class="grid-2"><div class="field"><label class="label" for="ad-t">Intitulé du poste</label><input id="ad-t" type="text" name="title"></div>
          <div class="field"><label class="label" for="ad-c">Entreprise</label><input id="ad-c" type="text" name="company"></div></div>
        <div class="field"><label class="label" for="ad-d">Texte de l'annonce</label><textarea id="ad-d" name="description" aria-describedby="ad-dh"></textarea><span class="hint" id="ad-dh">Facultatif, mais l'analyse est plus juste avec le texte complet.</span></div>
        <p class="form-error" role="alert"></p><div><button class="btn">Ajouter l'annonce</button></div></form></details></section>`;
  bindActions();
  const emptyWhy = {
    good: `Aucune offre retenue pour l'instant : aucune n'atteint ton exigence. <a href="#/reglages/recherche">Élargis tes métiers ou baisse l'exigence</a>, ou attends la prochaine recherche.`,
    pending: "Aucune offre en attente d'analyse.", out: "Aucune offre écartée.", all: "Aucune offre." };
  const row = (o) => {
    const a = appBy[o.id], r = o.score_reasons || {}, why = r.dealbreaker || (r.gaps || [])[0] || "";
    const state = a ? statusTag(a) : `<span class="status ${o.score === null ? "run" : (o.score ?? 0) >= min ? "run" : "off"}">${o.score === null ? "En analyse" : (o.score ?? 0) >= min ? "Offre retenue" : "Écartée"}</span>`;
    const sentOrGone = a && ["submitted", "applying", "skipped", "failed"].includes(a.status);
    const box = sentOrGone ? `<span class="pick" aria-hidden="true"></span>`
      : `<label class="pick"><input type="checkbox" data-pick="${o.id}" ${picked.has(o.id) ? "checked" : ""}><span class="sr-only">Choisir ${esc(o.company)}, ${esc(o.title)}</span></label>`;
    // L'état n'est montré que s'il apprend quelque chose : candidature en cours, ou onglet « Toutes ».
    const shown = a || UI.offerGroup === "all" ? state : "";
    return `<li class="pickable">${box}<details class="offer"><summary class="orow">${mono(o.company)}
        <span class="orow-main"><b>${esc(o.company)}</b><span class="orow-title">${esc(o.title)}</span>
          <span class="orow-meta">${o.location ? `<span translate="no">${esc(o.location)}</span>` : ""}<span class="orow-src">${esc(SOURCE[o.source] || "Site carrières de l'entreprise")}</span><span>trouvée ${when(o.created_at)}</span></span></span>
        <span class="orow-fit">${fitTag(o.score)}</span><span class="orow-state">${shown}</span><span class="orow-chev" aria-hidden="true">${icon("arrow-left", "ico-s")}</span></summary>
      <div class="offer-body">
        ${(r.reasons || []).length ? `<ul class="reasons">${r.reasons.map((x) => `<li>${icon("check")}<span>${esc(x)}</span></li>`).join("")}</ul>` : ""}
        ${(r.gaps || []).length ? `<ul class="reasons gaps">${r.gaps.map((x) => `<li>${icon("alert")}<span>${esc(x)}</span></li>`).join("")}</ul>` : ""}
        ${!(r.reasons || []).length && !(r.gaps || []).length ? `<p class="caption">${o.score === null ? "Analyse en attente." : esc(why || "Pas de détail d'analyse.")}</p>` : ""}
        <div class="row"><a class="btn secondary" href="${esc(o.url)}" target="_blank" rel="noopener">Ouvrir l'annonce ${icon("external", "ico-s")}</a>
          ${a ? `<a class="btn" href="#/candidatures/${a.id}">Voir la candidature</a>` : ""}
          ${!a || !["submitted", "uncertain", "applying"].includes(a.status) ? `<button class="btn text" type="button" data-remove-offer="${o.id}" data-label="${esc(o.company)}, ${esc(o.title)}">Retirer l'offre</button>` : ""}</div></div></details></li>`;
  };
  const fmt = (n) => n.toLocaleString(LOC());
  const PAGE = 30;
  const picked = UI.picked || (UI.picked = new Map());      // offres cochées, gardées d'une page et d'un filtre à l'autre
  const pickBar = () => {
    let bar = document.getElementById("pickbar");
    if (!picked.size) { bar?.remove(); return; }
    if (!bar) { bar = document.createElement("div"); bar.id = "pickbar"; bar.className = "pickbar glass"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", "Offres sélectionnées"); $app.querySelector("main").append(bar); }
    const n = picked.size, below = [...picked.values()].filter((o) => o.below).length;
    bar.innerHTML = `<span><b>${plural(n, "offre sélectionnée", "offres sélectionnées")}</b>${below ? `<span class="caption"> dont ${below} sous ton exigence</span>` : ""}</span>
      <span class="row"><button class="btn text" type="button" data-unpick>Tout désélectionner</button><button class="btn" type="button" data-apply>${icon("send")}Postuler à ${n > 1 ? `ces ${n} offres` : "cette offre"}</button></span>`;
    bar.querySelector("[data-unpick]").addEventListener("click", () => { picked.clear(); draw(); });
    bar.querySelector("[data-apply]").addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      if (!(await confirmDialog({ title: `Postuler à ${plural(n, "offre", "offres")} ?`,
        body: `Les dossiers déjà prêts partent tout de suite ; pour les autres, CandiPilot prépare d'abord le CV et la lettre, puis l'extension les dépose, ${S.me.daily_limit} par jour au plus.${below ? ` ${below > 1 ? `${below} offres sont sous ton niveau d'exigence : tu les choisis quand même.` : "Une offre est sous ton niveau d'exigence : tu la choisis quand même."}` : ""}${S.me.extension?.connected ? "" : " L'extension n'est pas connectée en ce moment : les envois partiront dès que Chrome sera ouvert avec l'extension reliée."}`,
        confirm: "Postuler" }))) return;
      busy(btn, async () => {
        try {
          const r = await api("/api/offers/apply", { method: "POST", body: { offer_ids: [...picked.keys()] } });
          picked.clear(); S.me.paused = false;
          toast([r.launched && `${plural(r.launched, "candidature lancée", "candidatures lancées")}`, r.preparing && `${plural(r.preparing, "dossier en préparation", "dossiers en préparation")}`, r.already && `${r.already} déjà en cours`].filter(Boolean).join(", ") + ".");
          viewOffers();
        } catch (x) { toast(x.message, "error"); }
      });
    });
  };
  // Ascenseur : haut, bas, repères (niveaux de pertinence ou périodes) et une piste cliquable qui saute n'importe où.
  const lift = () => {
    const box = document.getElementById("lift"); if (!box) return;
    const had = box.contains(document.activeElement) ? (document.activeElement.classList.contains("lift-track") ? ".lift-track" : document.activeElement.classList.contains("down") ? ".lift-end.down" : null) : null;
    box.parentElement.classList.toggle("no-lift", total <= PAGE);
    if (total <= PAGE) { box.innerHTML = ""; return; }
    const pct = (o) => Math.min(100, (o / total) * 100);
    box.innerHTML = `<button type="button" class="lift-end" data-go="0" aria-label="Haut de la liste">${icon("arrow-left", "ico-s")}</button>
      <div class="lift-track" role="slider" tabindex="0" aria-label="Position dans la liste" aria-valuemin="1" aria-valuemax="${total}" aria-valuenow="${start + 1}" aria-valuetext="Offres ${fmt(start + 1)} à ${fmt(Math.min(total, start + offers.length))} sur ${fmt(total)}">
        <span class="lift-win" style="top:${pct(start)}%;height:${Math.max(3, pct(offers.length))}%"></span>
        ${marks.map((m) => `<button type="button" class="lift-mark" style="top:${pct(m.offset)}%" data-go="${m.offset}" title="${esc(m.label)} : ${fmt(m.count)}"><span>${esc(m.label)}</span></button>`).join("")}</div>
      <button type="button" class="lift-end down" data-go="${Math.max(0, total - PAGE)}" aria-label="Bas de la liste">${icon("arrow-left", "ico-s")}</button>`;
    box.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); go(+b.dataset.go); }));
    const tr = box.querySelector(".lift-track");
    tr.addEventListener("click", (e) => { const r = tr.getBoundingClientRect(); go(Math.floor(((e.clientY - r.top) / r.height) * total / PAGE) * PAGE); });
    tr.addEventListener("keydown", (e) => {
      const k = { ArrowDown: PAGE, PageDown: PAGE * 5, ArrowUp: -PAGE, PageUp: -PAGE * 5 }[e.key];
      if (k) { e.preventDefault(); go(start + k); } else if (e.key === "Home") { e.preventDefault(); go(0); } else if (e.key === "End") { e.preventDefault(); go(total - 1); }
    });
    if (had) box.querySelector(had)?.focus({ preventScroll: true });   // clavier : le focus reste sur l'ascenseur
  };
  const go = async (to) => {                  // saute à une position : la page qui la contient s'affiche
    to = Math.max(0, Math.min(Math.max(0, total - PAGE), Math.round(to)));   // la dernière page est toujours pleine
    const r = await api(qs(to)); offers = r.items; total = r.total; counts = r.counts; marks = r.marks || marks; start = to; draw();
    document.getElementById("ocount").scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };
  const draw = () => {
    document.getElementById("ocount").textContent = total ? (total > offers.length ? `Offres ${fmt(start + 1)} à ${fmt(start + offers.length)} sur ${fmt(total)}` : plural(total, "offre", "offres")) : "";
    const here = marks.filter((m) => m.offset <= start).pop();
    document.getElementById("oresults").innerHTML = offers.length ? offers.map(row).join("")
      : `<li class="empty"><p>${UI.offerQuery ? "Aucune offre ne correspond à cette recherche." : emptyWhy[UI.offerGroup]}</p></li>`;
    document.getElementById("oprev").innerHTML = start > 0 ? `<button class="btn secondary" type="button" data-step="-1">${fmt(PAGE)} précédentes</button>${here ? `<span class="caption">${esc(here.label)}</span>` : ""}` : "";
    document.getElementById("omore").innerHTML = start + offers.length < total ? `<button class="btn secondary" type="button" data-step="1">${fmt(Math.min(PAGE, total - start - offers.length))} suivantes <span class="caption">(${fmt(total - start - offers.length)} restantes)</span></button>` : "";
    $app.querySelectorAll("[data-step]").forEach((b) => b.addEventListener("click", () => busy(b, () => go(start + PAGE * +b.dataset.step))));
    const setPick = (c) => {
      const o = offers.find((x) => x.id === +c.dataset.pick);
      if (c.checked) picked.set(o.id, { below: !appBy[o.id] && (o.score === null || o.score < min) }); else picked.delete(o.id);
    };
    $app.querySelectorAll("[data-pick]").forEach((c) => c.addEventListener("change", () => { setPick(c); pickBar(); pageAll(); }));
    const pageAll = () => {
      const all = $app.querySelector("#pickall"), boxes = [...$app.querySelectorAll("[data-pick]")];
      if (!all) return; all.checked = boxes.length > 0 && boxes.every((c) => c.checked); all.indeterminate = !all.checked && boxes.some((c) => c.checked);
    };
    const head = document.getElementById("ocount");
    if (!document.getElementById("pickall") && head) head.insertAdjacentHTML("afterend", `<label class="pickall"><input type="checkbox" id="pickall"> Tout sélectionner sur cette page</label>`);
    const all = document.getElementById("pickall");
    if (all && !all.dataset.bound) { all.dataset.bound = "1"; all.addEventListener("change", () => {
      $app.querySelectorAll("[data-pick]").forEach((c) => { c.checked = all.checked; setPick(c); }); pickBar(); }); }
    pageAll(); pickBar();
    lift();
  };
  let seq = 0;
  const reload = async () => {                // filtre, recherche ou tri changés : on repart de la première page
    const my = ++seq, r = await api(qs(0));
    if (my !== seq) return;                   // une frappe plus récente a déjà relancé la recherche
    offers = r.items; total = r.total; counts = r.counts; marks = r.marks || []; start = 0;
    $app.querySelectorAll("[data-og]").forEach((b) => { b.querySelector("em").textContent = fmt(counts[b.dataset.og] ?? 0); });
    draw();
  };
  if (document.getElementById("oresults")) {
    draw();
    let t;
    document.getElementById("oq").addEventListener("input", (e) => { UI.offerQuery = e.target.value; clearTimeout(t); t = setTimeout(reload, 250); });
    document.getElementById("osort").addEventListener("change", (e) => { UI.offerSort = e.target.value; reload(); });
    $app.querySelectorAll("[data-og]").forEach((b) => b.addEventListener("click", () => {
      UI.offerGroup = b.dataset.og; $app.querySelectorAll("[data-og]").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); reload();
    }));
  }
  const addForm = document.getElementById("add");
  addForm.url.addEventListener("change", () => { if (!addForm.company.value.trim()) addForm.company.value = companyFromUrl(addForm.url.value.trim()); });
  addForm.url.addEventListener("paste", () => setTimeout(() => { if (!addForm.company.value.trim()) addForm.company.value = companyFromUrl(addForm.url.value.trim()); }));
  document.getElementById("add").addEventListener("submit", (e) => {
    e.preventDefault(); const f = e.target;
    if (!/^https?:\/\//.test(f.url.value.trim())) { fieldError(f, "Colle le lien complet de l'annonce, qui commence par https://", "[name=url]"); return; }
    if (!f.title.value.trim()) { fieldError(f, "Indique l'intitulé du poste.", "[name=title]"); return; }
    busy(f.querySelector("button"), async () => {
      try {
        await api("/api/offers", { method: "POST", body: { url: f.url.value.trim(), title: f.title.value.trim(), company: f.company.value.trim(), description: f.description.value } });
        toast("Annonce ajoutée : elle est en cours d'analyse."); await load(); viewOffers();
      } catch (x) { fieldError(f, x.message); }
    });
  });
}

// ================================================================ réglages
const TABS = [["profil", "Profil et CV"], ["recherche", "Recherche"], ["autorisations", "Autorisations"], ["reponses", "Réponses mémorisées"], ["extension", "Extension"], ["suivi", "Suivi Google Sheet"], ["documents", "Documents"], ["cle", "Clé Claude"], ["donnees", "Compte et sécurité"]];
const TAB_META = {
  profil: ["user", "Tes coordonnées, ton CV de référence et ta lettre type : ce que CandiPilot utilise pour remplir les formulaires."],
  recherche: ["search", "Les offres que CandiPilot doit chercher, et celles qu'il doit écarter."],
  autorisations: ["sliders", "Ce que CandiPilot peut faire en ton nom, à quel rythme et sur quels sites."],
  reponses: ["question", "Tes réponses aux questions des formulaires, réutilisées quand la même question revient."],
  extension: ["plug", "L'extension Chrome qui dépose les candidatures depuis ton ordinateur."],
  suivi: ["list", "Une ligne par candidature confirmée dans ta propre Google Sheet."],
  documents: ["file", "Tous les CV, lettres et preuves d'envoi, à télécharger."],
  cle: ["key", "Ta propre clé Anthropic : ta consommation de Claude est payée sur ton crédit."],
  donnees: ["shield", "Connexion, mot de passe, appareils connectés et tes données."],
};
const SITE_LEVELS = [["auto", "Envoi automatique"], ["prefill", "Rempli, envoyé par moi"], ["forbidden", "Ne jamais postuler"]];
const qaRow = (q, a, i) => `<div class="qa"><label class="sr-only" for="q-${i}">Question</label><input id="q-${i}" type="text" value="${esc(q)}" placeholder="Question, ex. Prétentions salariales" data-suggest="questions">
  <label class="sr-only" for="r-${i}">Réponse</label><input id="r-${i}" type="text" value="${esc(a)}" placeholder="Ta réponse"><button type="button" class="icon-btn" data-rm aria-label="Retirer cette réponse">${icon("x")}</button></div>`;

const DOC_KIND = { cv: "CV de référence", tailored_cv: "CV adapté", letter: "Lettre de motivation", proof: "Preuve d'envoi" };
const kb = (n) => n > 1e6 ? `${(n / 1e6).toLocaleString(LOC(), { maximumFractionDigits: 1 })} Mo` : `${Math.max(1, Math.round(n / 1e3))} ko`;
function docRow(d) {
  const ico = d.kind === "proof" ? "eye" : "file";
  return `<li class="doc-row"><span class="tile ${d.kind === "cv" ? "" : d.kind === "proof" ? "green" : "blue"}" aria-hidden="true">${icon(ico, "ico-s")}</span>
    <span class="doc-main"><a href="/api/documents/${d.id}" target="_blank" rel="noopener"><b>${DOC_KIND[d.kind] || "Document"}</b>${d.company ? ` : ${esc(d.company)}` : ""}</a>
      <span class="caption">${d.title ? `${esc(d.title)}, ` : ""}${esc(when(d.created_at))}, ${kb(d.size)}</span></span>
    ${d.application_id ? `<a class="btn text" href="#/candidatures/${d.application_id}">Candidature</a>` : d.kind === "cv" ? `<a class="btn text" href="#/reglages/profil">Remplacer</a>` : ""}</li>`;
}
function sessRow(x) {
  const name = x.kind === "extension" ? "Extension Chrome" : x.current ? "Ce navigateur" : "Autre navigateur";
  return `<li class="sess-row"><span class="tile ${x.current ? "green" : ""}" aria-hidden="true">${icon(x.kind === "extension" ? "plug" : "user", "ico-s")}</span>
    <span class="doc-main"><b>${name}</b><span class="caption">Connecté ${esc(when(x.created_at))}, dernière activité ${esc(when(x.last_seen))}</span></span>
    ${x.current ? `<span class="status sent">Session actuelle</span>` : `<button type="button" class="btn text" data-sess="${x.id}" data-sess-kind="${x.kind}">${x.kind === "extension" ? "Déconnecter l'extension" : "Déconnecter"}</button>`}</li>`;
}

// Clé Claude personnelle : enregistrée chiffrée, jamais réaffichée (seuls ses 4 derniers caractères).
function claudeKeyBody() {
  const k = S.me.claude_key || {};
  if (!k.available) return `<section class="panel panel-pad stack"><p class="muted">Cette fonction n'est pas encore activée sur cette plateforme.</p></section>`;
  const form = (label) => `<form id="ck" class="stack" novalidate autocomplete="off"><div class="field"><label class="label" for="ck-key">${k.set ? "Nouvelle clé" : "Ta clé Claude"}</label>
      <input id="ck-key" name="key" type="password" autocomplete="off" spellcheck="false" placeholder="sk-ant-…" required aria-describedby="ck-hint"><span class="caption" id="ck-hint">Elle est vérifiée auprès d'Anthropic, puis enregistrée chiffrée. Personne ne peut la relire, pas même toi.</span></div>
      <p class="form-error" role="alert"></p><div><button class="btn">${label}</button></div></form>`;
  if (k.set) return `<section class="panel panel-pad stack"><div class="row"><span class="status sent">Clé enregistrée</span><span class="caption" translate="no">sk-ant-${esc(k.hint)}</span></div>
      <p class="muted">Tes analyses d'offres, tes CV, tes lettres et tes candidatures sont payés avec ta clé. Ta consommation se suit dans ta console Anthropic, page Facturation.</p>
      <div class="row"><a class="btn text" href="https://platform.claude.com/settings/billing" target="_blank" rel="noopener">${icon("external")}Ouvrir ma console Anthropic</a></div></section>
    <section class="section"><div class="section-head"><h2>Remplacer la clé</h2></div><div class="panel panel-pad">${form("Vérifier et remplacer")}</div></section>
    <section class="section"><div class="section-head"><h2>Supprimer la clé</h2></div><div class="panel panel-pad stack"><p class="muted">${k.shared ? "Ton compte utilisera de nouveau la clé de la plateforme." : "Les analyses et les candidatures se mettent en pause jusqu'à ce que tu ajoutes une nouvelle clé."} Pour la désactiver complètement, supprime-la aussi dans ta console Anthropic.</p>
      <div><button class="btn danger" type="button" id="ck-del">Supprimer ma clé</button></div></div></section>`;
  return `<section class="panel panel-pad stack"><p class="muted">${k.shared ? "Sans clé, ton compte utilise celle de la plateforme. Avec ta clé, ta consommation est payée sur ton propre crédit Anthropic." : "CandiPilot utilise Claude pour analyser les offres, adapter ton CV, écrire tes lettres et déposer tes candidatures. Ajoute ta clé : c'est ton crédit Anthropic qui paie ta consommation."}</p>
      ${form("Vérifier et enregistrer")}</section>
    <section class="section"><div class="section-head"><h2>Créer ta clé (5 minutes)</h2></div><div class="panel panel-pad"><ol class="stack" style="padding-left:20px">
      <li>Crée ton compte sur <a href="https://platform.claude.com" target="_blank" rel="noopener">platform.claude.com</a>.</li>
      <li>Dans <b>Facturation</b>, achète un peu de crédit. Laisse la recharge automatique désactivée : ton crédit reste ton plafond.</li>
      <li>Dans <b>Clés API</b>, crée une clé, copie-la, puis colle-la ici. Elle commence par « sk-ant- » et ne s'affiche qu'une fois.</li>
      <li>Ne l'envoie jamais par message, à personne.</li></ol></div></section>`;
}

async function viewSettings(tab = "profil") {
  if (tab === "sites") tab = "autorisations";
  if (!TABS.some(([t]) => t === tab)) tab = "profil";
  const sites = tab === "autorisations" ? await api("/api/sites") : [];
  const tr = tab === "suivi" ? await api("/api/tracker/script") : null;
  const docs = tab === "documents" ? await api("/api/documents") : [];
  const sess = tab === "donnees" ? await api("/api/auth/sessions") : [];
  const p = S.me.profile;
  const save = (label = "Enregistrer") => `<p class="form-error" role="alert"></p><div><button class="btn">${label}</button></div>`;
  const bodies = {
    profil: () => `<form id="f" class="panel panel-pad stack-l" novalidate><h2>Coordonnées</h2>${identityFields(p)}${save()}</form>
      <section class="section"><div class="section-head"><h2>CV de référence</h2></div><p class="muted">${p.has_cv ? "Ton CV est enregistré. Chaque CV adapté est construit à partir de lui." : "Aucun CV pour l'instant."}</p>${cvDrop(p.has_cv)}</section>
      <section class="section"><div class="section-head"><h2>Lettre de référence</h2></div><p class="muted">Colle une lettre dont tu es satisfait : chaque nouvelle lettre en reprendra le ton et la structure.</p>
        <form id="lt" class="stack"><label class="sr-only" for="lt-t">Lettre de référence</label><textarea id="lt-t" name="letter_template">${esc(p.letter_template)}</textarea>${save()}</form></section>`,
    recherche: () => `<form id="f" class="panel panel-pad stack-l" novalidate>${prefsFields(S.me.preferences)}${save()}</form>
      <section class="section"><div class="section-head"><h2>Refaire l'analyse</h2></div><div class="panel panel-pad stack">
        <p class="muted">Fait réexaminer par Claude les offres déjà notées, avec tes critères actuels. Les offres devenues des candidatures gardent leur note et ne sont pas touchées. Rien n'est supprimé.</p>
        <div><button class="btn secondary" type="button" id="reanalyse">${icon("search")}Refaire l'analyse des offres</button></div></div></section>
      <section class="section"><div class="section-head"><h2>Repartir de zéro</h2></div><div class="panel panel-pad stack">
        <p class="muted">Efface les offres trouvées et les candidatures pas encore envoyées, puis relance une recherche avec tes critères actuels. Ton profil, ton CV, tes réponses mémorisées, tes règles de sites et les candidatures déjà envoyées sont conservés.</p>
        <div><button class="btn secondary" type="button" id="reset">${icon("search")}Repartir de zéro</button></div></div></section>`,
    autorisations: () => `<form id="f" class="stack-l" novalidate>${consentFields()}${save("Enregistrer mes autorisations")}</form>
      <section class="section"><div class="section-head"><h2>Pilote</h2></div>${pilot()}</section>
      <section class="section"><div class="section-head"><h2>Sites</h2></div><p class="muted">Ce que CandiPilot peut faire sur chaque site. Les sites absents de cette liste, comme les pages carrières d'entreprises, sont en envoi automatique.</p>
        <details class="panel rules" style="overflow:hidden"><summary class="panel-pad spread"><span><b>Règles par site</b><br><span class="caption">${sites.filter((s) => s.level === "auto").length} en envoi automatique, ${sites.filter((s) => s.level === "prefill").length} remplis puis envoyés par toi, ${sites.filter((s) => s.level === "forbidden").length} interdits</span></span><span class="btn text">Afficher</span></summary><table class="table"><thead><tr><th scope="col">Site</th><th scope="col">Règle</th><th scope="col"><span class="sr-only">Action</span></th></tr></thead><tbody>
          ${sites.map((s, i) => `<tr><td>${esc(s.domain)}</td><td><label class="sr-only" for="site-${i}">Règle pour ${esc(s.domain)}</label><select id="site-${i}" data-site="${esc(s.domain)}">
            ${SITE_LEVELS.map(([v, l]) => `<option value="${v}" ${s.level === v ? "selected" : ""}>${l}</option>`).join("")}</select></td>
            <td>${s.custom ? `<button type="button" class="btn text" data-site-reset="${esc(s.domain)}" aria-label="${s.default ? "Rétablir le réglage par défaut" : "Retirer ta règle"} pour ${esc(s.domain)}">${s.default ? "Rétablir" : "Retirer"}</button>` : ""}</td></tr>`).join("")}</tbody></table></details>
        <form id="site-add" class="row" novalidate><div style="flex:1;min-width:220px"><label class="sr-only" for="site-new">Nouveau site</label><input id="site-new" type="text" name="domain" placeholder="Ajouter un site, ex. jobs.exemple.fr"></div>
          <button class="btn secondary">Ne jamais y postuler</button></form></section>`,
    reponses: () => `<form id="f" class="panel panel-pad stack-l" novalidate><p class="muted">Les réponses données aux questions des formulaires. CandiPilot les réutilise dès qu'une même question revient, au lieu de te la reposer.</p>
      <div id="qa">${Object.entries(p.answers).map(([q, a], i) => qaRow(q, a, i)).join("") || `<p class="caption" id="qa-empty">Aucune réponse mémorisée pour l'instant.</p>`}</div>
      <div><button type="button" class="btn secondary" id="qa-add">Ajouter une réponse</button></div>${save()}</form>`,
    extension: () => `<div class="panel panel-pad">${extensionBlock()}</div>${autoUpdateBlock()}`,
    suivi: () => `<section class="panel panel-pad stack"><h2>Ta Google Sheet de suivi</h2>
        <p class="muted">Après chaque envoi confirmé, CandiPilot passe le statut de l'offre à « Postulé le … » dans ta feuille, ou ajoute une ligne si l'offre n'y est pas (colonnes A à J : date d'ajout, catégorie, entreprise, intitulé, lieu, début, date limite, lien, pourquoi, statut).</p>
        <p class="status ${tr.url ? "ok" : "you"}" style="align-self:start">${tr.url ? "Feuille connectée" : "Pas encore connectée"}</p></section>
      <section class="panel panel-pad stack"><h2>Connecter la feuille (une seule fois)</h2>
        <ol class="stack" style="padding-left:20px"><li>Ouvre ta Google Sheet, puis <b>Extensions › Apps Script</b>.</li>
          <li>Remplace le contenu par le script ci-dessous, puis enregistre.</li>
          <li><b>Déployer › Nouveau déploiement</b>, type <b>Application web</b>, exécuter en tant que <b>Moi</b>, accès <b>Tout le monde</b>. Autorise l'accès.</li>
          <li>Copie l'adresse de l'application web et colle-la ici.</li></ol>
        <div class="row"><button class="btn secondary" type="button" id="copy-script">${icon("file")}Copier le script</button></div>
        <details><summary>Voir le script</summary><pre style="white-space:pre-wrap;font-size:12px;max-height:260px;overflow:auto">${esc(tr.script)}</pre></details>
        <form id="trk" class="stack" novalidate><label for="trk-url">Adresse de l'application web</label>
          <input id="trk-url" name="url" type="url" value="${esc(tr.url || "")}" placeholder="https://script.google.com/macros/s/…/exec">
          <p class="form-error" role="alert"></p><div class="row"><button class="btn">Enregistrer</button></div></form></section>`,
    documents: () => `<section class="panel panel-pad stack"><h2>Tes documents</h2><p class="muted">Ton CV de référence, les CV adaptés et les lettres préparées pour chaque candidature, ainsi que les captures de confirmation d'envoi.</p>
      ${docs.length ? `<ul class="doc-list">${docs.map(docRow).join("")}</ul>` : `<p class="caption">Aucun document pour l'instant. Commence par <a href="#/reglages/profil">ajouter ton CV</a>.</p>`}</section>`,
    cle: () => claudeKeyBody(),
    donnees: () => `<section class="section"><div class="section-head"><h2>Adresse de connexion</h2></div>
        <form id="f-email" class="panel panel-pad stack" novalidate><p class="muted">Tu te connectes avec <b>${esc(S.me.email)}</b>. Les alertes et les liens de mot de passe arrivent à cette adresse.</p>
          ${S.me.mail_enabled ? (S.me.email_verified ? `<p class="status sent" style="align-self:start">Adresse confirmée</p>`
            : `<div class="row"><span class="status you">Adresse à confirmer</span><button class="btn text" type="button" data-resend-verify>Renvoyer le lien de confirmation</button></div>`) : ""}
          <div class="grid-2"><div class="field"><label class="label" for="ce-email">Nouvelle adresse</label><input id="ce-email" name="email" type="email" autocomplete="email" required aria-describedby="ce-email-err"><span class="err" id="ce-email-err"></span></div>
            ${pwField({ id: "ce-pw", label: "Mot de passe actuel" })}</div>
          <p class="form-error" role="alert"></p><div><button class="btn secondary">Changer d'adresse</button></div></form></section>
      <section class="section"><div class="section-head"><h2>Mot de passe</h2></div>
        <form id="f-pw" class="panel panel-pad stack" novalidate>
          <div class="grid-2">${pwField({ id: "cp-cur", name: "current", label: "Mot de passe actuel" })}${pwField({ id: "cp-new", name: "new", label: "Nouveau mot de passe", auto: "new-password", hint: "8 caractères au moins." })}</div>
          <p class="form-error" role="alert"></p><div class="row"><button class="btn secondary">Changer le mot de passe</button><span class="caption">Les autres navigateurs seront déconnectés.</span></div></form></section>
      <section class="section"><div class="section-head"><h2>Appareils connectés</h2></div>
        <div class="panel"><ul class="sess-list">${sess.map(sessRow).join("")}</ul>
          ${sess.filter((x) => x.kind === "web" && !x.current).length || sess.filter((x) => x.kind === "extension").length > 1 ? `<div class="panel-pad row" style="border-top:1px solid var(--line)">
            ${sess.filter((x) => x.kind === "web" && !x.current).length ? `<button class="btn text" type="button" id="sess-others">Déconnecter tous les autres navigateurs</button>` : ""}
            ${sess.filter((x) => x.kind === "extension").length > 1 ? `<button class="btn text" type="button" id="sess-ext-idle">Retirer les anciennes connexions de l'extension</button>` : ""}</div>` : ""}</div></section>
      <section class="section"><div class="section-head"><h2>Tes données</h2></div><div class="panel panel-pad stack"><ul class="facts-list"><ul class="facts-list">
        <li>${icon("user")}<p><b>Ton profil</b><span>Coordonnées, e-mail de candidature, critères et réponses mémorisées.</span></p></li>
        <li>${icon("file")}<p><b>Tes documents</b><span>Ton CV de référence, les CV adaptés et les lettres préparées.</span></p></li>
        <li>${icon("list")}<p><b>Tes candidatures</b><span>Les offres analysées, les décisions prises, les preuves d'envoi et l'historique.</span></p></li>
        <li class="no">${icon("x")}<p><b>Jamais tes mots de passe des sites d'emploi</b><span>Tu les saisis toi-même sur chaque site.</span></p></li></ul>
        <div class="row"><a class="btn secondary" href="/api/me/export" download>${icon("download")}Télécharger mes données</a><span class="caption">Un fichier JSON avec ton profil, tes offres, tes candidatures et leur historique.</span></div></div></section>
      <section class="section"><div class="section-head"><h2>Documents légaux</h2></div><div class="panel panel-pad"><p class="legal-inline">${legalLinks(" ")}</p></div></section>
      <section class="section"><div class="section-head"><h2>Session</h2></div><div class="panel panel-pad spread"><p>Connecté avec <b>${esc(S.me.email)}</b></p><button class="btn secondary" type="button" data-logout>${icon("logout")}Se déconnecter</button></div></section>
      <section class="section"><div class="section-head"><h2>Supprimer mon compte</h2></div><div class="panel panel-pad stack"><p class="muted">Efface définitivement ton profil, tes documents, tes offres et l'historique de tes candidatures.</p>
        <div><button class="btn danger" type="button" id="delete">Supprimer mon compte</button></div></div></section>`,
  };
  $app.innerHTML = shell("reglages", `<header class="page-head greet"><img class="greet-photo" src="/assets/img/reglages-instruments.webp" style="object-position:75% 40%" width="800" height="452" alt="" decoding="async"><div><h1>Réglages</h1><p>Ton profil, ta recherche, ce que CandiPilot peut faire en ton nom, et ton compte.</p></div></header>
    <div class="settings"><nav class="settings-nav" aria-label="Sections des réglages">${TABS.map(([t, l]) => `<a href="#/reglages/${t}" ${t === tab ? 'aria-current="page"' : ""}>${icon(TAB_META[t][0], "ico-s")}<span>${l}</span></a>`).join("")}</nav>
    <div class="stack-l" style="min-width:0"><header class="set-head"><span class="tile" aria-hidden="true">${icon(TAB_META[tab][0])}</span><div><h2>${TABS.find(([t]) => t === tab)[1]}</h2><p>${TAB_META[tab][1]}</p></div></header>${bodies[tab]()}</div></div>`);
  bindShell(); bindPilot(); bindActions();
  const nav = $app.querySelector(".settings-nav"), curTab = nav?.querySelector("[aria-current=page]");
  if (nav && curTab && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = Math.max(0, curTab.offsetLeft - 12);   // mobile : l'onglet ouvert visible

  const f = document.getElementById("f");
  if (f) { bindTags(f); bindIdeas(f); }
  const saved = async (form, fn) => {
    fieldError(form, "");
    await busy(form.querySelector("button:not([type=button])"), async () => {
      try { if ((await fn()) === false) return; S.me = await api("/api/me"); toast("Modifications enregistrées."); }
      catch (x) { fieldError(form, x.message); }
    });
  };
  f?.addEventListener("submit", (e) => {
    e.preventDefault();
    saved(f, async () => {
      if (tab === "profil") { const body = readIdentity(f); if (!checkIdentity(f, body)) return false; await api("/api/profile", { method: "PUT", body }); }
      if (tab === "recherche") {
        const body = readPrefs(f);
        if (!body.jobs.length) { fieldError(f, "Garde au moins un métier.", "[data-tags=jobs] input"); return false; }
        await api("/api/preferences", { method: "PUT", body });
      }
      if (tab === "autorisations") return saveConsent(f);
      if (tab === "reponses") {
        const answers = {};
        f.querySelectorAll(".qa").forEach((r) => { const [q, a] = r.querySelectorAll("input"); if (q.value.trim() && a.value.trim()) answers[q.value.trim()] = a.value.trim(); });
        await api("/api/profile", { method: "PUT", body: { answers } });
      }
    });
  });
  $app.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy); toast("Commande copiée."); } catch { toast("Copie impossible : sélectionne la commande à la main.", "error"); }
  }));
  document.getElementById("copy-script")?.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(tr.script); toast("Script copié."); } catch { toast("Copie impossible : ouvre « Voir le script ».", "error"); }
  });
  const trk = document.getElementById("trk");
  trk?.addEventListener("submit", (e) => { e.preventDefault(); saved(trk, async () => { await api("/api/tracker", { method: "PUT", body: { url: trk.url.value.trim() } }); viewSettings("suivi"); }); });
  const lt = document.getElementById("lt");
  lt?.addEventListener("submit", (e) => { e.preventDefault(); saved(lt, () => api("/api/profile", { method: "PUT", body: { letter_template: lt.letter_template.value } })); });
  if (tab === "profil") bindCv(() => { toast("CV remplacé."); viewSettings("profil"); });
  bindShowPw();
  const fe = document.getElementById("f-email");
  fe?.addEventListener("submit", (e) => {
    e.preventDefault(); fieldError(fe, "");
    const email = fe.email.value.trim();
    if (!checkFields([[fe.email, !validEmail(email) ? "Saisis une adresse e-mail valide." : email.toLowerCase() === S.me.email ? "C'est déjà ton adresse de connexion." : ""], [fe.password, fe.password.value ? "" : "Saisis ton mot de passe actuel."]])) return;
    busy(fe.querySelector("button:not([type=button])"), async () => {
      try {
        const r = await api("/api/auth/email", { method: "POST", body: { email, password: fe.password.value } });
        S.me = await api("/api/me");
        toast(r.verification_sent ? `Adresse modifiée. Confirme-la avec le lien envoyé à ${email}.` : "Adresse de connexion modifiée.");
        viewSettings("donnees");
      }
      catch (x) { fieldError(fe, x.message); }
    });
  });
  const fp = document.getElementById("f-pw");
  fp?.addEventListener("submit", (e) => {
    e.preventDefault(); fieldError(fp, "");
    if (!checkFields([[fp.current, fp.current.value ? "" : "Saisis ton mot de passe actuel."], [fp.new, pwMsg(fp.new.value) || (fp.new.value === fp.current.value ? "Choisis un mot de passe différent de l'actuel." : "")]])) return;
    busy(fp.querySelector("button:not([type=button])"), async () => {
      try {
        const r = await api("/api/auth/password", { method: "POST", body: { current: fp.current.value, new: fp.new.value } });
        toast(r.signed_out ? `Mot de passe changé. ${plural(r.signed_out, "autre navigateur déconnecté", "autres navigateurs déconnectés")}.` : "Mot de passe changé.");
        viewSettings("donnees");
      } catch (x) { fieldError(fp, x.message); }
    });
  });
  $app.querySelectorAll("[data-sess]").forEach((b) => b.addEventListener("click", async () => {
    const ext = b.dataset.sessKind === "extension";
    if (!(await confirmDialog(ext ? { title: "Déconnecter l'extension ?", body: "Elle arrête de postuler jusqu'à ce que tu la relies de nouveau depuis Réglages, Extension.", confirm: "Déconnecter l'extension", danger: true }
      : { title: "Déconnecter ce navigateur ?", body: "Il faudra s'y reconnecter avec ton e-mail et ton mot de passe.", confirm: "Déconnecter" }))) return;
    busy(b, async () => {
      try { await api(`/api/auth/sessions/${b.dataset.sess}`, { method: "DELETE" }); toast(ext ? "Extension déconnectée." : "Navigateur déconnecté."); if (ext) S.me = await api("/api/me"); viewSettings("donnees"); }
      catch (x) { toast(x.message, "error"); }
    });
  }));
  document.getElementById("sess-ext-idle")?.addEventListener("click", (e) => busy(e.currentTarget, async () => {
    try { const r = await api("/api/auth/sessions/idle-extensions", { method: "POST" }); toast(r.removed ? `${plural(r.removed, "ancienne connexion retirée", "anciennes connexions retirées")}.` : "Aucune connexion inactive depuis plus d'une heure."); viewSettings("donnees"); }
    catch (x) { toast(x.message, "error"); }
  }));
  document.getElementById("sess-others")?.addEventListener("click", (e) => busy(e.currentTarget, async () => {
    try { const r = await api("/api/auth/sessions/others", { method: "POST" }); toast(r.signed_out ? `${plural(r.signed_out, "navigateur déconnecté", "navigateurs déconnectés")}.` : "Aucun autre navigateur connecté."); viewSettings("donnees"); }
    catch (x) { toast(x.message, "error"); }
  }));
  $app.querySelectorAll("[data-site-reset]").forEach((b) => b.addEventListener("click", () => busy(b, async () => {
    try { await api(`/api/sites/${encodeURIComponent(b.dataset.siteReset)}`, { method: "DELETE" }); toast("Règle retirée."); viewSettings("autorisations"); }
    catch (x) { toast(x.message, "error"); }
  })));
  document.getElementById("qa-add")?.addEventListener("click", () => {
    document.getElementById("qa-empty")?.remove();
    const box = document.getElementById("qa"); box.insertAdjacentHTML("beforeend", qaRow("", "", Date.now())); bindSmart(box); box.lastElementChild.querySelector("input").focus();
  });
  document.getElementById("qa")?.addEventListener("click", (e) => { const b = e.target.closest("[data-rm]"); if (b) b.closest(".qa").remove(); });
  $app.querySelectorAll("[data-site]").forEach((sel) => sel.addEventListener("change", async () => {
    try { await api("/api/sites", { method: "PUT", body: { domain: sel.dataset.site, level: sel.value } }); toast(`Règle enregistrée pour ${sel.dataset.site}.`); }
    catch (x) { toast(x.message, "error"); }
  }));
  document.getElementById("site-add")?.addEventListener("submit", (e) => {
    e.preventDefault(); const form = e.target, dom = form.domain.value.trim();
    if (!dom) { form.domain.focus(); return; }
    busy(form.querySelector("button"), async () => {
      try { await api("/api/sites", { method: "PUT", body: { domain: dom, level: "forbidden" } }); toast(`CandiPilot ne postulera plus sur ${dom}.`); viewSettings("autorisations"); }
      catch (x) { toast(x.message, "error"); }
    });
  });
  document.getElementById("reset")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    if (!(await confirmDialog({ title: "Repartir de zéro ?", body: "Les offres trouvées et les candidatures non envoyées seront effacées, puis une nouvelle recherche démarrera avec tes critères enregistrés. Enregistre d'abord tes critères si tu viens de les modifier.", confirm: "Effacer et relancer", danger: true }))) return;
    busy(btn, async () => {
      try { const r = await api("/api/reset", { method: "POST" }); S.fresh = "";
        toast(`${r.offers} offres et ${r.applications} candidatures effacées. Nouvelle recherche lancée.`); go("offres"); }
      catch (x) { toast(x.message, "error"); }
    });
  });
  const ck = document.getElementById("ck");
  ck?.addEventListener("submit", (e) => {
    e.preventDefault();
    const input = ck.querySelector("#ck-key"), key = input.value.trim();
    if (!key) return fieldError(ck, "Colle ta clé Claude.");
    saved(ck, async () => { await api("/api/claude-key", { method: "PUT", body: { key } }); input.value = ""; setTimeout(() => viewSettings("cle"), 0); });
  });
  document.getElementById("ck-del")?.addEventListener("click", async (e) => {
    if (!confirm("Supprimer ta clé Claude de CandiPilot ?")) return;
    await busy(e.currentTarget, async () => { await api("/api/claude-key", { method: "DELETE" }); S.me = await api("/api/me"); toast("Clé supprimée."); viewSettings("cle"); });
  });
  document.getElementById("reanalyse")?.addEventListener("click", async (e) => {
    await busy(e.currentTarget, async () => {
      const r = await api("/api/offers/reanalyse", { method: "POST" });
      toast(r.queued ? `${r.queued} offre(s) renvoyée(s) à l'analyse.` : "Aucune offre à réanalyser.");
    });
  });
  document.getElementById("delete")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    if (!(await confirmDialog({ title: "Supprimer ton compte ?", body: "Ton profil, tes documents, tes offres et l'historique de tes candidatures seront effacés. Cette action est définitive.", confirm: "Supprimer définitivement", danger: true }))) return;
    busy(btn, async () => { await api("/api/me", { method: "DELETE" }); S.me = null; location.href = "/"; });
  });
}

// ================================================================ routage
const landing = document.getElementById("landing");
function showApp(on) {
  if (on && landing?.isConnected) landing.remove();          // une seule zone principale dans la page
  $app.hidden = !on;
}
const BASE_TITLE = document.title;
async function render() {
  const hash = location.hash;
  document.title = BASE_TITLE;
  if (!hash.startsWith("#/")) {                                // accueil public et ancres de la page
    if (!landing.isConnected) location.reload();
    return;
  }
  let [route, arg] = hash.slice(2).split("/");
  if (route === "a-faire") route = "accueil";                  // ancienne adresse (liens des e-mails déjà envoyés)
  showApp(true);
  if (route === "connexion" || route === "inscription") return viewAuth(route);
  if (route === "mot-de-passe-oublie") return viewForgot();
  if (route === "mot-de-passe") return viewReset(arg);
  if (route === "verifier") return viewVerify(arg);
  if (LEGAL_PAGES.some(([k]) => k === route)) return viewLegal(route);
  if (!S.me) {
    $app.innerHTML = skeleton();
    try { await load(); S.fresh = hash; } catch { return; }
  }
  if (route === "demarrer" || (!onboarded() && route !== "reglages")) return viewStart();
  window.scrollTo(0, 0);
  if (route === "candidatures" && arg) return viewApp(arg);
  if ((route === "accueil" || route === "candidatures" || !route) && S.fresh !== hash) {
    S.fresh = hash; try { await load(); } catch { /* garde l'affichage précédent */ }
  }
  if (route === "candidatures") return viewApps();
  if (route === "offres") return viewOffers();
  if (route === "reglages") return viewSettings(arg);
  return viewHome();
}
window.addEventListener("hashchange", () => { S.fresh = null; render().catch((x) => toast(x.message, "error")); });
// L'état affiché suit l'état réel : rafraîchi toutes les 45 s sur l'accueil et les listes, sauf pendant une saisie.
setInterval(async () => {
  if (document.hidden || !S.me || !/^#\/(accueil|candidatures|offres)?$/.test(location.hash)) return;
  if (document.activeElement && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
  if (document.querySelector("details.offer[open], [role=menu]:not([hidden])")) return;
  try { await load(); S.fresh = location.hash; render(); } catch { /* hors ligne */ }
}, 45000);
document.addEventListener("visibilitychange", async () => {
  if (document.hidden || !S.me || !/^#\/(accueil|candidatures)?$/.test(location.hash)) return;
  try { await load(); render(); } catch { /* hors ligne : l'affichage reste en place */ }
});

(async () => {
  document.getElementById("site-actions")?.insertAdjacentHTML("afterbegin", langToggle("btn text"));
  await i18nStart();
  if (location.hash.startsWith("#/")) return render().catch((x) => toast(x.message, "error"));
  // Accueil public : si une session existe, le bouton principal mène à l'espace personnel.
  try {
    const s = await (await fetch("/api/auth/session", { credentials: "same-origin" })).json();
    if (s.authenticated) document.getElementById("site-actions").innerHTML = `${langToggle("btn text")}<a class="btn" href="#/accueil">Mon espace</a>`;
  } catch { /* la page reste utilisable sans réseau */ }
})();
