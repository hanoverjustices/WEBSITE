(() => {
  const menu = document.getElementById('siteMenu');
  const toggle = menu.querySelector('.site-menu-toggle');
  const panel = menu.querySelector('.site-menu-panel');
  if (panel && !panel.querySelector('a[href="/arcade/"]')) {
    const leisure = document.createElement('details');
    leisure.className = 'site-menu-group';
    leisure.setAttribute('name', 'site-sections');
    leisure.innerHTML = '<summary>Take a Break</summary><div><a href="/arcade/">Gaming Arcade</a></div>';
    panel.appendChild(leisure);
  }
  const groups = [...menu.querySelectorAll('.site-menu-group')];
  const wide = window.matchMedia('(min-width: 900px)');
  const routes = JSON.parse(document.getElementById('hjpa-section-urls').textContent);
  window.HJPA_SECTIONS = routes;

  function closeMenu() {
    groups.forEach(group => { group.open = false; });
    if (!wide.matches) menu.open = false;
  }
  function sizeMenu() {
    closeMenu();
    menu.open = wide.matches;
    menu.classList.toggle('wide-nav', wide.matches);
  }
  function updateLocation() {
    const path = location.pathname === '/' ? '/index.html' : location.pathname;
    const fragment = location.hash.slice(1);
    const sectionLink = routes[fragment];
    if (fragment === 'notice-board') {
      if (!document.getElementById('noticeBoard').open) window.openNoticeBoard();
    } else if (sectionLink && !document.getElementById(fragment) && new URL(sectionLink, location.origin).pathname !== path) {
      location.replace(sectionLink);
      return;
    }
    let current = [...menu.querySelectorAll('a')].find(link => link.pathname === path && link.hash === location.hash);
    current ||= [...menu.querySelectorAll('a')].find(link => link.pathname === path && !link.hash);
    menu.querySelectorAll('[aria-current]').forEach(link => link.removeAttribute('aria-current'));
    if (current) current.setAttribute('aria-current', current.hash ? 'location' : 'page');
  }
  sizeMenu();
  updateLocation();
  wide.addEventListener('change', sizeMenu);
  window.addEventListener('hashchange', updateLocation);
  window.addEventListener('pageshow', event => { if (event.persisted) { sizeMenu(); updateLocation(); } });
  document.addEventListener('click', event => {
    if (!menu.contains(event.target)) { closeMenu(); return; }
    const link = event.target.closest('a');
    if (!link) return;
    closeMenu();
    if (link.hasAttribute('data-open-notices') && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      document.getElementById('noticeLauncher').focus();
      window.openNoticeBoard();
    }
  });
  menu.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const group = groups.find(group => group.open);
    if (group) { group.open = false; group.querySelector('summary').focus(); }
    else if (!wide.matches) { menu.open = false; toggle.focus(); }
    event.stopPropagation();
  });
  menu.addEventListener('focusout', event => {
    if (event.relatedTarget && !menu.contains(event.relatedTarget)) closeMenu();
  });
})();
