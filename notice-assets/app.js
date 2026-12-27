(() => {
  const button = document.querySelector('.hjpa-install');
  if (!button) return;
  const standalone = matchMedia('(display-mode: standalone)');
  let promptEvent;
  function update() { button.hidden = standalone.matches || navigator.standalone === true; }
  update();
  standalone.addEventListener('change', update);
  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    promptEvent = event;
  });
  window.addEventListener('appinstalled', () => { button.hidden = true; promptEvent = null; });
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(console.error);
  button.addEventListener('click', async () => {
    if (promptEvent) {
      const event = promptEvent;
      promptEvent = null;
      try { await event.prompt(); await event.userChoice; return; } catch { /* Show browser instructions. */ }
    }
    const apple = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    const dialog = document.createElement('dialog');
    dialog.className = 'hjpa-help';
    dialog.setAttribute('aria-labelledby','hjpa-install-title');
    dialog.innerHTML = '<h2 id="hjpa-install-title">Install Hanover JPA</h2><p></p><form method="dialog"><button>Close</button></form>';
    dialog.querySelector('p').textContent = apple ? 'In Safari, tap Share, then Add to Home Screen. Turn on Open as Web App if shown, then tap Add.' : 'Open your browser menu and choose Install app or Add to Home screen. If neither appears, open this page in Chrome or Edge and try again.';
    document.body.append(dialog);
    dialog.addEventListener('close', () => { dialog.remove(); button.focus(); }, {once:true});
    dialog.showModal();
  });
})();