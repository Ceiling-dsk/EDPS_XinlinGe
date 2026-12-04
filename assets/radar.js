(() => {
  'use strict';
  const scriptURL = new URL(document.currentScript.src);
  const dataURL = new URL('../data/radar/', scriptURL);
  const page = document.querySelector('[data-radar-page]');
  const preview = document.querySelector('[data-radar-preview]');
  if (!page && !preview) return;
  const categories = { direct: 'Directly educational', transfer: 'Transferable to education' };
  const validDate = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(`${value}T12:00:00Z`));
  const formatDate = date => new Intl.DateTimeFormat('en-US', { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC' }).format(new Date(`${date}T12:00:00Z`));
  const element = (tag, className, text) => { const node = document.createElement(tag); if (className) node.className = className; if (text !== undefined) node.textContent = text; return node; };
  const safeURL = value => { try { const url = new URL(value); return url.protocol === 'https:' ? url.href : null; } catch { return null; } };
  const paperLink = (paper, className, text) => { const url = safeURL(paper.url); const link = element(url ? 'a' : 'span', className, text); if (url) { link.href = url; link.target = '_blank'; link.rel = 'noopener noreferrer'; } return link; };
  const fetchJSON = async name => { const response = await fetch(new URL(name, dataURL), { cache: 'no-cache', headers: { Accept: 'application/json' } }); if (!response.ok) throw new Error(`Reading list unavailable (${response.status})`); return response.json(); };
  const editions = new Map();
  const getEdition = async date => { if (!editions.has(date)) { const data = await fetchJSON(`${date}.json`); if (data.date !== date || !Array.isArray(data.papers)) throw new Error('Invalid edition'); data.papers = data.papers.filter(paper => paper && typeof paper.title === 'string' && categories[paper.category]); editions.set(date, data); } return editions.get(date); };
  let index;
  let dates = [];
  let request = 0;
  let state = { date: '', type: 'all' };
  const dateSelect = page?.querySelector('#radar-date');
  const status = page?.querySelector('[data-radar-status]');
  const list = page?.querySelector('[data-paper-list]');
  const error = page?.querySelector('[data-radar-error]');

  function readState() {
    const query = new URLSearchParams(location.search);
    return { date: query.get('date') || index.latest, type: ['direct', 'transfer'].includes(query.get('type')) ? query.get('type') : 'all' };
  }
  function navigate(date, type) {
    const url = new URL(location.href);
    if (date === index.latest) url.searchParams.delete('date'); else url.searchParams.set('date', date);
    if (type === 'all') url.searchParams.delete('type'); else url.searchParams.set('type', type);
    history.pushState({}, '', url);
    loadPage();
  }
  function paperCard(paper) {
    const article = element('article', 'radar-paper');
    article.dataset.category = paper.category;
    const meta = element('div', 'radar-paper-meta');
    meta.append(element('p', 'radar-venue', [paper.venue, paper.year].filter(Boolean).join(' · ')), element('p', 'radar-category', categories[paper.category]));
    const content = element('div', 'radar-paper-content');
    const heading = element('h3');
    heading.append(paperLink(paper, '', paper.title));
    content.append(heading);
    const summaryText = (Array.isArray(paper.summary) ? paper.summary : [paper.summary]).filter(value => typeof value === 'string').join(' ');
    content.append(element('p', 'radar-summary', summaryText));
    if (paper.education_relevance) {
      const relevance = element('div', 'radar-relevance');
      const text = element('p', '', paper.education_relevance);
      relevance.append(element('h4', '', paper.summary_method === 'extractive' ? 'Why it matters for education · Possible application' : 'Why it matters for education'), text);
      content.append(relevance);
    }
    const foot = element('div', 'radar-paper-foot');
    const tags = element('ul', 'radar-tags');
    tags.setAttribute('aria-label', 'Topic tags');
    (Array.isArray(paper.tags) ? paper.tags : []).filter(tag => typeof tag === 'string').forEach(tag => tags.append(element('li', '', tag)));
    foot.append(tags, paperLink(paper, 'radar-read-link', 'Read paper'));
    content.append(foot);
    if (paper.source?.name && safeURL(paper.source.url)) {
      const labels = { extractive: 'Abstract excerpt', editorial: 'Editorial summary', llm: 'AI-generated summary' };
      const source = element('p', 'radar-source', `${labels[paper.summary_method] || 'Source'} · `);
      const link = element('a', '', paper.source.name); link.href = safeURL(paper.source.url); link.target = '_blank'; link.rel = 'noopener noreferrer';
      source.append(link); content.append(source);
    }
    article.append(meta, content);
    return article;
  }
  function updateControls() {
    dateSelect.value = dates.includes(state.date) ? state.date : '';
    const position = dates.indexOf(state.date);
    page.querySelector('[data-older]').disabled = position < 0 || position >= dates.length - 1;
    page.querySelector('[data-newer]').disabled = position <= 0;
    page.querySelectorAll('[data-filter]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.filter === state.type)));
  }
  async function loadPage() {
    const thisRequest = ++request;
    state = readState();
    updateControls();
    error.hidden = true;
    list.replaceChildren();
    list.setAttribute('aria-busy', 'true');
    status.textContent = 'Loading papers…';
    const dateHeading = page.querySelector('[data-edition-date]');
    if (validDate(state.date)) { dateHeading.dateTime = state.date; dateHeading.textContent = formatDate(state.date); } else { dateHeading.removeAttribute('datetime'); dateHeading.textContent = 'Edition unavailable'; }
    page.querySelectorAll('[data-count]').forEach(node => { node.textContent = '0'; });
    const note = page.querySelector('[data-update-note]');
    note.hidden = true;
    if (!dates.includes(state.date)) {
      list.setAttribute('aria-busy', 'false');
      status.textContent = 'This date is not in the archive.';
      error.querySelector('p').textContent = 'Choose an available date from the archive or open the latest edition.';
      error.querySelector('button').textContent = 'View latest edition';
      error.hidden = false;
      return;
    }
    try {
      const edition = await getEdition(state.date);
      if (thisRequest !== request) return;
      const count = { all: edition.papers.length, direct: 0, transfer: 0 };
      edition.papers.forEach(paper => count[paper.category]++);
      page.querySelectorAll('[data-count]').forEach(node => { node.textContent = count[node.dataset.count]; });
      const shown = edition.papers.filter(paper => state.type === 'all' || paper.category === state.type);
      shown.forEach(paper => list.append(paperCard(paper)));
      status.textContent = `${shown.length} ${shown.length === 1 ? 'paper' : 'papers'}${state.type === 'all' ? ` · ${count.direct} directly educational · ${count.transfer} transferable to education` : ` · ${categories[state.type].toLowerCase()}`}`;
      if (!shown.length) list.append(element('p', 'radar-home-unavailable', count.all ? 'No papers match this filter. Choose All papers to see the full edition.' : 'This edition has no papers. Choose another date from the archive.'));
      const today = new Intl.DateTimeFormat('en-CA', { timeZone: index.timezone || 'America/Denver', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
      if (state.date !== index.latest) { note.textContent = `You’re reading an archived edition. The latest edition is ${formatDate(index.latest)}.`; note.hidden = false; }
      else if (index.latest !== today) { note.textContent = `The latest available edition is ${formatDate(index.latest)}. The next edition will appear here when it’s ready.`; note.hidden = false; }
    } catch {
      if (thisRequest !== request) return;
      status.textContent = 'The reading list could not be loaded.';
      error.querySelector('p').textContent = 'Try again in a moment or choose another edition from the archive.';
      error.querySelector('button').textContent = 'Try again';
      error.hidden = false;
    } finally { if (thisRequest === request) list.setAttribute('aria-busy', 'false'); }
  }
  async function loadPreview() {
    try {
      const edition = await getEdition(index.latest);
      const date = preview.querySelector('[data-preview-date]');
      date.dateTime = index.latest;
      date.textContent = `Latest edition · ${formatDate(index.latest)}`;
      const previewList = preview.querySelector('[data-preview-list]');
      previewList.replaceChildren();
      edition.papers.slice(0, 5).forEach(paper => {
        const row = element('li'); row.dataset.category = paper.category;
        const link = paperLink(paper, '', paper.title);
        row.append(element('span', 'radar-home-venue', [paper.venue, paper.year].filter(Boolean).join(' · ')), link, element('span', 'radar-home-type', paper.category === 'direct' ? 'Education' : 'Transferable'));
        previewList.append(row);
      });
    } catch { preview.querySelector('[data-preview-date]').textContent = 'The latest papers are temporarily unavailable.'; }
  }
  async function start() {
    try {
      index = await fetchJSON('index.json');
      if (!validDate(index.latest) || !Array.isArray(index.editions)) throw new Error('Invalid archive');
      dates = [...new Set(index.editions.map(edition => edition.date).filter(validDate))].sort().reverse();
      if (!dates.includes(index.latest)) throw new Error('Latest edition missing');
      if (page) {
        dateSelect.replaceChildren(...dates.map(date => { const option = element('option', '', formatDate(date)); option.value = date; return option; }));
        dateSelect.disabled = false;
        await loadPage();
      }
      if (preview) await loadPreview();
    } catch {
      if (page) { status.textContent = 'The archive could not be loaded.'; list.setAttribute('aria-busy', 'false'); error.querySelector('p').textContent = 'Try again in a moment.'; error.hidden = false; }
      if (preview) preview.querySelector('[data-preview-date]').textContent = 'The latest papers are temporarily unavailable.';
    }
  }
  if (page) {
    dateSelect.addEventListener('change', () => navigate(dateSelect.value, state.type));
    page.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => { if (index) navigate(state.date, button.dataset.filter); }));
    page.querySelector('[data-older]').addEventListener('click', () => { const date = dates[dates.indexOf(state.date) + 1]; if (date) navigate(date, state.type); });
    page.querySelector('[data-newer]').addEventListener('click', () => { const date = dates[dates.indexOf(state.date) - 1]; if (date) navigate(date, state.type); });
    page.querySelector('[data-radar-retry]').addEventListener('click', () => { if (index && !dates.includes(state.date)) navigate(index.latest, state.type); else if (index) loadPage(); else start(); });
    window.addEventListener('popstate', () => { if (index) loadPage(); });
  }
  start();
})();
