/* Connect resource cards, Gia citations and shareable links to the local reader. */
(() => {
  'use strict';
  const data = document.getElementById('hjpa-library-data');
  if (!data || !window.HJPAReader) return;
  const catalogue = JSON.parse(data.textContent);
  const byId = new Map();
  const byPath = new Map();
  for (const entry of catalogue) {
    byId.set(entry.id, entry);
    for (const path of [entry.url, ...(entry.aliases || [])]) {
      byPath.set(new URL(path, location.origin).pathname, entry);
    }
  }
  function openEntry(entry, page) {
    if (!entry) return false;
    window.HJPAReader.open({...entry, page: Number.isInteger(page) && page > 0 ? page : undefined});
    return true;
  }
  function openURL(href) {
    if (!href) return false;
    let url;
    try { url = new URL(href, location.href); } catch { return false; }
    if (url.origin !== location.origin) return false;
    const page = Number(new URLSearchParams(url.hash.slice(1)).get('page'));
    return openEntry(byPath.get(url.pathname), page);
  }
  window.HJPA_openLocalPdf = openURL;
  const previousOpen = window.openResourceById;
  window.openResourceById = function (id) {
    if (!openEntry(byId.get(id)) && previousOpen) previousOpen(id);
  };
  const previousSameTab = window.sameTab;
  if (previousSameTab) window.sameTab = function (url) {
    if (!openURL(url)) previousSameTab(url);
  };
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
      event.shiftKey || event.altKey || link.hasAttribute('download') || link.closest('#pdfDialog')) return;
    if (openURL(link.href)) event.preventDefault();
  });
  const params = new URLSearchParams(location.search);
  if (location.pathname.endsWith('/documents.html') && params.has('doc')) {
    openEntry(byId.get(params.get('doc')), Number(params.get('page')));
  }

  const search = document.getElementById('docFilter');
  if (!search) return;
  const subject = document.getElementById('docSubject');
  const list = [...document.querySelectorAll('#documents .document-card')];
  const normalise = text => text.normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  function filter() {
    const words = normalise(search.value).split(/\s+/).filter(Boolean);
    let count = 0;
    for (const card of list) {
      const entry = byId.get(card.dataset.id);
      const text = normalise([entry.title, entry.group, entry.keywords, entry.edition].filter(Boolean).join(' '));
      card.hidden = Boolean(subject.value && entry.group !== subject.value) || !words.every(word => text.includes(word));
      if (!card.hidden) count++;
    }
    document.getElementById('docCount').textContent = count + (count === 1 ? ' document' : ' documents');
    document.getElementById('docEmpty').hidden = count !== 0;
  }
  search.addEventListener('input', filter);
  subject.addEventListener('change', filter);
  document.getElementById('docReset').addEventListener('click', () => {
    search.value = ''; subject.value = ''; filter(); search.focus();
  });
})();
