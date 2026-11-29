// CandiPilot : liaison en un clic. Ne tourne que sur le site CandiPilot (voir manifest.json).
(() => {
  document.documentElement.dataset.candipilotExtension = chrome.runtime.getManifest().version;
  window.addEventListener('message', async (ev) => {
    if (ev.source !== window || ev.origin !== location.origin) return;
    const m = ev.data || {};
    if (m.source !== 'candipilot-web' || m.type !== 'link' || typeof m.token !== 'string') return;
    await chrome.storage.local.set({ api: location.origin, token: m.token, paused: false });
    chrome.runtime.sendMessage('tick');
    window.postMessage({ source: 'candipilot-extension', type: 'linked' }, location.origin);
  });
  window.postMessage({ source: 'candipilot-extension', type: 'ready' }, location.origin);
})();
