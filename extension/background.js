// CandiPilot : les « mains ». Lit les fiches d'offre que les sites refusent aux serveurs, et pour chaque
// candidature : ouvre l'offre, envoie la page à l'API (Claude décide),
// exécute les actions, s'arrête et prévient quand l'utilisateur doit intervenir. Aucune décision prise ici.
const STEP_PAUSE_MS = 1500, WATCH_EVERY_MS = 4000, WATCH_MAX_MS = 30 * 60 * 1000;
let busy = false;

async function cfg() { return chrome.storage.local.get({ api: 'http://127.0.0.1:8000', token: '', paused: false }); }

async function api(path, body) {
  const { api, token } = await cfg();
  const r = await fetch(api.replace(/\/$/, '') + path, {
    method: body ? 'POST' : 'GET',
    headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`${path} : ${r.status}`);
  return path.startsWith('/api/agent/file/') ? r : r.json();
}

async function loadFiles(files) {
  const out = {};
  for (const [kind, id] of Object.entries(files || {})) {
    const r = await api('/api/agent/file/' + id);
    const buf = new Uint8Array(await r.arrayBuffer());
    let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
    out[kind] = { b64: btoa(bin), name: r.headers.get('X-Filename') || kind + '.pdf', mime: r.headers.get('Content-Type') || 'application/pdf' };
  }
  return out;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitLoaded(tabId, timeout = 30000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const tab = await chrome.tabs.get(tabId).catch(() => null);
    if (!tab) throw new Error('onglet fermé');
    if (tab.status === 'complete' && tab.url && !tab.url.startsWith('about:')) { await sleep(1200); return; }   // laisse le temps aux scripts de la page
    await sleep(400);
  }
}

async function inPage(tabId, fn, args = []) {
  await chrome.scripting.executeScript({ target: { tabId }, files: ['content.js'] });
  const [res] = await chrome.scripting.executeScript({ target: { tabId }, func: fn, args });
  return res?.result;
}
const VERSION = chrome.runtime.getManifest().version;
const snap = async (tabId) => ({ ...(await inPage(tabId, () => window.__candipilot.snapshot())), capabilities: ['screenshot'] });

// Les candidatures s'ouvrent dans une fenêtre CandiPilot dédiée, à côté de ton travail : on y voit ce que fait
// le pilote, et l'onglet y est actif, ce qui permet une capture d'écran quand Claude doit regarder la page.
async function workWindow(url) {
  const { cpWindow } = await chrome.storage.session.get('cpWindow');
  if (cpWindow && await chrome.windows.get(cpWindow).catch(() => null)) return { windowId: cpWindow };
  const w = await chrome.windows.create({ url, focused: false, state: 'normal', width: 1280, height: 900 });
  await chrome.storage.session.set({ cpWindow: w.id });
  return { windowId: w.id, tab: w.tabs[0] };
}
async function openWork(url) {
  const { windowId, tab } = await workWindow(url);
  if (tab) return tab;
  const t = await chrome.tabs.create({ windowId, url, active: true });
  // Un seul onglet de travail à la fois dans la fenêtre CandiPilot : les anciens sont refermés.
  for (const old of await chrome.tabs.query({ windowId })) if (old.id !== t.id) chrome.tabs.remove(old.id).catch(() => {});
  return t;
}

// Capture de l'onglet (réduite à 1280 px de large) pour que Claude voie la page quand la liste d'éléments ne suffit pas.
async function screenshot(tabId) {
  const tab = await chrome.tabs.update(tabId, { active: true });
  await sleep(400);
  const url = await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'jpeg', quality: 70 }).catch(() => null);
  if (!url) return null;
  const bmp = await createImageBitmap(await (await fetch(url)).blob());
  const w = Math.min(1280, bmp.width), h = Math.round(bmp.height * (w / bmp.width));
  const c = new OffscreenCanvas(w, h); c.getContext('2d').drawImage(bmp, 0, 0, w, h);
  const buf = new Uint8Array(await (await c.convertToBlob({ type: 'image/jpeg', quality: 0.7 })).arrayBuffer());
  let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return { image: 'data:image/jpeg;base64,' + btoa(bin), width: w };
}

function notifyUser(id, title, message, withResume) {
  chrome.notifications.create('cp-' + id, {
    type: 'basic', iconUrl: 'icon.png', title, message, priority: 2,
    buttons: withResume ? [{ title: 'Reprendre' }] : [],
  });
}

chrome.notifications.onButtonClicked.addListener(async (nid) => {
  const id = Number(nid.replace('cp-', ''));
  await api('/api/agent/resume', { application_id: id }).catch(() => {});
  tick();
});

async function proof(tabId, appId) {
  const tab = await chrome.tabs.get(tabId);
  await chrome.tabs.update(tabId, { active: true });
  await sleep(500);
  const image = await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'png' }).catch(() => null);
  if (image) await api('/api/agent/proof', { application_id: appId, image }).catch(() => {});
}

async function watchConfirmation(tabId, appId) {
  const t0 = Date.now();
  while (Date.now() - t0 < WATCH_MAX_MS) {
    await sleep(WATCH_EVERY_MS);
    const s = await snap(tabId).catch(() => null);
    if (!s) return;                                         // onglet fermé
    const r = await api('/api/agent/watch', { application_id: appId, snapshot: s }).catch(() => null);
    if (r && r.status === 'submitted') { if (r.capture_proof) await proof(tabId, appId); return; }
    if (r && r.stop) return;
  }
}

// L'utilisateur saisit son mot de passe (ou passe la vérification) : dès que l'obstacle disparaît, on reprend ici.
async function waitObstacleGone(tabId, appId) {
  const t0 = Date.now();
  while (Date.now() - t0 < WATCH_MAX_MS) {
    await sleep(3000);
    const tab = await chrome.tabs.get(tabId).catch(() => null);
    if (!tab) return null;
    if (tab.status !== 'complete') continue;
    const s = await snap(tabId).catch(() => null);
    if (!s || s.signals.password || s.signals.captcha) continue;
    const r = await api('/api/agent/resume', { application_id: appId, in_place: true }).catch(() => null);
    return r && r.job;
  }
  return null;
}

async function drive(tab, job, files) {   // `tab` peut changer : suite ouverte dans un nouvel onglet
  for (let i = 0; i < 40; i++) {
    await waitLoaded(tab.id);
    const s = await snap(tab.id);
    let r = await api('/api/agent/step', { application_id: job.application_id, snapshot: s });
    if (r.need_screenshot) {
      const shot = await screenshot(tab.id);
      const s2 = shot ? { ...s, screenshot: shot.image, screenshot_w: shot.width } : { ...s, capabilities: [] };
      r = await api('/api/agent/step', { application_id: job.application_id, snapshot: s2 });
    }
    if (r.switch === 'screen') return driveScreen(tab, job, files);   // page trop difficile en mode texte : vraie souris, vrai clavier
    if (r.actions?.length) {
      const before = Date.now();
      await inPage(tab.id, (a, f) => window.__candipilot.run(a, f), [r.actions, files]).catch((e) => {
        if (!/Frame with ID|navigat|closed|No tab/i.test(String(e))) throw e;   // la page a changé pendant l'action : normal
      });
      // Le site a ouvert la suite dans un nouvel onglet (window.open, « Postuler » externe) : on continue dans celui-ci.
      await sleep(1500);
      const [child] = (await chrome.tabs.query({})).filter((t) => t.openerTabId === tab.id && t.id !== tab.id);
      if (child && Date.now() - before < 60000) {
        await chrome.tabs.remove(tab.id).catch(() => {});
        tab = child;
        await chrome.tabs.update(tab.id, { active: true }).catch(() => {});
      }
    }
    if (r.highlight) await inPage(tab.id, (id) => window.__candipilot.highlight(id), [r.highlight]);
    if (!r.stop) { await sleep(STEP_PAUSE_MS); continue; }
    return finish(tab, job, files, r);
  }
}

// Fin d'une tentative (commune aux deux modes) : preuve, intervention, formulaire rempli à envoyer, fermeture.
async function finish(tab, job, files, r) {
  await detach(tab.id);
  if (r.status === 'submitted') {
    if (r.capture_proof) await proof(tab.id, job.application_id);
    await chrome.tabs.remove(tab.id).catch(() => {});
  } else if (r.status === 'needs_user') {
    if (!r.keep_tab) { await chrome.tabs.remove(tab.id).catch(() => {}); notifyUser(job.application_id, `Question : ${job.company}`, r.message, false); return; }
    await chrome.tabs.update(tab.id, { active: true });
    chrome.windows.update(tab.windowId, { focused: true }).catch(() => {});
    notifyUser(job.application_id, `Action requise : ${job.company}`, r.message, true);
    const again = await waitObstacleGone(tab.id, job.application_id);
    if (again) return (again.mode === 'screen' ? driveScreen : drive)(tab, again, files);
  } else if (r.status === 'prefilled') {
    await chrome.tabs.update(tab.id, { active: true });
    chrome.windows.update(tab.windowId, { focused: true }).catch(() => {});
    notifyUser(job.application_id, `À toi de cliquer : ${job.company}`, r.message, false);
    watchConfirmation(tab.id, job.application_id);
  } else if (!r.keep_tab) await chrome.tabs.remove(tab.id).catch(() => {});
}

// ---------------------------------------------------------------- mode « écran » (3.0)
// Claude voit une capture de l'onglet et répond par des actions souris/clavier, exécutées comme de vrais
// évènements (protocole de débogage de Chrome, comme Claude in Chrome et Playwright). Chrome affiche alors
// « CandiPilot a commencé le débogage de ce navigateur » : c'est normal, et cela s'arrête à la fin du dépôt.
const attached = new Set();
async function attach(tabId) {
  if (!attached.has(tabId)) { await chrome.debugger.attach({ tabId }, '1.3'); attached.add(tabId); }
  await interceptChooser(tabId);
}
// Le sélecteur de fichiers de l'ordinateur ne doit jamais s'ouvrir : Chrome nous le signale à la place,
// et CandiPilot y dépose lui-même le CV (ou la lettre) enregistré sur la plateforme.
const choosers = new Map();
async function interceptChooser(tabId) {
  await cdp(tabId, 'Page.enable').catch(() => {});
  await cdp(tabId, 'Page.setInterceptFileChooserDialog', { enabled: true }).catch(() => {});
}
chrome.debugger.onEvent.addListener((src, method, params) => {
  if (method === 'Page.fileChooserOpened') choosers.set(src.tabId, params);
});
async function fillChooser(tabId, files) {
  const c = choosers.get(tabId); choosers.delete(tabId);
  if (!c?.backendNodeId) return null;
  const { object } = await cdp(tabId, 'DOM.resolveNode', { backendNodeId: c.backendNodeId });
  const label = (await cdp(tabId, 'Runtime.callFunctionOn', { objectId: object.objectId, returnByValue: true,
    functionDeclaration: `function () { const l = (this.labels && this.labels[0]) || this.closest('label, fieldset, section, div');
      return ((l && l.innerText) || this.name || this.id || '').slice(0, 200); }` })).result.value || '';
  const doc = /lettre|cover|motivation/i.test(label) && files.letter ? 'letter' : 'cv';
  const f = files[doc] || files.cv;
  if (!f) return { error: 'Aucun CV enregistré sur CandiPilot pour ce champ.' };
  await cdp(tabId, 'Runtime.callFunctionOn', { objectId: object.objectId, arguments: [{ value: f.b64 }, { value: f.name }, { value: f.mime }],
    functionDeclaration: `function (b64, name, mime) { const bin = Uint8Array.from(atob(b64), (ch) => ch.charCodeAt(0));
      const dt = new DataTransfer(); dt.items.add(new File([bin], name, { type: mime }));
      this.files = dt.files; this.dispatchEvent(new Event('input', { bubbles: true })); this.dispatchEvent(new Event('change', { bubbles: true })); }` });
  return { text: `Sélecteur de fichiers intercepté : ${doc === 'letter' ? 'lettre' : 'CV'} de CandiPilot joint (${f.name}).` };
}
async function detach(tabId) {
  if (!attached.has(tabId)) return;
  attached.delete(tabId);
  await chrome.debugger.detach({ tabId }).catch(() => {});
}
chrome.debugger.onDetach.addListener((src) => attached.delete(src.tabId));
const cdp = (tabId, method, params = {}) => chrome.debugger.sendCommand({ tabId }, method, params);

async function shrink(b64, mime) {          // capture réduite à 1280 px de large (coût, précision des clics)
  const bmp = await createImageBitmap(await (await fetch(`data:${mime};base64,${b64}`)).blob());
  const w = Math.min(1280, bmp.width), h = Math.round(bmp.height * (w / bmp.width));
  const c = new OffscreenCanvas(w, h); c.getContext('2d').drawImage(bmp, 0, 0, w, h);
  const buf = new Uint8Array(await (await c.convertToBlob({ type: 'image/jpeg', quality: 0.72 })).arrayBuffer());
  let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return { image: 'data:image/jpeg;base64,' + btoa(bin), width: w, height: h, bmp };
}
async function shot(tabId) {
  const { data } = await cdp(tabId, 'Page.captureScreenshot', { format: 'jpeg', quality: 80 });
  return shrink(data, 'image/jpeg');
}
async function zoomShot(tabId, region, k) {   // zoom : une zone de la capture, en pleine résolution
  const [x0, y0, x1, y1] = region.map((v) => v * k);
  const { data } = await cdp(tabId, 'Page.captureScreenshot', { format: 'jpeg', quality: 85,
    clip: { x: x0, y: y0, width: Math.max(1, x1 - x0), height: Math.max(1, y1 - y0), scale: 1 } });
  return 'data:image/jpeg;base64,' + data;
}

const KEYS = { return: ['Enter', 'Enter', 13, '\r'], enter: ['Enter', 'Enter', 13, '\r'], tab: ['Tab', 'Tab', 9], escape: ['Escape', 'Escape', 27],
  backspace: ['Backspace', 'Backspace', 8], delete: ['Delete', 'Delete', 46], space: [' ', 'Space', 32, ' '],
  up: ['ArrowUp', 'ArrowUp', 38], down: ['ArrowDown', 'ArrowDown', 40], left: ['ArrowLeft', 'ArrowLeft', 37], right: ['ArrowRight', 'ArrowRight', 39],
  page_down: ['PageDown', 'PageDown', 34], page_up: ['PageUp', 'PageUp', 33], home: ['Home', 'Home', 36], end: ['End', 'End', 35] };
const MODS = { alt: 1, ctrl: 2, control: 2, cmd: 4, meta: 4, super: 4, shift: 8 };
async function pressKey(tabId, spec) {
  const parts = spec.toLowerCase().split('+'), main = parts.pop();
  const modifiers = parts.reduce((m, p) => m | (MODS[p] || 0), 0);
  const [key, code, vk, text] = KEYS[main.replace('arrow', '')] ||
    (main.length === 1 ? [main, `Key${main.toUpperCase()}`, main.toUpperCase().charCodeAt(0), modifiers & 6 ? undefined : main] : [main, main, 0]);
  await cdp(tabId, 'Input.dispatchKeyEvent', { type: text ? 'keyDown' : 'rawKeyDown', key, code, windowsVirtualKeyCode: vk, modifiers, ...(text ? { text } : {}) });
  await cdp(tabId, 'Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode: vk, modifiers });
}
async function mouse(tabId, x, y, button = 'left', clickCount = 1) {
  await cdp(tabId, 'Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
  for (let i = 1; i <= clickCount; i++) {
    await cdp(tabId, 'Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button, clickCount: i });
    await cdp(tabId, 'Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button, clickCount: i });
  }
}

// Exécute une action de Claude. `k` convertit les pixels de la capture en pixels de la page.
async function act(tab, a, k, imgW, files, allowSubmit) {
  const i = a.input || {}, [cx, cy] = (i.coordinate || [0, 0]).map((v) => v * k);
  const CLICKS = { left_click: ['left', 1], double_click: ['left', 2], triple_click: ['left', 3], right_click: ['right', 1] };
  if (CLICKS[a.name]) {
    let hit = {};
    if (i.coordinate) {
      hit = await inPage(tab.id, (x, y, w) => window.__candipilot.hitAt(x, y, w), [i.coordinate[0], i.coordinate[1], imgW]).catch(() => ({}));
      if (hit.submit && !allowSubmit) return { blocked: 'submit', text: 'Envoi final non autorisé : laissé au candidat.' };
      await mouse(tab.id, cx, cy, ...CLICKS[a.name]);
    } else await mouse(tab.id, 0, 0, ...CLICKS[a.name]);
    await sleep(400);
    if (choosers.has(tab.id)) return (await fillChooser(tab.id, files)) || { text: 'OK' };
    return { text: hit.text ? `Cliqué : ${hit.text}` : 'OK', ...(hit.submit ? { submit_click: true } : {}) };
  }
  if (a.name === 'type') {
    if (await inPage(tab.id, () => window.__candipilot.passwordFocused()).catch(() => false))
      return { error: 'Champ mot de passe : la saisie est réservée au candidat.' };
    await cdp(tab.id, 'Input.insertText', { text: String(i.text || '') });
    return { text: 'OK' };
  }
  if (a.name === 'key') {
    for (let n = 0; n < Math.min(i.repeat || 1, 50); n++) await pressKey(tab.id, String(i.text || ''));
    await sleep(300);
    if (choosers.has(tab.id)) return (await fillChooser(tab.id, files)) || { text: 'OK' };   // Entrée sur un bouton « Importer »
    return { text: 'OK' };
  }
  if (a.name === 'scroll') {
    const d = 120 * Math.min(i.scroll_amount || 3, 15), dir = i.scroll_direction || 'down';
    const [x, y] = i.coordinate ? [cx, cy] : [400, 300];
    await cdp(tab.id, 'Input.dispatchMouseEvent', { type: 'mouseWheel', x, y,
      deltaX: dir === 'left' ? -d : dir === 'right' ? d : 0, deltaY: dir === 'up' ? -d : dir === 'down' ? d : 0 });
    return { text: 'OK' };
  }
  if (a.name === 'mouse_move') { await cdp(tab.id, 'Input.dispatchMouseEvent', { type: 'mouseMoved', x: cx, y: cy }); return { text: 'OK' }; }
  if (a.name === 'left_click_drag') {
    const [sx, sy] = (i.start_coordinate || [0, 0]).map((v) => v * k);
    await cdp(tab.id, 'Input.dispatchMouseEvent', { type: 'mousePressed', x: sx, y: sy, button: 'left', clickCount: 1 });
    await cdp(tab.id, 'Input.dispatchMouseEvent', { type: 'mouseMoved', x: cx, y: cy, button: 'left' });
    await cdp(tab.id, 'Input.dispatchMouseEvent', { type: 'mouseReleased', x: cx, y: cy, button: 'left', clickCount: 1 });
    return { text: 'OK' };
  }
  if (a.name === 'wait') { await sleep(Math.min(i.duration || 1, 10) * 1000); return { text: 'OK' }; }
  if (a.name === 'zoom' && i.region) return { image: await zoomShot(tab.id, i.region, k) };
  if (a.name === 'cursor_position') return { text: 'inconnue' };
  if (a.name === 'screenshot') return { text: 'Capture jointe ci-dessous.' };
  if (a.name === 'upload') {
    const f = files[i.document];
    if (!f) return { error: `Document « ${i.document} » indisponible.` };
    const name = await inPage(tab.id, (file, c, w) => window.__candipilot.uploadAt(file, c, w), [f, i.coordinate || null, imgW]);
    return { text: `Fichier joint : ${name}` };
  }
  return { error: `Action non prise en charge : ${a.name}` };
}

async function driveScreen(tab, job, files) {
  await attach(tab.id);
  let results = [];
  for (let turn = 0; turn < 45; turn++) {
    await waitLoaded(tab.id);
    await interceptChooser(tab.id);     // à chaque page : jamais le sélecteur de fichiers de l'ordinateur
    const s = await shot(tab.id);
    const vw = (await inPage(tab.id, () => innerWidth).catch(() => s.width)) || s.width;
    const k = vw / s.width;
    const info = await inPage(tab.id, (w) => window.__candipilot.pageInfo(w), [s.width]);
    const r = await api('/api/agent/screen', { application_id: job.application_id,
      page: { ...info, screenshot: s.image, width: s.width, height: s.height, results } });
    if (r.switch === 'text') { await detach(tab.id); return drive(tab, job, files); }   // vision indisponible côté serveur
    results = [];
    const before = Date.now();
    for (const a of r.actions || []) {
      let res;
      try { res = await act(tab, a, k, s.width, files, !!r.allow_submit); }
      catch (e) {
        if (/navigat|Frame|closed|No tab|detached/i.test(String(e))) res = { text: 'La page a changé.' };   // navigation : normal
        else res = { error: String(e.message || e).slice(0, 200) };
      }
      results.push({ id: a.id, ...res });
      if (res.error || res.blocked) break;
      await sleep(150 + Math.random() * 250);
    }
    // La suite s'est ouverte dans un nouvel onglet (window.open) : on la suit.
    await sleep(1200);
    const [child] = (await chrome.tabs.query({})).filter((t) => t.openerTabId === tab.id && t.id !== tab.id);
    if (child && Date.now() - before < 60000) {
      await detach(tab.id); await chrome.tabs.remove(tab.id).catch(() => {});
      tab = child; await chrome.tabs.update(tab.id, { active: true }).catch(() => {}); await attach(tab.id);
    }
    if (r.stop) {
      if (r.actions?.length) await sleep(800);
      return finish(tab, job, files, r);
    }
  }
  await detach(tab.id);
  throw new Error('trop d\'étapes');
}

// Fiche d'offre à lire (sites qui refusent les serveurs) : lue ici, dans le navigateur de l'utilisateur,
// puis envoyée à l'API pour analyse. Lecture simple d'abord ; si la page n'a pas son bloc JobPosting
// (contenu chargé par script), on l'ouvre dans un onglet en arrière-plan, puis on le ferme.
const LD_RX = /<script[^>]*application\/ld\+json[^>]*>([\s\S]*?)<\/script>/gi;

async function readOffer(job) {
  let ld = [];
  try {
    const r = await fetch(job.url, { credentials: 'include', headers: { Accept: 'text/html' } });
    if (r.ok) ld = [...(await r.text()).matchAll(LD_RX)].map((m) => m[1]);
  } catch (e) { /* on passe à l'onglet */ }
  if (!ld.some((b) => b.includes('JobPosting'))) {
    const tab = await chrome.tabs.create({ url: job.url, active: false });
    try {
      await waitLoaded(tab.id);
      const [res] = await chrome.scripting.executeScript({ target: { tabId: tab.id },
        func: () => [...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => s.textContent) });
      ld = res?.result || [];
    } finally { await chrome.tabs.remove(tab.id).catch(() => {}); }
  }
  await api('/api/agent/read', { offer_id: job.offer_id, ld });
}

async function runJob(job) {
  if (job.kind === 'read') return readOffer(job);
  const files = await loadFiles(job.files);
  const tab = await openWork(job.url);
  try { await (job.mode === 'screen' ? driveScreen : drive)(tab, job, files); }
  catch (e) {   // l'échec est dit au serveur : la candidature ne reste pas « en cours » indéfiniment
    console.warn('[CandiPilot]', e);
    await detach(tab.id);
    await api('/api/agent/abort', { application_id: job.application_id, error: String(e.message || e).slice(0, 300) }).catch(() => {});
  }
}

// Mise à jour automatique (installation locale) : le programme de mise à jour remplace les fichiers du dossier ;
// l'extension voit une version plus récente sur le disque et se recharge, entre deux candidatures seulement.
const newer = (a, b) => { const x = a.split('.').map(Number), y = b.split('.').map(Number);
  for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0); } return false; };
async function selfUpdate() {
  try {
    const disk = await (await fetch(chrome.runtime.getURL('manifest.json'), { cache: 'no-store' })).json();
    if (disk.version && newer(disk.version, VERSION)) { console.info('[CandiPilot] mise à jour', VERSION, '→', disk.version); chrome.runtime.reload(); return true; }
  } catch (e) { console.warn('[CandiPilot] vérification de version', e); }
  return false;
}

async function tick() {
  const { token, paused } = await cfg();
  if (busy) return;
  if (await selfUpdate()) return;
  if (!token || paused) return;
  busy = true;
  try {
    // Par passage : au plus 5 candidatures et 20 fiches lues, puis pause jusqu'au suivant.
    for (let applied = 0, read = 0; applied < 5 && read < 20;) {
      const { job } = await api(`/api/agent/next?reads=1&v=${VERSION}`);
      if (!job) break;
      try { await runJob(job); } catch (e) { console.warn('[CandiPilot]', e); }
      if (job.kind === 'read') { read++; await sleep(2500 + Math.random() * 3500); }
      else { applied++; await sleep(5000 + Math.random() * 10000); }
    }
  } catch (e) { console.warn('[CandiPilot]', e); }
  finally { busy = false; }
}

chrome.alarms.create('cp-tick', { periodInMinutes: 2 });
// Après une installation, une mise à jour (rechargement) ou le démarrage de Chrome : on reprend tout de suite.
chrome.runtime.onInstalled.addListener(() => { chrome.alarms.create('cp-tick', { periodInMinutes: 2 }); setTimeout(tick, 3000); });
chrome.runtime.onStartup.addListener(() => setTimeout(tick, 3000));
chrome.alarms.onAlarm.addListener((a) => a.name === 'cp-tick' && tick());
chrome.runtime.onMessage.addListener((m) => { if (m === 'tick') tick(); });
