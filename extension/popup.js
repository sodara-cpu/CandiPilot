const $ = (id) => document.getElementById(id);
async function render() {
  const c = await chrome.storage.local.get({ api: '', token: '', paused: false });
  $('api').value = c.api; $('token').value = c.token;
  $('pause').textContent = c.paused ? 'Reprendre l’automatisation' : 'Mettre en pause';
  $('state').textContent = !c.token ? 'Non relié à ton compte.' : c.paused ? 'En pause.' : 'Actif : je vérifie les candidatures toutes les 2 minutes.';
}
$('save').onclick = async () => {
  await chrome.storage.local.set({ api: $('api').value.trim(), token: $('token').value.trim() });
  chrome.runtime.sendMessage('tick'); render();
};
$('pause').onclick = async () => {
  const { paused } = await chrome.storage.local.get({ paused: false });
  await chrome.storage.local.set({ paused: !paused }); render();
};
render();
