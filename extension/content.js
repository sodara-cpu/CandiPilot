// CandiPilot : script injecté dans la page. AUCUNE logique de décision : il décrit la page et exécute les actions.
(() => {
  if (window.__candipilot) return;
  const SEL = 'input:not([type=hidden]), textarea, select, button, [role=button], a[href], input[type=submit], ' +
              '[role=combobox], [role=option], [role=checkbox], [role=radio], [role=switch], [role=tab], [role=menuitem], [contenteditable=true]';
  // Liens retenus : ceux qui font avancer une candidature (souvent des <a> stylés en boutons).
  const USEFUL_LINK = /postul|candidat|apply|application|commencer|continuer|continue|suivant|next|connexion|se connecter|sign ?in|log ?in|cr[ée]er (un|mon) compte|register|accept|j'accepte/i;

  // Parcourt aussi les « shadow DOM » ouverts (Workday, Phenom…).
  function deepAll(root, sel, out = []) {
    root.querySelectorAll(sel).forEach((e) => out.push(e));
    root.querySelectorAll('*').forEach((e) => e.shadowRoot && deepAll(e.shadowRoot, sel, out));
    return out;
  }
  const visible = (e) => {
    if (e.type === 'file') return true;                    // souvent masqué derrière un bouton stylé
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const clean = (t) => (t || '').replace(/\s+/g, ' ').trim().slice(0, 200);
  function labelOf(e) {
    if (e.getAttribute('aria-label')) return e.getAttribute('aria-label');
    const by = e.getAttribute('aria-labelledby');
    if (by) return by.split(' ').map((id) => document.getElementById(id)?.innerText || '').join(' ');
    if (e.id) { const l = e.getRootNode().querySelector(`label[for="${CSS.escape(e.id)}"]`); if (l) return l.innerText; }
    const wrap = e.closest('label'); if (wrap) return wrap.innerText;
    const field = e.closest('fieldset, [class*=field], [class*=question]');
    const lab = field && field.querySelector('label, legend, [class*=label]');
    return lab ? lab.innerText : (e.placeholder || e.name || '');
  }
  let counter = 0;
  function snapshot() {
    const elements = [];
    for (const e of deepAll(document, SEL)) {
      if (!visible(e) || e.disabled) continue;
      if (e.tagName === 'A' && e.getAttribute('role') !== 'button' && !USEFUL_LINK.test(clean(e.innerText || e.getAttribute('aria-label') || ''))) continue;
      if (!e.dataset.cpId) e.dataset.cpId = 'e' + (++counter);
      const tag = e.tagName.toLowerCase(), type = (e.getAttribute('type') || '').toLowerCase();
      const item = { id: e.dataset.cpId, tag, type, label: clean(labelOf(e)), name: e.name || '', placeholder: e.placeholder || '',
                     required: !!(e.required || e.getAttribute('aria-required') === 'true') };
      const role = e.getAttribute('role') || '';
      if (role) item.role = role;
      if (tag === 'button' || tag === 'a' || type === 'submit' || role) item.text = clean(e.innerText || e.value);
      if (role === 'checkbox' || role === 'radio' || role === 'switch') item.value = e.getAttribute('aria-checked') === 'true' ? 'checked' : '';
      if (tag === 'select') { item.options = [...e.options].map((o) => clean(o.text)); item.value = e.value ? clean(e.selectedOptions[0]?.text) : ''; }
      else if (type === 'checkbox' || type === 'radio') item.value = e.checked ? 'checked' : '';
      else if (type === 'password') item.value = e.value ? '***' : '';
      else if (type !== 'file') item.value = clean(e.value);
      elements.push(item);
    }
    const html = document.documentElement.innerHTML;
    // Un CAPTCHA ne bloque que s'il est affiché : les widgets « invisibles » (Lever, Greenhouse) sont présents
    // sur tous leurs formulaires et ne demandent rien tant qu'ils ne s'ouvrent pas.
    const shown = (e) => { const r = e.getBoundingClientRect(), st = getComputedStyle(e);
      return r.width >= 60 && r.height >= 60 && st.visibility !== 'hidden' && st.display !== 'none' && +st.opacity !== 0; };
    const captcha = [...document.querySelectorAll('iframe')].some((f) =>
        /recaptcha|hcaptcha|turnstile|challenges\.cloudflare|arkoselabs|funcaptcha/i.test(f.src) && shown(f) && !/size=invisible/.test(f.src))
      || [...document.querySelectorAll('.g-recaptcha, .h-captcha, .cf-turnstile')].some((e) => shown(e) && e.dataset.size !== 'invisible');
    const password = elements.some((x) => x.type === 'password');
    return { url: location.href, title: document.title, text: (document.body?.innerText || '').slice(0, 6000), elements,
             signals: { captcha, password, iframes: [...document.querySelectorAll('iframe')].map((f) => f.src).filter(Boolean).slice(0, 10) } };
  }
  const byId = (id) => deepAll(document, `[data-cp-id="${id}"]`)[0];
  function setValue(e, v) {   // compatible React / Vue : passe par le « setter » natif puis déclenche les événements
    const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, v);
    e.dispatchEvent(new Event('input', { bubbles: true }));
    e.dispatchEvent(new Event('change', { bubbles: true }));
    e.dispatchEvent(new Event('blur', { bubbles: true }));
  }
  async function run(actions, files) {
    const done = [];
    for (const a of actions) {
      if (a.type === 'click_at') {             // clic aux coordonnées d'une capture (élément absent de la liste)
        const k = innerWidth / (a.w || innerWidth);
        const hit = document.elementFromPoint(a.x * k, a.y * k);
        const t = hit && (hit.closest('a, button, [role=button], label, input, select, [role=option], [role=checkbox]') || hit);
        if (!t) { done.push({ ...a, ok: false, error: 'rien à cet endroit' }); continue; }
        const tl = t.closest('a[target]'); if (tl && tl.target !== '_self') tl.removeAttribute('target');
        t.click(); done.push({ ...a, ok: true, clicked: clean(t.innerText || t.value || t.tagName).slice(0, 80) }); continue;
      }
      const e = byId(a.target);
      if (!e) { done.push({ ...a, ok: false, error: 'introuvable' }); continue; }
      try {
        if (e.type === 'password') throw new Error('mot de passe : refusé');
        e.scrollIntoView({ block: 'center' });
        if (a.type === 'fill' && e.isContentEditable) { e.focus(); e.textContent = a.value || ''; e.dispatchEvent(new Event('input', { bubbles: true })); }
        else if (a.type === 'fill') setValue(e, a.value || '');
        else if (a.type === 'select' && e.tagName !== 'SELECT') {   // liste déroulante « maison » : ouvrir puis choisir
          e.click(); await new Promise((r) => setTimeout(r, 400));
          const want = (a.value || '').toLowerCase();
          const opts = deepAll(document, '[role=option], li[data-value], [class*=option]').filter(visible);
          const o = opts.find((x) => clean(x.innerText).toLowerCase() === want) || opts.find((x) => clean(x.innerText).toLowerCase().includes(want));
          if (!o) throw new Error('option absente');
          o.click();
        } else if (a.type === 'select') {
          const o = [...e.options].find((o) => clean(o.text) === a.value) || [...e.options].find((o) => clean(o.text).toLowerCase().includes((a.value || '').toLowerCase()));
          if (!o) throw new Error('option absente');
          e.value = o.value; e.dispatchEvent(new Event('change', { bubbles: true }));
        } else if (a.type === 'check') { if (!(e.checked || e.getAttribute('aria-checked') === 'true')) e.click(); }
        else if (a.type === 'upload') {
          const f = files[a.file];
          if (!f) throw new Error('fichier absent');
          const bin = Uint8Array.from(atob(f.b64), (c) => c.charCodeAt(0));
          const dt = new DataTransfer(); dt.items.add(new File([bin], f.name, { type: f.mime }));
          e.files = dt.files; e.dispatchEvent(new Event('change', { bubbles: true }));
        } else if (a.type === 'click') {
          // Un lien « Postuler » qui s'ouvre dans un nouvel onglet est suivi dans l'onglet courant : l'agent reste sur la page.
          const link = e.closest('a[target]');
          if (link && link.target !== '_self') link.removeAttribute('target');
          e.click();
        }
        done.push({ ...a, ok: true });
      } catch (err) { done.push({ ...a, ok: false, error: String(err.message || err) }); }
      await new Promise((r) => setTimeout(r, 250 + Math.random() * 400));   // rythme humain
    }
    return done;
  }
  function highlight(id) {
    const e = byId(id); if (!e) return;
    e.scrollIntoView({ block: 'center' });
    e.style.outline = '3px solid #172A46'; e.style.outlineOffset = '3px';
  }
  // ---------------------------------------------------------------- mode « écran » (extension 3)
  const SUBMIT = /envoyer|soumettre|submit|send application|valider (ma|la) candidature|postuler maintenant|terminer|finish/i;
  const kOf = (imgW) => innerWidth / (imgW || innerWidth);           // pixels de la capture → pixels CSS
  const kindOf = (e) => {
    const tag = e.tagName.toLowerCase(), type = (e.getAttribute('type') || '').toLowerCase(), role = e.getAttribute('role') || '';
    if (tag === 'input') return ['submit', 'button', 'image'].includes(type) ? 'submit' : (type || 'text');
    if (tag === 'a') return 'link';
    return role || tag;
  };
  // Éléments interactifs visibles avec leur centre en pixels de la capture : aide Claude à viser juste.
  function pageInfo(imgW) {
    const k = kOf(imgW), boxes = [];
    for (const e of deepAll(document, SEL)) {
      if (e.disabled || (e.tagName === 'A' && !clean(e.innerText || e.getAttribute('aria-label')))) continue;
      let r = e.getBoundingClientRect();
      if (e.type === 'file' && (r.width < 2 || r.height < 2)) {          // champ fichier masqué : on vise son libellé ou son parent
        const l = (e.id && document.querySelector(`label[for="${CSS.escape(e.id)}"]`)) || e.closest('label') || e.parentElement;
        if (l) r = l.getBoundingClientRect();
      } else if (!visible(e)) continue;
      if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth || r.width < 2) continue;
      const kind = kindOf(e);
      const filled = kind === 'file' ? e.files?.length > 0 : ['checkbox', 'radio'].includes(kind) ? e.checked
        : e.getAttribute('aria-checked') === 'true' || (e.tagName === 'SELECT' ? !!e.value : !!(e.value && kind !== 'submit' && kind !== 'button'));
      boxes.push({ label: clean(labelOf(e) || e.innerText || e.value || e.title).slice(0, 80), type: kind,
                   center: [Math.round((r.left + r.width / 2) / k), Math.round((r.top + r.height / 2) / k)],
                   ...(filled ? { filled: true } : {}), ...(e.required ? { required: true } : {}) });
      if (boxes.length >= 120) break;
    }
    // Éléments cliquables sans balise ni rôle (div avec onclick, curseur « main ») : indices pour Claude.
    const seen = new Set(boxes.map((b) => b.center.join()));
    let n = 0;
    for (const e of document.body ? document.body.querySelectorAll('div, span, li, p, img, svg') : []) {
      if (++n > 3000 || boxes.length >= 140) break;
      if (e.closest(SEL) || getComputedStyle(e).cursor !== 'pointer' || (e.parentElement && getComputedStyle(e.parentElement).cursor === 'pointer')) continue;
      const t = clean(e.innerText || e.getAttribute('aria-label') || e.getAttribute('alt') || ''), r = e.getBoundingClientRect();
      if (!t || t.length > 60 || r.width < 8 || r.bottom < 0 || r.top > innerHeight) continue;
      const c = [Math.round((r.left + r.width / 2) / k), Math.round((r.top + r.height / 2) / k)];
      if (!seen.has(c.join())) boxes.push({ label: t, type: 'clickable', center: c });
    }
    const s = snapshot();
    return { url: location.href, title: document.title, page_text: s.text, boxes,
             signals: { captcha: s.signals.captcha, password_focused: document.activeElement?.type === 'password' } };
  }
  // Ce qui se trouve sous un point : bouton d'envoi ? champ mot de passe ?
  function hitAt(x, y, imgW) {
    const k = kOf(imgW), e = document.elementFromPoint(x * k, y * k);
    if (!e) return { none: true };
    const t = e.closest('button, a, input, [role=button], label') || e;
    const text = clean(t.innerText || t.value || t.getAttribute('aria-label') || '');
    const link = t.closest('a[target]'); if (link && link.target !== '_self') link.removeAttribute('target');
    return { tag: t.tagName.toLowerCase(), text: text.slice(0, 80), password: t.type === 'password',
             submit: (t.type === 'submit' || t.tagName === 'BUTTON' || t.getAttribute('role') === 'button') && SUBMIT.test(text) };
  }
  function uploadAt(file, coord, imgW) {
    const k = kOf(imgW);
    let input = null;
    if (coord) {
      const e = document.elementFromPoint(coord[0] * k, coord[1] * k);
      const l = e && e.closest('label');
      input = (e && e.closest('input[type=file]')) || (l && (l.control || l.querySelector('input[type=file]')))
        || (e && e.closest('div, section, fieldset')?.querySelector('input[type=file]'));
    }
    input = input || deepAll(document, 'input[type=file]')[0];
    if (!input) throw new Error('aucun champ fichier sur la page');
    const bin = Uint8Array.from(atob(file.b64), (c) => c.charCodeAt(0));
    const dt = new DataTransfer(); dt.items.add(new File([bin], file.name, { type: file.mime }));
    input.files = dt.files;
    input.dispatchEvent(new Event('input', { bubbles: true })); input.dispatchEvent(new Event('change', { bubbles: true }));
    return file.name;
  }
  const passwordFocused = () => document.activeElement?.type === 'password';
  window.__candipilot = { snapshot, run, highlight, pageInfo, hitAt, uploadAt, passwordFocused };
})();
