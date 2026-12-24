/* Ad Library Insights: one page, no build step.
   State lives in S; every change re-renders the part of the page it touches. */
'use strict';

const PLATFORMS = { facebook: 'Facebook', instagram: 'Instagram', audience_network: 'Audience Network',
  messenger: 'Messenger', threads: 'Threads', whatsapp: 'WhatsApp' };
const LEVELS = ['data', 'analysis', 'plan'];
const STUDIO_TABS = ['overview', 'ads', 'audience', 'seismo', 'durata', 'structure', 'strategy'];
const IS_MCP_APP = Boolean(window.__MCP_APP_MODE__ && window.McpExtApps && window.McpExtApps.App);
let mcpApp = null;
const mcpMediaCache = new Map();

const store = {
  get(key, fallback) { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* private mode */ } },
};

const LEVELS_STATE = 'levelsState';
/* The chosen level is the open row. Both are remembered; level 1 is chosen, with its row closed, the first time. */
function loadLevel() {
  try {
    const saved = JSON.parse(store.get(LEVELS_STATE, ''));
    if (saved && ['data', 'analysis', 'plan'].includes(saved.level)) return { level: saved.level, open: saved.open !== false };
  } catch { /* nothing saved yet */ }
  return { level: 'data', open: false };
}
const START = loadLevel();

const _savedLang = store.get('lang', 'it');
const _savedTheme = store.get('theme', 'light');
const S = {
  lang: _savedLang === 'en' ? 'en' : 'it', theme: _savedTheme === 'dark' ? 'dark' : 'light',
  mode: 'company', level: START.level, levelOpen: START.open, deep: 10, frames: false, deepChoices: [10, 20, 50],
  country: 'EU', query: '', company: '', companyB: '', cmp: null, resultMode: null,
  pages: null, busy: null, busyMode: null, job: null, result: null, jobId: null, notice: null,
  project: null, overlay: null, estimate: null, pending: null,
  history: null, news: null, sort: 'score', filter: 'all', tableQuery: '',
  tab: 'overview', adsView: 'table', stratLevel: 'analysis', stratNeedProject: false,
  seismoWeek: null, aud: null,
  searchExpandedManual: false, home: false, opts: false, pick: false, deepTimes: {}, still: false, wayOpen: null, wayHint: false, mcpSent: false,
  aiJob: null, aiElapsed: 0, aiCopied: false, videoInspect: {},
  durataWindow: 90, durataBusy: false, durataError: false, durataCancelSeq: 0, durataElapsed: 0,
  searchSeq: 0, aiSeq: 0, newsSeq: 0, estSeq: 0,
  df: null, tp: null, ideas: [], aiUse: {},
  cmpCopied: false,
  link: { quick: null, mcp: 'checking', running: false, result: null, error: null, test: null, copy: null, hint: false },
};
let T = window.__STRINGS__ || { it: {}, en: {} };
let themeTimer = null;

/* ---------- helpers ---------- */
const $ = (selector, root = document) => root.querySelector(selector);
const esc = (value) => String(value ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function t(key, vars) {
  let text = (T[S.lang] && T[S.lang][key]) ?? (T.en && T.en[key]) ?? key;
  for (const name in vars || {}) text = text.replaceAll(`{${name}}`, vars[name]);
  if (!vars || S.lang !== 'it') return text;                                  // gli 8, degli 82, l'8%, all'84%
  return text.replace(/\b(de|ne|a|da|su|)(il?|l) (?=(8[\d.]*|11(\.\d{3})?)\b)/g, (all, pre, art) => (art === 'i' ? `${pre}gli ` : pre && art === 'l' ? `${pre}ll'` : !pre && art === 'il' ? "l'" : all));
}
const hasT = (key) => Boolean((T[S.lang] && T[S.lang][key]) ?? (T.en && T.en[key]));
const num = (value) => (value == null ? '—' : new Intl.NumberFormat(S.lang, { useGrouping: 'always' }).format(value));
const pct = (share) => `${Math.round((share || 0) * 100)}%`;
/* A number with its noun, singular for one: count(1, 'n.days') is "1 giorno" / "1 day". */
const tOne = (key, vars) => t(vars.n === '1' && hasT(`${key}.one`) ? `${key}.one` : key, vars);
const oneOrMore = (key, n) => t(n === 1 ? `${key}.one` : key, { n: num(n) });
const count = (n, key) => t(`${key}.${n === 1 ? 'one' : 'other'}`, { n: num(n) });
const days = (n) => (n == null ? '—' : count(n, 'n.days'));
/* An age span as the targeting has it; 65 is the top Meta offers and means 65 and over. */
function ageRange(low, high) {
  if (low == null && high == null) return '—';
  const from = low ?? 18;
  if (high == null || high >= 65) return from >= 65 ? '65+' : `${from}-65+`;
  return from === high ? `${from}` : `${from}-${high}`;
}
function named(type, code) {
  try { return new Intl.DisplayNames([S.lang], { type }).of(code) || code; } catch { return code; }
}
const region = (code) => (code === 'EU' ? t('country.eu') : code ? named('region', code) : '');

/* The library names places in English; show countries in the language of the page. */
const ISO = ('AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ '
  + 'CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR '
  + 'GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP '
  + 'KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT '
  + 'MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW '
  + 'SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ '
  + 'UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW').split(' ');
const BY_ENGLISH_NAME = { 'czech republic': 'CZ', turkey: 'TR', macedonia: 'MK', 'ivory coast': 'CI',
  'the netherlands': 'NL', 'south korea': 'KR', russia: 'RU', 'united states': 'US', 'united kingdom': 'GB' };
try {
  const english = new Intl.DisplayNames(['en'], { type: 'region' });
  ISO.forEach((code) => { BY_ENGLISH_NAME[english.of(code).toLowerCase()] ??= code; });
} catch { /* names stay in English */ }
function placeLabel(place) {
  const type = String(place.type || 'countries').toLowerCase();
  const code = type.startsWith('countr') && !type.includes('group') && BY_ENGLISH_NAME[String(place.name).toLowerCase()];
  if (code) return region(code);
  return type.includes('group') ? `${place.name} (${t('type.country_groups')})` : place.name;
}
function day(iso) {
  if (!iso) return '—';
  const d = new Date(`${String(iso).slice(0, 10)}T00:00:00`);
  if (Number.isNaN(d.getTime())) return '—';
  return new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'short', year: 'numeric' }).format(d);
}
function clock(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return new Intl.DateTimeFormat(S.lang, { hour: S.lang === 'en' ? 'numeric' : '2-digit', minute: '2-digit' }).format(d);
}
function dur(seconds) {
  seconds = Math.max(0, Math.round(seconds));
  if (seconds < 60) return `${seconds} s`;
  const rest = seconds % 60;
  return rest ? `${Math.floor(seconds / 60)} min ${rest} s` : `${seconds / 60} min`;
}
const initials = (name) => (name || '?').split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
function mediaAttr(src) {
  if (!src) return '';
  if (src.startsWith('/') || src.startsWith('data:') || src.startsWith('http')) return `src="${esc(src)}"`;
  const cached = mcpMediaCache.get(src);
  return cached ? `src="${esc(cached)}"` : `data-media-name="${esc(src)}"`;
}
function mediaImg(src, cls, alt = '', lazy = false) {
  if (!src) return '';
  const lzy = lazy && (src.startsWith('/') || src.startsWith('http')) ? ' loading="lazy"' : '';
  return `<img class="${cls}" ${mediaAttr(src)} alt="${esc(alt)}"${lzy}>`;
}
const avatar = (src, name, big) => (src
  ? `<img class="avatar${big ? ' big' : ''}" ${mediaAttr(src)} alt="" data-initials="${esc(initials(name))}">`
  : `<span class="avatar txt${big ? ' big' : ''}">${esc(initials(name))}</span>`);
// a logo or thumbnail that does not load falls back to initials or a clean tile
document.addEventListener('error', (event) => {
  const img = event.target;
  if (!(img instanceof HTMLImageElement)) return;
  if (img.classList.contains('avatar')) {
    const span = document.createElement('span');
    span.className = `avatar txt${img.classList.contains('big') ? ' big' : ''}`;
    span.textContent = img.dataset.initials || '?';
    img.replaceWith(span);
    return;
  }
  if (img.classList.contains('top-card-thumb')) {
    const span = document.createElement('span');
    span.className = 'top-card-thumb';
    img.replaceWith(span);
    return;
  }
  if (img.classList.contains('thumb')) {
    const span = document.createElement('span');
    span.className = 'thumb';
    img.replaceWith(span);
    return;
  }
  img.remove();
}, true);
const firstLine = (ad) => ((ad.body || '').trim().split('\n')[0] || ad.headline || '');

function _unwrapMcp(res) {
  if (!res) return {};
  if (res.structuredContent && typeof res.structuredContent === 'object') return res.structuredContent;
  const textBlock = (res.content || []).find((c) => c && c.type === 'text' && c.text);
  if (textBlock) {
    try { return JSON.parse(textBlock.text); } catch { return { ok: false, error: textBlock.text }; }
  }
  return {};
}
async function mcpCall(action, payload = {}) {
  if (!mcpApp) throw new Error('MCP App not connected');
  const raw = await mcpApp.callServerTool({ name: 'app_studio_action', arguments: { action, payload } });
  const data = _unwrapMcp(raw);
  if (data && data.ok === false && data.error) throw Object.assign(new Error(data.error), { data });
  return data;
}
function _baseName(p) {
  if (!p) return null;
  if (!p.includes('/') && !p.includes('\\') && !p.startsWith('data:')) return p;
  if (p.startsWith('data:') || p.startsWith('/media/')) return p;
  return String(p).split(/[/\\]/).pop() || null;
}
function _normalizeIncomingResult(raw) {
  const r = { ...raw };
  r.mode = r.mode || (r.page ? 'company' : 'keyword');
  r.ads = (r.ads || []).map((ad) => ({
    ...ad,
    thumbnail: ad.thumbnail || _baseName(ad.thumbnail_path),
    logo: ad.logo || _baseName(ad.logo_path),
    frames: (ad.frames || []).map(_baseName).filter(Boolean),
  }));
  if (r.page) r.page = { ...r.page, logo: r.page.logo || _baseName(r.page.logo_path) };
  r.request = r.request || { mode: r.mode, country: r.country || S.country, level: S.level, deep: S.deep, frames: false };
  r._live = true;
  return r;
}
function _resetViewFilters() {
  S.sort = 'score'; S.filter = 'all'; S.tableQuery = ''; S.seismoWeek = null; S.aud = null;
  S.aiJob = null; S.aiCopied = false; S.mcpSent = false; S.stratNeedProject = false;
  S.cmpCopied = false; S.durataCancelSeq++; S.durataBusy = false; S.durataError = false;
}
function hydrateFromMcpPayload(data) {
  if (!data || typeof data !== 'object') return;
  if (data.view === 'home') {
    if (data.country) S.country = data.country;
    if ('project' in data) S.project = data.project;
    if (Array.isArray(data.deep_choices)) S.deepChoices = data.deep_choices;
    if (Array.isArray(data.subjects)) S.history = data.subjects;
    S.busy = null; S.busyMode = null;
    render();
    return;
  }
  if (data.view === 'pages' || data.outcome === 'choose_page') {
    S.mode = 'company'; S.pages = data; S.cmp = null; S.notice = null; S.overlay = null;
    S.busy = null; S.busyMode = null; S.searchExpandedManual = false;
    render();
    hydrateMcpImages();
    return;
  }
  if (data.view === 'result' && data.result) {
    const r = _normalizeIncomingResult(data.result);
    _resetViewFilters();
    S.mode = r.mode; S.result = r; S.resultMode = r.mode; S.tab = 'overview';
    S.pages = null; S.cmp = null; S.notice = null; S.overlay = null;
    S.busy = null; S.busyMode = null; S.searchExpandedManual = false;
    render();
    hydrateMcpImages();
    return;
  }
  if (Array.isArray(data.ads)) {
    const r = _normalizeIncomingResult(data);
    _resetViewFilters();
    S.mode = r.mode; S.result = r; S.resultMode = r.mode; S.tab = 'overview';
    S.pages = null; S.cmp = null; S.notice = null; S.overlay = null;
    S.busy = null; S.busyMode = null; S.searchExpandedManual = false;
    render();
    hydrateMcpImages();
    return;
  }
  if (data.rows && data.names) {
    const mkSide = (name, ads) => ({ query: name, page: { name }, ads_parsed: (ads || []).length, ads: (ads || []).map((a) => ({ ...a, thumbnail: _baseName(a.thumbnail || a.thumbnail_path) })) });
    const topA = (data.top_ads && data.top_ads.a) || [];
    const topB = (data.top_ads && data.top_ads.b) || [];
    _resetViewFilters();
    S.mode = 'compare'; S.resultMode = 'compare'; S.cmp = null; S.pages = null; S.notice = null; S.overlay = null;
    S.busy = null; S.busyMode = null;
    S.result = { mode: 'compare', country: data.country || S.country, comparison: data, sides: [mkSide(data.names.a, topA), mkSide(data.names.b, topB)] };
    render();
    hydrateMcpImages();
  }
}
let _hydratingMedia = false;
async function hydrateMcpImages() {
  if (!IS_MCP_APP || !mcpApp || _hydratingMedia) return;
  _hydratingMedia = true;
  try {
    for (;;) {
      const nodes = [...document.querySelectorAll('img[data-media-name]')];
      const names = [...new Set(nodes.map((n) => n.dataset.mediaName).filter(Boolean))];
      if (!names.length) break;
      const batch = names.slice(0, 3);
      await Promise.all(batch.map(async (name) => {
        if (mcpMediaCache.has(name)) return;
        try {
          const got = await mcpCall('media', { name });
          mcpMediaCache.set(name, (got && got.data_uri) || '');
        } catch { mcpMediaCache.set(name, ''); }
      }));
      nodes.forEach((img) => {
        const key = img.dataset.mediaName;
        if (!key || !mcpMediaCache.has(key)) return;
        const uri = mcpMediaCache.get(key);
        img.removeAttribute('data-media-name');
        if (uri) img.src = uri;
        else if (img.classList.contains('avatar')) img.dispatchEvent(new Event('error'));
      });
    }
  } finally { _hydratingMedia = false; }
}

async function _mcpRoute(path, options = {}) {
  const url = new URL(path, 'http://local');
  const body = options.body || {};
  if (url.pathname === '/api/state') return mcpCall('state');
  if (url.pathname === '/api/pages') return mcpCall('pages', { name: url.searchParams.get('name') || '', country: url.searchParams.get('country') || S.country });
  if (url.pathname === '/api/estimate') {
    const lvl = url.searchParams.get('level') || 'data';
    const ads = Number(url.searchParams.get('ads') || 10);
    const fr = url.searchParams.get('frames') === '1';
    if (lvl === 'data') return { level: lvl, uses_assistant: false, ads, images: 0, tokens: 0, band: 'none', concepts: ads, ceiling: ads * 4, seconds: ads * 12 + 46 };
    const tokens = (2500 + ads * 400) * (lvl === 'plan' ? 4 : 3) + 3000;
    const band = tokens < 35000 ? 'low' : tokens < 110000 ? 'medium' : 'high';
    return { level: lvl, uses_assistant: true, ads, images: fr ? Math.min(ads, 10) * 3 : 0, tokens, band, concepts: ads, ceiling: ads * 4, seconds: ads * 12 + 46 + (fr ? 15 : 0) };
  }
  if (url.pathname === '/api/project' && options.method === 'PUT') return mcpCall('save_project', body);
  if (url.pathname === '/api/rivals') return mcpCall('rivals', Object.fromEntries(url.searchParams));
  if (url.pathname === '/api/differences') return { status: 'done', result: await mcpCall('differences', body) };
  if (url.pathname === '/api/tests/plan') return mcpCall('test_plan', body);
  if (url.pathname === '/api/tests') return mcpCall(options.method === 'POST' ? 'add_test' : 'tests', body);
  if (url.pathname === '/api/tests/restart') return mcpCall('restart_tests', body);
  if (url.pathname.startsWith('/api/tests/')) return mcpCall('test_results', { ...body, id: url.pathname.split('/')[3] });
  if (url.pathname === '/api/durata') return { id: 'mcp-durata', status: 'done', result: await mcpCall('durata', body) };
  if (url.pathname === '/api/video/inspect') return mcpCall('video_inspect', body);
  if (url.pathname === '/api/history') return { subjects: (await mcpCall('state')).subjects || [] };
  if (url.pathname === '/api/history/changes') return mcpCall('changes', { key: url.searchParams.get('key') || '' });
  if (url.pathname === '/api/jobs' && options.method === 'POST') {
    const act = body.mode === 'keyword' ? 'keyword' : body.mode === 'compare' ? 'compare' : 'company';
    const res = await mcpCall(act, body);
    const out = act === 'compare' ? res : (res.result ? _normalizeIncomingResult(res.result) : res);
    return { id: 'mcp-job', status: 'done', params: body, result: out };
  }
  throw new Error('unsupported in MCP view');
}

async function api(path, options = {}) {
  if (IS_MCP_APP) return _mcpRoute(path, options);
  const init = { method: options.method || 'GET', headers: { ...(options.headers || {}) } };
  if (options.body) { init.body = JSON.stringify(options.body); init.headers['Content-Type'] = 'application/json'; }
  const response = await fetch(path, init);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(data.error || response.statusText), { status: response.status, data });
  return data;
}

/* ---------- top bar ---------- */
function toggle(name, values, current, label) {
  return values.map((value) => `<button data-action="${name}" data-value="${value}" aria-pressed="${value === current}">${esc(label(value))}</button>`).join('');
}
function renderTop() {
  document.documentElement.lang = S.lang;
  document.documentElement.dataset.theme = S.theme;
  const searching = S.mode === 'company' || S.mode === 'keyword';
  $('#modes').innerHTML = [searching ? S.mode : 'company', 'compare', 'news'].map((mode, i) => `<button data-action="${i || !searching ? 'mode' : 'home'}" data-value="${mode}" aria-current="${mode === S.mode}">${esc(t(i ? `mode.${mode}` : 'button.search'))}</button>`).join('');
  $('.brand').setAttribute('aria-label', t('home.go'));
  const conn = $('#conn-pill');
  if (conn) {
    if (IS_MCP_APP) {
      conn.innerHTML = `<span class="conn-pill ok"><i class="conn-dot"></i>${esc(t('conn.mcp'))}</span>`;
    } else if (S.link.quick && S.link.quick.claude && S.link.mcp === 'connected' && S.link.quick.skills && S.link.quick.skills.installed) {
      conn.innerHTML = `<span class="conn-pill ok"><i class="conn-dot"></i>${esc(t('conn.ok'))}</span>`;
    } else {
      conn.innerHTML = `<button type="button" class="conn-pill" data-action="conn-open"><i class="conn-dot"></i>${esc(t('conn.setup'))}</button>`;
    }
  }
  const tut = $('#tut-btn');
  if (tut) tut.textContent = t('tut.btn');
  const langEl = $('#lang');
  if (langEl) {
    langEl.setAttribute('aria-label', t('lang.label'));
    langEl.innerHTML = toggle('lang', ['it', 'en'], S.lang, (v) => v.toUpperCase());
  }
  const sky = $('#theme .sky') || $('#theme').appendChild(document.createElement('button'));
  if (!sky.className) { sky.type = 'button'; sky.className = 'sky'; sky.dataset.action = 'theme'; sky.setAttribute('role', 'switch'); sky.innerHTML = '<svg viewBox="0 0 64 32" aria-hidden="true"><g class="stars"><circle cx="13" cy="9" r="1.3"/><circle cx="22" cy="18" r="1.7"/><circle cx="11" cy="22" r="1"/><circle cx="30" cy="8" r="1"/></g><path class="cloud" d="M37 25a5 5 0 0 1 1-9.900 7 7 0 0 1 13-1.500 6 6 0 0 1 3 11.400z"/></svg><i></i>'; }
  sky.setAttribute('aria-label', t('theme.night')); sky.title = t(`theme.${S.theme}`);
  sky.setAttribute('aria-checked', S.theme === 'dark'); sky.dataset.value = S.theme === 'dark' ? 'light' : 'dark';
}

/* ---------- search band ---------- */
/* Meta publishes audience and reach for ads delivered in these countries. */
const WITH_REACH = 'AT BE BG CY CZ DE DK EE ES FI FR GB GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split(' ');
const NO_ONE = 'AQ BV GS HM IO TF UM'.split(' ');
function setCountry(value) {
  S.country = value;
}
function countryOptions(selected) {
  const rows = (codes) => codes.map((code) => [region(code), code]).sort((a, b) => a[0].localeCompare(b[0], S.lang))
    .map(([name, code]) => `<option value="${code}"${code === selected ? ' selected' : ''}>${esc(name)}</option>`).join('');
  return `<optgroup label="${esc(t('country.reach'))}">${rows(WITH_REACH)}</optgroup><optgroup label="${esc(t('country.rest'))}">${rows(ISO.filter((code) => !WITH_REACH.includes(code) && !NO_ONE.includes(code)))}</optgroup>`;
}
/* A product is sold in one country: an area is not a market. */
const homeMarket = () => (S.country === 'EU' ? 'IT' : S.country);
function hasModeResult(mode = S.mode) {
  if (!S.result || S.resultMode !== mode) return false;
  return mode === 'compare' ? Boolean(S.result.comparison) : Boolean((S.result.ads || []).length);
}
function hasModeJob(mode = S.mode) {
  return Boolean(S.job && S.job.params && S.job.params.mode === mode);
}
function hasModeBusy(mode = S.mode) {
  return Boolean(S.busy && S.busyMode === mode);
}
function noticeText() {
  if (!S.notice) return '';
  return S.notice.key ? t(S.notice.key, S.notice.vars) : (S.notice.text || '');
}
function noticeBannerHtml() {
  if (!S.notice) return '';
  const btn = S.notice.canRetryAll
    ? `<button type="button" class="btn small" data-action="retry-all">${esc(t('button.retry_all'))}</button>`
    : '';
  return `<div class="notice-banner${S.notice.err ? ' err' : ''}" role="status"><p class="notice${S.notice.err ? ' err' : ''}">${esc(noticeText())}</p>${btn}</div>`;
}
function isSearchCollapsed() {
  return !S.home && (S.mode === 'keyword' || S.mode === 'company')
    && Boolean(hasModeBusy() || hasModeJob() || hasModeResult())
    && !S.searchExpandedManual;
}
/* ---------- the opening screen: one question, one field, and the saved ads as a scene ---------- */
const choosing = () => Boolean(S.mode === 'company' ? S.pages : S.mode === 'compare' && S.cmp);
const onStage = () => ['company', 'keyword', 'compare'].includes(S.mode) && (choosing() || !hasModeResult() || (S.home && S.mode !== 'compare'));
const CALM = window.matchMedia('(prefers-reduced-motion: reduce)');
const SETTLE = 'cubic-bezier(.22, 1, .36, 1)', TRAVEL = 'cubic-bezier(.77, 0, .175, 1)';
let wallAds = null;                          // null until the saved ads are read; [] when there are none
let stageDots = [];                          // where the dots of the drawing were when the search started
let askFrom = null;                          // where the typed name was when the search started
/* Before the first search: drawn products, never real brands and never a figure. */
const WALL_ART = ['<circle cx="29" cy="52" r="19"/><circle cx="71" cy="52" r="19"/><path class="l" d="M46 47q4-5 8 0M11 46 4 40M89 46l7-6"/>',
  '<path d="M42 10h16v16q14 7 14 22v42H28V48q0-15 14-22z"/><path class="b" d="M28 56h44v20H28z"/>',
  '<path d="M8 66V42q12 6 22-10l34 24q26 3 28 14v6H8z"/><path class="l" d="M36 37l-7 8M45 43l-7 8M54 50l-7 8M8 76h84"/>',
  '<path d="M20 34h52v26q0 22-26 22T20 60z"/><path class="l" d="M72 42h8q9 0 9 9t-9 9h-9M36 14q-6 6 0 12M54 14q-6 6 0 12"/>',
  '<path d="M38 4h24l3 24H35zM35 72h30l-3 24H38z"/><circle cx="50" cy="50" r="27"/><path class="l" d="M50 34v16l11 7"/>',
  '<path d="M34 10h32l18 38H16z"/><path class="l" d="M50 48v38M32 88h36"/>',
  '<path d="M14 38h72l-7 50H21z"/><path class="l" d="M34 48V30q0-18 16-18t16 18v18"/>',
  '<path class="l" d="M16 62V50q0-34 34-34t34 34v12"/><rect x="8" y="54" width="20" height="32" rx="9"/><rect x="72" y="54" width="20" height="32" rx="9"/>',
  '<path d="M26 12h11v34h31q7 0 7 8v12H26z"/><path class="l" d="M31 66v24M70 66v24"/>'];
const WALL_INK = [['#1f4bd8', '#ffd2dd', '#f2688f'], ['#f7c948', '#17324d', '#e4572e'], ['#f3ece2', '#b5452c', '#17324d'], ['#0f5c4d', '#f7dfae', '#ef8354'],
  ['#ee7a5b', '#fff1e0', '#4b1d3f'], ['#bfd7ea', '#0b3954', '#ff6663'], ['#4b1d3f', '#f6b8c8', '#f7c948'], ['#e8e4f3', '#4338a8', '#f2688f']];
const wallDrawing = (i, at = '') => {
  const [ground, ink, mark] = WALL_INK[i * 5 % 8], art = WALL_ART[(i * 4 + (i >> 3)) % 9];
  return at ? `<svg ${at} viewBox="-28 -28 156 156" fill="${ink}"><rect x="-28" y="-28" width="156" height="156" rx="20" fill="${ground}"/>${art.replaceAll('class="b"', `fill="${mark}"`).replaceAll('class="l"', `fill="none" stroke="${mark}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"`)}</svg>`
    : `<svg viewBox="-28 -28 156 156" preserveAspectRatio="xMidYMid slice" style="background:${ground};--i:${ink};--m:${mark}">${art}</svg>`;
};
/* web only */
/* Places on a grid of cols x rows with a clear block for the panel: the longest-running ads take 3x3, then 2x2, then one cell. */
function wallPlan(cols, rows, hole, n) {
  const taken = new Uint8Array(cols * rows), out = [];
  const fits = (x, y, k) => { for (let v = y; v < y + k; v++) for (let u = x; u < x + k; u++) if (u >= cols || v >= rows || taken[v * cols + u]) return false; return true; };
  const take = (x, y, w, h) => { for (let v = y; v < y + h; v++) for (let u = x; u < x + w; u++) taken[v * cols + u] = 1; };
  take(hole.x, hole.y, hole.w, hole.h);
  let free = cols * rows - hole.w * hole.h;
  const place = (k) => {
    let best = null, far = -1;
    for (let y = 0; y <= rows - k; y++) for (let x = 0; x <= cols - k; x++) {
      if (!fits(x, y, k)) continue;
      const gap = out.reduce((m, o) => Math.min(m, Math.hypot(o.x + o.k / 2 - x - k / 2, (o.y + o.k / 2 - y - k / 2) * 1.3)), 99) + ((x * 7 + y * 11) % 5) / 20;
      if (gap > far) { far = gap; best = { x, y, k }; }
    }
    if (best) { out.push(best); take(best.x, best.y, k, k); free -= k * k; }
    return best;
  };
  for (let i = 0; i < Math.round(cols / 4) && place(3);) i++;
  for (let i = 0; (i < cols * .7 || free > n - out.length) && place(2);) i++;
  const small = [];
  for (let v = 0; v < rows; v++) for (let u = 0; u < cols; u++) if (!taken[v * cols + u]) small.push({ x: u, y: v, k: 1 });
  small.sort((a, b) => (a.x * 37 + a.y * 53) % 41 - (b.x * 37 + b.y * 53) % 41);
  return out.concat(small).slice(0, n);
}
/* end web only */
function renderWall() {
  const box = $('#wall'), on = onStage(), busy = (hasModeJob() || hasModeBusy()) && !choosing();
  document.body.classList.toggle('stage', on); document.body.classList.toggle('low', window.innerHeight < 780);
  const panel = on && (busy ? $('.live-stepper') : $('#search .home'));
  const scene = !panel || !wallAds ? '' : busy ? 'wall' : 'dots';
  document.body.dataset.scene = scene;
  if (scene !== 'wall') { box.innerHTML = ''; box.dataset.plan = ''; }
  if (!scene) { peek(); stageMotion(0, 0); return; }
  const top = $('.topbar').offsetHeight, width = document.documentElement.clientWidth, room = window.innerHeight - top;
  if (scene === 'dots') {
    const low = width < 640 ? 170 : 150, foot = Math.max(low, Math.min(room - panel.offsetHeight - 30, room * .36, 330)), height = Math.max(room, panel.offsetHeight + foot + 16);
    document.body.style.setProperty('--ask', `${top + 8 + Math.max(0, (height - foot - 16 - panel.offsetHeight) * .5)}px`);
    document.body.style.setProperty('--stage', `${height}px`);
    if (!document.body.dataset.seen) { document.body.dataset.seen = 1; document.body.classList.add('opening'); setTimeout(() => document.body.classList.remove('opening'), 1200); }
    stageMotion(top + height - foot, foot);
    return wallLight();
  }
  if (IS_MCP_APP) { panel.style.top = `${top + 60}px`; return; }
/* web only */
  const cols = width < 640 ? 6 : width < 1000 ? 10 : 16, cell = width / cols, wide = cols === 16 ? 10 : cols === 10 ? 8 : 6;
  panel.style.width = `${cell * wide}px`;
  const need = Math.ceil((panel.offsetHeight + 8) / (cell * .94)), rows = Math.max(need + (cols === 6 ? 4 : 2), Math.round(room / cell)), tall = Math.max(cell * .94, room / rows);
  const hole = { x: (cols - wide) / 2, y: Math.floor((rows - need) / 2), w: wide, h: need }, height = tall * rows;
  panel.style.top = `${top + tall * hole.y + (tall * need - panel.offsetHeight) / 2}px`;
  document.body.style.setProperty('--stage', `${height}px`);
  const plan = wallPlan(cols, rows, hole, wallAds.length || 999).map(({ x, y, k }) => ({ x: x * cell, y: y * tall, w: k * cell, h: k * tall }));
  const key = [Math.round(width), Math.round(height), plan.length, S.lang].join();
  if (box.dataset.plan === key) return wallLight();
  box.dataset.plan = key; box.style.top = `${top}px`;
  peek(); stageMotion(0, 0, plan.length);
  box.innerHTML = plan.map((p, i) => `<span style="left:${p.x.toFixed(1)}px;top:${p.y.toFixed(1)}px;width:${p.w.toFixed(1)}px;height:${p.h.toFixed(1)}px">${wallAds[i] ? `<img src="${esc(wallAds[i].src)}" alt="" decoding="async">` : wallDrawing(i)}</span>`).join('');
  wallLight();
  if (!CALM.matches) wallArrive(plan.length);
/* end web only */
}
/* web only */
/* A search starts: every dot of the drawing opens into a picture, and the typed name grows into the title. */
function wallArrive(count) {
  [...$('#wall').children].forEach((el, i) => {
    const old = stageDots[i], now = old && el.getBoundingClientRect();
    if (old) el.animate([{ transformOrigin: '0 0', transform: `translate(${old.left - now.left}px, ${old.top - now.top}px) scale(${old.width / now.width}, ${old.height / now.height})` }, { transformOrigin: '0 0', transform: 'none' }],
      { duration: 820, delay: (i * 29) % count * 3, easing: TRAVEL, fill: 'backwards' });
    else el.animate([{ opacity: 0, transform: 'scale(.94)' }, { opacity: 1, transform: 'none' }], { duration: 620, delay: (i * 29) % count * 7, easing: SETTLE, fill: 'backwards', composite: 'accumulate' });
  });
  stageDots = [];
  const title = askFrom && $('.live-stepper h2');
  if (title) {
    const now = title.getBoundingClientRect(), k = askFrom.size / parseFloat(getComputedStyle(title).fontSize);
    title.animate([{ transformOrigin: '0 0', transform: `translate(${askFrom.left - now.left}px, ${askFrom.top - now.top}px) scale(${k})` }, { transformOrigin: '0 0', transform: 'none' }], { duration: 620, easing: TRAVEL, fill: 'backwards' });
    askFrom = null;
  }
}
/* end web only */
/* The moving drawing (motion.js) in the strip under the field. The embedded page is built without it. */
function stageMotion(top, height, dots = 0) {
/* web only */
  const strip = $('#scene');
  if (!height) {
    stageDots = dots ? Motion.places(dots) : [];
    if (strip.dataset.key) { strip.dataset.key = ''; Motion.stop(); strip.replaceChildren(); }
    return;
  }
  strip.style.top = `${top}px`;
  const key = [document.documentElement.clientWidth, Math.round(height), S.theme].join();
  if (strip.dataset.key === key) return;
  const from = strip.dataset.key && Motion.now(); strip.dataset.key = key; strip.style.height = `${height}px`;
  const tone = (name) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim(), dark = S.theme === 'dark';
  const hex = tone('text').match(/[0-9a-f]{2}/gi).map((v) => parseInt(v, 16) / 255);
  Motion.start(strip, { page: tone('page'), ink: tone('text'), soft: tone('muted-soft'), accent: tone('accent'), women: tone('women'), men: tone('men'), bar: dark ? '#46506a' : '#b9b4a8', waveInk: hex,
    art: (i, x, y, size) => wallDrawing(i, `x="${x}" y="${y}" width="${size}" height="${size}"`) },
  { calm: CALM.matches, from, say: (name) => { if (name === 'wave') return; S.drawn = name; if (!$('#wall').childElementCount) wallSay(); } });
/* end web only */
}
/* What is lit: the ads of the company being typed, or a share of the wall while a search runs. */
function wallLight(share) {
/* web only */
  const box = $('#wall'), all = [...box.children];
  if (hasModeJob() || hasModeBusy()) {
    if (share != null) box.dataset.share = share;
    const lit = all.length * (Number(box.dataset.share) || .06);
    box.classList.add('dim'); all.forEach((el, i) => el.classList.toggle('lit', (i * 29) % all.length < lit));
    return;
  }
  box.dataset.share = '';
  const words = (S.mode === 'company' ? [S.company] : S.mode === 'compare' ? [S.companyB, S.company] : []).map((name) => name.trim().toLowerCase()).filter((name) => name.length > 1);
  const ad = words.map((word) => wallAds.find((row) => row.name.toLowerCase().includes(word))).find(Boolean);
  wallSay(ad); peek(ad);
/* end web only */
}
/* Under the field: what the drawing shows, or the saved ad of the company being typed. */
const wallNote = (ad) => (IS_MCP_APP ? '' : ad ? t(ad.active ? 'wall.active' : 'wall.ran', { name: ad.name, days: days(ad.days), date: day(ad.taken_at) }) : S.drawn ? t(`scene.${S.drawn}`) : '');
function wallSay(ad) {
/* web only */
  const note = $('.stage-note span'), text = wallNote(ad);
  if (note && note.textContent !== text) { note.textContent = text; if (text) appear('.stage-note span'); }
/* end web only */
}
/* The picture of the saved ad of the company being typed rises from the drawing, which turns into a calm wave. */
function peek(ad) {
/* web only */
  const card = $('#peek'), strip = $('#scene');
  if (ad && card.dataset.value !== ad.src) { card.dataset.value = ad.src; card.innerHTML = `<img src="${esc(ad.src)}" alt="">`; }
  if (strip) { card.style.top = `${parseFloat(strip.style.top) + (parseFloat(strip.style.height) - 148) / 2}px`; Motion.hold(Boolean(ad)); }
  card.className = ad ? 'on' : '';
/* end web only */
}
async function loadWall() {
  if (!IS_MCP_APP) try { wallAds = (await api('/api/wall')).ads; } catch { /* drawn products instead */ }
  wallAds = wallAds || [];
  renderWall();
}
/* web only */
document.addEventListener('pointermove', (event) => { if (event.pointerType !== 'touch') Motion.point(event.clientX, event.clientY); });
/* end web only */
window.addEventListener('resize', () => { if (onStage()) renderWall(); });
/* web only */
/* The new ads take the largest places on the wall, then travel to the top of their report. */
async function land(seq) {
  if (Now.can(S.result)) { Now.gather(); return render(); }     // its dots make the passage
  const tiles = [...$('#wall').children].slice(0, 3).map((el) => el.firstElementChild), top = ((S.result && S.result.ads) || []).filter((ad) => ad.thumbnail && ad.thumbnail.startsWith('/')).slice(0, 3);
  if (CALM.matches || !document.startViewTransition || document.hidden || document.body.dataset.scene !== 'wall' || S.resultMode === 'compare' || !top.length || tiles.length < 3) return render();
  const pictures = await Promise.race([Promise.all(top.map((ad) => { const img = new Image(); img.src = ad.thumbnail; return img.decode().then(() => img, () => null); })), sleep(900).then(() => [])]);
  if (S.searchSeq !== seq) return;
  const shown = pictures.map((img, i) => { if (!img) return null; tiles[i].replaceWith(img); return img; });
  $('#wall').classList.add('dim'); [...$('#wall').children].forEach((el) => el.classList.toggle('lit', shown.includes(el.firstElementChild)));
  await sleep(520);
  if (S.searchSeq !== seq) return;
  const name = (els) => els.forEach((el, i) => { if (el) el.style.viewTransitionName = `top-${i}`; });
  name(shown);
  const move = document.startViewTransition(() => { render(); window.scrollTo({ top: 0, behavior: 'instant' }); name([...document.querySelectorAll('.top-card-thumb')]); });
  move.finished.catch(() => {}).then(() => document.querySelectorAll('.top-card-thumb').forEach((el) => { el.style.viewTransitionName = ''; }));
  move.ready.catch(() => {});
  return move.updateCallbackDone;
}
/* end web only */
/* Everything that can stay as it is: depth, level, assistant. */
function optionsHtml(locked) {
  return `<div class="opts-back" data-action="opts-close"></div><aside class="opts" role="dialog" aria-label="${esc(t('home.opts'))}"><header><h2>${esc(t('home.opts'))}</h2><button type="button" class="btn quiet small" data-action="opts-close">${esc(t('button.close'))}</button></header>
  <div class="options">
    <span>${esc(t('deep.before'))}</span>
    <div class="switch" role="group">${toggle('deep', S.deepChoices, S.deep, String)}</div>
    <span>${esc(t('deep.after'))}${S.estimate && S.estimate.seconds ? ` · ${esc(t('deep.time', { time: dur(S.estimate.seconds) }))}` : ''}</span>
  </div>
  <div class="levels-head"><h2>${esc(t('lv.title'))}</h2><p>${esc(t('lv.sub'))}</p></div>
  <div class="levels">${levelRows()}</div>
  ${IS_MCP_APP ? '' : `<details class="way" ${S.wayOpen ?? S.level !== 'data' ? 'open' : ''}><summary><h2 class="way-title">${esc(t('way.title'))}</h2><p class="way-lead">${esc(t('way.lead'))}</p></summary><section id="way"></section></details>`}</aside>`;
}
/* What the chosen level gives back, in one sentence, with the one thing it still needs. */
function askGetHtml() {
  if (S.mode === 'compare') return esc(t('ask.get.compare'));
  const time = S.estimate && S.estimate.seconds ? ` ${esc(t('ask.time', { time: about(S.estimate.seconds) }))}` : '';
  const need = S.level === 'plan' ? `<button type="button" class="linklike" data-action="project">${esc(t(S.project ? 'ask.see.project' : 'ask.need.project'))}</button>` : '';
  return `${esc(t(`ask.get.${S.level}`))}${time} ${need}`;
}
const about = (seconds) => t(seconds < 90 ? 'time.one' : 'time.some', { n: num(Math.round(seconds / 60)) });
/* How many ads are opened one by one: what that means, what it costs, and a picture of the share. */
function deepMenu() {
  return `<div class="lmenu" role="menu" aria-label="${esc(t('deep.ask'))}"><p class="lmenu-lead"><strong>${esc(t('deep.ask'))}</strong>${esc(t('deep.why'))}</p>${S.deepChoices.map((n, i) => `<div class="pick-row"><button type="button" role="menuitemradio" aria-checked="${S.deep === n}" data-action="deep-pick" data-value="${n}">
      <strong>${esc(t('deep.first', { n: num(n) }))}<span>${esc(t(`deep.kind.${Math.min(i, 2)}`))}</span></strong><i class="ticks" aria-hidden="true"><i style="width:${100 * n / Math.max(...S.deepChoices)}%"></i></i>${S.deepTimes[n] ? `<small>${esc(about(S.deepTimes[n]))}</small>` : ''}</button></div>`).join('')}</div>`;
}
/* web only */
/* Three questions side by side: what a level answers, a drawing of what comes back, when it is the right one, what it needs. */
function levelArt(level) {
  const inside = level === 'data' ? [[5, 132, 96], [7, 104, 81], [4, 74, 66], [1, 44, 48]].map(([art, w, score], i) => `${wallDrawing(art, `x="0" y="${i * 26}" width="22" height="22"`)}<rect class="t" x="32" y="${i * 26 + 7}" width="140" height="8" rx="2"/><rect class="${i ? 'm' : 'a'} grow" style="--i:${i}" x="32" y="${i * 26 + 7}" width="${w}" height="8" rx="2"/><text x="182" y="${i * 26 + 15}">${score}</text>`).join('')
    : level === 'analysis' ? [[86, 30], [22, 58], [68, 34]].map(([mine, other], i) => `<rect class="t" x="0" y="${16 + i * 34}" width="202" height="2"/><circle class="ring show" style="--i:${i}" cx="${other * 2}" cy="${17 + i * 34}" r="6"/><circle class="show" style="--i:${i + 1}" cx="${mine * 2}" cy="${17 + i * 34}" r="8"/>`).join('')
      : `${Array.from({ length: 100 }, (_, i) => `<rect class="${i < 38 ? 'm' : 't'}" x="${i % 20 * 10.2}" y="${Math.floor(i / 20) * 10.2}" width="7.500" height="7.500" rx="1.500"/>`).join('')}<rect class="t" x="0" y="72" width="202" height="8" rx="2"/><rect class="a grow" style="--i:3" x="0" y="72" width="138" height="8" rx="2"/><path class="stop" d="M138 62v28"/>`;
  return `<svg class="lv-art" viewBox="0 0 206 104" aria-hidden="true">${inside}</svg>`;
}
/* end web only */
/* The embedded page lists the countries in a plain field; the app opens its own menu. */
const countryField = (locked) => (IS_MCP_APP ? `<label class="field"><span>${esc(t('field.country'))}</span><select data-bind="country" ${locked ? 'disabled' : ''}><option value="EU">${esc(t('country.eu'))}</option>${countryOptions(S.country)}</select></label>`
  : `<div class="pick-wrap wide"><button type="button" class="ask-country" data-action="country-menu" aria-label="${esc(`${t('field.country')}: ${region(S.country)}`)}" aria-haspopup="dialog" aria-expanded="${S.pick === 'country'}" ${locked ? 'disabled' : ''}>${S.country === 'EU' ? FLAGS : ''}${esc(region(S.country))}</button>${S.pick === 'country' ? countryMenu() : ''}</div>`);
function levelMenu() {
  return `<div class="lmenu levels3" role="menu" aria-label="${esc(t('lv.ask'))}"><p class="lmenu-lead"><strong>${esc(t('lv.ask'))}</strong>${esc(t('lv.why'))}</p><div class="lv3">${LEVELS.map((level) => `<div class="pick-row"><button type="button" role="menuitemradio" aria-checked="${S.level === level}" data-action="level-pick" data-value="${level}">
      <small>${esc(t(`level.${level}`))}, ${esc(t(`ask.level.${level}`).toLowerCase())}</small>${IS_MCP_APP ? '' : levelArt(level)}<strong>${esc(t(`lv.q.${level}`))}</strong><span>${esc(t(`lv.get.${level}`))}</span>
      <span><b>${esc(t('lv.when'))}</b> ${esc(t(`lv.when.${level}`))}</span><span><b>${esc(t('lv.need'))}</b> ${esc(t(`lv.need.${level}`))}</span></button>
      <button type="button" class="pick-help" data-action="level-help" data-value="${level}" aria-label="${esc(t('ask.help', { level: t(`level.${level}`).toLowerCase() }))}">?</button></div>`).join('')}</div>
    <button type="button" class="pick-more" data-action="opts">${esc(t('ask.more'))}</button></div>`;
}
/* web only */
/* The flags of the area: twelve stars, and the crosses of the United Kingdom. */
const FLAGS = `<svg class="flags" viewBox="0 0 50 30" aria-hidden="true"><defs><clipPath id="uk"><circle cx="35" cy="15" r="13"/></clipPath></defs><g clip-path="url(#uk)"><path fill="#012169" d="M9 0h52v30H9z"/><path stroke="#fff" stroke-width="5.5" d="M9 0l52 30M61 0L9 30"/><path stroke="#c8102e" stroke-width="2" d="M9 0l52 30M61 0L9 30"/><path stroke="#fff" stroke-width="9" d="M35 0v30M9 15h52"/><path stroke="#c8102e" stroke-width="5" d="M35 0v30M9 15h52"/></g><circle class="cut" cx="15" cy="15" r="15"/><circle cx="15" cy="15" r="13" fill="#039"/><g fill="#fc0">${Array.from({ length: 12 }, (_, i) => { const a = i * Math.PI / 6, x = 15 + 8.4 * Math.sin(a), y = 15 - 8.4 * Math.cos(a); return `<path d="M${Array.from({ length: 10 }, (_, k) => { const b = k * Math.PI / 5, r = k % 2 ? .7 : 1.8; return `${(x + r * Math.sin(b)).toFixed(2)} ${(y - r * Math.cos(b)).toFixed(2)}`; }).join('L')}z"/>`; }).join('')}</g></svg>`;
function countryMenu() {
  const row = (code) => `<button type="button" aria-pressed="${S.country === code}" data-action="country-pick" data-value="${code}">${esc(region(code))}</button>`;
  const rows = (codes) => codes.map((code) => [region(code), code]).sort((a, b) => a[0].localeCompare(b[0], S.lang)).map(([, code]) => row(code)).join('');
  return `<div class="lmenu places" role="dialog" aria-label="${esc(t('field.country'))}">
    <button type="button" class="area" aria-pressed="${S.country === 'EU'}" data-action="country-pick" data-value="EU">${FLAGS}<span><strong>${esc(t('country.eu.long'))}</strong><span>${esc(t('country.eu.d'))}</span></span></button>
    <input type="text" id="place-find" placeholder="${esc(t('country.find'))}" aria-label="${esc(t('country.find'))}" autocomplete="off" spellcheck="false">
    <div class="place-list"><section><h3>${esc(t('country.one'))}</h3><div>${rows(WITH_REACH)}</div></section>
    <section><h3>${esc(t('country.world'))}</h3><p>${esc(t('country.world.d'))}</p><div>${rows(ISO.filter((code) => !WITH_REACH.includes(code) && !NO_ONE.includes(code)))}</div></section><p class="none" hidden>${esc(t('country.none'))}</p></div></div>`;
}
const plainName = (text) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
function filterPlaces(text) {
  const want = plainName(text), menu = $('.places');
  menu.querySelectorAll('.place-list button').forEach((el) => { el.hidden = Boolean(want) && !plainName(el.textContent).split(/[ -]/).some((word, i, all) => all.slice(i).join(' ').startsWith(want)); });
  let left = 0;
  menu.querySelectorAll('section').forEach((el) => { const some = el.querySelectorAll('button:not([hidden])').length; el.hidden = !some; left += some; });
  menu.querySelector('.none').hidden = left > 0;
}
/* end web only */
function renderSearch() {
  const held = document.activeElement, bound = held && $('#search').contains(held) && held.dataset.bind, caret = bound && held.selectionStart;
  renderSearchBand();
  const back = bound && $(`#search [data-bind="${bound}"]`);
  if (back && !back.disabled && document.activeElement !== back) { back.focus({ preventScroll: true }); if (caret != null && back.setSelectionRange) back.setSelectionRange(caret, caret); }
}
function renderSearchBand() {
  const active = S.mode === 'keyword' || S.mode === 'company';
/* web only */
  if (isSearchCollapsed() && S.resultMode === S.mode && (Now.can(S.result) || Others.can(S.result)) && !S.job && !S.busy) { $('#search').innerHTML = noticeBannerHtml(); return; }     // its first screen carries the same controls
  if (S.mode === 'news' || S.mode === 'compare' && !S.home && !S.searchExpandedManual && hasModeResult('compare') && !S.cmp && !S.job && !S.busy) { $('#search').innerHTML = S.mode === 'news' ? '' : noticeBannerHtml(); return; }
/* end web only */
  if (isSearchCollapsed()) {
    const label = (S.result && S.resultMode === S.mode)
      ? ((S.result.page && S.result.page.name) || S.result.query || S.company || S.query)
      : (S.mode === 'company' ? (S.company || t('mode.company')) : (S.query || t('mode.keyword')));
    const projBtn = S.level === 'plan' ? `<button class="linklike compact-pill" data-action="project">${esc(t('ask.see.project'))}</button>` : '';
    const freshBtn = S.result && S.resultMode === S.mode && !S.job && !S.busy
      ? `<button class="btn quiet small" data-action="search-fresh">${esc(t('search.fresh'))}</button>` : '';
    const isAllHist = Boolean(S.result && S.result.request && S.result.request.active_status === 'all');
    const histBtn = S.result && S.resultMode === 'company' && !S.job && !S.busy
      ? `<button class="btn quiet small" data-action="${isAllHist ? 'retry-active' : 'retry-all'}">${esc(t(isAllHist ? 'button.only_active' : 'button.include_ended_short'))}</button>` : '';
    $('#search').innerHTML = `<div class="search-compact">
      <span class="compact-title">${esc(label || t(`mode.${S.mode}`))}</span>
      <div class="compact-pills">
        <span class="compact-pill">${esc(region(S.country))}</span>
        <span class="compact-pill">${esc(t(`level.${S.tab === 'strategy' ? S.stratLevel : S.level}`))}</span>
        <span class="compact-pill">${esc(`${num(S.deep)} ${t('deep.after')}`)}</span>
        ${projBtn}
      </div>
      <div class="compact-actions">${histBtn}${freshBtn}<button class="btn quiet small" data-action="search-expand">${esc(t('search.edit'))}</button></div>
    </div>`;
    return;
  }
  if (S.mode === 'news') {
    $('#search').innerHTML = `<div class="search-in"><div class="search-head"><div><h1>${esc(t('mode.news'))}</h1><p>${esc(t('news.lead'))}</p></div></div></div>`;
    return;
  }
  if (choosing() && !S.job && !S.busy) { $('#search').innerHTML = chooserHtml(); hydrateMcpImages(); return; }
  const locked = Boolean(S.job || S.busy), two = S.mode === 'compare';
  if (two && (hasModeJob() || hasModeBusy())) { $('#search').innerHTML = ''; return; }
  const back = S.home && hasModeResult() ? `<button type="button" class="linklike" data-action="home-back">${esc(t('home.back', { name: (S.result.page && S.result.page.name) || S.result.query || '' }))}</button>` : '';
  const saved = locked || two ? [] : (S.history || []).slice(0, 3);
  const scroll = $('.opts') ? $('.opts').scrollTop : 0;
  const input = (bind, label, hint) => `<label class="field"><span>${esc(t(label))}</span><input type="text" data-bind="${bind}" value="${esc(S[bind])}" placeholder="${esc(t(hint || label))}" ${locked ? 'disabled' : ''} autocomplete="off" spellcheck="false"></label>`;
  $('#search').innerHTML = `<div class="search-in home">
  <div class="kinds" role="group" aria-label="${esc(t('home.kind'))}">${['company', 'keyword', 'compare'].map((mode) => `<button type="button" data-action="mode" data-value="${mode}" aria-pressed="${mode === S.mode}" ${locked ? 'disabled' : ''}>${esc(t(mode === 'compare' ? 'ask.two' : `news.kind.${mode}`))}</button>`).join('')}</div>
  <h1>${esc(t(`home.ask.${S.mode}`))}</h1>
  <div class="fields${two ? ' two' : ''}">
    <div class="ask-names">${two ? input('company', 'field.companyA') + input('companyB', 'field.companyB') : S.mode === 'company' ? input('company', 'field.company') : input('query', 'field.keyword', 'field.keyword.hint')}</div>
    <div class="ask-row">
      ${countryField(locked)}
      ${two ? '' : `<div class="pick-wrap wide"><button type="button" class="ask-level" data-action="level-menu" aria-haspopup="menu" aria-expanded="${S.pick === 'level'}" ${locked ? 'disabled' : ''}>${esc(t(`level.${S.level}`))} <span>${esc(t(`ask.level.${S.level}`))}</span></button>${S.pick === 'level' ? levelMenu() : ''}</div>`}
      <div class="pick-wrap"><button type="button" class="ask-depth" data-action="deep-menu" aria-haspopup="menu" aria-expanded="${S.pick === 'deep'}" ${locked ? 'disabled' : ''}>${esc(t('deep.btn'))} <span>${esc(t('deep.first', { n: num(S.deep) }).toLowerCase())}</span></button>${S.pick === 'deep' ? deepMenu() : ''}</div>
      <button class="btn" data-action="submit" ${locked ? 'disabled' : ''}>${esc(t(two ? 'button.compare' : 'button.search'))}</button>
    </div>
  </div>
  <p class="ask-get" aria-live="polite">${askGetHtml()}</p>
  ${noticeBannerHtml()}
  <div class="stage-row">${saved.length ? `<span>${esc(t('search.quick.label'))}</span>${saved.map((row) => `<button type="button" data-action="quick-reopen" data-value="${esc(row.key)}">${esc(row.label)}${saved.some((other) => other !== row && other.label === row.label) ? ` <small>${esc(region(row.country))}</small>` : ''}</button>`).join('')}` : ''}${back}</div>
  ${IS_MCP_APP ? '' : helpersHtml()}
  ${onStage() && !IS_MCP_APP ? `<p class="stage-note"><span>${esc(wallNote())}</span>${CALM.matches ? '' : `<button type="button" data-action="still" aria-label="${esc(t(S.still ? 'scene.go' : 'scene.stop'))}" title="${esc(t(S.still ? 'scene.go' : 'scene.stop'))}"><svg viewBox="0 0 12 12" aria-hidden="true"><path d="${S.still ? 'M3 1.500l7.500 4.500L3 10.500z' : 'M2.500 1.500h2.500v9H2.500zM7 1.500h2.500v9H7z'}"/></svg></button>`}</p>` : ''}</div>${S.opts ? optionsHtml(locked) : ''}`;
  if (S.opts) { $('.opts').scrollTop = scroll; if (!IS_MCP_APP) renderWay(); }
}
const _EUR_MARKETS = new Set(['EU','AT','BE','BG','CY','DE','EE','ES','FI','FR','GR','HR','IE','IT','LT','LU','LV','MT','NL','PT','SI','SK']);
function simMoney(val, isEur) {
  const s = num(val);
  if (!isEur) return s;
  return S.lang === 'it' ? `${s} €` : `€${s}`;
}
function levelRows() {
  return LEVELS.map((level, index) => {
    const chosen = S.level === level, open = chosen && S.levelOpen;
    return `<div class="lvl${open ? ' open' : ''}${chosen ? ' chosen' : ''}">
      <button class="lvl-head" data-action="lv-toggle" data-value="${level}" aria-expanded="${open}" aria-current="${chosen}" aria-controls="lv-${level}">
        <span class="lvl-n">${index + 1}</span>
        <span class="lvl-t"><strong>${esc(t(`lv.${level}.title`))}</strong><span>${esc(t(`lv.${level}.sub`))}</span></span>
        <span class="lvl-tag">${esc(t(`lv.${level}.tag`))}</span>
        <span class="lvl-arrow" aria-hidden="true"></span>
      </button>
      <div class="lvl-body" id="lv-${level}" ${open ? '' : 'hidden'}><ol>${[1, 2, 3].map((n) => `<li>${esc(t(`tut.step.${level}.${n}`))}</li>`).join('')}</ol></div>
    </div>`;
  }).join('');
}

/* ---------- connection to Claude Code ---------- */
/* web only: the embedded page is built without these lines */
const INSTALL_URL = 'https://claude.com/product/claude-code';
function linkStates() {
  const { quick, mcp } = S.link;
  const claude = !quick ? 'checking' : quick.claude ? 'ok' : 'todo';
  let server = 'checking';
  if (quick && !quick.claude) server = 'todo';
  else if (quick) server = { connected: 'ok', missing: 'todo', unknown: 'unknown', no_claude: 'todo' }[mcp] || 'checking';
  const skills = !quick ? 'checking' : quick.skills.installed ? 'ok' : 'todo';
  return { claude, server, skills, all: claude === 'ok' && server === 'ok' && skills === 'ok' };
}
function exampleSentence() {
  return t('link.example', { keyword: S.query.trim() || t('link.example.keyword'), country: region(S.country) });
}
function linkMessages(L, states) {
  let html = '';
  if (L.error) {
    const code = L.error.error;
    const key = `link.err.${code}`;
    html += `<p class="way-msg warn">${esc(T[S.lang][key] || T.en[key] ? t(key) : t('link.err.other'))}</p>`;
    if (code === 'claude_missing') html += `<p class="way-msg"><a href="${INSTALL_URL}" target="_blank" rel="noopener noreferrer">${esc(t('link.install'))}</a></p>`;
    if (code === 'command_failed' && L.error.detail) html += `<p class="way-detail"><span>${esc(t('link.detail'))}</span> ${esc(L.error.detail)}</p>`;
  } else if (!S.link.quick || S.link.quick.claude === false) {
    if (S.link.quick) html += `<p class="way-msg warn">${esc(t('link.err.claude_missing'))}</p><p class="way-msg"><a href="${INSTALL_URL}" target="_blank" rel="noopener noreferrer">${esc(t('link.install'))}</a></p>`;
  }
  if (L.result && L.result.ok) {
    const copied = L.result.skills.copied;
    html += `<p class="way-msg">${esc(t(L.result.server === 'added' ? 'link.done.added' : 'link.done.already'))}${copied ? ` ${esc(count(copied, 'link.done.skills'))}` : ''}</p>`;
    if (L.result.skills.kept.length) html += `<p class="way-msg warn">${esc(t('link.kept', { n: num(L.result.skills.kept.length) }))} <button class="linklike" data-action="link-overwrite-open">${esc(t('link.kept.btn'))}</button></p>`;
  }
  return html;
}
/* ---------- the assistants, in sight under the search field ---------- */
const HELPERS = { claude: 'Claude Code', codex: 'ChatGPT Codex', antigravity: 'Google Antigravity', mcp: '', chat: '' };
function helperState(id) {
  if (id === 'mcp' || id === 'chat') return id;
  const { quick, mcp } = S.link;
  if (!quick) return 'checking';
  if (id !== 'claude') { const found = (quick.others || {})[id] || {}; return found.connected ? 'on' : found.found ? 'off' : 'none'; }
  return !quick.claude ? 'none' : linkStates().all ? 'on' : mcp === 'checking' ? 'checking' : 'off';
}
const helperName = (id) => HELPERS[id] || t(`way.name.${id}`);
function helpersHtml() {
  if (S.mode === 'compare') return '';
  return `<section class="helpers" aria-labelledby="helpers-t"><header><h2 id="helpers-t">${esc(t('way.strip'))}</h2><p>${esc(t('way.strip.d'))}</p><button type="button" class="linklike" data-action="opts">${esc(t('way.strip.more'))}</button></header>
    <ul>${Object.keys(HELPERS).map((id) => { const state = helperState(id); return `<li><button type="button" class="${state}" data-action="helper" data-value="${id}"><strong>${esc(helperName(id))}</strong><small>${esc(t(`way.state.${state}`))}</small></button></li>`; }).join('')}</ul></section>`;
}
function renderHelpers() { const el = $('.helpers'); if (el) { const held = el.contains(document.activeElement) && document.activeElement.dataset.value; el.outerHTML = helpersHtml(); if (held) $(`.helpers [data-value="${held}"]`).focus(); } }
/* One assistant: what will be done on this computer, and the button that does it. */
function helperDialog({ id }) {
  const L = S.link, q = L.quick || {}, state = helperState(id), done = L.helper === id ? L : {};
  const command = { claude: q.command, codex: q.codex_command, antigravity: q.antigravity_entry, mcp: `{"mcpServers": ${q.antigravity_entry || ''}}` }[id];
  const failed = done.error ? `<p class="way-msg warn" role="alert">${esc(T[S.lang][`link.err.${done.error.error}`] ? t(`link.err.${done.error.error}`) : t('link.err.other'))}</p>${done.error.detail ? `<p class="way-detail">${esc(done.error.detail)}</p>` : ''}` : '';
  const ready = state === 'on' ? `<p class="way-msg" role="status">${esc(t('way.on', { name: helperName(id) }))}</p><p class="way-label">${esc(t('way.try'))}</p>
    <div class="cmdline"><p class="command">${esc(exampleSentence())}</p><button type="button" class="btn quiet small" data-action="helper-copy" data-value="say">${esc(t(L.copied === 'say' ? 'link.copied' : 'link.copy'))}</button></div>` : '';
  const kept = id === 'claude' && L.result && L.result.ok && L.result.skills.kept.length ? `<p class="way-msg warn">${esc(t('link.kept', { n: num(L.result.skills.kept.length) }))} <button type="button" class="linklike" data-action="link-overwrite-open">${esc(t('link.kept.btn'))}</button></p>` : '';
  const show = command && state !== 'on' ? `<div class="cmdline"><p class="command">${esc(command)}</p>${id === 'mcp' || state === 'none' ? `<button type="button" class="btn quiet small" data-action="helper-copy" data-value="command">${esc(t(L.copied === 'command' ? 'way.copied' : 'way.copy'))}</button>` : ''}</div>` : '';
  const act = state === 'off' || state === 'checking' ? `<button type="button" class="btn" data-action="helper-go" data-value="${id}" ${L.running || state === 'checking' ? 'disabled' : ''}>${esc(t(L.running ? 'link.btn.running' : 'link.btn'))}</button>`
    : id === 'chat' && hasModeResult() && S.jobId ? `<button type="button" class="btn" data-action="way-copy">${esc(t('way.c.btn'))}</button>` : '';
  return `<div class="dialog wide helper" role="dialog" aria-modal="true" aria-label="${esc(helperName(id))}"><h2>${esc(helperName(id))}</h2><p class="lead">${esc(t(state === 'on' ? 'way.do.on' : state === 'none' ? 'way.do.none' : `way.do.${id}`, { name: helperName(id) }))}</p>
    ${show}${failed}${ready}${kept}
    ${id === 'claude' && state === 'none' ? `<p class="way-msg"><a href="${INSTALL_URL}" target="_blank" rel="noopener noreferrer">${esc(t('link.install'))}</a></p>` : ''}
    <div class="foot"><button type="button" class="btn quiet" data-action="close">${esc(t('button.close'))}</button>${act}</div></div>`;
}
function renderWay() {
  renderHelpers();
  if (S.overlay && S.overlay.type === 'helper') renderOverlay();
  const el = $('#way');
  if (!el) return;
  const L = S.link, states = linkStates();
  const mark = (name, state) => `<li class="${state}"><span class="mark" aria-hidden="true"></span><span>${esc(t(`link.${name}`))}</span>
      <span class="state">${esc(t(`link.state.${{ ok: 'ok', todo: 'todo', checking: 'checking', unknown: 'unknown' }[state]}`))}</span></li>`;
  const busy = L.running || !L.quick || !L.quick.claude || states.all;
  const connectLabel = L.running ? 'link.btn.running' : states.all ? 'link.btn.done' : 'link.btn';
  const showTest = states.all || (L.result && L.result.ok);
  const testNote = L.test ? `<p class="way-msg" role="status">${esc(t(L.test === 'running' ? 'link.test.running' : `link.test.${L.test}`))}</p>` : '';
  const after = showTest ? `<div class="way-after"><p class="way-label">${esc(t('link.example.label'))}</p>
      <div class="cmdline"><p class="command">${esc(exampleSentence())}</p><button class="btn quiet small" data-action="link-copy">${esc(t('link.copy'))}</button></div>
      ${L.copy ? `<p class="way-msg${L.copy === 'failed' ? ' warn' : ''}" role="status">${esc(t(L.copy === 'ok' ? 'link.copied' : 'link.copy.failed'))}</p>` : ''}
      <p class="way-msg">${esc(t('link.restart'))}</p></div>` : '';
  el.innerHTML = `<div class="ways">
      <article class="way-card">
        <p class="way-badge">${esc(t('way.a.badge'))}</p>
        <h3>${esc(t('way.a.title'))}</h3><p>${esc(t('way.a.text'))}</p>
        <ul class="checks">${mark('claude', states.claude)}${mark('mcp', states.server)}${mark('skills', states.skills)}</ul>
        ${linkMessages(L, states)}
        <div class="way-act"><button class="btn" data-action="link-open" ${busy ? 'disabled' : ''}>${esc(t(connectLabel))}</button>
          ${showTest ? `<button class="btn quiet" data-action="link-test" ${L.test === 'running' ? 'disabled' : ''}>${esc(t('link.test'))}</button>` : ''}</div>
        ${testNote}${after}
      </article>
      <article class="way-card">
        <p class="way-badge"></p>
        <h3>${esc(t('way.b.title'))}</h3><p>${esc(t('way.b.text'))}</p>
        <div class="way-act"><button class="btn quiet" data-action="way-run" ${!L.quick || !L.quick.claude ? 'disabled' : ''}>${esc(t('way.b.btn'))}</button></div>
        ${S.wayHint ? `<p class="way-msg" role="status">${esc(t('way.b.hint'))}</p>` : ''}
      </article>
      <article class="way-card">
        <p class="way-badge"></p>
        <h3>${esc(t('way.c.title'))}</h3><p>${esc(t('way.c.text'))}</p>
        <div class="way-act"><button class="btn quiet" data-action="way-copy">${esc(t('way.c.btn'))}</button></div>
        ${L.hint ? `<p class="way-msg" role="status">${esc(t('way.c.hint'))}</p>` : ''}
      </article>
    </div>
    <details class="lvl-details multi-cli">
      <summary>${esc(t('way.multi.title'))}</summary>
      <div class="multi-grid">
        <div class="multi-box"><strong>${esc(t('way.multi.ag.t'))}</strong><span>${esc(t('way.multi.ag.d'))}</span><code>${esc((L.quick && L.quick.antigravity_entry) || '{"ad-library-insights": {"command": "python", "args": ["-m", "ad_library_insights"]}}')}</code></div>
        <div class="multi-box"><strong>${esc(t('way.multi.cx.t'))}</strong><span>${esc(t('way.multi.cx.d'))}</span><code>${esc((L.quick && L.quick.codex_command) || 'codex mcp add ad-library-insights -- python -m ad_library_insights')}</code></div>
      </div>
    </details>
    <p class="way-how"><button class="linklike" data-action="tutorial">${esc(t('way.how'))}</button></p>`;
}
let linkSeq = 0;
async function loadLink(connectedNow = false) {
  const L = S.link, seq = ++linkSeq, had = Boolean(L.quick && L.quick.claude);
  if (!connectedNow) L.mcp = 'checking';
  try { L.quick = await api('/api/link/status'); } catch { L.quick = { claude: false, skills: { installed: false, modified: [] }, command: '', skills_folder: '~/.claude/skills' }; }
  if (seq !== linkSeq) return;
  if (connectedNow && L.quick.claude) L.mcp = 'connected';
  renderTop();
  renderWay();
  if (had !== Boolean(L.quick.claude) && S.result) renderResults();       // the results may be open already: their report button depends on it
  if (L.quick.claude) {
    try {
      const { state } = await api('/api/link/mcp');
      if (seq === linkSeq) L.mcp = connectedNow && state === 'unknown' ? 'connected' : state;
    } catch { if (seq === linkSeq && !connectedNow) L.mcp = 'unknown'; }
  } else if (seq === linkSeq) L.mcp = 'no_claude';
  if (seq === linkSeq) { renderTop(); renderWay(); if ($('.ask-get')) $('.ask-get').innerHTML = askGetHtml(); }
}
/* end web only */
function newToken() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}
async function runConnect(overwrite, assistant = 'claude') {
  const L = S.link;
  L.helper = assistant; L.running = true; L.error = null; L.result = null; L.test = null; renderWay();
  const token = newToken();
  try {
    L.result = await api('/api/link/connect', { method: 'POST', headers: { 'X-Link-Token': token }, body: { token, assistant, overwrite_skills: overwrite } });
    if (assistant !== 'claude') L.result = null;
  } catch (error) {
    L.error = { error: (error.data && error.data.error) || 'other', detail: error.data && error.data.detail };
  }
  L.running = false;
  await loadLink(Boolean(L.result && L.result.ok));
}
async function testLink() {
  const L = S.link;
  L.test = 'running'; renderWay();
  try {
    const { state } = await api('/api/link/mcp');
    L.mcp = state;
    L.test = state === 'connected' ? 'ok' : state === 'unknown' ? 'unknown' : 'no';
  } catch { L.test = 'unknown'; }
  renderWay();
}
/* web only */
function linkDialog(overlay) {
  const q = S.link.quick || {};
  if (overlay.overwrite) {
    const kept = S.link.result && S.link.result.skills ? S.link.result.skills.kept : [];
    const files = kept.length ? kept : ((q.skills && q.skills.modified) || []);
    return `<div class="dialog" role="dialog" aria-modal="true"><h2>${esc(t('link.overwrite.title'))}</h2><p class="lead">${esc(t('link.overwrite.lead'))}</p>
      <ul class="files">${files.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>
      <div class="foot"><button class="btn quiet" data-action="close">${esc(t('link.cancel'))}</button><button class="btn" data-action="link-go">${esc(t('link.overwrite.go'))}</button></div></div>`;
  }
  return `<div class="dialog wide" role="dialog" aria-modal="true"><h2>${esc(t('link.confirm.title'))}</h2><p class="lead">${esc(t('link.confirm.lead'))}</p>
    <div class="cmdline"><p class="command">${esc(q.command || '')}</p></div>
    <p class="smallnote">${esc(t('link.confirm.skills', { folder: q.skills_folder || '' }))}</p>
    <div class="foot"><button class="btn quiet" data-action="close">${esc(t('link.cancel'))}</button><button class="btn" data-action="link-go">${esc(t('link.confirm.go'))}</button></div></div>`;
}
/* end web only */
function updateProgress() {
  const text = $('#ptext');
  if (!text) return;
  const bar = $('#pbar');
  let label = t(S.mode === 'keyword' ? 'phase.queued' : 'pages.searching'), left = '', share = null, activeIdx = 0;
  if (S.job) {
    const { phase, detail = {} } = S.job;
    if (phase === 'details') {
      label = t('phase.details', detail);
      share = detail.total ? detail.done / detail.total : 0;
      if (detail.eta_seconds) left = t('phase.left', { time: dur(detail.eta_seconds) });
      activeIdx = 2;
    } else if (phase === 'waiting') {
      label = t('phase.waiting', detail);
      activeIdx = 1;
    } else if (phase === 'media') {
      label = t('phase.media');
      share = 0.92;
      activeIdx = 3;
    } else if (phase === 'list' && (S.job.params && S.job.params.mode !== 'keyword')) {
      label = t('phase.list.company');
      activeIdx = 1;
    } else {
      label = hasT(`phase.${phase}`) ? t(`phase.${phase}`) : t('phase.queued');
      activeIdx = phase === 'list' ? 1 : 0;
    }
/* web only */
    if (phase === 'list' && detail.listed) { label = t(`now.list.${detail.list}`, { cards: num(Math.min(detail.cards, detail.listed)), listed: num(detail.listed) }); share = Math.min(1, detail.cards / detail.listed); }
/* end web only */
    if (detail.side) label = t('cmp.side', { n: detail.side }) + label;
  }
  text.textContent = label;
  if (onStage() && $('#wall').childElementCount) wallLight(activeIdx === 2 ? .12 + .8 * (share || 0) : activeIdx === 3 ? .95 : .04 + .06 * activeIdx);
  if ($('#pleft')) $('#pleft').textContent = left;
  if (bar && bar.firstElementChild) {
    bar.classList.toggle('open', share === null);
    bar.firstElementChild.style.width = share === null ? '' : `${Math.max(3, Math.round(share * 100))}%`;
  }
  document.querySelectorAll('.step-item').forEach((node, idx) => {
    node.classList.toggle('done', idx < activeIdx);
    node.classList.toggle('active', idx === activeIdx);
  });
}

/* ---------- results ---------- */
/* Several pages carry the same name: the person says which one, for one company or for each of two. */
function chooserHtml() {
  const at = S.mode === 'compare' ? S.cmp.sides.findIndex((side) => !side.picked) : -1, side = at < 0 ? null : S.cmp.sides[at];
  const pages = side ? side.pages : S.pages.pages, likely = side ? side.suggested : S.pages.suggested_page_id, name = side ? side.name : S.company;
  return `<div class="search-in home"><div class="kinds"><button type="button" data-action="choose-back">${esc(t('pages.back'))}</button></div>
    <h1>${esc(t('pages.which', { name }))}</h1>
    <ul class="choose" aria-label="${esc(t('pages.title'))}">${pages.map((page) => `<li><button type="button" data-action="${side ? 'cmp-pick' : 'choose-page'}" ${side ? `data-side="${at}"` : ''} data-value="${esc(page.page_id)}">
      ${avatar(page.logo, page.name)}<span><strong>${esc(page.name)}${page.verified ? ` <small>${esc(t('pages.verified'))}</small>` : ''}</strong><small>${esc([page.category, page.instagram && `@${page.instagram}`].filter(Boolean).join(', '))}</small></span>
      <span><b>${num(page.followers)}</b><small>${esc(t('pages.followers').toLowerCase())}</small></span>${page.page_id === likely ? `<em>${esc(t('pages.likely'))}</em>` : ''}</button></li>`).join('')}</ul>
    <p class="stage-note"><span>${esc(wallNote())}</span></p></div>`;
}
/* Google keeps its own archive, by site: the site most ads lead to opens it on the right company. */
function googleLink(r) {
  const seen = {};
  (r.ads || []).forEach((ad) => { const site = String(ad.landing_domain || '').replace(/^www\./, ''); if (site && !/(facebook|instagram|whatsapp|messenger|google|apple|linktr|bit)\.|^(wa|fb|m)\.me$/.test(site)) seen[site] = (seen[site] || 0) + 1; });
  const site = Object.keys(seen).sort((a, b) => seen[b] - seen[a])[0];
  return site ? `https://adstransparency.google.com/?region=${r.country === 'EU' ? 'anywhere' : esc(r.country)}&domain=${encodeURIComponent(site)}` : 'https://adstransparency.google.com/';
}
/* Ads read and ads in the list, identical ones included. Reports saved before 1.0 counted cards. */
function listSize(r) {
  const s = r.signals || {};
  return [s.ads_read ?? r.ads_parsed ?? (r.ads || []).length, s.listed_ads ?? s.active_ads ?? (r.ads || []).length];
}
function headSection(r) {
  const company = r.mode === 'company';
  const page = r.page || {};
  const [read, total] = listSize(r);
  const loaded = t('result.loaded', { loaded: num(read), total: num(total),
    time: `${t(r.from_cache ? 'result.cache' : 'result.fresh')}${r.fetched_at && clock(r.fetched_at) ? `, ${clock(r.fetched_at)}` : ''}` });
  const title = company ? esc(page.name || r.query) : esc(t('result.keyword', { query: r.query, country: region(r.country) }));
  const facts = { category: page.category, followers: num(page.followers), country: region(r.country) };
  const sub = company ? `${esc(t(page.category ? 'result.sub.company' : 'result.sub.company.nocat', facts))}<br>${esc(loaded)}` : esc(loaded), source = `<br>${esc(t('result.source'))}`;
  const histPill = (r.request && r.request.active_status === 'all')
    ? `<span class="hist-pill">${esc(t('badge.history_all'))}</span>` : '';
  return `<section class="rhead">${company ? avatar(page.logo, page.name, true) : ''}
    <div class="grow"><h1>${title}${histPill}</h1><p>${sub}${source}${r.country === 'EU' ? `<br>${esc(t('ask.eu'))}` : ''}</p></div>
    <div class="rlinks"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(t('link.meta'))}</a>
    ${company ? `<a href="${googleLink(r)}" target="_blank" rel="noopener">${esc(t('link.ads.google'))}</a>` : ''}
    <button class="linklike" data-action="kpi-open">${esc(t('kpi.btn'))}</button>
    <button class="linklike" data-action="guide">${esc(t('link.guide'))}</button></div></section>`;
}
function changesSection(r) {
  const c = r.changes;
  if (!c) return '';
  if (!c.available) return `<section class="changes"><p class="muted">${esc(t('changes.first'))}</p></section>`;
  const date = c.previous_taken_at ? `${day(c.previous_taken_at)}, ${clock(c.previous_taken_at)}` : '—';
  const { new: fresh = 0, stopped = 0, changed = 0 } = c.counts || {};
  const text = fresh + stopped + changed ? t('changes.since', { date, new: fresh, stopped, changed }) : t('changes.same', { date });
  return `<section class="changes"><p>${esc(text)}</p><button class="btn quiet small" data-action="news-open" data-value="${esc(c.key)}">${esc(t('news.view'))}</button></section>`;
}
/* When the ceiling of ads opened stopped the reading, say it with the numbers. */
function cappedSection(r) {
  const d = r.deep;
  let out = '';
  if (d && d.capped && d.concepts) {
    let text = t(d.concepts === 1 ? 'deep.capped.one' : 'deep.capped.other',
      { n: num(d.concepts), requested: num(d.requested), ceiling: num(d.ceiling) });
    if (d.left_out) text += ` ${count(d.left_out, 'deep.left')}`;
    out += `<section class="changes capped"><p>${esc(text)}</p></section>`;
  }
  const off = (r.signals && r.signals.off_query) || 0;
  if (r.mode === 'keyword' && ((r.ads || []).length <= 3 || (off > 0 && off * 2 >= (r.ads || []).length))) {
    out += `<section class="changes"><p class="muted">${esc(t('result.thin.keyword', { off: num(off), total: num((r.ads || []).length) }))}</p></section>`;
  }
  return out;
}
function reachWasRead(r) {
  if (!r) return false;
  if (r.deep && Number(r.deep.read || 0) > 0) return true;
  return (r.ads || []).some((ad) => Boolean(ad.reach || (ad.card_reach && Object.keys(ad.card_reach).length)));
}
function isSingleConcept(r, ad) {
  return Boolean((ad && ad.single_concept) || (r && (r.ads || []).length === 1));
}
function verdictLabel(ad, r) {
  if (ad && ad.verdict === 'average') {
    if (isSingleConcept(r, ad)) return t('verdict.single');
    if (r && (r.ads || []).length > 1 && (r.ads || []).length < 5) return t('verdict.small_sample');
  }
  return t(`verdict.${ad.verdict}`);
}
function metricsSection(r) {
  const s = r.signals || {};
  const reachObj = s.reach || {};
  const reach = reachObj.available ? reachObj.median_reach_per_day : null;
  const isAll = Boolean(r.request && r.request.active_status === 'all');
  const [loaded, total] = listSize(r), partial = total > loaded && loaded > 0;
  const activeLbl = isAll ? t('m.active.all') : t('m.active');
  const activeWhy = isAll ? t('m.active.all.x') : t(r.mode === 'company' ? 'm.active.x' : 'm.active.x.keyword');
  const reachWhy = reach != null
    ? t(reachObj.ads_with_market_reach === 1 ? 'm.reachday.single.x' : 'm.reachday.x')
    : t(reachWasRead(r) ? 'm.reachday.none' : 'm.reachday.unread');
  const share30 = partial
    ? t('m.new30.share.loaded', { share: pct(s.share_started_last_30_days), loaded: num(loaded) })
    : t('m.new30.share', { share: pct(s.share_started_last_30_days) });
  const cells = [
    [num(total), activeLbl, activeWhy, 'help.m.active.body', false],
    [pct(s.video_share), t('m.video'), t(isAll ? 'm.video.all.x' : 'm.video.x'), 'help.m.video.body', false],
    [num(s.new_per_week), t('m.weekly'), t(isAll ? 'm.weekly.all.x' : 'm.weekly.x'), 'help.m.weekly.body', false],
    [reach == null ? '—' : num(reach), t('m.reachday'), reachWhy, 'help.m.reachday.body', false],
    [num(s.started_last_30_days), t('m.new30'), `${t(isAll ? 'm.new30.all.x' : 'm.new30.x')} ${share30}.`, 'help.m.new30.body', true],
  ];
  return `<section>
    <div style="margin-bottom:14px">
      <div class="sec-eyebrow">${esc(t('overview.kpis.eyebrow'))}</div>
      <h2 class="sec-title-line">${esc(t('overview.kpis.title'))}${simplePop('overview.kpis.title', 'help.kpis.title', 'help.kpis.body')}</h2>
    </div>
    <div class="metrics">${cells.map(([value, label, why, bodyKey, right]) => `<div class="metric">
      <div class="metric-head"><span class="metric-lbl">${esc(label)}</span>${helpPopover(label, '', `<p>${esc(t(bodyKey))}</p>`, right, label)}</div>
      <b>${esc(value)}</b><small>${esc(why)}</small>
    </div>`).join('')}</div>
  </section>`;
}
/* The first few places, then "e altri N": `all` is the full count when the list was cut. */
function placeNames(places, total, all, limit = 8) {
  if (!places.length) return esc(t('f.places.none'));
  const shown = places.slice(0, limit).map((place) => {
    const share = total && place.ads < total ? ` ${t('f.places.count', { n: place.ads, total })}` : '';
    return esc(placeLabel(place)) + (share ? `<span class="dim">${esc(share)}</span>` : '');
  });
  const every = Math.max(all ?? 0, places.length), rest = every - shown.length;
  if (rest <= 0) return shown.join(', ');
  return `<span class="dim">${esc(count(every, 'n.places'))}: </span>${shown.join(', ')}<span class="dim"> ${esc(count(rest, 'list.more'))}</span>`;
}
function ageNames(ranges, total) {
  if (!ranges.length) return '—';
  const [main] = ranges;
  const share = total && main.ads < total ? ` ${t('f.places.count', { n: main.ads, total })}` : '';
  const others = ranges.length > 1 ? `${share ? ',' : ''} ${count(ranges.length - 1, 'f.age.more')}` : '';
  return esc(ageRange(main.age_min, main.age_max)) + (share || others ? `<span class="dim">${esc(share + others)}</span>` : '');
}
const shareRows = (rows, label) => `<ul class="rows">${(rows || []).slice(0, 5).map((row) => `<li><span>${esc(label(row))}</span><span>${pct(row.share).replace(/^0%/, '<1%')}</span></li>`).join('') || `<li><span class="dim">—</span></li>`}</ul>`;
function factsSection(r) {
  const s = r.signals || {}, audience = s.audience, reach = s.reach || {};
  const places = audience && (audience.locations_included || []).length
    ? `<dl><dt>${esc(t('f.places.in'))}</dt><dd>${placeNames(audience.locations_included || [], audience.ads_with_audience, audience.locations_included_count)}</dd>
       <dt>${esc(t('f.places.out'))}</dt><dd>${placeNames(audience.locations_excluded || [], audience.ads_with_audience, audience.locations_excluded_count, 3)}</dd></dl>
       <p class="note">${esc(t('f.places.note'))}</p>`
    : `<p class="note" style="margin-top:0">${esc(t('f.places.unread'))} ${esc(t('f.places.note'))}</p>`;
  const who = audience ? `<dl>
      <dt>${esc(t('f.audience.age'))}</dt><dd>${ageNames(audience.age_ranges || [], audience.ads_with_audience)}</dd>
      <dt>${esc(t('f.audience.gender'))}</dt><dd>${Object.keys(audience.genders || {}).map((g) => esc(t(`gender.${g}`))).join(', ') || '—'}</dd>
      <dt>${esc(t('f.audience.breadth'))}</dt><dd>${Object.keys(audience.breadth || {}).map((b) => esc(t(`breadth.${b}`))).join(', ') || '—'}</dd></dl>`
    : '<p class="dim">—</p>';
  const coverage = !reach.available ? `<p class="note" style="margin-top:0">${esc(t(reachWasRead(r) ? 'f.reach.none' : 'f.reach.unread'))}</p>`
    : !reach.ads_with_market_reach ? `<p class="note" style="margin-top:0">${esc(t('f.reach.elsewhere', { country: region(r.country) }))}</p>`
    : reach.ads_with_market_reach === 1
      ? `<dl>
        <dt>${esc(t('f.reach.single.perday'))}</dt><dd class="num">${num(reach.median_reach_per_day)}</dd>
        <dt>${esc(t('f.reach.single.total'))}</dt><dd class="num">${num(reach.median_reach_total)}</dd></dl>
        <p class="note">${esc(t('f.reach.note.one', { country: region(r.country) }))}</p>`
      : `<dl>
        <dt>${esc(t('f.reach.perday.median'))}</dt><dd class="num">${num(reach.median_reach_per_day)}</dd>
        <dt>${esc(t('f.reach.perday.best'))}</dt><dd class="num">${num(reach.highest_reach_per_day)}</dd>
        <dt>${esc(t('f.reach.total.median'))}</dt><dd class="num">${num(reach.median_reach_total)}</dd>
        <dt>${esc(t('f.reach.total.best'))}</dt><dd class="num">${num(reach.highest_reach_total)}</dd></dl>
        <p class="note">${esc(t('f.reach.note', { n: reach.ads_with_market_reach, country: region(r.country) }))}</p>`;
  const reused = ((s.copy_patterns && s.copy_patterns.reused_texts) || []).slice(0, 4).map((row) => `<li><span>${esc(row.opening)}</span><span>${esc(oneOrMore('f.reused.n', row.creatives))}</span></li>`).join('');
  return `<section class="facts">
    <div style="margin-bottom:16px">
      <div class="sec-eyebrow">${esc(t('overview.facts.eyebrow'))}</div>
      <h2 class="sec-title-line">${esc(t('overview.facts.title'))}${simplePop('overview.facts.title', 'help.facts.title', 'help.facts.body')}</h2>
    </div>
    <div class="facts-grid">
      <div class="fact wide"><h2>${esc(t('f.places'))}${simplePop('f.places', 'f.places', 'help.f.places.body')}</h2>${places}</div>
      <div class="fact"><h2>${esc(t('f.audience'))}${simplePop('f.audience', 'f.audience', 'help.f.audience.body', null, true)}</h2>${who}</div>
      <div class="fact"><h2>${esc(t('f.reach'))}${simplePop('f.reach', 'f.reach', 'help.f.reach.body')}</h2>${coverage}</div>
      <div class="fact"><h2>${esc(t('f.langs'))}${simplePop('f.langs', 'f.langs', 'help.f.langs.body')}</h2>${shareRows(s.languages, (row) => named('language', row.language))}</div>
      <div class="fact"><h2>${esc(t('f.platforms'))}${simplePop('f.platforms', 'f.platforms', 'help.f.platforms.body', null, true)}</h2>${shareRows(s.platforms, (row) => PLATFORMS[row.platform] || row.platform)}</div>
      <div class="fact"><h2>${esc(t('f.buttons'))}${simplePop('f.buttons', 'f.buttons', 'help.f.buttons.body')}</h2>${shareRows(s.buttons, (row) => row.button)}</div>
      <div class="fact"><h2>${esc(t('f.dest'))}${simplePop('f.dest', 'f.dest', 'help.f.dest.body')}</h2>${shareRows(s.destinations, (row) => row.domain)}</div>
      <div class="fact"><h2>${esc(t('f.reused'))}${simplePop('f.reused', 'f.reused', 'help.f.reused.body', null, true)}</h2><ul class="rows">${reused || '<li><span class="dim">—</span></li>'}</ul></div>
    </div>
  </section>`;
}
/* "k of m ads read" for a concept whose reach was summed over some of its ads. */
function cardsNote(ad) {
  if (ad.reach_total == null || (ad.cards || 1) < 2) return '';
  return (ad.reach_cards_read || 1) > 1 ? t('d.reach.cards', { k: ad.reach_cards_read, n: ad.cards }) : t('d.reach.cards.one', { n: ad.cards });
}
function reachCells(ad) {
  if (ad.reach_total != null) {
    const tip = cardsNote(ad) ? ` title="${esc(cardsNote(ad))}"` : '';
    const part = (ad.cards || 1) > (ad.reach_cards_read || 1) ? `<span class="rel">${esc(t('t.part', { k: num(ad.reach_cards_read || 1), n: num(ad.cards) }))}</span>` : '';
    return `<td class="r"${tip}>${num(ad.reach_total)}${part}</td><td class="r"${tip}>${num(ad.reach_per_day)}</td>`;
  }
  if (!ad.reach) return '<td class="r dim">—</td><td class="r dim">—</td>';
  if (!ad.reach.available) return `<td class="r dim" colspan="2">${esc(t('t.nopub'))}</td>`;
  if (ad.reach_total == null) return `<td class="r dim" colspan="2">${esc(t('t.elsewhere'))}</td>`;
  return `<td class="r">${num(ad.reach_total)}</td><td class="r">${num(ad.reach_per_day)}</td>`;
}
const SORTS = {
  score: (a, b) => b.score - a.score,
  perday: (a, b) => (b.reach_per_day ?? -1) - (a.reach_per_day ?? -1) || b.score - a.score,
  days: (a, b) => (b.days_running ?? -1) - (a.days_running ?? -1) || b.score - a.score,
};
const kindTag = (ad) => (ad.kind && ad.kind !== 'standard' ? t(`kind.${ad.kind}`) : '');
function verdictCell(ad, r) {
  return `<span class="v-${ad.verdict}">${esc(verdictLabel(ad, r))}</span><span class="rel">${esc(t(`reliability.${ad.reliability}`))}</span>`;
}
function tableLegend() {
  return `<details class="table-legend">
    <summary>${esc(t('leg.title'))}</summary>
    <div class="leg-grid">
      <div class="leg-col"><h4>${esc(t('leg.g1'))}</h4><ul class="leg-list">
        <li><strong class="v-scaling">${esc(t('verdict.scaling'))}:</strong><span>${esc(t('leg.v.scaling'))}</span></li>
        <li><strong class="v-holding">${esc(t('verdict.holding'))}:</strong><span>${esc(t('leg.v.holding'))}</span></li>
        <li><strong class="v-testing">${esc(t('verdict.testing'))}:</strong><span>${esc(t('leg.v.testing'))}</span></li>
        <li><strong class="v-review">${esc(t('verdict.review'))}:</strong><span>${esc(t('leg.v.review'))}</span></li>
        <li><strong class="v-average">${esc(t('verdict.average'))}:</strong><span>${esc(t('leg.v.other'))}</span></li>
      </ul></div>
      <div class="leg-col"><h4>${esc(t('leg.g2'))}</h4><ul class="leg-list">
        <li><strong>${esc(t('reliability.high'))}:</strong><span>${esc(t('leg.r.high'))}</span></li>
        <li><strong>${esc(t('reliability.medium'))}:</strong><span>${esc(t('leg.r.medium'))}</span></li>
        <li><strong>${esc(t('reliability.low'))}:</strong><span>${esc(t('leg.r.low'))}</span></li>
      </ul></div>
      <div class="leg-col"><h4>${esc(t('leg.g3'))}</h4><ul class="leg-list">
        <li><strong>${esc(t('t.score'))}:</strong><span>${esc(t('leg.c.score'))}</span></li>
        <li><strong>${esc(t('t.creatives'))}:</strong><span>${esc(t('leg.c.creatives'))}</span></li>
        <li><strong>${esc(t('t.perday'))}:</strong><span>${esc(t('leg.c.perday'))}</span></li>
      </ul></div>
    </div>
  </details>`;
}
function filteredAds(r) {
  const q = (S.tableQuery || '').trim().toLowerCase();
  return [...(r.ads || [])].filter((ad) => {
    if (S.filter === 'scaling' && ad.verdict !== 'scaling') return false;
    if (S.filter === 'video' && ad.media_type !== 'video') return false;
    if (S.filter === 'high' && ad.reliability !== 'high') return false;
    if (q) {
      const hay = `${ad.body || ''} ${ad.headline || ''} ${ad.advertiser || ''} ${ad.landing_domain || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }).sort(SORTS[S.sort] || SORTS.score);
}
function tableRowsHtml(r) {
  const company = r.mode === 'company';
  const ads = filteredAds(r), by = (ad) => ({ perday: ad.reach_per_day, days: ad.days_running }[S.sort] ?? (S.sort === 'score' ? ad.score : 0)) || 0, most = Math.max(1, ...ads.map(by));
  return ads.map((ad, index) => {
    const thumb = ad.thumbnail ? mediaImg(ad.thumbnail, 'thumb', '', true) : '<span class="thumb"></span>';
    const sub = company
      ? esc([t(`format.${ad.media_type || 'unknown'}`), ad.cta, kindTag(ad)].filter(Boolean).join(' · '))
      : `${ad.advertiser ? `<button type="button" class="adv-jump" data-action="jump-company" data-value="${esc(ad.advertiser)}">${esc(ad.advertiser)}</button>` : ''}${kindTag(ad) ? ` · ${esc(kindTag(ad))}` : ''}`;
    return `<tr class="pick${ad.status === 'active' ? ' live' : ''}" style="--long:${(by(ad) / most).toFixed(3)}" data-action="open-ad" data-value="${esc(ad.library_id)}">
    <td class="rank">${index + 1}</td>
    <td><div class="adcell">${thumb}<div class="adtext"><div>${esc(firstLine(ad) || t('t.notext'))}</div><small>${sub}</small></div></div></td>
    <td class="tier">${verdictCell(ad, r)}</td>
    <td class="r">${isSingleConcept(r, ad) ? '—' : Math.round(ad.score)}</td><td class="r">${num(ad.days_running)}</td><td class="r">${num(ad.creatives)}</td>
    ${company ? '' : `<td class="fmt">${esc(t(`format.${ad.media_type || 'unknown'}`))}</td>`}${reachCells(ad)}</tr>`;
  }).join('');
}
function cardsGridHtml(r) {
  const company = r.mode === 'company';
  return filteredAds(r).map((ad) => {
    const media = ad.thumbnail ? mediaImg(ad.thumbnail, '', '', true) : `<span class="dim">${esc(t(`format.${ad.media_type || 'unknown'}`))}</span>`;
    const reachTxt = ad.reach_per_day != null ? t('n.perday.short', { n: num(ad.reach_per_day) }) : (ad.impression_rank ? `#${num(ad.impression_rank)}` : '');
    const sub = [days(ad.days_running), oneOrMore('f.reused.n', ad.creatives || 1), reachTxt].filter(Boolean).join(' · ');
    const scoreTxt = isSingleConcept(r, ad) ? t('score.na_single') : `${Math.round(ad.score)}/100`;
    return `<button type="button" class="ad-card" data-action="open-ad" data-value="${esc(ad.library_id)}">
      <div class="ad-card-media">${media}</div>
      <div class="ad-card-body">
        <div class="ad-card-head"><span class="v-${ad.verdict}">${esc(verdictLabel(ad, r))}</span><span class="ad-card-score">${esc(scoreTxt)}</span></div>
        <div class="ad-card-copy">${esc(firstLine(ad) || t('t.notext'))}</div>
        <div class="ad-card-meta">${company ? esc(sub) : `${esc(ad.advertiser || '')} · ${esc(sub)}`}</div>
      </div>
    </button>`;
  }).join('');
}
function helpPopover(topic, titleKey, bodyHtml, alignRight = false, rawTitle = null) {
  const heading = rawTitle || (titleKey ? t(titleKey) : topic);
  return `<span class="help-wrap"><button type="button" class="help-btn" data-action="help-toggle" aria-label="${esc(t('help.aria', { topic }))}" aria-expanded="false">?</button><div class="help-pop${alignRight ? ' right' : ''}" role="tooltip"><h4>${esc(heading)}</h4>${bodyHtml}</div></span>`;
}
function simplePop(topicKey, titleKey, bodyKey, howKey = null, alignRight = false) {
  const topic = hasT(topicKey) ? t(topicKey) : topicKey;
  const howHtml = howKey ? `<p class="hp-how">${esc(t(howKey))}</p>` : '';
  return helpPopover(topic, titleKey, `<p>${esc(t(bodyKey))}</p>${howHtml}`, alignRight);
}
function adColPop() {
  return simplePop('t.ad', 'help.col.ad.title', 'help.col.ad.body');
}
function tierScalePop() {
  const rows = [
    ['verdict.scaling', 'leg.v.scaling'],
    ['verdict.holding', 'leg.v.holding'],
    ['verdict.testing', 'leg.v.testing'],
    ['verdict.review', 'leg.v.review'],
    ['verdict.average', 'leg.v.other'],
  ].map(([k, desc]) => `<li><strong>${esc(t(k))}:</strong>${esc(t(desc))}</li>`).join('');
  return helpPopover(t('t.tier'), 'help.tier.title', `<ul class="help-scale">${rows}</ul>`);
}
function scoreScalePop(alignRight = true) {
  const bands = [1, 2, 3, 4].map((n) => `<li>${esc(t(`help.score.b${n}`))}</li>`).join('');
  return helpPopover(t('t.score'), 'help.score.title', `<p>${esc(t('help.score.formula'))}</p><ul class="help-scale">${bands}</ul>`, alignRight);
}
function daysColPop(alignRight = true) {
  return simplePop('t.days', 'help.col.days.title', 'help.col.days.body', null, alignRight);
}
function creativesColPop(alignRight = true) {
  return simplePop('t.creatives', 'help.col.creatives.title', 'help.col.creatives.body', null, alignRight);
}
function reachedColPop(countryName, alignRight = true) {
  const label = t('t.reached', { country: countryName });
  return helpPopover(label, 'help.col.reached.title', `<p>${esc(t('help.col.reached.body'))}</p>`, alignRight);
}
function perdayPop(alignRight = true) {
  return helpPopover(t('t.perday'), 'help.perday.title', `<p>${esc(t('help.perday.body'))}</p>`, alignRight);
}
function durataPop() {
  return helpPopover(t('dur.title'), 'help.durata.title', `<p>${esc(t('help.durata.body'))}</p>`);
}
function weibullPop() {
  const rows = [1, 2, 3].map((n) => `<li>${esc(t(`help.weibull.r${n}`))}</li>`).join('');
  return helpPopover(t('dur.kpi.weibull'), 'help.weibull.title', `<ul class="help-scale">${rows}</ul>`);
}
function lindyPop(alignRight = true) {
  return helpPopover(t('dur.kpi.lindy'), 'help.lindy.title', `<p>${esc(t('help.lindy.body'))}</p>`, alignRight);
}
function ritmoPop() {
  return helpPopover(t('rit.title'), 'help.ritmo.title', `<p>${esc(t('help.ritmo.body'))}</p>`);
}
function staLtaPop() {
  return helpPopover(t('rit.kpi.stalta'), 'help.stalta.title', `<p>${esc(t('help.stalta.body'))}</p>`);
}
function cusumPop() {
  return helpPopover(t('rit.kpi.cusum'), 'help.cusum.title', `<p>${esc(t('help.cusum.body'))}</p>`);
}
function littlePop(alignRight = true) {
  return helpPopover(t('rit.kpi.little'), 'help.little.title', `<p>${esc(t('help.little.body'))}</p>`, alignRight);
}
function strutturaPop() {
  return helpPopover(t('str.title'), 'help.struttura.title', `<p>${esc(t('help.struttura.body'))}</p>`);
}
function concPop() {
  return helpPopover(t('str.kpi.conc'), 'help.conc.title', `<p>${esc(t('help.conc.body'))}</p>`);
}
function ncdPop() {
  return helpPopover(t('str.kpi.copy'), 'help.ncd.title', `<p>${esc(t('help.ncd.body'))}</p>`);
}
function shannonPop(alignRight = true) {
  return helpPopover(t('str.kpi.shannon'), 'help.shannon.title', `<p>${esc(t('help.shannon.body'))}</p>`, alignRight);
}
function anomaliePop() {
  return helpPopover(t('anom.title'), 'help.anomalie.title', `<p>${esc(t('help.anomalie.body'))}</p>`);
}
function piankaPop() {
  return helpPopover(t('cmp.pianka.title'), 'help.pianka.title', `<p>${esc(t('help.pianka.body'))}</p>`);
}
function tldrSection(r) {
  const s = r.signals || {}, v = s.verdicts || {};
  const conceptCount = r.distinct_ads ?? (r.ads || []).length;
  const concepts = count(conceptCount, 'n.concepts');
  const isAll = Boolean(r.request && r.request.active_status === 'all');
  const [loaded, total] = listSize(r), partial = total > loaded && loaded > 0;
  const weeklyStr = Number(s.new_per_week) === 1 ? t('tldr.weekly.one') : t('tldr.weekly.other', { n: num(s.new_per_week) });
  const companyKey = isAll
    ? (partial ? 'tldr.company.all.partial' : 'tldr.company.all')
    : (partial ? 'tldr.company.partial' : 'tldr.company');
  let main = r.mode === 'company'
    ? t(companyKey, { active: num(total), loaded: num(loaded), concepts, video: pct(s.video_share), weekly_str: weeklyStr })
    : t('tldr.keyword', { loaded: num(loaded), concepts, video: pct(s.video_share) });
  const reach = s.reach && s.reach.available ? s.reach.median_reach_per_day : null;
  main += reach != null
    ? t('tldr.reach', { reach: num(reach), country: region(r.country) })
    : t(reachWasRead(r) ? 'tldr.noreach' : 'tldr.reach.unread', { country: region(r.country) });
  let sub = t('tldr.verdicts', { scaling: num(v.scaling || 0), holding: num(v.holding || 0), review: num(v.review || 0) });
  if (r.durata && r.durata.available) {
    sub += r.durata.median_reached
      ? t('tldr.durata.median', { window: num(r.durata.window_days || 90), median: num(r.durata.median_days) })
      : t('tldr.durata.open', { window: num(r.durata.window_days || 90) });
  }
  if (r.mode === 'company' && !r.spinta && r.ritmo && r.ritmo.available) {
    const m = r.ritmo;
    if (m.trigger_ai) {
      const parts = [];
      if (m.sta_lta && m.sta_lta.trigger_ai) {
        parts.push(m.sta_lta.ratio != null ? t('tldr.ritmo.spike_part', { ratio: num(m.sta_lta.ratio) }) : t('tldr.ritmo.burst_part'));
      }
      if (m.cusum && m.cusum.trigger_ai && m.cusum.primary) {
        const p = m.cusum.primary;
        const fmt = hasT(`format.${p.format}`) ? t(`format.${p.format}`) : p.format;
        parts.push(t('tldr.ritmo.drift_part', { fmt, from: Math.round(p.baseline_share * 100), to: Math.round(p.recent_share * 100) }));
      }
      sub += t('tldr.ritmo.alert', { detail: parts.join(' · ') });
    } else {
      const stKey = (m.sta_lta && m.sta_lta.measurable && m.sta_lta.state) ? m.sta_lta.state : 'steady';
      sub += t('tldr.ritmo.steady', { state: t(`rit.state.${stKey}`).toLowerCase() });
    }
  }
  if (r.struttura && r.struttura.copy_families && r.struttura.copy_families.measurable) {
    const cf = r.struttura.copy_families;
    sub += t('tldr.struttura.families', { k: num(cf.families_count), m: num(cf.evaluated) });
  }
  if (r.anomalie && r.anomalie.available && (r.anomalie.items || []).length) {
    const anomN = r.anomalie.items.length;
    sub += anomN === 1 ? t('tldr.anomalie.flagged.one') : t('tldr.anomalie.flagged', { n: num(anomN) });
  }

  let overviewExtras = '';
  if (S.tab === 'overview') {
    const st = (r.ritmo && r.ritmo.available && r.ritmo.sta_lta && r.ritmo.sta_lta.state) || 'steady';
    const stLbl = hasT(`rit.state.${st}`) ? t(`rit.state.${st}`) : st;
    const p1Val = t('tldr.p1.v', { scaling: num(v.scaling || 0), concepts });
    const p1Sub = reach != null
      ? t('tldr.p1.s', { reach: num(reach), country: region(r.country), active: num(total) })
      : t('tldr.p1.empty', { country: region(r.country) });
    const p2Val = r.spinta ? weeklyStr : t('tldr.p2.v.ritmo', { state: stLbl, weekly: num(s.new_per_week) });
    const p2Sub = (r.durata && r.durata.available && r.durata.median_reached)
      ? t('tldr.p2.s.dur', { median: num(r.durata.median_days) })
      : t('tldr.p2.s.nodur', { video: pct(s.video_share), holding: num(v.holding || 0) });
    const cf = r.struttura && r.struttura.copy_families;
    const anomCount = (r.anomalie && r.anomalie.available && (r.anomalie.items || []).length) || 0;
    const anomStr = anomCount === 1 ? t('tldr.p3.anom.one') : t('tldr.p3.anom.many', { n: num(anomCount) });
    const p3Val = (cf && cf.measurable) ? t('tldr.p3.v', { fam: num(cf.families_count), anom: anomStr }) : t(conceptCount === 1 ? 'tldr.p3.fallback.one' : 'tldr.p3.fallback', { concepts, video: pct(s.video_share) });
    const p3Sub = t('tldr.p3.s');

    overviewExtras = `<div class="tldr-pillars">
        <div class="tldr-pillar">
          <div class="tldr-pillar-k">${esc(t('tldr.p1.k'))}${simplePop('tldr.p1.k', 'help.p1.title', 'help.p1.body')}</div>
          <div class="tldr-pillar-v">${esc(p1Val)}</div>
          <div class="tldr-pillar-s">${esc(p1Sub)}</div>
        </div>
        <div class="tldr-pillar">
          <div class="tldr-pillar-k">${esc(t('tldr.p2.k'))}${simplePop('tldr.p2.k', 'help.p2.title', 'help.p2.body')}</div>
          <div class="tldr-pillar-v">${esc(p2Val)}</div>
          <div class="tldr-pillar-s">${esc(p2Sub)}</div>
        </div>
        <div class="tldr-pillar">
          <div class="tldr-pillar-k">${esc(t('tldr.p3.k'))}${simplePop('tldr.p3.k', 'help.p3.title', 'help.p3.body', null, true)}</div>
          <div class="tldr-pillar-v">${esc(p3Val)}</div>
          <div class="tldr-pillar-s">${esc(p3Sub)}</div>
        </div>
      </div>
      <div class="verdict-mini-legend">
        <strong>${esc(t('leg.mini.label'))}</strong>
        <span class="vleg-item"><span class="v-scaling">${esc(t('verdict.scaling'))}</span><span>${esc(t('leg.mini.scaling'))}</span></span>
        <span class="vleg-item"><span class="v-holding">${esc(t('verdict.holding'))}</span><span>${esc(t('leg.mini.holding'))}</span></span>
        <span class="vleg-item"><span class="v-testing">${esc(t('verdict.testing'))}</span><span>${esc(t('leg.mini.testing'))}</span></span>
        <span class="vleg-item"><span class="v-review">${esc(t('verdict.review'))}</span><span>${esc(t('leg.mini.review'))}</span></span>
        <button type="button" class="linklike" data-action="rtab" data-value="ads" style="margin-left:auto">${esc(t('leg.mini.more'))}</button>
      </div>`;
  }

  return `<section class="tldr" aria-label="${esc(t('tldr.label'))}">
    <div class="tldr-head">
      <div class="tldr-title-group">
        <div class="tldr-eyebrow-row"><span class="tldr-label">${esc(t('tldr.label'))}</span></div>
        <h2 class="tldr-hero-title">${esc(t(r.mode === 'company' ? 'tldr.hero.company' : 'tldr.hero.keyword'))}${simplePop('tldr.label', 'help.quadro.title', 'help.quadro.body', 'help.quadro.how')}</h2>
      </div>
      <div class="tldr-act"><button class="linklike" data-action="guide">${esc(t('tldr.help'))}</button></div>
    </div>
    <div class="tldr-lines"><strong>${esc(main)}</strong><span>${esc(sub)}</span></div>
    ${overviewExtras}
  </section>`;
}
function renderKmSvg(d) {
  const W = 640, H = 188, padL = 42, padR = 16, padT = 12, padB = 26;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxX = Math.max(Number(d.tau_days || d.max_observed_days || 1), 1);
  const px = (dayVal) => +(padL + (Math.min(dayVal, maxX) / maxX) * plotW).toFixed(1);
  const py = (surv) => +(padT + (1 - Math.max(0, Math.min(1, surv))) * plotH).toFixed(1);
  const steps = d.curve || [];

  const kmPts = [[px(0), py(1)]];
  const topPts = [[px(0), py(1)]];
  const botPts = [[px(0), py(1)]];
  let prevS = 1, prevHi = 1, prevLo = 1;
  for (const step of steps) {
    const x = px(step.day);
    kmPts.push([x, py(prevS)], [x, py(step.survival)]);
    topPts.push([x, py(prevHi)], [x, py(step.ci_high)]);
    botPts.push([x, py(prevLo)], [x, py(step.ci_low)]);
    prevS = step.survival;
    prevHi = step.ci_high;
    prevLo = step.ci_low;
  }
  const endX = px(maxX);
  kmPts.push([endX, py(prevS)]);
  topPts.push([endX, py(prevHi)]);
  botPts.push([endX, py(prevLo)]);

  const linePath = kmPts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x},${y}`).join(' ');
  const bandPts = topPts.concat(botPts.reverse()).map(([x, y]) => `${x},${y}`).join(' ');

  const yTicks = [1.0, 0.5, 0.0].map((val) => {
    const y = py(val);
    const dash = val === 0.5 ? ' stroke-dasharray="4 4"' : '';
    return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="var(--line-soft)"${dash} stroke-width="1"/>
      <text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="var(--muted)" font-size="11">${Math.round(val * 100)}%</text>`;
  }).join('');

  const xCandidates = [0, 7, 14, 30, 60, 90, 120, 180].filter((v) => v <= maxX);
  if (xCandidates[xCandidates.length - 1] !== maxX) xCandidates.push(maxX);
  const xTicks = [];
  let lastTickX = -999;
  for (const val of xCandidates) {
    const x = px(val);
    if (x - lastTickX < 36 && val !== maxX) continue;
    lastTickX = x;
    const lbl = val === 0 ? '0' : t('dur.days.short', { n: val });
    xTicks.push(`<text x="${x}" y="${H - 6}" text-anchor="middle" fill="var(--muted)" font-size="11">${esc(lbl)}</text>`);
  }

  let medianMark = '';
  if (d.median_reached && d.median_days != null && d.median_days <= maxX) {
    const mx = px(d.median_days), my = py(0.5);
    medianMark = `<line x1="${mx}" y1="${my}" x2="${mx}" y2="${py(0)}" stroke="var(--warn)" stroke-dasharray="3 3" stroke-width="1.4"/>
      <circle cx="${mx}" cy="${my}" r="4" fill="var(--warn)" stroke="var(--surface)" stroke-width="1.5"/>`;
  }

  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('dur.chart.title'))}">
    ${yTicks}${xTicks.join('')}
    <polygon points="${bandPts}" fill="var(--accent)" fill-opacity="0.14"/>
    <path d="${linePath}" fill="none" stroke="var(--accent)" stroke-width="2.2" stroke-linejoin="round"/>
    ${medianMark}
  </svg>`;
}
function durataUnavailableText(d) {
  if (d.reason === 'country') return t('dur.unavail.country');
  if (d.reason === 'partial_list' && d.loaded_share == null) return t('dur.unavail.unverified');
  const share = d.loaded_share != null ? pct(d.loaded_share) : '—';
  if (d.reason === 'partial_list') return t('dur.unavail.partial_list', { share });
  if (d.reason === 'too_few_concepts') return t('dur.unavail.too_few_concepts', { found: num(d.concepts_in_window), window: num(d.window_days || 90) });
  if (d.reason === 'too_few_ended') return t('dur.unavail.too_few_ended', { ended: num(d.ended_in_window), found: num(d.concepts_in_window), window: num(d.window_days || 90) });
  return t('dur.unavail.other', { reason: d.reason || '—' });
}
function durFunnelHtml(d) {
  const raw = d.milestones || {};
  const entries = [7, 14, 30, 60, 90]
    .filter((age) => raw[String(age)] != null)
    .map((age) => ({ age, surv: Number(raw[String(age)]), isMedian: false }));
  if (d.median_reached && d.median_days != null) {
    const medAge = Math.max(1, Math.round(Number(d.median_days)));
    const match = entries.find((row) => row.age === medAge);
    if (match) match.isMedian = true;
    else entries.push({ age: medAge, surv: 0.5, isMedian: true });
  }
  if (!entries.length) return '';
  entries.sort((a, b) => a.age - b.age);

  const metaFor = (row) => {
    if (row.isMedian) return { phase: t('dur.funnel.pmed'), cls: 'warn', text: t('dur.funnel.mmed', { d: num(row.age) }), stage: t('dur.funnel.stage.med', { d: num(row.age) }) };
    if (row.age <= 7) return { phase: t('dur.funnel.p7'), cls: '', text: t('dur.funnel.m7'), stage: t('dur.funnel.stage.d', { d: num(row.age) }) };
    if (row.age <= 14) return { phase: t('dur.funnel.p14'), cls: '', text: t('dur.funnel.m14'), stage: t('dur.funnel.stage.d', { d: num(row.age) }) };
    if (row.age <= 30) return { phase: t('dur.funnel.p30'), cls: 'accent', text: t('dur.funnel.m30'), stage: t('dur.funnel.stage.d', { d: num(row.age) }) };
    if (row.age <= 60) return { phase: t('dur.funnel.p60'), cls: 'accent', text: t('dur.funnel.m60'), stage: t('dur.funnel.stage.d', { d: num(row.age) }) };
    return { phase: t('dur.funnel.p90'), cls: 'ok', text: t('dur.funnel.m90'), stage: t('dur.funnel.stage.d', { d: num(row.age) }) };
  };

  const rowsHtml = entries.map((row) => {
    const m = metaFor(row);
    const activePct = Math.max(0, Math.min(100, Math.round(row.surv * 100)));
    const endedPct = `${100 - activePct}%`;
    return `<tr${row.isMedian ? ' class="is-median"' : ''}>
      <td><strong>${esc(m.stage)}</strong></td>
      <td><div class="surv-bar-wrap"><div class="surv-track"><div class="surv-fill" style="width:${activePct}%"></div></div><strong class="num">${activePct}%</strong></div></td>
      <td class="num muted">${esc(t('dur.funnel.ended.val', { pct: endedPct }))}</td>
      <td><span class="phase-badge ${m.cls}">${esc(m.phase)}</span></td>
      <td class="muted">${esc(m.text)}</td>
    </tr>`;
  }).join('');

  return `<div class="lifecycle-card">
    <div class="sec-eyebrow">${esc(t('dur.funnel.eyebrow'))}${simplePop('dur.funnel.eyebrow', 'help.funnel.title', 'help.funnel.body')}</div>
    <h3 style="font-size:1rem;font-weight:660;margin-top:2px">${esc(t('dur.funnel.title'))}</h3>
    <div class="table-scroll"><table class="lifecycle-table">
      <thead><tr><th>${esc(t('dur.funnel.col.stage'))}</th><th>${esc(t('dur.funnel.col.active'))}</th><th>${esc(t('dur.funnel.col.ended'))}</th><th>${esc(t('dur.funnel.col.phase'))}</th><th>${esc(t('dur.funnel.col.meaning'))}</th></tr></thead>
      <tbody>${rowsHtml}</tbody>
    </table></div>
  </div>`;
}
function durataSection(r) {
  if (r.mode !== 'company') {
    return `<section class="durata-locked"><p class="muted">${esc(t('dur.locked'))}</p></section>`;
  }
  const d = r.durata;
  const activeWin = Number(S.durataWindow || (d && d.window_days) || 90);
  const windows = `<div class="switch" role="group" aria-label="${esc(t('dur.window'))}">${toggle('durata-window', [60, 90, 120, 180], activeWin, (v) => t('dur.days.short', { n: v }))}</div>`;
  const busy = S.durataBusy || Boolean(S.job || S.busy);
  let body = '';
  if (S.durataBusy) {
    body = `<div class="durata-busy-card">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap">
        <div>
          <strong>${esc(t('dur.loading', { window: activeWin }))}</strong>
          <small id="durata-elapsed" style="display:block;color:var(--muted);margin-top:3px">${esc(t('dur.elapsed', { sec: S.durataElapsed || 0 }))}</small>
        </div>
        <button type="button" class="btn quiet small" data-action="durata-cancel">${esc(t('dur.cancel'))}</button>
      </div>
      <div class="bar open" style="margin-top:12px"><i></i></div>
    </div>`;
  } else if (S.durataError) {
    body = `<p class="notice err" style="margin-top:14px">${esc(t('dur.err'))}</p>`;
  } else if (d && d.available) {
    const share = d.loaded_share != null ? pct(d.loaded_share) : '—';
    const lead = d.median_reached
      ? t('dur.summary.reached', { total: num(d.concepts_in_window), window: num(d.window_days || activeWin), active: num(d.active_in_window), ended: num(d.ended_in_window), share, median: num(d.median_days) })
      : t('dur.summary.open', { total: num(d.concepts_in_window), window: num(d.window_days || activeWin), active: num(d.active_in_window), ended: num(d.ended_in_window), share });
    const w = d.weibull;
    const weibullHtml = w
      ? `<strong>${esc(t(`dur.regime.${w.regime}`))}</strong>`
      : `<strong>${esc(t('dur.kpi.weibull.none'))}</strong><small>${esc(t('dur.kpi.weibull.none.sub'))}</small>`;
    const lindyHtml = (d.lindy && d.lindy.length)
      ? `<ul class="durata-lindy">${d.lindy.map((row) => `<li>${esc(t('dur.kpi.lindy.row', { age: num(row.after_days), share: pct(row.still_active_share), risk: num(row.at_risk) }))}</li>`).join('')}</ul>`
      : `<strong>${esc(t('dur.kpi.lindy.none'))}</strong><small>${esc(t('dur.kpi.lindy.none.sub'))}</small>`;
    const longItem = (d.longest_active || [])[0];
    const fastItem = (d.fastest_ended || [])[0];
    const example = (x) => { const ad = (r.ads || []).find((a) => a.library_id === x.library_id), name = `${t('dur.days.short', { n: x.days })} · ${ad ? firstLine(ad) || t('t.notext') : x.library_id}`; return ad ? `<button type="button" class="linklike" data-action="open-ad" data-value="${esc(ad.library_id)}">${esc(name)}</button>` : esc(name); };
    const exLong = (d.longest_active || []).slice(0, 2).map(example).join('');
    const exFast = (d.fastest_ended || []).slice(0, 2).map(example).join('');
    const smallNote = (d.small_sample || Number(d.ended_in_window || 0) < 20)
      ? `<p class="notice" style="margin-top:10px">${esc(t('dur.small_sample', { ended: num(d.ended_in_window || 0) }))}</p>`
      : '';
    body = `<p class="durata-lead">${esc(lead)}</p>
      ${smallNote}
      <div class="durata-kpis">
        <div class="durata-kpi"><span class="durata-kpi-label">${esc(t('dur.kpi.median'))}${simplePop('dur.kpi.median', 'help.dur.median.title', 'help.dur.median.body')}</span>
          <strong>${esc(d.median_reached ? days(d.median_days) : t('dur.kpi.open'))}</strong>
          <small>${esc(t('dur.kpi.rmst', { tau: num(d.tau_days || d.max_observed_days), days: num(d.rmst_days) }))}</small></div>
        <div class="durata-kpi"><span class="durata-kpi-label">${esc(t('dur.kpi.weibull'))}${weibullPop()}</span>${weibullHtml}</div>
        <div class="durata-kpi"><span class="durata-kpi-label">${esc(t('dur.kpi.lindy'))}${lindyPop(true)}</span>${lindyHtml}</div>
      </div>
      <div class="km-layout">
        <div class="durata-chart">
          <div class="durata-chart-head"><span>${esc(t('dur.chart.prob'))}${simplePop('dur.chart.prob', 'help.km.chart.title', 'help.km.chart.body')}</span>${d.median_reached ? `<strong>${esc(t('dur.chart.median', { n: num(d.median_days) }))}</strong>` : ''}</div>
          ${renderKmSvg(d)}
        </div>
        <div class="km-extremes-box">
          <div class="sec-eyebrow">${esc(t('dur.extremes.eyebrow'))}${simplePop('dur.extremes.eyebrow', 'help.extremes.title', 'help.extremes.body', null, true)}</div>
          <h3 style="font-size:1rem;font-weight:660;margin-top:2px">${esc(t('dur.extremes.title'))}</h3>
          <div class="km-extremes-rows">
            <div class="km-extreme-row"><span>${esc(t('dur.extremes.active_max'))}</span><strong class="num">${esc(longItem ? days(longItem.days) : '—')}</strong></div>
            <div class="km-extreme-row"><span>${esc(t('dur.extremes.fast_cut'))}</span><strong class="num">${esc(fastItem ? days(fastItem.days) : '—')}</strong></div>
            <div class="km-extreme-row"><span>${esc(t('dur.extremes.cohort', { window: num(d.window_days || activeWin) }))}</span><strong class="num">${esc(t('dur.extremes.cohort.val', { total: num(d.concepts_in_window), active: num(d.active_in_window), ended: num(d.ended_in_window) }))}</strong></div>
          </div>
          ${(exLong || exFast) ? `<div class="durata-examples">${exLong ? `<span>${esc(t('dur.examples.long'))}: ${exLong}</span>` : ''}${exFast ? `<span>${esc(t('dur.examples.fast'))}: ${exFast}</span>` : ''}</div>` : ''}
        </div>
      </div>
      ${durFunnelHtml(d)}
      <p class="tablenote">${esc(t('dur.note'))}</p>`;
  } else if (d && !d.available) {
    body = `<p class="notice" style="margin-top:14px">${esc(durataUnavailableText(d))}</p><p class="tablenote">${esc(t('dur.note'))}</p>`;
  } else {
    body = `<p class="muted" style="margin-top:12px">${esc(t('dur.idle'))}</p>`;
  }
  return `<section class="durata-sec">
    <div class="durata-head">
      <div class="durata-head-title">
        <div class="sec-eyebrow">${esc(t('dur.eyebrow'))}</div>
        <h2>${esc(t('dur.title'))}${durataPop()}</h2>
        <p>${esc(t('dur.sub'))}</p>
      </div>
      <div class="durata-controls">
        <span>${esc(t('dur.window'))}</span>${windows}
        <button class="btn small${d ? ' quiet' : ''}" data-action="durata-run" ${busy ? 'disabled' : ''}>${esc(t(d ? 'dur.rerun' : 'dur.run'))}</button>
      </div>
    </div>
    ${body}
  </section>`;
}
/* One rule for the colour, the legend and the words: how many times the average of eight weeks. */
function weekRatio(st, w) {
  const mean = st.lta_total ? st.lta_total / 8 : Number(st.lta_mean || 0), n = Number(w.concepts || 0);
  return w.is_sta && st.ratio != null ? Number(st.ratio) : mean > 0 ? Math.round((n / mean) * 100) / 100 : null;
}
function renderRitmoSvg(m) {
  const st = m.sta_lta || {};
  const weeks = st.weeks || [];
  if (!weeks.length) return '';
  const selIdx = S.seismoWeek != null && S.seismoWeek >= 0 && S.seismoWeek < weeks.length
    ? S.seismoWeek : weeks.length - 1;
  const W = 640, H = 152, padL = 34, padR = 14, padT = 18, padB = 24;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxY = Math.max(1, Number(st.lta_mean || 0), ...weeks.map((w) => Number(w.concepts || 0)));
  const slot = plotW / weeks.length;
  const barW = Math.max(18, Math.round(slot * 0.56));
  const yOf = (val) => +(padT + (1 - Math.max(0, val) / maxY) * plotH).toFixed(1);

  const bars = weeks.map((w, idx) => {
    const cx = padL + slot * (idx + 0.5);
    const x = +(cx - barW / 2).toFixed(1);
    const countVal = Number(w.concepts || 0);
    const rawH = Math.round((countVal / maxY) * plotH);
    const bh = countVal ? Math.max(4, rawH) : 1;
    const y = +(padT + plotH - bh).toFixed(1);
    const fill = weekRatio(st, w) >= 2.5 ? 'var(--warn)' : w.is_sta ? 'var(--accent)' : 'var(--now-dot, var(--line))';
    const lbl = w.week_start ? new Date(`${w.week_start}T12:00`).toLocaleDateString(S.lang, { day: 'numeric', month: 'short' }) : '';
    const isSel = idx === selIdx;
    const strokeAttr = isSel ? ' stroke="var(--text)" stroke-width="2"' : '';
    const hitX0 = +(padL + slot * idx).toFixed(1);
    const hitX1 = +(padL + slot * (idx + 1)).toFixed(1);
    return `<g class="ritmo-bar-hit" data-action="seismo-week" data-value="${idx}">
      <path class="bar-bg" d="M${hitX0},${padT} H${hitX1} V${padT + plotH} H${hitX0} Z" fill="var(--text)" opacity="0"/>
      <rect x="${x}" y="${y}" width="${barW}" height="${bh}" rx="3" fill="${fill}" fill-opacity=".95"${strokeAttr}/>
      <text x="${cx.toFixed(1)}" y="${Math.max(11, y - 4).toFixed(1)}" text-anchor="middle" paint-order="stroke" stroke="var(--page)" stroke-width="4" fill="${isSel ? 'var(--text)' : 'var(--muted)'}" font-size="10" font-weight="${isSel ? '700' : '500'}">${countVal}</text>
      <text x="${cx.toFixed(1)}" y="${H - 6}" text-anchor="middle" fill="${isSel ? 'var(--text)' : 'var(--muted)'}" font-size="10" font-weight="${isSel ? '700' : '500'}">${esc(lbl)}</text>
    </g>`;
  }).join('');

  const meanVal = Number(st.lta_mean || 0);
  const meanLine = meanVal > 0
    ? `<line x1="${padL}" y1="${yOf(meanVal)}" x2="${W - padR}" y2="${yOf(meanVal)}" stroke="var(--accent)" stroke-dasharray="4 4" stroke-width="1.3"/>`
    : '';
  const baseLine = `<line x1="${padL}" y1="${padT + plotH}" x2="${W - padR}" y2="${padT + plotH}" stroke="var(--line-soft)" stroke-width="1"/>`;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('rit.chart.title'))}">
    ${baseLine}${meanLine}${bars}
  </svg>`;
}
function ritWeekInspectorHtml(m, st) {
  const weeks = st.weeks || [];
  if (!weeks.length) return '';
  const idx = S.seismoWeek != null && S.seismoWeek >= 0 && S.seismoWeek < weeks.length
    ? S.seismoWeek : weeks.length - 1;
  const w = weeks[idx];
  const ratioVal = weekRatio(st, w);
  const dateLbl = w.week_start ? day(w.week_start) : `W${idx + 1}`;
  let desc = '';
  if (Number(w.concepts || 0) === 0) desc = t('rit.week.desc.zero');
  else if (ratioVal >= 2.5) desc = t('rit.week.desc.spike', { lta: num(st.lta_mean || 0) });
  else desc = t(`rit.week.desc.${ratioVal == null || ratioVal > 1.25 ? 'more' : ratioVal < .75 ? 'less' : 'norm'}`, { lta: num(st.lta_mean || 0) });

  return `<aside class="week-detail-card">
    <div class="sec-eyebrow">${esc(t('rit.week.eyebrow', { idx: idx + 1, tot: weeks.length }))}</div>
    <h3 style="font-size:1rem;font-weight:660;margin-top:2px">${esc(t('rit.week.title', { date: dateLbl, n: count(w.concepts || 0, 'n.concepts') }))}</h3>
    <div style="margin:10px 0">
      ${w.concepts && ratioVal != null ? `<div class="week-stat"><span class="muted">${esc(t('rit.week.ratio'))}</span><strong class="num">${esc(t('rit.week.ratio.val', { ratio: num(ratioVal) }))}</strong></div>` : ''}
      <div class="week-stat"><span class="muted">${esc((t('rit.chart.baseline', { n: num(st.lta_mean || 0) }).split(':')[0] || '').trim())}</span><strong class="num">${esc((t('rit.chart.baseline', { n: num(st.lta_mean || 0) }).split(':')[1] || '').trim())}</strong></div>
    </div>
    <p style="font-size:.86rem;color:var(--muted);line-height:1.48">${esc(desc)}</p>
    <p style="font-size:.78rem;color:var(--muted);margin-top:10px">${esc(t('rit.week.hint'))}</p>
  </aside>`;
}
function ritmoUnavailableText(m) {
  const share = m.loaded_share != null ? pct(m.loaded_share) : '—';
  if (m.reason === 'partial_list') return t('rit.unavail.partial_list', { share });
  if (m.reason === 'insufficient_history') return t('rit.unavail.insufficient_history');
  return t('rit.unavail.other', { reason: m.reason || '—' });
}
function ritmoSection(r, inNews = false) {
  if (!r) return '';
  if (r.mode !== 'company') {
    return !inNews ? `<section class="ritmo-locked"><p class="muted">${esc(t('rit.locked'))}</p></section>` : '';
  }
  if (!r.ritmo) return '';
  const m = r.ritmo;
  const busy = S.durataBusy || Boolean(S.job || S.busy);
  const refreshBtn = !inNews && r.page && r.page.page_id
    ? `<div class="ritmo-controls"><button class="btn small quiet" data-action="ritmo-refresh" ${busy ? 'disabled' : ''}>${esc(t('rit.refresh'))}</button></div>`
    : '';

  const ritNoteTxt = (m.snapshots || 0) < 2 ? t('rit.note.one') : t('rit.note', { snapshots: num(m.snapshots || 0) });
  let body = '';
  if (!m.available) {
    body = `<p class="notice" style="margin-top:14px">${esc(ritmoUnavailableText(m))}</p>
      <p class="ritmo-note">${esc(ritNoteTxt)}</p>`;
  } else {
    const st = m.sta_lta || {};
    const cu = m.cusum || {};
    const lt = m.littles_law || {};

    let stHtml;
    if (st.measurable) {
      const head = !st.sta_count ? t('rit.stalta.zero') : st.ratio != null ? t('rit.stalta.ratio', { ratio: num(st.ratio) }) : t('rit.stalta.burst');
      const stateLbl = hasT(`rit.state.${st.state}`) ? t(`rit.state.${st.state}`) : (st.state || '');
      stHtml = `<strong>${esc(head)}</strong>
        <small>${st.sta_count ? `${esc(stateLbl)} · ` : ''}${esc(t('rit.stalta.meta', { sta: num(st.sta_count), lta: num(st.lta_mean), p: num(st.p_value) }))}</small>
        ${st.survivor_bias_caveat ? `<small>${esc(t('rit.stalta.caveat'))}</small>` : ''}`;
    } else {
      stHtml = `<strong>${esc(t('rit.state.none'))}</strong>
        <small>${esc(t('rit.stalta.none_sub', { sta: num(st.sta_count || 0), lta: num(st.lta_total || 0) }))}</small>`;
    }

    let cuHtml;
    if (cu.measurable && cu.primary) {
      const p = cu.primary;
      const fmtLbl = hasT(`format.${p.format}`) ? t(`format.${p.format}`) : p.format;
      const head = cu.drift_detected
        ? t('rit.cusum.shift', { fmt: fmtLbl, from: Math.round(p.baseline_share * 100), to: Math.round(p.recent_share * 100) })
        : t('rit.cusum.steady');
      cuHtml = `<strong>${esc(head)}</strong>
        <small>${esc(t('rit.cusum.meta', { n: num(cu.concepts), days: num(cu.span_days), peak: num(p.cusum_peak), h: num(p.threshold) }))}</small>
        ${cu.drift_detected && p.changepoint_date ? `<small>${esc(t('rit.cusum.cp', { date: day(p.changepoint_date) }))}</small>` : ''}`;
    } else {
      cuHtml = `<strong>${esc(t('rit.state.none'))}</strong><small>${esc(t('rit.cusum.none_sub'))}</small>`;
    }

    let ltHtml;
    if (lt.measurable) {
      const stateKey = `rit.little.${lt.balance_state}`;
      const head = lt.steady_state_checked && hasT(stateKey)
        ? t(stateKey)
        : t('rit.little.implied', { days: num(lt.implied_mean_days) });
      const meta = lt.steady_state_checked
        ? t('rit.little.meta_checked', { active: num(lt.active_concepts), rate: num(lt.lambda_per_week), rmst: num(lt.mean_duration_days), exp: num(lt.expected_active), window: num(lt.cohort_window_days || 90) })
        : t('rit.little.meta_implied', { active: num(lt.active_concepts), rate: num(lt.lambda_per_week) });
      ltHtml = `<strong>${esc(head)}</strong><small>${esc(meta)}</small>`;
    } else {
      ltHtml = `<strong>${esc(t('rit.state.none'))}</strong><small>${esc(t('rit.little.none_sub'))}</small>`;
    }

    let alertHtml = '';
    if (m.trigger_ai) {
      const parts = [];
      if (st.trigger_ai) parts.push(st.ratio != null ? t('tldr.ritmo.spike_part', { ratio: num(st.ratio) }) : t('tldr.ritmo.burst_part'));
      if (cu.trigger_ai && cu.primary) {
        const p = cu.primary;
        const fmtLbl = hasT(`format.${p.format}`) ? t(`format.${p.format}`) : p.format;
        parts.push(t('tldr.ritmo.drift_part', { fmt: fmtLbl, from: Math.round(p.baseline_share * 100), to: Math.round(p.recent_share * 100) }));
      }
      const exIds = [...new Set([...(st.trigger_ai ? (st.recent_ids || []) : []), ...(cu.trigger_ai ? (cu.example_ids || []) : [])])].slice(0, 4);
      alertHtml = `<div class="ritmo-alert">
        <strong>${esc(t('rit.alert.lead'))} ${esc(parts.join(' · '))}</strong>
        <small>${esc(t('rit.alert.ids'))}</small>
        ${exIds.map((id) => (r.ads || []).find((ad) => ad.library_id === id)).filter(Boolean).map((ad) => `<button type="button" class="linklike" data-action="open-ad" data-value="${esc(ad.library_id)}">${esc(firstLine(ad) || t('t.notext'))}</button>`).join('')}
      </div>`;
    }

    const chartHtml = st.weeks && st.weeks.length
      ? `<div class="ritmo-inspector-grid">
          <div class="ritmo-chart">
            <div class="chart-legend">
              <span><i class="leg-dot" style="background:var(--warn)"></i>${esc(t('rit.leg.spike'))}</span>
              <span><i class="leg-dot" style="background:var(--accent)"></i>${esc(t('rit.leg.current'))}</span>
              <span><i class="leg-dot" style="background:var(--now-dot, var(--line))"></i>${esc(t('rit.leg.normal'))}</span>
            </div>
            <div class="ritmo-chart-head"><span>${esc(t('rit.chart.title'))}</span><span>${esc(t('rit.chart.baseline', { n: num(st.lta_mean || 0) }))} · <strong>${esc(t('rit.chart.sta', { n: num(st.sta_count || 0) }))}</strong></span></div>
            ${renderRitmoSvg(m)}
          </div>
          ${ritWeekInspectorHtml(m, st)}
        </div>` : '';

    body = `${alertHtml}
      <div class="ritmo-kpis">
        <div class="ritmo-kpi"><span class="ritmo-kpi-label">${esc(t('rit.kpi.stalta'))}${staLtaPop()}</span>${stHtml}</div>
        <div class="ritmo-kpi"><span class="ritmo-kpi-label">${esc(t('rit.kpi.cusum'))}${cusumPop()}</span>${cuHtml}</div>
        <div class="ritmo-kpi"><span class="ritmo-kpi-label">${esc(t('rit.kpi.little'))}${littlePop(true)}</span>${ltHtml}</div>
      </div>
      ${chartHtml}
      <p class="ritmo-note">${esc(ritNoteTxt)}</p>`;
  }

  return `<section class="ritmo-sec">
    <div class="ritmo-head">
      <div class="ritmo-head-title">
        <div class="sec-eyebrow">${esc(t('rit.eyebrow'))}${simplePop('rit.eyebrow', 'help.ritmo.eyebrow.title', 'help.ritmo.eyebrow.body')}</div>
        <h2>${esc(t('rit.title'))}${ritmoPop()}</h2>
        <p>${esc(t('rit.sub'))}</p>
      </div>
      ${refreshBtn}
    </div>
    ${body}
  </section>`;
}
function strutturaSection(r) {
  if (!r || !r.struttura) return '';
  const s = r.struttura;
  const subKey = r.mode === 'company' ? 'str.sub.company' : 'str.sub.keyword';
  const rc = s.reach_concentration || {};
  const cf = s.copy_families || {};
  const sh = s.shannon || {};

  let concHtml;
  if (rc.measurable) {
    const lvlKey = `str.conc.level.${rc.level}`;
    const lvl = hasT(lvlKey) ? t(lvlKey) : (rc.level || '');
    concHtml = `<strong>${esc(t('str.conc.head', { top1: pct(rc.top1_share), top3: pct(rc.top3_share) }))}</strong>
      <small>${esc(t('str.conc.meta', { level: lvl, n: num(rc.concepts_with_reach), hhi: num(rc.hhi), eff: num(rc.effective_n), gini: num(rc.gini) }))}</small>
      ${rc.scope === 'eu_uk' ? `<small>${esc(t('str.conc.scope_eu'))}</small>` : ''}`;
  } else {
    concHtml = `<strong>${esc(t('str.conc.none'))}</strong><small>${esc(t('str.conc.none_sub'))}</small>`;
  }

  let copyHtml;
  if (cf.measurable) {
    copyHtml = `<strong>${esc(t('str.copy.head', { k: num(cf.families_count), m: num(cf.evaluated) }))}</strong>
      <small>${esc(t('str.copy.meta', { ratio: num(cf.diversity_ratio), max: pct(cf.largest_family_share), ncd: num(cf.median_pairwise_ncd) }))}</small>`;
  } else {
    copyHtml = `<strong>${esc(t('str.copy.none'))}</strong><small>${esc(t('str.copy.none_sub'))}</small>`;
  }

  const shLine = (row, strKey, labelFn) => {
    if (!row || !row.measurable) return '';
    const lblKey = `str.shannon.label.${row.label}`;
    const lbl = hasT(lblKey) ? t(lblKey) : (row.label || '');
    const dom = labelFn ? labelFn(row.dominant) : row.dominant;
    return `<small>${esc(t(strKey, { label: lbl, eff: num(row.effective_k), k: num(row.categories), dom, share: pct(row.dominant_share) }))}</small>`;
  };
  const fmtLine = shLine(sh.formats, 'str.shannon.fmt', (d) => (hasT(`format.${d}`) ? t(`format.${d}`) : d));
  const destLine = shLine(sh.destinations, 'str.shannon.dest');
  let shHtml = '';
  if (fmtLine || destLine) shHtml += `${fmtLine}${destLine}`;
  else shHtml += `<small>${esc(t('str.shannon.none'))}</small>`;

  let famHtml = '';
  if (cf.measurable && (cf.top_families || []).length) {
    const chips = cf.top_families.map((fam) => {
      const famHead = fam.size === 1
        ? t('str.families.item.one', { share: pct(fam.share), id: fam.representative_id })
        : t('str.families.item', { size: num(fam.size), share: pct(fam.share), id: fam.representative_id });
      return `<button type="button" class="fam-chip" data-action="open-ad" data-value="${esc(fam.representative_id)}">
      <strong>${esc(famHead)}</strong>
      <span>${esc(fam.opening || '—')}</span>
    </button>`;
    }).join('');
    famHtml = `<div class="struttura-families">
      <div class="struttura-families-head">${esc(t('str.families.title'))}${simplePop('str.families.title', 'help.families.title', 'help.families.body')}</div>
      <div class="fam-chips">${chips}</div>
    </div>`;
  }

  const noteText = rc.measurable ? t('str.note', { n: num(rc.concepts_with_reach) }) : t('str.note.noreach');
  return `<section class="struttura-sec">
    <div class="struttura-head">
      <div class="struttura-head-title">
        <div class="sec-eyebrow">${esc(t('str.eyebrow'))}</div>
        <h2>${esc(t('str.title'))}${strutturaPop()}</h2>
        <p>${esc(t(subKey))}</p>
      </div>
    </div>
    <div class="struttura-kpis">
      <div class="struttura-kpi"><span class="struttura-kpi-label">${esc(t('str.kpi.conc'))}${concPop()}</span>${concHtml}</div>
      <div class="struttura-kpi"><span class="struttura-kpi-label">${esc(t('str.kpi.copy'))}${ncdPop()}</span>${copyHtml}</div>
      <div class="struttura-kpi"><span class="struttura-kpi-label">${esc(t('str.kpi.shannon'))}${shannonPop(true)}</span>${shHtml}</div>
    </div>
    ${famHtml}
    <p class="struttura-note">${esc(noteText)}</p>
  </section>`;
}
function anomDetailText(item, baselines) {
  const m = item.metrics || {};
  const b = baselines || {};
  const perDay = t('t.perday').toLowerCase();
  const rpd = m.reach_per_day != null ? `${num(Math.round(m.reach_per_day))} ${perDay}` : '—';
  const medianRpd = b.median_reach_per_day != null ? `${num(Math.round(b.median_reach_per_day))} ${perDay}` : '—';
  const daysStr = m.days_running != null ? days(m.days_running) : '—';
  const medDaysStr = b.median_days != null ? days(Math.round(Number(b.median_days))) : '—';
  const medCharsStr = b.median_body_chars != null ? num(Math.round(Number(b.median_body_chars))) : '—';
  const creativesStr = oneOrMore('f.reused.n', m.creatives || 1);
  if (item.kind === 'long_live_low_reach') {
    return t('anom.detail.long_live_low_reach', { days: daysStr, median_days: medDaysStr, rpd, median_rpd: medianRpd });
  }
  if (item.kind === 'fast_breakout_reach') {
    return t('anom.detail.fast_breakout_reach', { days: daysStr, rpd, median_rpd: medianRpd });
  }
  if (item.kind === 'high_reach_minimal_copy') {
    return t('anom.detail.high_reach_minimal_copy', { rpd, median_rpd: medianRpd, chars: num(m.body_chars ?? 0), median_chars: medCharsStr });
  }
  if (item.kind === 'many_creatives_low_reach') {
    return t('anom.detail.many_creatives_low_reach', { creatives: creativesStr, rpd, median_rpd: medianRpd });
  }
  if (item.kind === 'long_live_single_creative_top_rank') {
    const basis = m.reach_per_day != null
      ? rpd
      : (m.impression_rank != null ? t('anom.norpd', { rank: num(m.impression_rank) }) : '—');
    return t('anom.detail.long_live_single_creative_top_rank', { days: daysStr, basis });
  }
  return item.detail || '';
}
function anomalieSection(r) {
  if (!r || !r.anomalie) return '';
  const a = r.anomalie;
  const subKey = r.mode === 'company' ? 'anom.sub.company' : 'anom.sub.keyword';
  let body = '';
  if (!a.available) {
    body = `<p class="notice" style="margin-top:14px">${esc(t('anom.unavail'))}</p>`;
  } else if (!(a.items || []).length) {
    body = `<p class="muted" style="margin-top:14px">${esc(t('anom.empty'))}</p>`;
  } else {
    const cards = a.items.map((item) => {
      const m = item.metrics || {};
      const kindKey = `anom.kind.${item.kind}`;
      const kindLbl = hasT(kindKey) ? t(kindKey) : item.kind;
      const rpdTxt = m.reach_per_day != null
        ? `${num(m.reach_per_day)} ${t('t.perday').toLowerCase()}`
        : (m.impression_rank != null ? t('anom.norpd', { rank: num(m.impression_rank) }) : '—');
      const metaTxt = t('anom.meta', {
        days: m.days_running != null ? days(m.days_running) : '—',
        creatives: oneOrMore('f.reused.n', m.creatives || 1),
        rpd: rpdTxt,
      });
      return `<button type="button" class="anom-card" data-action="open-ad" data-value="${esc(item.library_id)}">
        <span class="anom-tag">${esc(kindLbl)}</span>
        <strong class="anom-open">${esc(item.opening || t('t.notext'))}</strong>
        <small class="anom-detail">${esc(anomDetailText(item, a.baselines))}</small>
        <span class="anom-meta">${esc(metaTxt)}</span>
      </button>`;
    }).join('');
    body = `<div class="anomalie-grid">${cards}</div>`;
  }
  return `<section class="anomalie-sec">
    <div class="anomalie-head">
      <div class="anomalie-head-title">
        <div class="sec-eyebrow">${esc(t('anom.eyebrow'))}</div>
        <h2>${esc(t('anom.title'))}${anomaliePop()}</h2>
        <p>${esc(t(subKey))}</p>
      </div>
    </div>
    ${body}
    <p class="anomalie-note">${esc(t('anom.note'))}</p>
  </section>`;
}
function tierPanelHtml() {
  const tiers = [
    ['v-scaling', 'tier.s.tag', 'tier.s.desc'],
    ['v-holding', 'tier.a.tag', 'tier.a.desc'],
    ['v-average', 'tier.b.tag', 'tier.b.desc'],
    ['v-testing', 'tier.t.tag', 'tier.t.desc'],
    ['v-review', 'tier.r.tag', 'tier.r.desc'],
  ].map(([cls, tag, desc]) => `<div class="tier-item">
    <span class="${cls}">${esc(t(tag))}</span>
    <p>${esc(t(desc))}</p>
  </div>`).join('');
  return `<div class="tier-panel">
    <div class="tier-panel-head">
      <span class="sec-eyebrow" style="margin-bottom:0">${esc(t('tier.panel.title'))}${tierScalePop()}</span>
      <span class="muted" style="font-size:.78rem">${esc(t('tier.panel.sub'))}</span>
    </div>
    <div class="tier-legend-grid">${tiers}</div>
    <div class="rel-strip">
      <strong>${esc(t('tier.rel.title'))}</strong>
      <span><strong>${esc(t('reliability.high'))}:</strong> ${esc(t('leg.r.high'))}</span>
      <span><strong>${esc(t('reliability.medium'))}:</strong> ${esc(t('leg.r.medium'))}</span>
      <span><strong>${esc(t('reliability.low'))}:</strong> ${esc(t('leg.r.low'))}</span>
    </div>
  </div>`;
}
function tableSection(r) {
  const company = r.mode === 'company';
  const isCards = S.adsView === 'cards';
  const countryName = region(r.country);
  const bodyHtml = isCards
    ? `<div class="ads-grid" id="ads-grid">${cardsGridHtml(r)}</div>`
    : `<div class="table-scroll"><table class="ads${company ? '' : ' mixed'}"><thead><tr><th></th><th>${esc(t('t.ad'))}${adColPop()}</th><th>${esc(t('t.tier'))}${tierScalePop()}</th>
    <th class="r">${esc(t('t.score'))}${scoreScalePop(true)}</th><th class="r">${esc(t('t.days'))}${daysColPop(true)}</th><th class="r">${esc(t('t.creatives'))}${creativesColPop(true)}</th>
    ${company ? '' : `<th>${esc(t('t.format'))}</th>`}<th class="r">${esc(t('t.reached', { country: countryName }))}${reachedColPop(countryName, true)}</th><th class="r">${esc(t('t.perday'))}${perdayPop(true)}</th></tr></thead>
    <tbody id="ads-tbody">${tableRowsHtml(r)}</tbody></table></div>`;
  const opened = r.deep ? r.deep.read : r.ads.reduce((sum, ad) => sum + (ad.reach ? 1 : 0) + Object.keys(ad.card_reach || {}).length, 0);
  const concepts = r.deep ? r.deep.concepts : r.ads.filter((ad) => ad.reach).length;
  return `<section>
    <div class="sec-eyebrow">${esc(t('ads.eyebrow'))}</div>
    <div style="display:flex;align-items:flex-start;justify-content:space-between;flex-wrap:wrap;gap:12px;margin-bottom:14px">
      <div>
        <h2 class="sec-title-line">${esc(t('ads.title', { country: countryName }))}${simplePop('ads.eyebrow', 'help.ads.sec.title', 'help.ads.sec.body')}</h2>
        <p class="muted" style="font-size:.9rem;margin-top:3px">${esc(t('ads.sub'))}</p>
      </div>
    </div>
    ${tierPanelHtml()}
    <div class="sortbar">
      <span>${esc(t('sort.by'))}</span><div class="switch" role="group">${toggle('sort', ['score', 'perday', 'days'].filter((v) => v !== 'perday' || r.ads.some((ad) => ad.reach_per_day != null)), S.sort, (v) => t(`sort.${v}`))}</div>
      <div class="switch" role="group">${toggle('tfilter', ['all', 'scaling', 'video', 'high'], S.filter, (v) => t(`filter.${v}`))}</div>
      <div class="switch" role="group">${toggle('ads-view', ['table', 'cards'], S.adsView, (v) => t(`ads.view.${v}`))}</div>
      <span class="sort-spacer"></span>
      <input type="search" class="tbl-search" id="tbl-q" data-bind="tableQuery" value="${esc(S.tableQuery)}" placeholder="${esc(t('filter.search'))}" autocomplete="off">
      <button class="btn quiet small" data-action="export-csv">${esc(t('export.csv'))}</button>
    </div>
    ${tableLegend()}
    ${bodyHtml}${opened ? `<p class="tablenote">${esc(t(concepts === 1 ? 't.note.one' : 't.note', { concepts: count(concepts, 'n.concepts'), opened: count(opened, 'n.ads') }))}</p>` : ''}</section>`;
}
function liveStepperHtml() {
  const title = S.mode === 'compare' ? t('ask.both', { a: S.company, b: S.companyB }) : S.mode === 'company' ? ((S.job && S.pending && S.pending.page_name) || S.company || t('mode.company')) : (S.query || t(`mode.${S.mode}`));
  return `<div class="live-stepper">
    <h2>${esc(title)}</h2>
    <div class="step-meta"><span id="ptext"></span><span class="num" id="pleft"></span></div>
    <div class="bar open" id="pbar"><i></i></div>
    <div class="step-row">${[1, 2, 3, 4].map((n) => `<div class="step-item">${esc(t(`step.${n}`))}</div>`).join('')}</div>
  </div>`;
}
function studioTabBadge(r, tab) {
  if (tab === 'ads') return num((r.ads || []).length);
  if (tab === 'seismo' && r.ritmo && r.ritmo.sta_lta && r.ritmo.sta_lta.state === 'spike' && r.ritmo.sta_lta.ratio != null) {
    return `${num(r.ritmo.sta_lta.ratio)}x`;
  }
  if (tab === 'durata' && r.durata && r.durata.available && r.durata.median_reached && r.durata.median_days != null) {
    return t('dur.days.short', { n: num(r.durata.median_days) });
  }
  if (tab === 'structure' && r.anomalie && (r.anomalie.items || []).length) {
    return num(r.anomalie.items.length);
  }
  return null;
}
function studioTabsHtml(r) {
  const btns = STUDIO_TABS.map((tab, idx) => {
    const badge = studioTabBadge(r, tab);
    return `<button type="button" class="studio-tab" role="tab" data-action="rtab" data-value="${tab}" aria-selected="${S.tab === tab}">
      <span class="tab-num">${idx + 1}.</span><span>${esc(t(`tab.${tab}`))}</span>${badge != null ? `<span class="tab-badge">${esc(badge)}</span>` : ''}
    </button>`;
  }).join('');
  return `<nav class="studio-tabs" role="tablist">${btns}<span class="tab-hint">${esc(t('tab.hint'))}</span></nav>`;
}
/* ---------- chosen and reached audience ---------- */
const AUD_AGES = [18, 25, 35, 45, 55, 65];
const AUD_FIRST = 6;                         // comparisons shown before "show the others"
const audPct = (v) => (v > 0 && v < 1 ? '<1%' : v > 99 && v < 100 ? '>99%' : `${Math.round(v)}%`);
const audRange = (low, high) => (audPct(low) === audPct(high) ? audPct(low) : `${audPct(low).replace('%', '')}–${audPct(high)}`);
const audGroups = (r) => ((r.pubblico && r.pubblico.groups) || []).filter((g) => g.ads.length);
const audGender = (code) => t(`aud.gender.${code}`);
function audPlaces(g) {
  if (!g.places.length) return '';
  return g.places.length <= 2 ? g.places.map((place) => placeLabel(place).split(',')[0]).join(', ') : count(g.places.length, 'n.places');
}
/* One colour each for women, men and age, always with a sign or a word beside it. */
const AUD_ICON = { women: '<circle cx="8" cy="5.5" r="3.7"/><path d="M8 9.2V15M5.4 12.4h5.2"/>', men: '<circle cx="6.3" cy="9.7" r="3.9"/><path d="M9.1 6.9 14 2M10 2h4v4"/>', age: '<path d="M2 8h12M2 5v6M14 5v6"/>' };
const audTag = (kind, text) => `<span class="tag ${kind}"><svg viewBox="0 0 16 16" aria-hidden="true">${AUD_ICON[kind]}</svg>${esc(text)}</span>`;
const audKind = { Men: 'men', Women: 'women' };
const audSpan = (g) => `${g.age_min}${g.age_max >= 65 ? '–65+' : g.age_max > g.age_min ? `–${g.age_max}` : ''}`;
const audAsked = (g) => `${(g.gender === 'All' ? ['Women', 'Men'] : [g.gender]).map((who) => audTag(audKind[who], audGender(who))).join('')}${audTag('age', t('aud.age.tag', { range: audSpan(g) }))}`;
/* All the ads of the group taken together. */
function audTotal(g) {
  const sum = (pick) => g.ads.reduce((total, ad) => total + pick(ad), 0);
  const male = sum((ad) => ad.male), men = 100 * male / (male + sum((ad) => ad.female));
  const bands = AUD_AGES.map((_, i) => sum((ad) => ad.bands[i])), all = bands.reduce((x, y) => x + y, 0);
  return { men, bands: bands.map((n) => 100 * n / all), from: (age) => 100 * bands.slice(AUD_AGES.indexOf(age)).reduce((x, y) => x + y, 0) / all };
}
const audSplit = (men, big) => `<span class="aud-split${big ? ' big' : ''}"><b>${audTag('women', audPct(100 - men))}</b><i style="flex-grow:${Math.max(.5, 100 - men).toFixed(1)}"></i><i class="men" style="flex-grow:${Math.max(.5, men).toFixed(1)}"></i><b>${audTag('men', audPct(men))}</b></span>`;
/* Gender to point out: the one that was not chosen; men when both were. */
const audOther = (g) => (g.gender === 'Men' ? 'Women' : 'Men');
const audMen = (ad) => 100 * ad.male / (ad.male + ad.female);
function audState(r) {
  const groups = audGroups(r);
  const a = S.aud || (S.aud = { group: 0, more: null });
  if (!groups[a.group]) a.group = 0;
  const g = groups[a.group];
  if (g && a.view == null) Object.assign(a, { view: g.view, age: g.age, who: 'all' });
  return { groups, g, a };
}
/* Share shown for one ad: the other gender, or people from the chosen age up (all, men or women). */
function audValue(ad, g, a, age = a.age) {
  if (a.view === 'gender') return audOther(g) === 'Men' ? audMen(ad) : 100 - audMen(ad);
  const bands = a.who === 'all' ? ad.bands : ad[`${a.who}_bands`];
  const base = (a.who === 'all' ? ad.bands : ad.male_bands.concat(ad.female_bands)).reduce((x, y) => x + y, 0);
  return 100 * bands.slice(AUD_AGES.indexOf(age)).reduce((x, y) => x + y, 0) / base;
}
const audWho = (a) => (a.age === 18 ? t(`aud.who.${a.who}`) : t(`aud.who.${a.who}.from`, { age: a.age }));
/* Was the chosen gender kept, fully or almost? Then that gender is the one to show. */
const audKept = (g) => g.state === 'respected' || g.state === 'mostly';
/* The finding of a group: the gender that counts, or the people from its age up. */
function audFound(g, view = g.view) {
  const total = audTotal(g);
  if (view === 'age') return { kind: 'age', share: audPct(total.from(g.age)), what: t('aud.from', { age: g.age }) };
  const who = audKept(g) || (g.gender === 'All' && total.men < 50) ? (g.gender === 'All' ? 'Women' : g.gender) : audOther(g);
  return { kind: audKind[who], share: audPct(who === 'Men' ? total.men : 100 - total.men), what: audGender(who).toLowerCase() };
}
const audFoundTag = (g) => { const f = audFound(g); return audTag(f.kind, `${f.share} ${f.what}`); };
function audCard(g, i, on, logo) {
  const small = [count(g.ads.length, 'aud.n'), logo == null ? audPlaces(g) : '', g.ads[0].started ? day(g.ads[0].started) : ''].filter(Boolean).join(', ');
  const total = audTotal(g);
  return `<button type="button" class="aud-pick" data-action="aud-group" data-value="${i}" aria-pressed="${on}">
    <span class="aud-pick-t">${logo == null ? '' : avatar(logo, g.page)}<span>${logo == null ? '' : `<strong>${esc(g.page)}</strong>`}<small>${esc(small)}</small></span></span>
    <span class="aud-l">${esc(t('aud.pick.chosen'))}</span><span class="tags">${audAsked(g)}</span>
    <span class="aud-l">${esc(t('aud.pick.reached'))}${g.state === 'beyond' ? `<em>${esc(t('aud.flag'))}</em>` : ''}</span>${audSplit(total.men)}
    <span class="tags">${audTag('age', `${audPct(total.from(g.age))} ${t('aud.from', { age: g.age })}`)}</span></button>`;
}
/* Chosen beside reached, for gender and for age at once. */
function audMatch(r, g) {
  const total = audTotal(g), top = Math.max(...total.bands);
  const row = (view, label, asked, extra, reached) => {
    const f = audFound(g, view), span = view === 'age' ? g.ages[String(g.age)] : f.kind === 'men' ? g.men : { low: 100 - g.men.high, high: 100 - g.men.low };
    const spread = g.ads.length > 1 && audPct(span.low) !== audPct(span.high) ? `<small>${esc(t('aud.spread', { low: audPct(span.low), high: audPct(span.high) }))}</small>` : '';
    return `<div class="aud-row"><h3>${esc(label)}</h3><div><span class="aud-l">${esc(t('aud.pick.chosen'))}</span><span class="tags">${asked}</span>${extra}</div>
      <div><span class="aud-l">${esc(t('aud.pick.reached'))}</span><p class="aud-big ${f.kind}"><strong>${esc(f.share)}</strong> ${esc(f.what)}${spread}</p>${reached}</div></div>`;
  };
  const inside = (i) => AUD_AGES[i] <= Math.min(g.age_max, 65) && (AUD_AGES[i + 1] || 99) > g.age_min;
  const bands = AUD_AGES.map((age, i) => `<li class="${inside(i) ? 'in' : ''}"><b>${audPct(total.bands[i])}</b><i style="height:${Math.max(2, 58 * total.bands[i] / top).toFixed(1)}px"></i><span>${i === 5 ? '65+' : `${age}–${AUD_AGES[i + 1] - 1}`}</span></li>`).join('');
  const lead = findAd(g.ads[0].concept_id) || {};
  return `<div class="aud-match"><header>${avatar(lead.logo || '', g.page)}<strong>${esc(g.page)}</strong><span>${esc([count(g.ads.length, 'aud.n'), audPlaces(g)].filter(Boolean).join(', '))}</span></header>
    ${row('gender', t('aud.view.gender'), (g.gender === 'All' ? ['Women', 'Men'] : [g.gender]).map((who) => audTag(audKind[who], audGender(who))).join(''), '', audSplit(total.men, true))}
    ${row('age', t('aud.view.age'), audTag('age', t('aud.age.years', { range: audSpan(g) })), `<span class="aud-range">${AUD_AGES.map((_, i) => `<i class="${inside(i) ? 'in' : ''}"></i>`).join('')}</span>`, `<ol class="aud-bands">${bands}</ol>`)}</div>`;
}
/* Companies first, one card each; then the groups of ads of the chosen one, when it has several. */
function audChooser(r, groups, a) {
  const pageOf = (g) => g.page_id || g.page, mine = pageOf(groups[a.group]);
  const first = window.innerWidth <= 640 ? 3 : AUD_FIRST;
  const block = (kind, title, cards, at) => {
    const all = a.more === kind, shown = all ? cards : cards.slice(0, Math.max(first, at + 1)), rest = cards.length - shown.length;
    return `<div class="aud-choose"><h3>${esc(title)}</h3><div class="aud-picks">${shown.join('')}</div>
      ${rest > 0 ? `<button type="button" class="linklike" data-action="aud-more" data-value="${kind}">${esc(count(rest, `aud.more.${kind}`))}</button>` : ''}</div>`;
  };
  const heads = groups.map((g, i) => ({ g, i })).filter(({ g }, i) => groups.findIndex((other) => pageOf(other) === pageOf(g)) === i);
  const own = groups.map((g, i) => ({ g, i })).filter(({ g }) => pageOf(g) === mine);
  let out = '';
  if (heads.length > 1) {
    out += block('page', t('aud.choose.page'), heads.map(({ g, i }) => audCard(g, i, pageOf(g) === mine, (findAd(g.ads[0].concept_id) || {}).logo || '')),
      heads.findIndex(({ g }) => pageOf(g) === mine));
  }
  if (own.length > 1) {
    out += block('setting', heads.length > 1 ? t('aud.choose.setting.of', { page: groups[a.group].page }) : t('aud.choose.setting'),
      own.map(({ g, i }) => audCard(g, i, i === a.group, null)), own.findIndex(({ i }) => i === a.group));
  }
  return out;
}
function audExplain(g, a, low, high) {
  const lines = [];
  if (a.view === 'gender' && g.gender !== 'All') {
    lines.push(high < 1 ? t('aud.x.respected') : g.state === 'mostly' ? t('aud.x.mostly', { share: audRange(low, high) }) : g.suggestion ? t('aud.x.suggestion') : t('aud.x.beyond'));
  } else if (g.ads.length < 2) {
    lines.push(t('aud.x.single'));
  } else if (a.view === 'age' && a.age === 18 && a.who === 'all') {
    lines.push(t('aud.x.everyone'));
  } else {
    const points = a.view === 'gender' ? g.men.points : a.who === 'all' ? (g.ages[String(a.age)] || {}).points : null;
    const gap = count(Math.round(high) - Math.round(low), 'aud.points');
    lines.push(points == null ? t('aud.x.nolimit', { gap }) : t(high - low > points ? 'aud.x.wide' : 'aud.x.usual', { gap, limit: points, n: g.ads.length }));
  }
  if (g.ads.length > 1 && high - low >= 1) lines.push(t('aud.x.why'));
  return lines.join(' ');
}
function audCurveSvg(g, a, sorted) {
  const W = 720, H = 340, L = 46, R = 20, TOP = 26, B = 34;
  const top = a.who === 'all' ? 100 : Math.max(20, Math.ceil(Math.max(...g.ads.map((ad) => audValue(ad, g, a, 18))) / 20) * 20);
  const px = (i) => +(L + (W - L - R) * i / 5).toFixed(1);
  const py = (v) => +(TOP + (H - TOP - B) * (1 - v / top)).toFixed(1);
  const k = AUD_AGES.indexOf(a.age), x = px(k), first = sorted[0], last = sorted[sorted.length - 1];
  const line = (ad, cls) => `<polyline class="aud-line ${cls}" data-id="${esc(ad.library_id)}" points="${AUD_AGES.map((age, i) => `${px(i)},${py(audValue(ad, g, a, age))}`).join(' ')}"/>`;
  const grid = [0, .25, .5, .75, 1].map((f) => `<line class="aud-grid" x1="${L}" x2="${W - R}" y1="${py(top * f)}" y2="${py(top * f)}"/><text x="${L - 9}" y="${py(top * f) + 4}" text-anchor="end">${Math.round(top * f)}%</text>`).join('');
  const ticks = AUD_AGES.map((age, i) => `<text x="${px(i)}" y="${H - 10}" text-anchor="${i === 5 ? 'end' : 'middle'}"${i === k ? ' class="on"' : ''}>${age}${i === 5 ? '+' : ''}</text>`).join('');
  const high = audValue(first, g, a), low = audValue(last, g, a), many = sorted.length > 1 && audPct(high) !== audPct(low);
  const right = k < 4;
  const mark = k === 0 && a.who === 'all' ? '' : `<text class="aud-num" x="${right ? x + 13 : x - 13}" y="${Math.max(TOP + 24, py(high) - 13)}" text-anchor="${right ? 'start' : 'end'}">${audPct(high)}</text>
    ${many && k > 0 && k < 5 ? `<text class="aud-num" x="${x - 13}" y="${Math.min(H - B - 8, py(low) + 30)}" text-anchor="end">${audPct(low)}</text>` : ''}`;
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('aud.chart.alt', { who: audWho(a), share: audRange(low, high) }))}">
    <rect class="aud-band" x="${x}" y="${TOP}" width="${W - R - x}" height="${H - TOP - B}"/>${grid}${ticks}
    ${sorted.slice(1, -1).map((ad) => line(ad, '')).join('')}${sorted.length > 1 ? line(last, 'low') : ''}${line(first, 'high')}
    <line class="aud-mark" x1="${x}" x2="${x}" y1="${TOP - 9}" y2="${H - B}"/><circle class="aud-knob" cx="${x}" cy="${TOP - 11}" r="8"/>
    ${sorted.length > 1 ? `<circle class="aud-dot low" cx="${x}" cy="${py(low)}" r="5.5"/>` : ''}<circle class="aud-dot high" cx="${x}" cy="${py(high)}" r="5.5"/>${mark}</svg>`;
}
function audBody(r) {
  const { groups, g, a } = audState(r);
  const sorted = [...g.ads].sort((x, y) => audValue(y, g, a) - audValue(x, g, a));
  const high = audValue(sorted[0], g, a), low = audValue(sorted[sorted.length - 1], g, a);
  const split = g.ads.every((ad) => ad.male_bands);
  const ofGender = a.view === 'gender', kept = ofGender && audKept(g);
  const what = ofGender ? audGender(kept ? g.gender : audOther(g)).toLowerCase() : audWho(a);
  const rows = sorted.map((ad, i) => {
    const lead = findAd(ad.concept_id) || {}, value = audValue(ad, g, a), share = kept ? 100 - value : value;
    const cls = i === 0 ? ' high' : i === sorted.length - 1 ? ' low' : '';
    return `<button type="button" class="aud-ad" data-action="open-ad" data-id="${esc(ad.library_id)}" data-value="${esc(ad.concept_id)}">${ofGender ? '' : `<i class="${cls}"></i>`}
      ${lead.thumbnail ? mediaImg(lead.thumbnail, 'thumb', '', true) : ''}<span><strong>${esc(firstLine(lead) || t('t.notext'))}</strong><small>${esc(t('aud.ad.meta', { day: day(ad.started), people: num(ad.male + ad.female) }))}</small></span>${ofGender ? audSplit(audMen(ad)) : `<b>${audPct(share)}</b>`}</button>`;
  }).join('');
  const tab = (value, on, label, act) => `<button type="button" data-action="${act}" data-value="${value}" aria-pressed="${on}">${esc(label)}</button>`;
  return `${audChooser(r, groups, a)}
    ${audMatch(r, g)}
    <p class="aud-x">${esc(audExplain(g, a, low, high))}</p>
    <div class="aud-ctl"><h3>${esc(t('aud.each'))}</h3><div class="switch" role="group" aria-label="${esc(t('aud.view'))}">${tab('gender', ofGender, t('aud.view.gender'), 'aud-view')}${tab('age', !ofGender, t('aud.view.age'), 'aud-view')}</div>
      ${!ofGender && split ? `<div class="switch" role="group" aria-label="${esc(t('aud.people'))}">${tab('all', a.who === 'all', t('aud.p.all'), 'aud-who')}${tab('female', a.who === 'female', t('aud.p.female'), 'aud-who')}${tab('male', a.who === 'male', t('aud.p.male'), 'aud-who')}</div>` : ''}
      ${ofGender ? '' : `<span>${esc(t('aud.drag'))}</span>`}</div>
    ${ofGender ? `<div class="aud-list wide">${rows}</div>` : `<div class="aud-cols ${{ male: 'men', female: 'women' }[a.who] || 'age'}"><div><div class="aud-chart" id="aud-chart">${audCurveSvg(g, a, sorted)}<input type="range" min="0" max="5" step="1" value="${AUD_AGES.indexOf(a.age)}" data-aud-age aria-label="${esc(t('aud.slider'))}" aria-valuetext="${esc(audWho(a))}"></div><p class="aud-axis">${esc(t('aud.axis'))}</p></div>
      <div class="aud-list"><h3>${esc(t('aud.list'))}<span>${esc(what)}</span></h3>${rows}</div></div>`}
    <p class="tablenote">${esc(t(g.scope === 'country' ? 'aud.note.country' : 'aud.note.published', { country: region(r.country) }))}${g.too_few_people ? ` ${esc(count(g.too_few_people, 'aud.few'))}` : ''}</p>`;
}
function audienceSection(r) {
  const p = r.pubblico, ready = p && audGroups(r).length;
  const why = !p || p.reason === 'not_read' ? 'aud.none.unread' : p.reason === 'too_few' ? 'aud.none.few' : 'aud.none.reach';
  return `<section class="aud"><h2 class="sec-title-line">${esc(t('aud.title'))}${simplePop('aud.title', 'aud.title', 'help.aud.body', 'help.aud.how')}</h2>
    <p class="aud-sub">${esc(t('aud.sub'))}</p>${ready ? `<div id="aud-body">${audBody(r)}</div>` : `<p class="notice" style="margin-top:14px">${esc(t(why))}</p>`}</section>`;
}
/* Redraw the section only, and give the focus back to the control that was used. */
function renderAudience(focus) {
  const box = $('#aud-body');
  if (!box || !S.result) return;
  box.innerHTML = audBody(S.result);
  hydrateMcpImages();
  const again = focus && $(focus, box);
  if (again) again.focus({ preventScroll: true });
}
function audTeaser(r) {
  const g = audGroups(r).find((row) => row.state === 'beyond' || row.state === 'differs');
  if (!g) return '';
  return `<section class="changes aud-tease"><p><strong>${esc(g.page)}</strong><span>${esc(t('aud.pick.chosen'))}</span>${audAsked(g)}<span>${esc(t('aud.pick.reached'))}</span>${audFoundTag(g)}</p><button type="button" class="btn quiet small" data-action="rtab" data-value="audience">${esc(t('aud.teaser.btn'))}</button></section>`;
}
function audDragTo(clientX) {
  const svg = $('#aud-chart svg');
  if (!svg || !S.aud) return;
  const box = svg.getBoundingClientRect();
  const at = ((clientX - box.left) / box.width * 720 - 46) / (720 - 46 - 20) * 5;
  const age = AUD_AGES[Math.max(0, Math.min(5, Math.round(at)))];
  if (age !== S.aud.age) { S.aud.age = age; renderAudience(); }
}
let audDragging = false;
document.addEventListener('pointerdown', (event) => {
  if (event.button || !event.target.closest || !event.target.closest('#aud-chart')) return;
  audDragging = true;
  if (event.pointerType !== 'touch') event.preventDefault();
  audDragTo(event.clientX);
});
document.addEventListener('pointermove', (event) => { if (audDragging) audDragTo(event.clientX); });
for (const end of ['pointerup', 'pointercancel']) document.addEventListener(end, () => { audDragging = false; });
/* Pointing at an ad, in the list or in the bars, lights its line. */
document.addEventListener('pointerover', (event) => {
  const row = event.target.closest && event.target.closest('.aud-ad');
  if (!$('#aud-body')) return;
  document.querySelectorAll('#aud-body .lit').forEach((el) => el.classList.remove('lit'));
  if (row) document.querySelectorAll(`#aud-chart [data-id="${CSS.escape(row.dataset.id)}"]`).forEach((el) => el.classList.add('lit'));
});
function topPreviewSection(r) {
  const allAds = r.ads || [];
  const top = allAds.slice(0, 3);
  if (!top.length) return '';
  const single = allAds.length === 1;
  const cards = top.map((ad) => {
    const thumb = ad.thumbnail ? mediaImg(ad.thumbnail, 'top-card-thumb', '', true) : '<span class="top-card-thumb"></span>';
    const meta = [days(ad.days_running), oneOrMore('f.reused.n', ad.creatives || 1), ad.reach_per_day != null ? t('n.perday.short', { n: num(ad.reach_per_day) }) : ''].filter(Boolean).join(' · ');
    const scoreTxt = isSingleConcept(r, ad) ? t('score.na_single') : `${Math.round(ad.score)}/100`;
    return `<button type="button" class="top-card" data-action="open-ad" data-value="${esc(ad.library_id)}">
      ${thumb}<div class="top-card-body">
        <div class="top-card-top"><span class="v-${ad.verdict}">${esc(verdictLabel(ad, r))}</span><strong>${esc(scoreTxt)}</strong></div>
        <div class="top-card-copy">${esc(firstLine(ad) || t('t.notext'))}</div>
        <div class="top-card-meta">${esc(meta)}</div>
      </div>
    </button>`;
  }).join('');
  return `<section class="top-preview">
    <div class="sec-eyebrow">${esc(t('top.eyebrow'))}</div>
    <div class="top-preview-head"><h2>${esc(t(single ? 'top.title.one' : 'top.title'))}${simplePop('top.title', 'help.top.title', 'help.top.body')}</h2><button type="button" class="linklike" data-action="rtab" data-value="ads">${esc(t('top.all', { n: num(allAds.length) }))}</button></div>
    <div class="top-cards">${cards}</div>
    ${single ? `<p class="muted" style="margin-top:10px;font-size:.86rem">${esc(t('score.na_single.note'))}</p>` : ''}
  </section>`;
}
function keywordJumpSection(r) {
  if (r.mode !== 'keyword' || !(r.advertisers || []).length) return '';
  const btns = r.advertisers.slice(0, 6).map((row) => `<button type="button" class="btn quiet small" data-action="jump-company" data-value="${esc(row.advertiser)}">${esc(row.advertiser)} (${num(row.ads)})</button>`).join('');
  return `<section class="jump-box"><p class="muted">${esc(t('jump.kw_note'))}</p><div class="jump-list">${btns}</div></section>`;
}
function linkifyAdIds(escapedHtml) {
  return escapedHtml.replace(/(?<![\d/\w])(\d{12,18})(?!\d)/g, '<button type="button" class="linklike id-link" data-action="open-ad" data-value="$1">$1</button>');
}
function formatInlineMd(raw) {
  let s = esc(raw);
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/(^|[\s(«])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>');
  return linkifyAdIds(s);
}
function _mdCells(row) {
  return row.replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
}
function renderMarkdownSafe(md) {
  const lines = String(md || '').split(/\r?\n/).map((l) => l.replace(/^\s*> ?/, ''));
  const out = [];
  const lists = [];                    // indents of the open lists
  let inTable = false;
  const closeList = (to = -1) => { while (lists.length && lists[0] > to) { out.push('</li></ul>'); lists.shift(); } };
  const closeTable = () => { if (inTable) { out.push('</tbody></table></div>'); inTable = false; } };
  for (let i = 0; i < lines.length; i++) {
    const trimmed = lines[i].trim();
    if (!trimmed || /^[-*_]{3,}$/.test(trimmed)) { closeTable(); continue; }
    const isPipe = trimmed.startsWith('|') && trimmed.slice(1).includes('|');
    if (!inTable && isPipe) {
      const next = (lines[i + 1] || '').trim();
      if (next.includes('-') && next.includes('|') && /^\|?[\s:|-]+\|?$/.test(next)) {
        closeList();
        const ths = _mdCells(trimmed).map((c) => `<th>${formatInlineMd(c)}</th>`).join('');
        out.push(`<div class="table-scroll"><table class="md-table"><thead><tr>${ths}</tr></thead><tbody>`);
        inTable = true;
        i++;
        continue;
      }
    }
    if (inTable) {
      if (isPipe) {
        out.push(`<tr>${_mdCells(trimmed).map((c) => `<td>${formatInlineMd(c)}</td>`).join('')}</tr>`);
        continue;
      }
      closeTable();
    }
    const h = trimmed.match(/^(#{1,6})\s+(.+)$/);
    if (h) { closeList(); const lvl = Math.min(3, h[1].length); out.push(`<h${lvl}>${formatInlineMd(h[2])}</h${lvl}>`); continue; }
    const li = trimmed.match(/^[-*]\s+(.+)$/);
    if (li) {
      const at = lines[i].search(/\S/);
      closeList(at);
      if (lists[0] === at) out.push('</li>'); else { out.push('<ul>'); lists.unshift(at); }
      out.push(`<li>${formatInlineMd(li[1])}`);
      continue;
    }
    closeList();
    out.push(`<p>${formatInlineMd(trimmed)}</p>`);
  }
  closeList();
  closeTable();
  return out.join('');
}
/* ---------- level 2: what a company does that the others do not ---------- */
/* Everything here is counted by the program (lab/differenze.py). The page only shows it. */
const DF = () => S.df || (S.df = { key: null, companies: [], report: null, studies: {}, tests: {}, picks: [], found: null, busy: false, detail: null, error: null, ai: null, choose: false });
const dfKey = (r) => (r && r.mode === 'company' && r.page && r.page.page_id ? `${r.country}:${r.page.page_id}` : null);
async function dfLoad(r) {
  const d = DF(), key = dfKey(r);
  if (!key || d.key === key) return;
  Object.assign(d, { key, companies: [], report: null, picks: [], found: null, busy: false, detail: null, error: null, ai: null, choose: false });
  try {
    const got = await api(`/api/rivals?country=${encodeURIComponent(r.country)}&page_id=${r.page.page_id}`);
    if (d.key !== key) return;
    d.companies = got.companies || []; d.report = got.report; d.studies = got.studies || {}; d.tests = got.tests || {};
    d.picks = got.report ? got.report.companies.slice(1).map((c) => ({ page_id: c.page_id, name: c.name })) : [];
  } catch { /* the list of known companies is a convenience */ }
  if (S.tab === 'strategy' && S.result === r) renderResults();
}
async function dfFind() {
  const d = DF(), box = $('#df-name'), name = (box ? box.value : '').trim();
  if (!name || d.busy) return;
  d.busy = 'pages'; d.error = null; d.found = null; renderResults();
  try {
    const got = await api(`/api/pages?name=${encodeURIComponent(name)}&country=${encodeURIComponent(S.result.country)}`);
    d.found = (got.pages || []).filter((p) => String(p.page_id) !== String(S.result.page.page_id)).slice(0, 5);
    if (!d.found.length) d.error = t('df.none', { name });
  } catch { d.error = t('error.title'); }
  d.busy = false; renderResults();
}
async function dfRun(fresh) {
  const d = DF(), r = S.result, key = d.key;
  if (!d.picks.length || d.busy) return;
  d.busy = 'compare'; d.error = null; d.detail = null; d.found = null; renderResults(); tpFocus('#df-now');
  try {
    let job = await api('/api/differences', { method: 'POST', body: { country: r.country, page_id: r.page.page_id, rivals: d.picks.map((p) => p.page_id), fresh } });
    while (job.status === 'running' && d.key === key) {
      await sleep(700);
      job = await api(`/api/jobs/${job.id}`);
      d.detail = job.detail;
      const el = $('#df-now');
      if (el) el.textContent = dfNow();
    }
    if (d.key !== key) return;
    if (job.status !== 'done') throw new Error();
    if (job.result.measurable) { d.report = job.result; d.choose = false; }
    else d.error = t(`df.err.${job.result.reason}`, { name: job.result.subject, n: num(job.result.texts), min: num(job.result.min_texts) });
  } catch { if (d.key === key) d.error = t('df.err'); }
  const here = document.activeElement === document.body || document.activeElement === $('#df-now');
  d.busy = false; renderResults();
  if (here) tpFocus(d.error ? '[data-action="df-run"]' : '.df-head');
}
function dfNow() {
  const d = DF(), at = d.detail && d.detail.side;
  if (!at) return t('df.busy');
  const who = [S.result.page.name, ...d.picks.map((p) => p.name)][at - 1] || '';
  return t('df.busy.at', { name: who, i: num(at), n: num(d.detail.of) });
}
async function dfPromises() {
  const d = DF(), r = S.result, key = d.key;
  if (IS_MCP_APP) return mcpAsk(t('df.mcp', { page: r.page.page_id, country: r.country, rivals: d.report.companies.slice(1).map((c) => c.page_id).join(', ') }));
  const token = newToken();
  try {
    d.ai = await api('/api/ai/promises', { method: 'POST', headers: { 'X-Run-Token': token }, body: { token, country: r.country, page_id: r.page.page_id } });
    renderResults();
    while (d.ai.status === 'running' && d.key === key) { await sleep(900); d.ai = await api(`/api/ai/jobs/${d.ai.id}`); }
    if (d.key !== key) return;
    if (d.ai.promises && d.ai.promises.measurable) d.report = { ...d.report, promises: d.ai.promises };
  } catch (error) { d.ai = { status: 'error', error: (error.data && error.data.error) || '', detail: error.message }; }
  renderResults();
}
const per100 = (share) => num(Math.round(share * 100));
const dfAnd = (list) => list.join(', ').replace(/, ([^,]+)$/, ` ${t('df.and')} $1`);
const dfUp = (row) => row.status === 'more' || (row.status === 'some' && row.gap > 0);
/* Who does as much as the company, when it differs only from some. */
const dfNear = (row, names) => ({ apart: dfAnd(row.apart.map((i) => names[i])), near: dfAnd(names.filter((_, i) => i && row.cells[i].share != null && !row.apart.includes(i))) });
const others = (cells) => { const got = cells.slice(1).filter((c) => c.share != null); return got.reduce((sum, c) => sum + c.share, 0) / got.length; };
/* One ad to make for a trait or a promise: a suggestion of method, written in data/prove.json. */
const dfTest = (key) => (DF().tests[key] || {})[S.lang] || '';
const dfTry = (key) => { const text = dfTest(key); return t('df.try', { what: text.charAt(0).toLowerCase() + text.slice(1) }); };
const dfRows = (report) => [...report.rows, ...((report.promises && report.promises.rows) || []).map((x) => ({ ...x, read: true }))];
const dfIdea = (key) => { const on = S.ideas.some((x) => x.key === key); return `<button type="button" class="linklike" data-action="df-idea" data-value="${esc(key)}" aria-pressed="${on}">${esc(t(on ? 'df.idea.on' : 'df.idea'))}</button>`; };
const dfShare = (c) => (c.share == null ? esc(t('df.unknown')) : `<b>${per100(c.share)}%</b> ${esc(t('df.count', { n: num(c.count), all: num(c.texts) }))}`);
/* One line from 0 to 100: a full dot for the company, a hollow shape of its own for each competitor. */
const dfMark = (i, at = '') => `<i class="${i ? `ring r${i}` : 'dot'}"${at}></i>`;
function dfRow(row, names, ideas, said) {
  const spots = row.cells.map((c, i) => (c.share == null ? '' : dfMark(i, ` style="left:${c.share * 100}%"`))).reverse().join('');
  const id = (row.examples && row.examples[0] && row.examples[0][0]) || null, study = row.status && DF().studies[row.study], can = row.action === 'try' || row.action === 'not_alone';
  return `<li class="df-row${row.status ? '' : ' plain'}">
    <div class="df-what"><h4>${esc(t(`df.k.${row.key}`))}</h4>${row.status === 'some' ? `<p>${esc(t(dfUp(row) ? 'df.some.more' : 'df.some.less', dfNear(row, names)))}</p>` : ''}${row.action && row.key !== said && !(row.status === 'some' && !can) ? `<p>${esc(can ? dfTry(row.key) : t(`df.do.${row.action}`))}</p>` : ''}${row.read && row.status ? `<p><small>${esc(t('df.read'))}</small></p>` : ''}</div>
    <div class="df-line">${row.status === 'free' ? `<p class="me">${esc(t('df.none.of', { n: num(row.cells.reduce((sum, c) => sum + c.count, 0)), all: num(row.cells.reduce((sum, c) => sum + c.texts, 0)) }))}</p>` : `<div class="df-track" aria-hidden="true">${spots}</div>
      <p>${row.cells.map((c, i) => `<span${i ? '' : ' class="me"'}>${dfMark(i)}${i ? `${esc(names[i])} ` : ''}${dfShare(c)}</span>`).join('')}</p>`}</div>
    ${row.status && ideas ? `<div class="df-side">${can ? dfIdea(row.key) : ''}${dfUp(row) && id ? (findAd(id) ? `<button type="button" class="linklike" data-action="open-ad" data-value="${esc(id)}">${esc(t('df.see'))}</button>` : `<a href="https://www.facebook.com/ads/library/?id=${esc(id)}" target="_blank" rel="noopener">${esc(t('df.see'))}</a>`) : ''}</div>` : ''}
    ${study ? `<details class="df-study"><summary>${esc(t('df.study'))}</summary>${studyHtml(study)}</details>` : ''}
  </li>`;
}
const studyHtml = (s) => `<p>${esc(s[S.lang])} ${esc(t('study.on', { what: s[`sample_${S.lang}`] }))} ${esc(s[`limit_${S.lang}`])} <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.ref)}</a></p>`;
function dfGroups(rows, names, said) {
  const part = (keys, title, more) => { const got = rows.filter((x) => keys.includes(x.status)); return got.length ? `<h3>${esc(t(title(got)))}</h3>${more ? `<p class="muted">${esc(t(more))}</p>` : ''}<ul class="df-list">${got.map((x) => dfRow(x, names, true, said)).join('')}</ul>` : ''; };
  const rest = rows.filter((x) => !x.status);
  return `${part(['more', 'less'], () => 'df.g.solid')}${part(['some'], () => 'df.g.some')}${part(['free'], (got) => (got.every((x) => x.cells.every((c) => !c.count)) ? 'df.g.nobody' : 'df.g.free'), 'df.g.free.x')}${part(['common'], () => 'df.g.common')}
    ${rest.length ? `<details class="df-rest"><summary>${esc(t('df.g.rest', { n: num(rest.length) }))}</summary><p class="muted">${esc(t('df.g.rest.x'))}</p><ul class="df-list">${rest.map((x) => dfRow(x, names, false)).join('')}</ul></details>` : ''}`;
}
/* The answer in one sentence, from the widest solid gap. */
const dfTop = (report) => dfRows(report).filter((x) => x.solid || x.status === 'some').sort((a, b) => Boolean(b.solid) - Boolean(a.solid) || Boolean(a.read) - Boolean(b.read) || Math.abs(b.gap) - Math.abs(a.gap))[0];        // what was counted comes before what was read
function dfHead(report) {
  const top = dfTop(report);
  if (!top) return t('df.head.none', { name: report.subject });
  const rest = top.cells.slice(1).map((c, i) => [c.share, report.companies[i + 1].name, i + 1]).filter((c) => c[0] != null && (top.solid || top.apart.includes(c[2])));
  const them = !top.solid && rest.length === 1 ? `${per100(rest[0][0])}%` : rest.length < 3 ? rest.map(([share, name]) => t('df.head.of', { n: per100(share), name })).join(` ${t('df.and')} `) : t('df.head.mean', { n: per100(others(top.cells)) });
  const names = report.companies.map((c) => c.name);
  return t(`df.head.${top.solid ? '' : 'some.'}${top.gap > 0 ? 'more' : 'less'}`, { ...(top.solid ? {} : dfNear(top, names)), name: report.subject, what: t(`df.v.${top.key}`), a: per100(top.cells[0].share), them });
}
function dfReport(report) {
  const names = report.companies.map((c) => c.name), list = (keep, say) => report.companies.filter(keep).map(say);
  const read = report.promises && report.promises.measurable ? report.promises : null, ai = DF().ai, busy = ai && ai.status === 'running', top = dfTop(report), rows = dfRows(report);
  const can = IS_MCP_APP ? canAskMcp() : Boolean(S.link.quick && S.link.quick.claude);
  const again = ai && ai.promises && !ai.promises.measurable ? t(`df.ai.${ai.promises.reason}`) : ai && ai.status === 'error' ? aiError(ai) : '';
  const idea = top && dfUp(top) ? top : rows.find((x) => x.status === 'more') || rows.find(dfUp) || rows.find((x) => x.status === 'free');
  const why = !idea || idea === top ? '' : idea.status === 'free' ? t(idea.cells.some((c) => c.count) ? 'df.why.free' : 'df.why.nobody', { what: t(`df.v.${idea.key}`) }) : t(idea.status === 'some' ? 'df.why.some' : 'df.why.more', { ...(idea.status === 'some' ? dfNear(idea, names) : {}), name: names[0], what: t(`df.v.${idea.key}`) });
  const note = [t('df.source', { list: report.companies.map((c) => `${c.name} ${num(c.texts)}`).join(', ') }),
    ...list((c) => c.partial, (c) => (c.listed ? t('df.part', { name: c.name, ads: num(c.read), covered: num(Math.round(c.loaded_share * c.listed / 10) * 10), all: num(c.listed) }) : t('df.part.some', { name: c.name }))),
    ...list((c) => c.older, (c) => t('df.older', { name: c.name })),
    (report.left_out || []).length ? t('df.left', { min: num(report.min_texts), names: report.left_out.map((c) => c.name).join(', ') }) : '',
    read ? t('df.p.done', { list: read.texts.map(num).join(', ').replace(/, ([^,]+)$/, ` ${t('df.and')} $1`), agree: num(read.agree), pairs: num(read.pairs) }) : '', t('df.meta')].filter(Boolean).join(' ');
  return `<h2 class="df-head" tabindex="-1">${esc(dfHead(report))}</h2>${top && top.read ? `<p class="muted">${esc(t('df.read'))}</p>` : ''}
    ${idea ? `<p class="df-next">${why ? `${esc(why)} ` : ''}${esc(dfTry(idea.key))} ${dfIdea(idea.key)}</p>` : ''}
    <p class="df-key">${names.map((name, i) => `<span>${dfMark(i)}${esc(name)}</span>`).join('')}<span>${esc(t('df.scale'))}</span><button type="button" class="linklike" data-action="df-choose">${esc(t('df.change'))}</button></p>
    ${dfGroups(rows, names, idea && idea.key)}
    ${read ? '' : `<section class="df-promises"><h3>${esc(t('df.p.title'))}</h3><p>${esc(t('df.p.why'))}</p>${busy ? `<div class="progress"><p>${esc(t('df.p.busy'))}</p><div class="bar open"><i></i></div></div>`
    : can ? `<button type="button" class="btn quiet" data-action="df-promises">${esc(t(IS_MCP_APP ? 'df.p.ask' : 'df.p.go'))}</button>` : `<p class="muted">${esc(t('df.p.need'))}</p>`}
      ${S.mcpSent && IS_MCP_APP ? `<p class="muted">${esc(t('strat.ai.mcp_sent'))}</p>` : ''}${again ? `<p class="notice err">${esc(again)}</p>` : ''}</section>`}
    <p class="df-source">${esc(note)} <button type="button" class="linklike" data-action="df-fresh">${esc(t('df.fresh'))}</button></p>`;
}
function diffSection(r) {
  if (!dfKey(r)) return `<section class="lv-part"><h2>${esc(t('df.title', { name: r.query || '' }))}</h2><p class="lead">${esc(t('df.keyword'))}</p></section>`;
  const d = DF();
  if (d.key !== dfKey(r)) dfLoad(r);
  const known = [...d.picks, ...d.companies.filter((c) => !d.picks.some((p) => p.page_id === c.page_id))];
  const on = (c) => d.picks.some((p) => p.page_id === String(c.page_id));
  const line = (c, extra) => `<label class="df-pick"><input type="checkbox" data-df-pick="${esc(c.page_id)}" data-name="${esc(c.name)}" ${on(c) ? 'checked' : ''} ${d.busy || (!on(c) && d.picks.length >= 4) ? 'disabled' : ''}><span>${esc(c.name)}</span>${extra ? `<small>${esc(extra)}</small>` : ''}</label>`;
  if (d.report && !d.choose && !d.busy && !d.error) return `<section class="lv-part">${dfReport(d.report)}</section>`;
  let read = '';
/* web only */
  read = `<p class="muted">${esc(t('now.df.known'))}</p>`;
/* end web only */
  return `<section class="lv-part"><h2>${esc(t('df.title', { name: r.page.name || r.query }))}</h2><p class="lead">${esc(t('df.lead'))}</p>
    <div class="df-choose"><h3>${esc(t('df.with'))}</h3><p class="muted">${esc(t('df.with.x'))}</p>
      ${known.length ? `${read}<div class="df-picks">${known.slice(0, 12).map((c) => line(c)).join('')}</div>` : ''}
      <div class="df-add"><input type="text" id="df-name" placeholder="${esc(t('df.add.hint'))}" aria-label="${esc(t('df.add'))}" autocomplete="off" ${d.busy ? 'disabled' : ''}><button type="button" class="btn quiet" data-action="df-find" ${d.busy ? 'disabled' : ''}>${esc(t('df.add'))}</button></div>
      ${d.found && d.found.length ? `<div class="df-picks found">${d.found.map((p) => line({ page_id: String(p.page_id), name: p.name }, p.followers ? `${t('pages.followers')} ${num(p.followers)}` : p.category)).join('')}</div>` : ''}
      ${d.busy ? `<div class="progress"><p id="df-now" tabindex="-1" role="status">${esc(d.busy === 'pages' ? t('df.busy.pages') : dfNow())}</p><div class="bar open"><i></i></div></div>`
    : `<button type="button" class="btn" data-action="df-run" ${d.picks.length ? '' : 'disabled'}>${esc(t(d.report ? 'df.again' : 'df.go'))}</button>`}
      ${d.error ? `<p class="notice err">${esc(d.error)}</p>` : ''}</div></section>`;
}

/* ---------- level 3: the next test ---------- */
/* The figures come from the program (lab/prova.py): nothing is computed here. */
const TP_FIELDS = { product: ['price', 'vat_pct', 'product_cost', 'shipping_cost'], contact: ['customer_value', 'close_rate_pct'], subscription: ['monthly_margin', 'months', 'close_rate_pct'] };
const TP_COSTS = ['payment_fee_pct', 'payment_fee_fixed', 'return_rate_pct', 'other_costs'];
const TP_MONEY = ['test_budget', 'make_cost', 'follow'];
const TP = () => S.tp || (S.tp = { card: { kind: 'product', market: homeMarket(), ...(S.project || {}) }, seen: null, seq: 0, book: null, open: null, rows: [], read: null, error: null, note: null, names: {} });
const tpMoney = (value) => { const cents = value % 1 ? 2 : 0, s = Number(value).toLocaleString(S.lang, { minimumFractionDigits: cents, maximumFractionDigits: cents, useGrouping: 'always' }); return !_EUR_MARKETS.has(String(TP().card.market || '').toUpperCase()) ? s : S.lang === 'it' ? `${s}\u00a0€` : `€${s}`; };
const tpResult = (cost, n) => t(`tp.${cost && cost.result === 'contact' ? 'contact' : 'sale'}.${n}`);
let tpTimer = null;
async function tpPreview() {
  const p = TP(), seq = ++p.seq;
  try { const got = await api('/api/tests/plan', { method: 'POST', body: { card: p.card } }); if (p.seq !== seq) return; p.seen = got.ok || !p.last ? got : { ...p.last, read: got.read, errors: got.errors, old: true }; if (got.ok) p.last = got; } catch { return; }
  const el = $('#tp-sheet'), book = $('.tp-book');
  if (el) el.innerHTML = tpSheet();
  /* the saved tests of this product, read with the costs just typed */
  if (book && p.seen.tests && !book.contains(document.activeElement)) { p.book.tests = p.seen.tests; book.outerHTML = tpTests(); }
  document.querySelectorAll('[data-tp-say]').forEach((node) => { node.textContent = tpSay(node.dataset.tpSay); });
  document.querySelectorAll('[data-tp-err]').forEach((node) => { node.textContent = tpErr(node.dataset.tpErr); });
}
/* Under each field: how the figure was read, or what the app uses when it is empty. */
function tpSay(name) {
  const p = TP(), seen = p.seen || {}, given = String(p.card[name] ?? '').trim(), got = (seen.read || {})[name], used = name === 'test_budget' ? 'budget' : name;
  if (name === 'vat_pct') return given || !seen.ok ? '' : t(seen.cost.vat_pct ? 'tp.vat' : 'tp.vat.0', { n: num(seen.cost.vat_pct) });
  return given ? (got != null && (got >= 1000 || given.includes('.')) ? t('tp.say', { value: tpMoney(got) }) : '') : seen.plan && !seen.old && TP_MONEY.includes(name) ? t('tp.say.none', { value: tpMoney(seen.plan[used]) }) : '';
}
const tpErr = (name) => { const p = TP(), seen = p.seen || {}, code = (seen.errors || {})[name]; return code && (String(p.card[name] ?? '').trim() || seen.old) ? t(`proj.err.${code}`) : ''; };
async function tpBook() { const p = TP(); try { p.book = await api('/api/tests'); } catch { p.book = { tests: [] }; } tpDraw(); }
function tpInput(el) { const p = TP(); p.card[el.dataset.tp] = el.value; p.note = null; clearTimeout(tpTimer); tpTimer = setTimeout(tpPreview, 350); }
const tpDraw = () => { if (S.overlay && S.overlay.type === 'test') renderOverlay(); else renderResults(); };
/* One idea per ad; the first free place, or the last, is for the ad the user already runs. */
const tpIdeas = (n) => Array.from({ length: n }, (_, i) => {
  const now = Math.min(S.ideas.length, n - 1), from = i === now ? null : S.ideas[i], own = TP().names[i] || {};
  return { name: own.name ?? (from ? t(`df.k.${from.key}`) : i === now ? t('tp.idea.now') : ''), changes: own.changes ?? (from ? dfTest(from.key) : '') };
});
/* A hundred tests like this one: the filled ones close at a loss. */
const tpDots = (loss) => `<div class="tp-dots" aria-hidden="true">${Array.from({ length: 100 }, (_, i) => `<i${i < Math.round(loss * 100) ? ' class="lost"' : ''}></i>`).join('')}</div>`;
function tpSheet() {
  const p = TP(), seen = p.seen;
  if (!seen || !seen.ok) return `<p class="tp-empty">${esc(t(Object.keys((seen || {}).errors || {}).some(tpErr) ? 'tp.fix' : 'tp.fill'))}</p>`;
  const { plan, cost } = seen, fact = (label, value, more) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd><p>${esc(more)}</p></div>`;
  const most = fact(t('tp.max', { one: tpResult(cost, 'one') }), tpMoney(cost.max_cost), t('tp.max.x') + (cost.parts ? ` ${tpMoney(cost.price)}${cost.parts.map((x) => ` − ${tpMoney(x.value)} ${t(`tp.p.${x.key}`)}`).join('')} = ${tpMoney(cost.max_cost)}.${cost.unsaid.length ? ` ${t('tp.unsaid')}` : ''}` : cost.ad_fee_pct ? ` ${t('tp.fee', { n: num(cost.ad_fee_pct) })}` : ''));
  if (!plan.enough) return `<h3>${esc(t('tp.small'))}</h3><p>${esc(t('tp.small.x', { min: tpMoney(plan.minimum) }))}</p><dl class="tp-facts">${most}</dl>`;
  const own = plan.assumptions.own_data, mean = per100(plan.assumptions.mean), past = own ? per100(seen.learned.past) : '', again = own ? `<p><button type="button" class="linklike" data-action="tp-restart">${esc(t('tp.restart'))}</button></p>` : p.note === 'tp.restarted' ? `<p id="tp-done" tabindex="-1">${esc(t(p.note))}</p>` : '', top = !plan.worth || (!own && p.top);
  const what = tpResult(cost, plan.needs === 1 ? 'one' : 'many'), needs = plan.needs === 1 ? what : `${num(plan.needs)} ${what}`, big = t('tp.big', { n: num(plan.ads), each: tpMoney(plan.per_ad) });
  return `${seen.old ? `<p class="notice err">${esc(t('tp.old'))}</p>` : ''}<h3>${esc(plan.worth ? big : t(own ? 'tp.no.own' : 'tp.no'))}</h3>
    ${plan.worth ? '' : `<p>${esc(t(own && seen.learned.past < 1 ? 'tp.worthless.own' : plan.follow ? 'tp.worthless' : 'tp.worthless.0', { n: num(plan.ads), each: tpMoney(plan.per_ad), past }))}</p>`}${top ? again : ''}
    <dl class="tp-facts">${most}${fact(t('tp.stop'), tpMoney(plan.stop), tOne('tp.stop.x', { none: tpResult(cost, 'none'), n: per100(plan.stop_error) }))}
      ${fact(t('tp.risk'), tpMoney(plan.at_risk), plan.making ? t('tp.risk.x', { ads: tpMoney(plan.budget), make: tpMoney(plan.making) }) : t('tp.risk.only'))}
      ${fact(t('tp.after'), tpMoney(plan.follow), plan.follow ? tOne('tp.after.x', { needs, n: per100(plan.goes_on) }) : t('tp.after.0'))}</dl>
    <div class="tp-odds">${tpDots(plan.loss)}<div><p><b>${esc(tOne(plan.follow ? 'tp.loss' : 'tp.loss.0', { n: per100(plan.loss), follow: tpMoney(plan.follow) }))}</b></p><p>${esc(`${plan.worst ? `${t('tp.loss.worst', { worst: tpMoney(plan.worst) })} ` : ''}${t('tp.loss.low', { n: per100(plan.loss_low) })}`)}</p></div></div>
    <details class="df-study"><summary>${esc(t('tp.how'))}</summary><p>${esc(t(own ? 'tp.how.own' : 'tp.how.x', { mean, past, spread: per100(plan.assumptions.spread) }))}</p><p>${esc(t('tp.how.n', { list: plan.options.map((o) => `${num(o.ads)}: ${per100(o.loss)}`).join(', ') }))}</p>${['hard_to_predict', 'small_tests', 'same_creative'].map((k) => (DF().studies[k] ? studyHtml(DF().studies[k]) : '')).join('')}</details>
    ${top ? '' : again}
    <h4>${esc(t('tp.ideas'))}</h4><p class="muted">${esc(t(S.ideas.length ? 'tp.ideas.x' : 'tp.ideas.none'))}${S.ideas.length >= plan.ads ? ` ${esc(t('tp.ideas.more'))}` : ''} ${esc(t('tp.ideas.own'))}</p>
    <ol class="tp-ideas">${tpIdeas(plan.ads).map((x, i) => `<li><input type="text" data-tp-idea="${i}" data-part="name" value="${esc(x.name)}" placeholder="${esc(t('tp.idea.name'))}" aria-label="${esc(t('tp.idea.name'))} ${i + 1}"><input type="text" data-tp-idea="${i}" data-part="changes" value="${esc(x.changes)}" placeholder="${esc(t('tp.idea.changes'))}" aria-label="${esc(t('tp.idea.changes'))} ${i + 1}"></li>`).join('')}</ol>
    <button type="button" class="btn" data-action="tp-save" ${seen.old ? 'disabled' : ''}>${esc(t('tp.save'))}</button> <span class="muted" role="status">${esc(p.note && p.note !== 'tp.restarted' ? t(p.note) : '')}</span>`;
}
function tpForm() {
  const p = TP(), card = p.card;
  const field = (name) => `<label class="tp-field"><span>${esc(t(`tp.f.${name}`))}</span>${name === 'market' ? `<select data-tp="market">${countryOptions(card.market || homeMarket())}</select>` : `<input type="text" ${name === 'product' ? '' : 'inputmode="decimal"'} data-tp="${name}" value="${esc(card[name] ?? '')}" autocomplete="off">`}<em data-tp-err="${name}">${esc(tpErr(name))}</em>${/^(product|market|months)$|(rate|fee)_pct$/.test(name) ? '' : `<small class="tp-say" data-tp-say="${name}">${esc(tpSay(name))}</small>`}${hasT(`tp.f.${name}.x`) ? `<small>${esc(t(`tp.f.${name}.x`))}</small>` : ''}</label>`;
  return `<form class="tp-form" onsubmit="return false"><fieldset><legend>${esc(t('tp.kind'))}</legend><div class="tp-kinds">${Object.keys(TP_FIELDS).map((k) => `<label><input type="radio" name="tp-kind" data-tp-kind="${k}" ${card.kind === k ? 'checked' : ''}><span>${esc(t(`tp.kind.${k}`))}</span></label>`).join('')}</div></fieldset>
    ${field('product')}<div class="tp-two">${TP_FIELDS[card.kind].map(field).join('')}</div>
    ${card.kind === 'product' ? `<details class="tp-costs" ${TP_COSTS.some((k) => String(card[k] ?? '').trim()) ? 'open' : ''}><summary>${esc(t('tp.costs'))}</summary><div class="tp-two">${TP_COSTS.map(field).join('')}</div></details>` : ''}
    <div class="tp-two">${[...TP_MONEY, 'market'].map(field).join('')}</div></form>`;
}
function tpTests() {
  const p = TP();
  if (!p.book) { tpBook(); return ''; }
  if (!p.book.tests.length) return '';
  return `<section class="tp-book"><h2>${esc(t('tp.book'))}</h2><p class="lead">${esc(t('tp.book.x'))}</p>
    <ul>${p.book.tests.slice(0, 8).map((x) => `<li id="tp-${esc(x.id)}"><div class="tp-test"><div><h3>${esc(x.name)}</h3><p class="muted">${esc(t('tp.test', { date: day(x.created), n: num(x.ads), stop: tpMoney(x.stop) }))}</p></div><button type="button" class="btn quiet small" data-action="tp-open" data-value="${esc(x.id)}" aria-expanded="${p.open === x.id}">${esc(t(p.open === x.id ? 'button.close' : x.results.length ? 'tp.update' : 'tp.enter'))}</button></div>
      ${p.open === x.id ? tpResults(x) : x.results.length ? tpVerdicts(x.results, x) : ''}</li>`).join('')}</ul></section>`;
}
/* web only */
const tpDropHtml = (id) => `<button type="button" class="linklike" data-action="tp-drop" data-value="${esc(id)}">${esc(t(TP().drop ? 'tp.drop.yes' : 'tp.drop'))}</button>`;
/* end web only */
function tpResults(test) {
  const p = TP(), shop = test.result === 'sale' || test.kind === 'product', cols = ['name', 'spend', 'results', ...(shop ? ['add_to_cart'] : [])];
  if (p.file) return `<div class="tp-enter"><h4>${esc(t('tp.pick', { n: num(test.ads) }))}</h4><div class="df-picks">${p.file.map((row, i) => `<label class="df-pick"><input type="checkbox" data-tp-file="${i}" ${row.planned ? 'checked' : ''}><span>${esc(row.name)}</span><small>${esc(tpMoney(row.spend))}, ${esc(num(row.results))} ${esc(t(`tp.${shop ? 'sale' : 'contact'}.${row.results === 1 ? 'unit' : 'many'}`))}</small></label>`).join('')}</div>
    ${p.column ? `<p class="muted">${esc(t('tp.column', { name: p.column }))}</p>` : ''}${p.error ? `<p class="notice err" role="alert">${esc(t(...p.error))}</p>` : ''}
    <div class="ai-actions"><button type="button" class="btn" data-action="tp-picked" data-value="${esc(test.id)}">${esc(t('tp.picked'))}</button></div></div>`;
  return `<div class="tp-enter"><table><thead><tr>${cols.map((c) => `<th>${esc(t(`tp.c.${c === 'results' ? (shop ? 'sales' : 'results') : c}`))}</th>`).join('')}</tr></thead><tbody>${p.rows.map((row, i) => `<tr>${cols.map((c) => `<td><input type="text" ${c === 'name' ? '' : 'inputmode="decimal"'} data-tp-row="${i}" data-part="${c}" value="${esc(row[c] ?? '')}" aria-label="${esc(t(`tp.c.${c}`))} ${i + 1}"></td>`).join('')}</tr>`).join('')}</tbody></table>
    <div class="ai-actions"><button type="button" class="btn" data-action="tp-read" data-value="${esc(test.id)}">${esc(t('tp.read'))}</button><button type="button" class="linklike" data-action="tp-more">${esc(t('tp.more'))}</button><label class="linklike tp-file">${esc(t('tp.csv'))}<input type="file" accept=".csv,text/csv" data-tp-csv="${esc(test.id)}"></label>${IS_MCP_APP ? '' : tpDropHtml(test.id)}</div>
    ${p.error ? `<p class="notice err" role="alert">${esc(t(...p.error))}</p>` : ''}</div>`;
}
/* Ad by ad: what to do, and where the expected cost falls against the most a result may cost. */
function tpVerdicts(rows, test) {
  const raise = rows.filter((x) => x.verdict === 'raise'), most = tpMoney(test.max_cost), kind = test.result === 'sale' || test.kind === 'product' ? 'sale' : 'contact', units = (n) => t(`tp.${kind}.${n === 1 ? 'unit' : 'many'}`);
  const off = (row) => /stop|check/.test(row.verdict), said = (name) => (S.lang === 'it' ? `«${name}»` : `“${name}”`);
  const next = test.next === 'missing' ? `${count(test.missing, 'tp.missing')} ${t('tp.missing.x')}` : t(`tp.next.${test.next}${test.over ? (raise.length && test.follow === 0 ? '.0' : '') : raise.length > 1 ? '.many' : test.next === 'wait' && rows.some(off) ? '.some' : ''}`, { name: dfAnd(raise.map((row) => said(row.name))), most, follow: tpMoney(test.follow || 0), each: tpMoney(test.per_ad) }) + (test.next === 'raise' && raise.length < rows.length ? ` ${t('tp.next.rest')}` : '') + (test.in_steps && test.follow !== 0 ? ` ${t('tp.next.steps', { n: per100(Math.min(...raise.map((x) => x.beats))), most })}` : '');
  const seen = TP().seen || {}, same = (a, b) => String(a || '').trim().toLowerCase() === String(b || '').trim().toLowerCase();
  /* with the costs just typed every sale loses money: no order given before holds */
  if (Object.values(seen.errors || {}).includes('no_margin') && same(test.product, TP().card.product)) return `<div class="tp-read"><p class="tp-next" tabindex="-1">${esc(t('tp.next.lost'))}</p></div>`;
  return `<div class="tp-read">${test.era ? `<p class="tp-next" tabindex="-1">${esc(t('tp.era'))}</p><button type="button" class="linklike" data-action="tp-restart" data-value="${esc(test.id)}">${esc(t('tp.count'))}</button>` : `<p class="tp-next" tabindex="-1">${esc(next)}</p>`}<ul>${rows.map((x) => `<li><span><b>${esc(x.name)}</b><small>${esc(x.results ? t('tp.cost', { spend: tpMoney(x.spend), cost: tpMoney(Math.round(x.spend / x.results * 100) / 100), n: num(x.results), unit: units(x.results) }) : t('tp.nothing', { spend: tpMoney(x.spend), unit: units(0) }))}</small></span>
      <span class="df-track tp-track" aria-hidden="true"><i class="dot" style="left:${Math.min(100, x.expected / test.max_cost * 50)}%"></i></span><span>${esc(t('tp.expected', { cost: tpMoney(x.expected) }))}<small>${esc(tOne('tp.beats', { n: per100(x.beats), most }))}</small>${off(x) && x.results && (x.expected < test.max_cost) !== (x.spend / x.results < test.max_cost) ? `<small>${esc(t(x.expected < test.max_cost ? 'tp.above' : 'tp.below'))}</small>` : ''}</span>${test.era ? '' : `<strong class="v-${esc(x.verdict)}">${esc(t(`tp.v.${x.verdict}`))}</strong>`}</li>`).join('')}</ul>
    <p class="muted">${esc(t('tp.tick', { most }))} ${rows.length > 1 && test.next !== 'level' && rows[0].results && !off(rows[0]) ? esc(tOne('tp.best', { name: rows[0].name, n: per100(rows[0].best) })) : ''} ${esc(t('tp.people'))}</p>${test.column || test.known != null ? `<p class="muted">${test.known != null ? esc(t('tp.known', { past: per100(test.known) })) : ''} ${test.column ? esc(t('tp.column', { name: test.column })) : ''}</p>` : ''}</div>`;
}
/* The card on the sheet is the one the assistant works on: it is saved before asking. */
async function tpKeep() {
  let got = null;
  try { got = await api('/api/project', { method: 'PUT', body: TP().card }); } catch { /* shown below */ }
  S.stratNeedProject = !(got && got.project);
  if (S.stratNeedProject) renderResults(); else S.project = got.project;
  return !S.stratNeedProject;
}
async function tpSave() {
  const p = TP(), seen = p.seen;
  if (!seen || !seen.ok || seen.old || !seen.plan.enough) return;
  if (!String(p.card.product || '').trim()) { const box = $('[data-tp="product"]'); p.note = 'tp.need.name'; $('#tp-sheet').innerHTML = tpSheet(); if (box) box.focus(); return; }
  try {
    const got = await api('/api/tests', { method: 'POST', body: { card: p.card, ads: tpIdeas(seen.plan.ads).map((x, i) => ({ ...x, name: x.name || t('tp.ad', { n: i + 1 }) })) } });
    if (!got.ok) throw new Error(got.error || '');
    S.project = got.project; p.note = 'tp.saved'; p.names = {};
  } catch { p.note = 'error.title'; }
  await tpBook();
  tpFocus('.tp-book [data-action="tp-open"]');
}
/* The page is drawn again after each step: the keyboard goes to what comes next. */
const tpFocus = (selector) => { const el = $(selector); if (el) el.focus({ preventScroll: true }); };
function tpOpen(id) {
  const p = TP(), test = p.book.tests.find((x) => x.id === id);
  p.error = p.file = p.drop = null; p.open = p.open === id ? null : id;
  p.rows = test.results.length ? [...test.results, ...(test.left || [])].map((x, i) => ({ ...x, name: x.name || t('tp.ad', { n: i + 1 }) })) : Array.from({ length: test.ads }, (_, i) => ({ name: (test.ideas[i] || {}).name || t('tp.ad', { n: i + 1 }) }));
  tpDraw();
  tpFocus(p.open ? '[data-tp-row="0"][data-part="spend"]' : `#tp-${id} [data-action="tp-open"]`);
}
async function tpRead(id, csv = '', column = '') {
  const p = TP();
  try {
    const got = await api(`/api/tests/${id}/results`, { method: 'POST', body: csv ? { csv, card: p.card } : { column, card: p.card, rows: p.rows.map(({ name, spend, results, add_to_cart }) => ({ name, spend, results, add_to_cart })) } });        // the program reads the figures as they were typed
    p.file = got.error === 'choose' ? got.rows : null; p.column = got.column;
    if (p.file) p.error = null; else if (got.ok === false) p.error = [`tp.err.${got.error}`, { n: got.row, list: (got.columns || []).join(', ') }]; else { p.open = p.error = null; p.note = ''; }
  } catch { p.error = [csv ? 'tp.err.csv' : 'tp.err.rows']; }
  await tpBook(); tpPreview();
  tpFocus(p.file ? '[data-tp-file="0"]' : p.error ? '[data-action="tp-read"]' : `#tp-${id} .tp-next`);
}
function testSection() {
  const p = TP();
  if (!p.seen) { p.seen = { ok: false }; tpPreview(); }
  if (!Object.keys(DF().studies).length && !p.asked) { p.asked = true; api(`/api/rivals?country=${encodeURIComponent(p.card.market || 'IT')}&page_id=0`).then((got) => { DF().studies = got.studies || {}; DF().tests = got.tests || {}; const el = $('#tp-sheet'); if (el) el.innerHTML = tpSheet(); }).catch(() => {}); }
  return `<section class="lv-part"><h2>${esc(t('tp.title'))}</h2><p class="lead">${esc(t('tp.lead'))}</p>
    <div class="tp-grid">${tpForm()}<div id="tp-sheet" aria-live="polite">${tpSheet()}</div></div></section>${tpTests()}`;
}
const testDialog = () => `<div class="dialog wide lv-dialog" role="dialog" aria-modal="true" aria-label="${esc(t('tp.title'))}"><button type="button" class="btn quiet small x" data-action="close">${esc(t('button.close'))}</button>${testSection()}</div>`;

/* ---------- the tab of levels 2 and 3 ---------- */
const canAskMcp = () => Boolean(mcpApp && mcpApp.getHostCapabilities && mcpApp.getHostCapabilities()?.message);
async function mcpAsk(text) {
  try { await mcpApp.sendMessage({ role: 'user', content: [{ type: 'text', text }] }); S.mcpSent = true; } catch { S.mcpSent = false; }
  renderResults();
}
/* The usual reason is an expired sign-in: then say how to renew it. */
const aiError = (job) => t(/authenticat|oauth|login|log in/i.test(job.detail || '') ? 'strat.ai.login' : 'strat.ai.err');
/* How much of the assistant's allowance the request takes: an estimate, said before starting. */
function aiUse(r, lvl) {
  const ads = (r.request && r.request.deep) || S.deep, frames = r.request && r.request.frames ? 1 : 0, key = `${lvl}:${ads}:${frames}`, had = S.aiUse[key];
  if (had === undefined) {
    S.aiUse[key] = null;
    api(`/api/estimate?level=${lvl}&ads=${ads}&frames=${frames}`).then((est) => { S.aiUse[key] = est; if (S.tab === 'strategy' && S.result === r) renderResults(); }).catch(() => {});
  }
  return had ? `<p class="lv-use">${esc(t('strat.use', { band: t(`band.${had.band}`).toLowerCase() }))}</p>` : '';
}
/* What the assistant adds: a written report for level 2, the texts of the ads for level 3. */
function aiSection(r, lvl) {
  const subj = (r.page && r.page.name) || r.query || t(`mode.${r.mode}`);
  const running = Boolean(S.aiJob && S.aiJob.status === 'running');
  let button = '';
  if (IS_MCP_APP) button = canAskMcp() ? `<button type="button" class="btn quiet" data-action="mcp-send-ai">${esc(t('strat.ai.mcp'))}</button>` : `<p class="muted">${esc(t('strat.ai.mcp_global', { name: subj }))}</p>`;
  else if (S.link.quick && S.link.quick.claude) button = `<button type="button" class="btn quiet" data-action="ai-run" ${running ? 'disabled' : ''}>${esc(t(`strat.run.${lvl}`))}</button>`;
  let out = '';
  if (S.stratNeedProject) out = `<p class="notice err">${esc(t('tp.fill'))}</p>`;
  else if (IS_MCP_APP && S.mcpSent) out = `<p class="audit-pill ok">${esc(t('strat.ai.mcp_sent'))}</p>`;
  else if (S.aiJob && (S.aiJob.level || S.aiFor) === lvl) {
    if (running) out = `<div class="progress"><p><span>${esc(t('strat.ai.running'))}</span> <span class="muted num" id="ai-elapsed">${S.aiElapsed ? `${S.aiElapsed} s` : ''}</span></p><div class="bar open"><i></i></div></div>`;
    else if (S.aiJob.status === 'error') out = `<p class="notice err">${esc(aiError(S.aiJob))}</p>`;
    else if (S.aiJob.markdown) {
      const a = S.aiJob.audit;
      let points = '';
/* web only */
      if (a && a.warning_count) points = `<ul class="ai-points muted">${a.warnings.map((w) => `<li>${esc(t(`now.ai.${w.code}`, { id: w.id }))} <q>${esc((w.line || '').replace(/^[-*|\s]+/, '').replace(/\*\*/g, ''))}</q></li>`).join('')}</ul>`;
/* end web only */
      out = `${a ? `<p class="audit-pill ${a.warning_count ? 'warn' : 'ok'}">${esc(a.warning_count ? t('strat.ai.audit.warn', { n: num(a.warning_count) }) : t('strat.ai.audit.ok', { n: num((a.checked_ad_ids || []).length) }))}</p>` : ''}${points}<div class="ai-report-view">${renderMarkdownSafe(S.aiJob.markdown)}</div>
        <div class="ai-actions"><button type="button" class="btn quiet small" data-action="copy-ai-report">${esc(t(S.aiCopied ? 'strat.ai.copied' : 'strat.ai.copy_report'))}</button></div>`;
    }
  }
  return `<section class="lv-ai"><h2>${esc(t(`strat.t.${lvl}`))}</h2><p class="lead">${esc(t(`strat.x.${lvl}`))}</p>
    <div class="ai-actions">${button}${IS_MCP_APP ? '' : `<button type="button" class="${button ? 'linklike' : 'btn quiet'}" data-action="brief">${esc(t('strat.ai.export'))}</button>`}</div>${aiUse(r, lvl)}<div id="ai-job-region">${out}</div></section>`;
}
function strategyTabSection(r) {
  const lvl = S.stratLevel === 'plan' ? 'plan' : 'analysis';
  return `<div class="lv-tab"><nav class="lv-switch" aria-label="${esc(t('tab.strategy'))}">${['analysis', 'plan'].map((k) => `<button type="button" data-action="strat-level" data-value="${k}" aria-pressed="${k === lvl}"><span>${esc(t(`level.${k}`))}</span><strong>${esc(t(r.mode === 'keyword' && hasT(`now.k.q.${k}`) ? `now.k.q.${k}` : `strat.q.${k}`))}</strong></button>`).join('')}</nav>
    ${lvl === 'analysis' ? dfKey(r) ? diffSection(r) : '' : testSection()}${aiSection(r, lvl)}</div>`;
}
function renderResults() {
  const el = $('#results');
/* web only */
  document.body.classList.remove('with-now');
/* end web only */
  if (S.home) { el.innerHTML = ''; return; }
/* web only */
  if (S.mode === 'news' && S.history || S.mode === 'compare' && !hasModeBusy() && !hasModeJob() && !S.cmp && hasModeResult('compare')) {
    const news = S.mode === 'news', opened = $('.o-all', el) && $('.o-all', el).open; el.innerHTML = news ? Others.news() : Others.compare(S.result);
    if (opened && $('.o-all', el)) $('.o-all', el).open = true;
    document.body.classList.add('with-now'); Others.mount(news ? `n${S.news && S.news.subject.key}` : `c${S.result.sides.map((x) => (x.page || {}).page_id + x.fetched_at)}`); return;
  }
/* end web only */
  if (S.mode === 'news') { renderNews(); hydrateMcpImages(); return; }
  if (S.mode === 'compare') {
    if (hasModeBusy() || hasModeJob()) { el.innerHTML = liveStepperHtml(); updateProgress(); return; }
    el.innerHTML = !S.cmp && hasModeResult('compare') ? compareSheet(S.result) : '';
    hydrateMcpImages();
    return;
  }
  if ((hasModeBusy() || hasModeJob()) && !(S.pages && S.mode === 'company') && !hasModeResult()) {
    el.innerHTML = liveStepperHtml();
    updateProgress();
    return;
  }
  if (choosing()) { el.innerHTML = ''; return; }
  if (!hasModeResult()) { el.innerHTML = ''; return; }
  const r = S.result;
  if (!STUDIO_TABS.includes(S.tab)) S.tab = 'overview';
  let tabBody = '';
  if (S.tab === 'overview') tabBody = `${topPreviewSection(r)}${cappedSection(r)}${changesSection(r)}${audTeaser(r)}${metricsSection(r)}${factsSection(r)}`;
  else if (S.tab === 'ads') tabBody = `${tableSection(r)}`;
  else if (S.tab === 'audience') tabBody = audienceSection(r);
  else if (S.tab === 'seismo') tabBody = `${ritmoSection(r)}${keywordJumpSection(r)}`;
  else if (S.tab === 'durata') tabBody = `${durataSection(r)}${keywordJumpSection(r)}`;
  else if (S.tab === 'structure') tabBody = `${strutturaSection(r)}${anomalieSection(r)}`;
  else if (S.tab === 'strategy') tabBody = `${strategyTabSection(r)}`;
/* web only */
  if (Now.can(r) || Others.can(r)) {
    const word = !Now.can(r);
    if (S.moreOf !== r) { S.moreOf = r; S.more = ''; }
    if (S.tab !== 'strategy') S.more = S.tab === 'overview' ? '' : S.tab;            // what is open under its question
    S.tab = 'strategy';                                                               // levels 2 and 3 are always the last question
    const same = word ? $('#others', el) && S.wordOf === r && S.wordIn === S.lang : $('#now', el) && Now.shows(r);                    // the drawings stay where they are
    if (!same) el.innerHTML = `${word ? Others.keyword(r) : Now.html(r)}${Questions.html(r)}`;
    const body = { seismo: () => `${ritmoSection(r)}${changesSection(r)}`, ads: () => `${cappedSection(r)}${tableSection(r)}${metricsSection(r)}${factsSection(r)}`, audience: () => audienceSection(r), durata: () => durataSection(r), structure: () => `${strutturaSection(r)}${anomalieSection(r)}` }[S.more];
    Questions.fill(S.more, body ? body() : '', strategyTabSection(r));
    document.body.classList.add('with-now');
    if (!same) { if (word) { S.wordOf = r; S.wordIn = S.lang; Others.mount(`k${r.query}${r.fetched_at}`); } else Now.mount(r); Questions.mount(r); }
    return;
  }
/* end web only */
  el.innerHTML = `<div class="sheet">${headSection(r)}${S.tab === 'strategy' ? '' : tldrSection(r)}${studioTabsHtml(r)}${tabBody}</div>`;
  const tab = $('.studio-tab[aria-selected="true"]', el);
  if (tab) tab.parentElement.scrollLeft = tab.offsetLeft - 16;                 // on a phone the open tab may be off to the right
  hydrateMcpImages();
}

/* ---------- two companies ---------- */
function cmpValue(row, value) {
  const list = (items, label) => (items && items.length ? items.map(label).join(', ') : '—');
  switch (row.kind) {
    case 'number': return num(value);
    case 'percent': return value == null ? '—' : pct(value);
    case 'shares': return esc(list(value, (i) => `${row.key === 'formats' ? t(`format.${i.label}`) : i.label} ${pct(i.share)}`));
    case 'languages': return esc(list(value, (i) => `${named('language', i.label)} ${pct(i.share)}`));
    case 'platforms': return esc(list(value, (i) => `${PLATFORMS[i.label] || i.label} ${pct(i.share)}`));
    case 'genders': return esc(list(value, (g) => t(`gender.${g}`)));
    case 'breadths': return esc(list(value, (b) => t(`breadth.${b}`)));
    case 'places': return value && value.length ? placeNames(value, null, value.length, row.key === 'locations_excluded' ? 3 : 8) : '—';
    case 'text': return esc(row.key === 'age_range' && value ? ageRange(...String(value).split('-').map((part) => (/^\d+$/.test(part) ? Number(part) : null))) : value ?? '—');
    default: return esc(value ?? '—');
  }
}
function genderLabel(g) {
  if (g === 'female' && hasT('gender.Women')) return t('gender.Women');
  if (g === 'male' && hasT('gender.Men')) return t('gender.Men');
  if (g === 'all' && hasT('gender.All')) return t('gender.All');
  if (g === 'unknown' && hasT('gender.unknown')) return t('gender.unknown');
  return hasT(`gender.${g}`) ? t(`gender.${g}`) : (g || '—');
}
function piankaSection(c) {
  const ov = c.audience_overlap;
  if (!ov) return '';
  if (!ov.measurable) {
    return `<section class="pianka-sec">
      <div class="pianka-head"><h2>${esc(t('cmp.pianka.title'))}${piankaPop()}</h2></div>
      <p class="muted" style="margin-top:8px">${esc(t('cmp.pianka.none'))}</p>
    </section>`;
  }
  const pctVal = Math.round((ov.overlap || 0) * 100);
  const bandKey = `cmp.pianka.band.${ov.band}`;
  const bandLbl = hasT(bandKey) ? t(bandKey) : (ov.band || '');
  const segText = (row) => `${region(row.country)} · ${row.age_range} · ${genderLabel(row.gender)} (${pct(row.share_a)} vs ${pct(row.share_b)})`;
  const listCol = (title, items) => (items && items.length
    ? `<div><h4>${esc(title)}</h4><ul>${items.map((x) => `<li>${esc(segText(x))}</li>`).join('')}</ul></div>` : '');
  const cols = `${listCol(t('cmp.pianka.shared'), ov.shared_segments)}${listCol(t('cmp.pianka.only_a', { name: c.names.a }), ov.distinct_a)}${listCol(t('cmp.pianka.only_b', { name: c.names.b }), ov.distinct_b)}`;
  return `<section class="pianka-sec">
    <div class="pianka-head"><h2>${esc(t('cmp.pianka.title'))}${piankaPop()}</h2></div>
    <div class="pianka-bar-row">
      <div class="pianka-track"><div class="pianka-fill" style="width:${pctVal}%"></div></div>
      <span class="pianka-pct">${esc(`${pctVal}%`)}</span>
    </div>
    <p class="pianka-sub">${esc(t('cmp.pianka.meta', { pct: `${pctVal}%`, band: bandLbl, a: num(ov.ads_a), b: num(ov.ads_b) }))}</p>
    ${cols ? `<div class="pianka-cols">${cols}</div>` : ''}
  </section>`;
}
function compareSheet(r) {
  const c = r.comparison, [a = {}, b = {}] = r.sides || [];
  const head = (side) => { const page = side.page || {}; return `<div>${avatar(page.logo, page.name, true)}<div><h1>${esc(page.name || side.query)}</h1>
    <p>${esc(t('cmp.sub', { category: page.category || '—', followers: num(page.followers), loaded: num(side.ads_parsed) }))}</p></div></div>`; };
  const fmt = (note, value) => (note.key === 'video_share' ? pct(value) : num(value));
  const notes = (c.highlights || []).map((note) => {
    const leader = c.names[note.leader], other = c.names[note.leader === 'a' ? 'b' : 'a'];
    let text = t(`hl.${note.key}`, { leader, other, ratio: num(note.ratio), lead: fmt(note, note.lead), trail: fmt(note, note.trail) });
    if (note.key === 'median_reach_per_day' && note.lead_total != null && note.trail_total != null && note.trail_total > note.lead_total) {
      text += t('hl.reach.total_flip', { other, trail_total: num(note.trail_total), lead_total: num(note.lead_total) });
    }
    return `<li>${esc(text)}</li>`;
  }).join('');
  let group = null;
  const rows = (c.rows || []).map((row) => {
    const title = row.group !== group ? `<tr class="group"><td colspan="3">${esc(t(`cmp.group.${row.group}`))}</td></tr>` : '';
    group = row.group;
    const numeric = row.kind === 'number' || row.kind === 'percent' ? ' class="num"' : '';
    return `${title}<tr><td>${esc(t(`cmp.row.${row.key}`, { country: region(r.country) }))}</td><td${numeric}>${cmpValue(row, row.a)}</td><td${numeric}>${cmpValue(row, row.b)}</td></tr>`;
  }).join('');
  const top = (side) => {
    const list = (side.ads || []).slice(0, 5);
    if (!list.length) return `<div><p class="muted">${esc(t('cmp.side.empty', { country: region(r.country) }))}</p></div>`;
    return `<div><div class="table-scroll"><table class="ads"><tbody>${list.map((ad) => `<tr class="pick" data-action="open-ad" data-value="${esc(ad.library_id)}">
    <td><div class="adcell">${ad.thumbnail ? mediaImg(ad.thumbnail, 'thumb', '', true) : '<span class="thumb"></span>'}
      <div class="adtext"><div>${esc(firstLine(ad) || t('t.notext'))}</div><small>${esc(`${verdictLabel(ad, side)} · ${days(ad.days_running)} · ${oneOrMore('f.reused.n', ad.creatives)}`)}</small></div></div></td>
    <td class="r">${isSingleConcept(side, ad) ? '—' : Math.round(ad.score || 0)}</td></tr>`).join('')}</tbody></table></div></div>`;
  };
  const isAll = Boolean(r.request && r.request.active_status === 'all');
  const oneEmpty = !((a.ads || []).length) || !((b.ads || []).length);
  const zeroBar = (!isAll && oneEmpty)
    ? `<section class="ready"><p>${esc(t('cmp.zero.hint'))}</p><button class="btn small" data-action="retry-all">${esc(t('button.retry_all'))}</button></section>`
    : (isAll ? `<section class="changes"><p class="muted">${esc(t('badge.history_all'))}</p></section>` : '');
  const partialParts = [
    [a, c.names.a],
    [b, c.names.b],
  ].filter(([side]) => {
    const [loaded, total] = listSize(side);
    return loaded > 0 && total > loaded;
  }).map(([side, nm]) => t('cmp.partial.side', { name: nm, loaded: num(listSize(side)[0]), total: num(listSize(side)[1]) }));
  const partialBar = partialParts.length
    ? `<section class="changes"><p class="muted">${esc(t('cmp.partial.note', { detail: partialParts.join(' · ') }))}</p></section>` : '';
  return `<div class="sheet">
    <section class="cmphead">${head(a)}${head(b)}</section>
    ${zeroBar}${partialBar}
    <section class="ready"><p>${esc(t(S.cmpCopied ? 'cmp.brief.copied' : 'cmp.brief.ready'))}</p>
      <button class="btn quiet small" data-action="copy-cmp-brief">${esc(t('cmp.brief.btn'))}</button></section>
    <section><h2>${esc(t('cmp.highlights'))}</h2>${notes ? `<ul class="notes">${notes}</ul>` : `<p class="muted" style="margin-top:8px">${esc(t('cmp.none'))}</p>`}
      <p class="pianka-note">${esc(t('cmp.note'))}</p></section>
    ${piankaSection(c)}
    <section><div class="table-scroll"><table class="cmp"><thead><tr><th></th><th>${esc(c.names.a)}</th><th>${esc(c.names.b)}</th></tr></thead><tbody>${rows}</tbody></table></div></section>
    <section><h2 style="margin-bottom:14px">${esc(t('cmp.top'))}</h2><div class="tops">${top(a)}${top(b)}</div>
      <p class="pianka-note"><button class="linklike" data-action="guide">${esc(t('link.guide'))}</button></p></section>
  </div>`;
}
function buildCompareBrief(r) {
  const c = r.comparison, [a, b] = r.sides;
  const lines = [`# Competitive Comparison: ${c.names.a} vs ${c.names.b} (${region(r.country)})`, ''];
  c.rows.forEach((row) => {
    lines.push(`- ${t(`cmp.row.${row.key}`, { country: region(r.country) })}: ${c.names.a} = ${JSON.stringify(row.a)} | ${c.names.b} = ${JSON.stringify(row.b)}`);
  });
  if (c.audience_overlap && c.audience_overlap.measurable) {
    lines.push(`- EU+UK audience overlap (Pianka): ${Math.round(c.audience_overlap.overlap * 100)}% (${c.audience_overlap.band})`);
  }
  lines.push('', `## Top concepts of ${c.names.a}`);
  a.ads.slice(0, 5).forEach((ad, i) => lines.push(`${i + 1}. [Score ${Math.round(ad.score)} · ${ad.days_running}d] ${firstLine(ad)}`));
  lines.push('', `## Top concepts of ${c.names.b}`);
  b.ads.slice(0, 5).forEach((ad, i) => lines.push(`${i + 1}. [Score ${Math.round(ad.score)} · ${ad.days_running}d] ${firstLine(ad)}`));
  lines.push('', 'Please write an executive head-to-head diagnosis: (1) where each advertiser is strongest, (2) which hooks and formats hold up best for each, and (3) three concrete creative gaps a challenger can exploit.');
  return lines.join('\n');
}
function exportCsv(r) {
  const headers = ['Rank', 'Library_ID', 'Advertiser', 'Verdict', 'Reliability', 'Score', 'Scale_60', 'Staying_25', 'Creatives_15', 'Days_Running', 'Creatives_Count', 'Format', 'Reach_Country', 'Reach_Per_Day', 'CTA', 'Domain', 'Copy_Opening', 'Ad_URL'];
  const csvEsc = (v) => `"${String(v ?? '').replaceAll('"', '""')}"`;
  const rows = filteredAds(r).map((ad, idx) => {
    const pts = ad.score_points || {};
    return [idx + 1, ad.library_id, ad.advertiser, t(`verdict.${ad.verdict}`), t(`reliability.${ad.reliability}`), Math.round(ad.score),
      Math.round(pts.scale || 0), Math.round(pts.staying || 0), Math.round(pts.creative || 0), ad.days_running, ad.creatives,
      ad.media_type, ad.reach_total ?? '', ad.reach_per_day ?? '', ad.cta ?? '', ad.landing_domain ?? '', firstLine(ad), ad.ad_url].map(csvEsc).join(',');
  });
  const blob = new Blob([`\uFEFF${headers.join(',')}\n${rows.join('\n')}\n`], { type: 'text/csv;charset=utf-8' });
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.href = url;
  link.download = `ad-library-insights-${(r.page && r.page.name) || r.query || 'export'}-${r.country}.csv`.replace(/[^a-zA-Z0-9._-]+/g, '-');
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const findAd = (id) => {
  const pools = S.result ? (S.result.sides ? S.result.sides.map((side) => side.ads || []) : [S.result.ads || []]) : [];
  const all = pools.flat().filter(Boolean);
  return all.find((item) => item.library_id === id)
    || all.find((item) => item.card_reach && Object.prototype.hasOwnProperty.call(item.card_reach, id));
};
async function submitCompare() {
  const names = [S.company.trim(), S.companyB.trim()];
  if (!names[0] || !names[1]) return note('error.input', null, true);
  const seq = ++S.searchSeq;
  S.result = null; S.resultMode = null; S.cmp = null; S.busy = 'pages'; S.busyMode = 'compare'; render();
  try {
    const sides = [];
    for (const name of names) {
      const found = await api(`/api/pages?name=${encodeURIComponent(name)}&country=${S.country}`);
      if (S.searchSeq !== seq) return;
      if (!found.pages.length) { S.busy = null; S.busyMode = null; return note('pages.none.named', { name, country: region(S.country) }); }
      sides.push({ name, pages: found.pages, suggested: found.suggested_page_id,
        picked: found.pages.length === 1 ? found.pages[0].page_id : null });
    }
    if (S.searchSeq !== seq) return;
    S.busy = null; S.busyMode = null; S.cmp = { sides };
    if (sides.every((side) => side.picked)) {
      if (sides[0].picked === sides[1].picked) { S.cmp = null; return note('error.same_page', null, true); }
      return launchCompare();
    }
    render();
  } catch (error) { if (S.searchSeq === seq) { S.busy = null; S.busyMode = null; failed(error.message); } }
}
function launchCompare() {
  if (!S.cmp || !S.cmp.sides || S.cmp.sides.length < 2) return;
  const [first, second] = S.cmp.sides;
  if (first.picked === second.picked) { S.cmp = null; return note('error.same_page', null, true); }
  const pickedName = (side) => {
    const match = (side.pages || []).find((p) => p.page_id === side.picked);
    return (match && match.name) || side.name || '';
  };
  S.pending = {
    mode: 'compare', page_id: first.picked, page_id_b: second.picked,
    page_name: pickedName(first), page_name_b: pickedName(second),
    country: S.country, fresh: false,
  };
  S.cmp = null;
  return launch();
}

/* ---------- what changed ---------- */
const stamp = (iso) => (iso ? `${day(iso)}, ${clock(iso)}` : '—');
function adCell(ad, keyword) {
  return `<div class="adcell">${ad.thumbnail ? mediaImg(ad.thumbnail, 'thumb', '', true) : '<span class="thumb"></span>'}
    <div class="adtext"><div><a href="${esc(ad.ad_url)}" target="_blank" rel="noopener">${esc(ad.opening || t('t.notext'))}</a></div>
    <small>${esc([keyword ? ad.advertiser : t(`format.${ad.media_type || 'unknown'}`), ad.cta].filter(Boolean).join(' · '))}</small></div></div>`;
}
function newsList(title, ads, keyword, extraHead, extraCell) {
  const body = ads.length ? `<div class="table-scroll"><table class="ads"><thead><tr><th>${esc(t('t.ad'))}</th>${extraHead}<th class="r">${esc(t('news.started'))}</th><th class="r">${esc(t('news.ran'))}</th><th class="r">${esc(t('t.score'))}</th></tr></thead>
    <tbody>${ads.map((ad) => `<tr><td>${adCell(ad, keyword)}</td>${extraCell(ad)}<td class="r">${ad.started ? esc(day(ad.started)) : '—'}</td><td class="r">${num(ad.days_running)}</td><td class="r">${(ad.score ?? ad.longevity_score) == null ? '—' : Math.round(ad.score ?? ad.longevity_score)}</td></tr>`).join('')}</tbody></table></div>`
    : `<p class="muted">${esc(t('news.none'))}</p>`;
  return `<section><div class="listhead"><h2>${esc(title)}</h2><span>${ads.length}</span></div>${body}</section>`;
}
function jsDriftBar(d) {
  const stKey = `news.drift.state.${d.state}`;
  const stateLbl = hasT(stKey) ? t(stKey) : (d.state || '');
  const gains = (d.top_gainers || []).map((g) => `${region(g.country)} ${g.age_range} ${genderLabel(g.gender)} (+${Math.round(g.delta * 100)}pp)`).join(', ');
  return `<section class="js-drift-bar">
    <strong>${esc(t('news.drift.title'))}</strong>
    <small>${esc(t('news.drift.meta', { dist: num(d.js_distance), state: stateLbl, days: num(d.days_between), n: num(d.snapshots_with_audience) }))}${gains ? ` · ${esc(t('news.drift.gainers', { list: gains }))}` : ''}</small>
  </section>`;
}
function newsDetail(c) {
  const keyword = c.subject.mode === 'keyword';
  const title = keyword ? t('result.keyword', { query: c.subject.label, country: region(c.subject.country) }) : `${c.subject.label} · ${region(c.subject.country)}`;
  const cells = [
    [c.counts.new, t('news.new'), `${t('news.new.x')} ${t('news.new.texts', { n: c.counts.new_texts })}`],
    [c.counts.stopped, t('news.stopped'), t('news.stopped.x')],
    [c.counts.changed, t('news.changed'), t('news.changed.x')],
  ];
  const what = (ad) => `<td>${ad.fields.map((f) => esc(t(`field.${f}`))).join(', ')}${ad.before.opening && ad.fields.includes('text') ? `<span class="was">${esc(t('news.before', { value: ad.before.opening }))}</span>` : ''}</td>`;
  const kind = (ad) => `<td class="dim">${esc(t(ad.new_text ? 'news.newtext' : 'news.reused'))}</td>`;
  return `<div class="sheet">
    <section class="rhead"><div class="grow"><h1>${esc(title)}</h1><p>${esc(t('news.span', { from: stamp(c.previous.taken_at), to: stamp(c.current.taken_at), gap: c.days_between < 1 ? oneOrMore('gap.hours', Math.max(1, Math.round(c.days_between * 24))) : days(Math.round(c.days_between)) }))}</p></div>
      <div class="rlinks"><button class="linklike" data-action="news-refresh" data-value="${esc(c.subject.key)}">${esc(t('news.refresh'))}</button></div></section>
    <section class="metrics three">${cells.map(([value, label, why]) => `<div class="metric"><div class="metric-head"><span class="metric-lbl">${esc(label)}</span></div><b>${num(value)}</b><small>${esc(why)}</small></div>`).join('')}</section>
    ${c.sample ? `<section><p class="muted">${esc(t('news.sample'))}</p></section>` : ''}
    ${c.subject && c.subject.mode === 'company' && c.ritmo ? ritmoSection({ mode: 'company', ritmo: c.ritmo, page: { page_id: c.subject.page_id }, country: c.subject.country }, true) : ''}
    ${c.audience_drift && c.audience_drift.measurable ? jsDriftBar(c.audience_drift) : ''}
    ${newsList(t('news.new'), c.new, keyword, '<th></th>', kind)}
    ${newsList(t('news.stopped'), c.stopped, keyword, '', () => '')}
    ${newsList(t('news.changed'), c.changed, keyword, `<th>${esc(t('news.what'))}</th>`, what)}
  </div>`;
}
function renderNews() {
  const el = $('#results');
  if (!S.history) { el.innerHTML = ''; return; }
  if (!S.history.length) { el.innerHTML = `<div class="sheet"><section><p class="muted">${esc(t('news.empty'))}</p></section></div>`; return; }
  const rows = S.history.map((row) => `<tr>
    <td>${esc(row.label)}</td><td>${esc(t(`news.kind.${row.mode}`))}</td><td>${esc(region(row.country))}</td>
    <td class="r">${row.snapshots}</td><td class="r">${esc(stamp(row.last_taken_at))}</td>
    <td class="r">${row.snapshots > 1 ? `<button class="btn small${S.news && S.news.subject.key === row.key ? '' : ' quiet'}" data-action="news-open" data-value="${esc(row.key)}">${esc(t('news.view'))}</button>` : `<span class="dim">${esc(t('news.second'))}</span>`}</td>
    <td class="r"><button class="btn quiet small" data-action="news-refresh" data-value="${esc(row.key)}">${esc(t('news.refresh'))}</button></td></tr>`).join('');
  el.innerHTML = `<div class="sheet"><section><h2 style="margin-bottom:18px">${esc(t('news.saved'))}</h2><div class="table-scroll"><table>
    <thead><tr><th>${esc(t('news.subject'))}</th><th>${esc(t('news.kind'))}</th><th>${esc(t('field.country'))}</th><th class="r">${esc(t('news.count'))}</th><th class="r">${esc(t('news.last'))}</th><th></th><th></th></tr></thead>
    <tbody>${rows}</tbody></table></div></section></div>${S.news ? newsDetail(S.news) : ''}`;
}
async function loadSaved() {
  if (IS_MCP_APP) return;
  try { S.history = (await api('/api/history')).subjects; } catch { return; }
  if (S.home) { renderSearch(); renderWall(); }
}
async function loadHistory() {
  try { S.history = (await api('/api/history')).subjects; } catch { S.history = []; }
  if (S.mode === 'news') renderResults();
}
async function openNews(key) {
  const seq = ++S.newsSeq;
  S.mode = 'news'; S.pages = null; S.notice = null; S.overlay = null;
  render();
  await loadHistory();
  if (S.newsSeq !== seq || S.mode !== 'news') return;
  try { S.news = await api(`/api/history/changes?key=${encodeURIComponent(key)}`); } catch { S.news = null; }
  if (S.newsSeq !== seq || S.mode !== 'news') return;
  if (S.news && !S.news.available) S.news = null;
  renderResults();
}
function refreshSubject(key) {
  const row = (S.history || []).find((item) => item.key === key) || (S.news && S.news.subject);
  if (!row) return;
  S.mode = row.mode; S.country = row.country; S.news = null;
  if (row.mode === 'keyword') S.query = row.label; else S.company = row.label;
  render();
  gate(row.mode === 'keyword' ? { mode: 'keyword', query: row.query || row.label, fresh: true }
    : { mode: 'company', page_id: row.page_id, fresh: true });
}

/* ---------- drawer: one ad ---------- */
function adDrawer(ad, r) {
  const points = ad.score_points || { scale: 0, staying: 0, creative: 0 };
  const weights = ad.score_weights || { scale: 60, staying: 25, creative: 15 };
  const where = region(r.country);
  const rateDays = ad.reach_days ?? Math.max(ad.ad_days ?? ad.days_running ?? 0, 7);
  const cardsNoteText = cardsNote(ad);
  const ageNote = ad.ad_days != null && ad.days_running != null && ad.days_running - ad.ad_days >= 30
    ? t('d.concept.age', { days: days(ad.days_running), ad: days(ad.ad_days) }) : '';
  const scaleWhy = ad.scale_basis === 'reach' ? t('d.scale.reach', { n: num(ad.reach_per_day), country: where, total: num(ad.reach_total) })
    : ad.reach_per_day_estimate != null ? t('d.scale.estimate', { n: num(ad.reach_per_day_estimate), rank: num(ad.impression_rank) })
    : ad.scale_basis === 'impressions' ? t('d.scale.impressions', { n: num(ad.impression_rank) }) : t('d.scale.none');
  const reach = ad.reach, audience = ad.audience;
  const places = (list, limit) => placeNames(list || [], null, (list || []).length, limit);
  let reachHtml;
  if (!reach) reachHtml = `<p class="muted">${esc(t('d.reach.unread'))}</p>`;
  else if (!reach.available) reachHtml = `<p class="muted">${esc(t('d.reach.none'))}</p>`;
  else {
    const countries = (reach.regions || []).flatMap((g) => g.countries || []).sort((a, b) => b.reach - a.reach).slice(0, 8);
    reachHtml = `<dl>
      ${ad.reach_total != null ? `<dt>${esc(t('d.reach.country', { country: where }))}</dt><dd>${num(ad.reach_total)}</dd>
      <dt>${esc(t('d.reach.perday', { country: where }))}</dt><dd>${num(ad.reach_per_day)}${(ad.reach_cards_read || 1) > 1 ? '' : ` <span class="muted">· ${esc(t('d.reach.perday.x', { total: num(ad.reach_total), days: days(rateDays) }))}</span>`}</dd>` : ''}
      ${reach.eu_total != null ? `<dt>${esc(t('d.reach.total'))}</dt><dd>${num(reach.eu_total)}</dd>` : ''}
      ${reach.uk_total != null ? `<dt>${esc(t('d.reach.uk'))}</dt><dd>${num(reach.uk_total)}</dd>` : ''}</dl>
      ${ad.reach_in_market === false ? `<p class="smallnote">${esc(t('d.reach.elsewhere'))}</p>` : ''}
      ${ad.reach_total === 0 ? `<p class="smallnote">${esc(t('d.reach.zero', { country: where }))}</p>` : ''}
      ${cardsNoteText ? `<p class="smallnote">${esc(cardsNoteText)}</p>` : ''}
      ${ad.reach_total ? `<p class="smallnote">${esc(t('d.reach.unique'))}</p>` : ''}
      ${countries.length > 1 ? `<h3 style="margin-top:16px">${esc(t('d.reach.bycountry'))}</h3><ul class="rows">${countries.map((c) => `<li><span>${esc(region(c.country))}</span><span>${num(c.reach)}</span></li>`).join('')}</ul>` : ''}`;
  }
  const review = ad.needs_review ? `<p class="review" style="margin-top:12px;font-size:1rem">${esc(t(ad.review && ad.review.basis === 'impressions' ? 'd.review.impressions' : 'd.review'))}</p>` : '';
  const recent = ad.too_recent ? `<p class="review" style="margin-top:12px;font-size:1rem">${esc(t('d.recent', { days: days(ad.days_running) }))}</p>` : '';
  const isVideo = ad.media_type === 'video' && /^\d{5,25}$/.test(String(ad.library_id || ''));
  const vi = isVideo ? S.videoInspect[ad.library_id] : null;
  let vidHtml = '';
  if (isVideo) {
    let viBody = '';
    if (vi && vi.loading) {
      viBody = `<div class="progress" style="margin-top:10px;padding-top:10px"><p><span>${esc(t('vid.loading'))}</span></p><div class="bar open"><i></i></div></div>`;
    } else if (vi && (vi.err || (vi.data && !vi.data.ok))) {
      viBody = `<p class="notice err" style="margin-top:10px;padding-top:10px">${esc((vi.data && vi.data.note) || t('vid.err'))}</p>`;
    } else if (vi && vi.data && vi.data.ok) {
      const vd = vi.data;
      const durTxt = vd.duration != null ? `${num(Math.round(vd.duration * 10) / 10)} s` : '—';
      const sheets = [
        vd.hook_sheet ? `<div class="vid-sheet-card"><strong>${esc(t('vid.hook'))}</strong>${mediaImg(vd.hook_sheet, 'vid-sheet-img', t('vid.hook'))}</div>` : '',
        vd.body_sheet ? `<div class="vid-sheet-card"><strong>${esc(t('vid.body'))}</strong>${mediaImg(vd.body_sheet, 'vid-sheet-img', t('vid.body'))}</div>` : '',
      ].filter(Boolean).join('');
      viBody = `<p class="smallnote" style="margin-top:8px">${esc(t('vid.meta', { dur: durTxt, ratio: vd.aspect_ratio || '—' }))}</p>
        ${sheets ? `<div class="vid-sheets">${sheets}</div>` : ''}`;
    }
    vidHtml = `<section class="vid-inspect-box"><div class="vid-inspect-head"><h3>${esc(t('vid.title'))}</h3>
      <button type="button" class="btn quiet small" data-action="video-inspect" data-value="${esc(ad.library_id)}" ${vi && vi.loading ? 'disabled' : ''}>${esc(t('vid.btn'))}</button>
      </div>${viBody}</section>`;
  }
  const single = isSingleConcept(r, ad);
  const drawerHead = single
    ? `${esc(t('score.na_single'))} · ${esc(verdictLabel(ad, r))}`
    : `${esc(t('d.score', { score: Math.round(ad.score) }))} · ${esc(verdictLabel(ad, r))}`;
  return `<aside class="drawer" role="dialog" aria-modal="true"><header><h2>${esc(ad.advertiser || '')}</h2><div class="drawer-nav"><button type="button" class="btn quiet small" data-action="ad-step" data-value="-1" aria-label="Previous">&larr;</button><button type="button" class="btn quiet small" data-action="ad-step" data-value="1" aria-label="Next">&rarr;</button></div><button class="x" data-action="close">${esc(t('button.close'))}</button></header><div class="body">
    <section><div class="hero">${ad.thumbnail ? mediaImg(ad.thumbnail, '', '') : ''}<div>
      <p><strong>${esc(ad.status === 'inactive' ? t('d.inactive') : t('d.active', { date: ad.started ? day(ad.started) : '—' }))}</strong></p>
      <p class="muted">${esc(days(ad.days_running))} · ${esc(t(`format.${ad.media_type || 'unknown'}`))}</p>
      ${ad.impression_rank ? `<p class="muted">${esc(t('d.rank', { n: ad.impression_rank }))}</p>` : ''}
      <p style="margin-top:10px"><a href="${esc(ad.ad_url)}" target="_blank" rel="noopener">${esc(t('link.meta'))}</a></p></div></div></section>
    ${vidHtml}
    <section><h3>${drawerHead}${scoreScalePop(true)}</h3>
      ${single ? `<p class="smallnote">${esc(t('score.na_single.note'))}</p>` : `<div class="scorebar three">${['scale', 'staying', 'creative'].map((part) => `<i style="width:${points[part]}%"></i>`).join('')}</div>`}
      <dl>
        <dt>${esc(t('d.part.scale'))}</dt><dd>${esc(t('d.score.of', { n: num(Math.round(points.scale)), max: weights.scale }))} <span class="muted">· ${esc(scaleWhy)}</span></dd>
        <dt>${esc(t('d.part.staying'))}</dt><dd>${esc(t('d.score.of', { n: num(Math.round(points.staying)), max: weights.staying }))} <span class="muted">· ${esc(t('d.staying.days', { days: days(ad.days_running) }))}</span></dd>
        <dt>${esc(t('d.part.creative'))}</dt><dd>${esc(t('d.score.of', { n: num(Math.round(points.creative)), max: weights.creative }))} <span class="muted">· ${esc(oneOrMore('d.creative.n', ad.creatives))}</span></dd>
      </dl>
      <p class="smallnote">${esc(t(`reliability.${ad.reliability}.x`))}</p>${ageNote ? `<p class="smallnote">${esc(ageNote)}</p>` : ''}${review}${recent}
      <h3 style="margin-top:18px">${esc(t('d.variants'))}</h3>
      <dl><dt>${esc(t('d.variants.cards'))}</dt><dd>${num(ad.cards)}</dd>
        <dt>${esc(t('d.variants.copies'))}</dt><dd>${num(ad.copies_total)}</dd>
        ${(ad.languages || []).length > 1 ? `<dt>${esc(t('d.variants.languages'))}</dt><dd>${ad.languages.map((code) => esc(named('language', code))).join(', ')}</dd>` : ''}
        ${ad.products ? `<dt>${esc(t('d.variants.products'))}</dt><dd>${num(ad.products)}</dd>` : ''}</dl>
      ${ad.kind && ad.kind !== 'standard' ? `<p class="smallnote">${esc(t(`d.kind.${ad.kind}`))}</p>` : ''}
      <p style="margin-top:12px"><button class="linklike" data-action="guide">${esc(t('link.guide'))}</button></p></section>
    <section><h3>${esc(t('d.text'))}</h3><p class="copy">${esc(ad.body || t('t.notext'))}</p>
      <dl style="margin-top:14px">${ad.headline ? `<dt>${esc(t('d.headline'))}</dt><dd>${esc(ad.headline)}</dd>` : ''}
      <dt>${esc(t('d.button'))}</dt><dd>${esc(ad.cta || '—')}</dd><dt>${esc(t('d.dest'))}</dt><dd>${esc(ad.landing_domain || '—')}</dd>
      <dt>${esc(t('d.platforms'))}</dt><dd>${(ad.platforms || []).map((p) => esc(PLATFORMS[p] || p)).join(', ') || '—'}</dd></dl></section>
    <section><h3>${esc(t('d.reach'))}</h3>${reachHtml}</section>
    ${audience ? `<section><h3>${esc(t('d.audience'))}</h3><dl>
      <dt>${esc(t('f.audience.age'))}</dt><dd>${esc(ageRange(audience.age_min, audience.age_max))}</dd>
      <dt>${esc(t('f.audience.gender'))}</dt><dd>${esc(t(`gender.${audience.gender || 'All'}`))}</dd>
      <dt>${esc(t('f.places.in'))}</dt><dd>${places(audience.locations_included, 8)}</dd>
      <dt>${esc(t('f.places.out'))}</dt><dd>${places(audience.locations_excluded, 3)}</dd></dl>
      <p class="smallnote">${esc(t('f.places.note'))}</p></section>` : ''}
    ${(ad.frames || []).length ? `<section><h3>${esc(t('d.frames'))}</h3><div class="frames">${ad.frames.map((src) => mediaImg(src, '', '')).join('')}</div></section>` : ''}
  </div></aside>`;
}
function guideDrawer() {
  const items = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `<section class="qa"><h3>${esc(t(`guide.q${n}`))}</h3><p>${esc(t(`guide.a${n}`))}</p>${n === 3 ? `<p class="eg muted">${esc(t('guide.example'))}</p>` : ''}</section>`).join('');
  return `<aside class="drawer" role="dialog" aria-modal="true"><header><h2>${esc(t('guide.title'))}</h2><button class="x" data-action="close">${esc(t('button.close'))}</button></header><div class="body">${items}</div></aside>`;
}

/* ---------- dialogs ---------- */
function briefDialog(overlay) {
  const made = overlay.made;
  const choices = S.deepChoices.filter((n) => n <= made.collected.ads);
  const frames = made.collected.frames
    ? `<label class="check"><input type="checkbox" data-change="brief-frames" ${made.frames ? 'checked' : ''}>${esc(t('confirm.frames.on'))}</label>`
    : `<span class="muted">${esc(t('brief.frames.none'))}</span>`;
  /* The text itself is never shown: the user copies it, and the stills open in their own folder. */
  const stills = made.images.length && made.frames_key
    ? `<div><span class="k">${esc(t('brief.stills'))}</span><span class="v"><span>${esc(count(made.images.length, 'brief.stills.v'))}</span>
        <button class="btn quiet small" data-action="open-frames">${esc(t('button.frames'))}</button></span></div>` : '';
  const status = overlay.status || {};
  return `<div class="dialog wide" role="dialog" aria-modal="true"><h2>${esc(t(`brief.title.${made.level}`))}</h2><p class="lead">${esc(t('brief.how'))}</p>
    <div class="use tight">
      <div><span class="k">${esc(t('brief.ads'))}</span><span class="v">${choices.length > 1 ? `<span class="switch" role="group">${toggle('brief-ads', choices, made.ads, String)}</span>` : num(made.ads)}</span></div>
      <div><span class="k">${esc(t('brief.frames'))}</span><span class="v">${frames}</span></div>${stills}
      <div><span class="k">${esc(t('confirm.band'))}</span><span class="v">${esc(t('brief.size', { n: num(made.size.tokens), band: t(`band.${made.size.band}`).toLowerCase() }))}</span></div>
    </div>
    <h3 class="sub">${esc(t('brief.code'))}</h3><p class="smallnote" style="margin-top:4px">${esc(t('brief.code.x'))}</p>
    <div class="cmdline"><p class="command">${esc(t(`brief.command.${made.level}`, { folder: made.folder_name }))}</p>
      <button class="btn quiet small" data-action="copy-command">${esc(t('button.copy.command'))}</button></div>
    <p class="status${status.err ? ' err' : ''}" role="status" aria-live="polite">${esc(status.text || '')}</p>
    <div class="foot"><button class="btn quiet" data-action="close">${esc(t('button.close'))}</button><button class="btn" data-action="copy-brief">${esc(t('button.copy'))}</button></div></div>`;
}
/* Copy to the clipboard; where the clipboard API is missing or refused, a hidden
   text box and the older copy command do it. Returns whether the copy went through. */
async function copyText(text) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(text); return true; }
  } catch { /* fall back below */ }
  const box = document.createElement('textarea');
  box.value = text;
  box.setAttribute('readonly', '');
  box.setAttribute('aria-hidden', 'true');
  box.className = 'offscreen';
  document.body.appendChild(box);
  box.select();
  let done = false;
  try { done = document.execCommand('copy'); } catch { done = false; }
  box.remove();
  return done;
}
function briefStatus(text, err) {
  if (!S.overlay || S.overlay.type !== 'brief') return;
  S.overlay.status = { text, err };
  renderOverlay();
}
/* ---------- how it works: a full page, one idea and one picture at a time ---------- */
const GUIDE = ['reads', 'joins', 'ranks', 'levels', 'people', 'again', 'google', 'limits'];
const GUIDE_NEEDS = { data: 3, analysis: 3, plan: 3 };
const guideLevel = (level) => `<div class="g-pick" role="group" aria-label="${esc(t('lv.title'))}">${LEVELS.map((value) => `<button type="button" data-action="guide-level" data-value="${value}" aria-pressed="${value === level}"><strong>${esc(t(`tut.want.${value}`))}</strong><span>${esc(t(`level.${value}`))}</span></button>`).join('')}</div>
  <div class="g-level"><div><h3>${esc(t(`lv.${level}.title`))}</h3><p>${esc(t(`tut.gives.${level}`))}</p>
    <h4>${esc(t('tut.steps'))}</h4><ol>${Array.from({ length: GUIDE_NEEDS[level] }, (_, i) => `<li>${esc(t(`tut.step.${level}.${i + 1}`))}</li>`).join('')}</ol>
    <p class="g-need"><b>${esc(t('tut.need'))}</b> ${esc(t(`tut.need.${level}`))}</p>
    <button type="button" class="btn" data-action="guide-use" data-value="${level}">${esc(t('tut.use', { level: t(`level.${level}`).toLowerCase() }))}</button></div>
  <figure>${guideOutput(level)}<figcaption>${esc(t(`tut.out.${level}`))}</figcaption></figure></div>`;
function guideOutput(level) {
  if (level === 'data') return `<ol class="g-rank">${[[94, 143, 5], [81, 96, 0], [66, 41, 2], [48, 12, 6]].map(([score, ran, art]) => `<li>${wallDrawing(art)}<span><i style="width:${score}%"></i></span><b>${score}</b><small>${esc(days(ran))}</small></li>`).join('')}</ol>`;
  if (level === 'analysis') return `<ul class="df-list g-diff">${[['offer', 86, 71, 27], ['price', 40, 38, 52], ['reviews', 17, 0, 2]].map(([k, mine, a, b]) => `<li><h4>${esc(t(`tut.ex.${k}`))}</h4><div class="df-track"><i class="ring" style="left:${a}%"></i><i class="ring r2" style="left:${b}%"></i><i class="dot" style="left:${mine}%"></i></div></li>`).join('')}</ul>`;
  return `<dl class="g-money">${[['ads', '4'], ['each', t('tut.ex.each.v')], ['stop', t('tut.ex.stop.v')], ['loss', '41']].map(([k, v]) => `<div><dt>${esc(t(`tut.ex.${k}`))}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`;
}
function guideReads() {
  const ad = !IS_MCP_APP && wallAds && wallAds[0];
  return `<div class="g-ad"><figure>${ad ? `<img src="${esc(ad.src)}" alt="">` : wallDrawing(0)}<figcaption>${esc(ad ? wallNote(ad) : t('tut.example'))}</figcaption></figure>
    <dl>${['what', 'since', 'chosen', 'reached'].map((k) => `<div><dt>${esc(t(`tut.fact.${k}`))}</dt><dd>${esc(t(`tut.fact.${k}.d`))}</dd></div>`).join('')}</dl></div>`;
}
/* 24 copies of 3 ads: apart as the library lists them, or in the 3 concepts the app counts. */
function guideJoins() {
  const kind = (i) => (i * 7 % 24 < 12 ? 0 : i * 7 % 24 < 20 ? 1 : 2), seen = [0, 0, 0];
  const cards = Array.from({ length: 24 }, (_, i) => {
    const k = kind(i), nth = seen[k]++;
    return `<span style="--x:${i % 8};--y:${i >> 3};--k:${k};--n:${nth}">${wallDrawing([0, 6, 11][k])}</span>`;
  }).join('');
  return `<div class="g-join" id="g-join"><div>${cards}${[12, 8, 4].map((n, k) => `<b style="--k:${k}">${esc(count(n, 'n.ads'))}</b>`).join('')}</div>
    <button type="button" class="btn quiet" data-action="guide-join"><span>${esc(t('tut.join.on'))}</span><span>${esc(t('tut.join.off'))}</span></button></div>`;
}
const guideRanks = () => `<div class="g-score"><p><strong>97</strong> ${esc(t('tut.of100'))}</p><dl>${[['reach', 57, 60], ['stay', 25, 25], ['make', 15, 15]].map(([k, got, max]) => `<div><dt>${esc(t(`tut.rank.${k}`))}</dt><dd><span style="width:${max / .6}%"><i style="width:${100 * got / max}%"></i></span><b>${got}<small> / ${max}</small></b></dd></div>`).join('')}</dl></div>`;
const guidePeople = () => `<div class="g-people"><div><h4>${esc(t('tut.people.chosen'))}</h4><p>${audTag('women', audGender('Women'))}${audTag('men', audGender('Men'))}${audTag('age', '18–65+')}</p></div>
  <div><h4>${esc(t('tut.people.reached'))}</h4>${audSplit(61, true)}</div></div>`;
const guideAgain = () => `<ul class="g-again">${['new', 'gone', 'changed'].map((k, i) => `<li>${wallDrawing([2, 5, 8][i])}<b>${esc(t(`tut.again.${k}`))}</b></li>`).join('')}</ul>`;
const guideGoogle = () => `<div class="g-two"><table><thead><tr><td></td><th scope="col">${esc(t('tut.google.a'))}</th><th scope="col">${esc(t('tut.google.b'))}</th></tr></thead><tbody>${[1, 2, 3, 4, 5].map((n) => `<tr><th scope="row">${esc(t(`tut.google.r${n}`))}</th>${['a', 'b'].map((k) => `<td data-of="${esc(t(`tut.google.${k}`))}">${esc(t(`tut.google.r${n}.${k}`))}</td>`).join('')}</tr>`).join('')}</tbody></table><p>${esc(t('tut.google.none'))} <a href="https://adstransparency.google.com/" target="_blank" rel="noopener">${esc(t('tut.google.open'))}</a></p></div>`;
const guideLimits = () => `<dl class="g-limits">${['spend', 'works'].map((k) => `<div><dt>${esc(t(`tut.limit.${k}`))}</dt><dd>${esc(t(`tut.limit.${k}.d`))}</dd></div>`).join('')}</dl>`;
function tutorialDialog(overlay) {
  const tab = Number(overlay.tab || 1), level = overlay.level || S.level;
  const rows = (list) => `<dl class="g-words">${list.map(([a, b, c, d]) => `<div><dt>${esc(a)}</dt><dd><p>${esc(b)}</p>${d ? `<p>${esc(d)}</p>` : ''}<code>${esc(c)}</code></dd></div>`).join('')}</dl>`;
  const kpi = (from, to) => rows(Array.from({ length: to - from + 1 }, (_, i) => ['t', 'd', 'f'].map((k) => t(`kpi.${from + i}.${k}`))));
  const picture = { reads: guideReads, joins: guideJoins, ranks: guideRanks, levels: () => `<div id="g-level">${guideLevel(level)}</div>`, people: guidePeople, again: guideAgain, google: guideGoogle, limits: guideLimits };
  const body = tab === 1 ? `<header class="g-hero"><h1 id="g-title">${esc(t('tut.title'))}</h1><p>${esc(t('tut.lead'))}</p></header>
    <div class="g-cols"><nav class="g-nav" aria-label="${esc(t('tut.title'))}">${GUIDE.map((id) => `<a href="#g-${id}" data-action="guide-go" data-value="${id}">${esc(t(`tut.${id}.nav`))}</a>`).join('')}</nav>
    <div>${GUIDE.map((id) => `<section id="g-${id}"><h2>${esc(t(`tut.${id}.t`))}</h2><p>${esc(t(`tut.${id}.d`))}</p>${picture[id]()}</section>`).join('')}
    <footer><button type="button" class="btn" data-action="guide-use" data-value="data">${esc(t('tut.start'))}</button></footer></div></div>`
    : tab === 2 ? `<header class="g-hero"><h1 id="g-title">${esc(t('tut.words'))}</h1><p>${esc(t('tut.5.intro'))}</p></header><h2>${esc(t('kpi.g1'))}</h2>${kpi(1, 8)}<h2>${esc(t('kpi.g2'))}</h2>${kpi(9, 13)}`
      : `<header class="g-hero"><h1 id="g-title">${esc(t('tut.link'))}</h1><p>${esc(t('tut.6.intro'))}</p></header>${rows([1, 2, 3, 4].map((c) => ['t', 'd', 'f', 'tip'].map((k) => t(`tut.6.c${c}.${k}`))))}`;
  return `<div class="dialog guide" role="dialog" aria-modal="true" aria-labelledby="g-title"><div class="g-bar"><div role="tablist">${['tut.title', 'tut.words', 'tut.link'].slice(0, IS_MCP_APP ? 2 : 3).map((key, i) => `<button type="button" role="tab" data-action="tut-tab" data-value="${i + 1}" aria-selected="${tab === i + 1}">${esc(t(key))}</button>`).join('')}</div>
    <button type="button" class="btn quiet small" data-action="close">${esc(t('tut.close'))}</button></div><div class="g-body">${body}</div></div>`;
}
/* The pictures of the guide play once, when they come into view. Everything is readable without them. */
let guideWatch = null;
function watchGuide() {
  if (guideWatch) { guideWatch.disconnect(); guideWatch = null; }
  const page = $('.dialog.guide');
  if (!page) return;
  guideWatch = new IntersectionObserver((seen) => seen.forEach((row) => {
    if (!row.isIntersecting) return;
    const id = row.target.id.slice(2);
    page.querySelectorAll('.g-nav a').forEach((a) => a.setAttribute('aria-current', a.dataset.value === id));
    if (id === 'joins' && !row.target.dataset.played) setTimeout(() => $('#g-join') && $('#g-join').classList.add('on'), 700);
    row.target.dataset.played = 1; row.target.classList.add('play');
  }), { root: page, rootMargin: '-22% 0px -68% 0px' });
  page.querySelectorAll('section[id^="g-"]').forEach((el) => guideWatch.observe(el));
}
let _opener = null;
/* While a window is open the page behind cannot be reached; on closing, the keyboard goes back where it was. */
function holdFocus(el, was) {
  const open = Boolean(el.firstChild);
  [...document.body.children].forEach((node) => { if (node !== el && !/SCRIPT|STYLE/.test(node.tagName)) node.inert = open; });
  if (open && !was && !el.contains(document.activeElement)) { const x = $('[data-action="close"]:not(.scrim)', el); if (x) x.focus({ preventScroll: true }); }
  if (!open && was && _opener) { const back = $(_opener); if (back) back.focus({ preventScroll: true }); _opener = null; }
}
function renderOverlay() {
  const el = $('#overlay'), was = Boolean(el.firstChild), from = document.activeElement;
  if (!was && S.overlay && from && from.dataset && from.dataset.action) _opener = `[data-action="${from.dataset.action}"]${from.dataset.value ? `[data-value="${CSS.escape(from.dataset.value)}"]` : ''}`;
  drawOverlay();
  holdFocus(el, was);
}
function drawOverlay() {
  const overlay = S.overlay, el = $('#overlay');
  document.body.classList.toggle('reading', Boolean(overlay && overlay.type === 'tutorial'));
/* web only */
  Motion.pause(S.still || Boolean(overlay));
/* end web only */
  if (!overlay) { el.innerHTML = ''; return; }
  let inner = '';
  if (overlay.type === 'ad') {
    const ad = findAd(overlay.id);
    inner = ad ? adDrawer(ad, S.result) : '';
  } else if (overlay.type === 'guide') inner = guideDrawer();
  else if (overlay.type === 'test') inner = testDialog();
  else if (overlay.type === 'brief') inner = briefDialog(overlay);
  else if (overlay.type === 'link-confirm') inner = linkDialog(overlay);
  else if (overlay.type === 'helper') inner = helperDialog(overlay);
  else if (overlay.type === 'tutorial') inner = tutorialDialog(overlay);
  if (!inner) { S.overlay = null; el.innerHTML = ''; return; }
  el.innerHTML = `<div class="scrim" data-action="close"></div>${inner}`;
  hydrateMcpImages(); watchGuide();
}
function render() { renderTop(); renderSearch(); renderResults(); renderOverlay(); renderWall(); }

/* ---------- actions ---------- */
async function openMenu(name) {
  S.pick = S.pick === name ? false : name; renderSearch();
  if (!S.pick) return;
  $(name === 'country' ? '#place-find' : '.lmenu [aria-checked="true"]').focus({ preventScroll: name === 'country' });
  const unread = name === 'deep' ? S.deepChoices.filter((n) => S.deepTimes[n] === undefined) : [];
  if (!unread.length) return;
  await Promise.all(unread.map(async (n) => { try { S.deepTimes[n] = (await api(`/api/estimate?level=data&ads=${n}&frames=0`)).seconds || null; } catch { /* the menu does without */ } }));
  if (S.pick === name) { const at = document.activeElement.dataset.value; renderSearch(); const same = $(`.lmenu [data-value="${at}"]`); if (same) same.focus(); }
}
function appear(selector) {
  const el = $(selector);
  if (el && !CALM.matches) el.animate([{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }], { duration: 260, easing: SETTLE });
}
/* With a mouse the field is ready to type in; on a phone the keyboard would cover the page. */
function focusAsk() { const field = $('.stage #search .home input'); if (field && !S.overlay && window.matchMedia('(pointer: fine)').matches) field.focus({ preventScroll: true }); }
async function refreshEstimate() {
  const seq = ++S.estSeq;
  try {
    const est = await api(`/api/estimate?level=${S.level}&ads=${S.deep}&frames=${S.frames && S.level !== 'data' ? 1 : 0}`);
    if (S.estSeq !== seq) return;
    S.estimate = est;
  } catch { if (S.estSeq !== seq) return; S.estimate = null; }
  const get = $('.ask-get');
  if (get) get.innerHTML = askGetHtml();
  if (S.opts && !S.job && !S.busy) renderSearch();
}
const failed = (why) => note(/^BrowserMissing/.test(why) && hasT('now.browser') ? 'now.browser' : 'error.title', null, true);
function note(key, vars, err) {
  S.notice = { key, vars, err };
/* web only */
  if (kept && (err || key === 'error.blocked')) { Object.assign(S, kept, { mode: kept.resultMode }); if (key !== 'now.browser') S.notice = { key: key === 'error.blocked' ? 'now.kept.blocked' : 'now.kept', err: true }; }
  kept = null;
/* end web only */
  render();
}

async function submit() {
  const typed = onStage() && $('#search .home input'), at = typed && typed.getBoundingClientRect();
  askFrom = at && typed.value.trim() ? { left: at.left, top: at.top + at.height * .16, size: parseFloat(getComputedStyle(typed).fontSize) } : null;
  S.opts = false; S.pick = false;
  S.notice = null; S.home = false; S.searchExpandedManual = false; S.wayHint = false;
  if (S.mode === 'compare') return submitCompare();
  if (S.mode === 'keyword') {
    if (!S.query.trim()) return note('error.input', null, true);
    return gate({ mode: 'keyword', query: S.query.trim() });
  }
  if (!S.company.trim()) return note('error.input', null, true);
  const seq = ++S.searchSeq;
  S.pages = null; S.result = null; S.resultMode = null; S.busy = 'pages'; S.busyMode = 'company'; render();
  try {
    const found = await api(`/api/pages?name=${encodeURIComponent(S.company.trim())}&country=${S.country}`);
    if (S.searchSeq !== seq) return;
    S.busy = null; S.busyMode = null;
    if (!found.pages.length) return note('pages.none', { country: region(S.country) });
    if (found.pages.length === 1) { if (S.level !== 'data') render(); return gate({ mode: 'company', page_id: found.pages[0].page_id, page_name: found.pages[0].name || S.company.trim() }); }
    S.pages = found; render(); appear('#search .home');
    window.scrollTo({ top: 0, behavior: 'instant' });
  } catch (error) { if (S.searchSeq === seq) { S.busy = null; S.busyMode = null; failed(error.message); } }
}
function gate(request) {
  S.home = false; S.opts = false;
  S.searchExpandedManual = false;
  S.pending = { fresh: false, ...request, country: S.country };
  return launch();
}
/* web only */
/* An update that fails gives back the results it started from: they are still true, only older. */
let kept = null;
/* end web only */
async function launch() {
  S.home = false; S.opts = false;
/* web only */
  kept = S.pending.fresh && S.result && !S.job ? { result: S.result, resultMode: S.resultMode, jobId: S.jobId, tab: S.tab, stratLevel: S.stratLevel } : null;
/* end web only */
  const seq = ++S.searchSeq;
  S.overlay = null; S.pages = null; S.result = null; S.resultMode = null; S.notice = null;
  S.searchExpandedManual = false;
  _resetViewFilters();
  S.aiSeq++;
  try {
    S.job = await api('/api/jobs', { method: 'POST', body: { ...S.pending, level: S.pending.mode === 'compare' ? 'data' : S.level, deep: S.deep, frames: S.frames } });
  } catch (error) {
    if (S.searchSeq !== seq) return;
    return failed();
  }
  if (S.searchSeq !== seq) return;
  render();
  while (S.job && S.job.status === 'running' && S.searchSeq === seq) {
    await sleep(700);
    if (S.searchSeq !== seq || !S.job) break;
    try { S.job = await api(`/api/jobs/${S.job.id}`); } catch { break; }
    if (S.searchSeq !== seq) break;
    updateProgress();
  }
  if (S.searchSeq !== seq) return;
  const job = S.job; S.job = null;
  if (!job || job.status !== 'done') return failed(job && job.error);
  const found = job.result.sides
    ? Boolean(job.result.comparison) && job.result.sides.some((side) => (side.ads || []).length)
    : Boolean((job.result.ads || []).length);
  if (!found) {
    const blocked = job.result.sides
      ? job.result.sides.some((side) => side.outcome === 'blocked')
      : job.result.outcome === 'blocked';
    if (blocked) return note('error.blocked');
    const wasAll = Boolean(job.params && job.params.active_status === 'all');
    if (job.result.outside_area && hasT('now.away')) return note('now.away', { n: num(job.result.outside_area) });
    if (wasAll) return note('error.no_results.all', { country: region(S.country) });
    S.notice = {
      key: 'error.no_results.active',
      vars: { country: region(S.country) },
      err: false,
      canRetryAll: true,
      retryParams: { ...job.params, active_status: 'all' },
    };
    render();
    window.scrollTo({ top: 0, behavior: 'instant' });
    return;
  }
/* web only */
  kept = null;
/* end web only */
  S.result = job.result; S.result._live = true; S.resultMode = job.params.mode; S.jobId = job.id;
  S.tab = job.params.level === 'data' || job.result.sides ? 'overview' : 'strategy';        // the level chosen is what opens
  S.stratLevel = (job.params.level === 'plan') ? 'plan' : 'analysis';
  if (IS_MCP_APP) render(); else await land(seq);
  if (S.searchSeq !== seq) return;
  window.scrollTo({ top: 0, behavior: 'instant' });
}
function setTab(tab) {
  if (!STUDIO_TABS.includes(tab) || !hasModeResult()) return;
  S.tab = tab; S.stratNeedProject = false;
  if (isSearchCollapsed()) renderSearch();         // the level in the header is the one on screen
  renderResults();
}
function stepAd(delta) {
  if (!S.overlay || S.overlay.type !== 'ad' || !S.result) return;
  const list = S.result.sides ? S.result.sides.flatMap((side) => side.ads) : filteredAds(S.result);
  if (!list.length) return;
  const idx = list.findIndex((item) => item.library_id === S.overlay.id);
  const nextIdx = idx < 0 ? 0 : (idx + delta + list.length) % list.length;
  S.overlay = { type: 'ad', id: list[nextIdx].library_id };
  renderOverlay();
}
async function runVideoInspect(adId) {
  if (!adId || (S.videoInspect[adId] && S.videoInspect[adId].loading)) return;
  S.videoInspect[adId] = { loading: true, data: null, err: false };
  renderOverlay();
  try {
    const data = await api('/api/video/inspect', { method: 'POST', body: { ad_id: adId } });
    S.videoInspect[adId] = { loading: false, data, err: false };
  } catch {
    S.videoInspect[adId] = { loading: false, data: null, err: true };
  }
  renderOverlay();
}
async function runAi() {
  const r = S.result;
  if (!r || !S.jobId) return;
  const level = S.stratLevel === 'plan' ? 'plan' : 'analysis';
  if (level === 'plan' && !(await tpKeep())) return;
  const seq = ++S.aiSeq;
  S.aiFor = level; S.stratNeedProject = false; S.aiElapsed = 0; S.aiCopied = false;
  const t0 = performance.now();
  const token = newToken();
  const adsCount = (r.request && r.request.deep) || S.deep;
  const useFrames = Boolean(r.request && r.request.frames);
  try {
    S.aiJob = await api('/api/ai/run', {
      method: 'POST',
      headers: { 'X-Run-Token': token },
      body: { token, job_id: S.jobId, level, ads: adsCount, frames: useFrames, lang: S.lang },
    });
  } catch (error) {
    if (S.aiSeq !== seq) return;
    if (error.data && error.data.error === 'project_required') { S.stratNeedProject = true; renderResults(); return; }
    S.aiJob = { status: 'error', error: (error.data && error.data.error) || 'command_failed', detail: error.message };
    renderResults();
    return;
  }
  if (S.aiSeq !== seq) return;
  renderResults();
  while (S.aiJob && S.aiJob.status === 'running' && S.aiSeq === seq) {
    await sleep(700);
    if (S.aiSeq !== seq || !S.aiJob) break;
    try { S.aiJob = await api(`/api/ai/jobs/${S.aiJob.id}`); } catch { break; }
    if (S.aiSeq !== seq) break;
    if (S.aiJob && S.aiJob.status === 'running') {
      S.aiElapsed = Math.round((performance.now() - t0) / 1000);
      const el = $('#ai-elapsed');
      if (el) el.textContent = `${S.aiElapsed} s`;
    }
  }
  if (S.aiSeq === seq && S.tab === 'strategy') renderResults();
}
async function sendMcpAi() {
  const r = S.result;
  if (!r || !mcpApp) return;
  const level = S.stratLevel === 'plan' ? 'plan' : 'analysis';
  if (level === 'plan' && !(await tpKeep())) return;
  S.stratNeedProject = false;
  const safeQuery = String(r.query || '').replace(/[\r\n]+/g, ' ').trim().slice(0, 120);
  const target = r.mode === 'company' && r.page && r.page.page_id
    ? `page_id ${r.page.page_id}` : `query "${safeQuery}"`;
  const skill = level === 'plan' ? 'competitor-plan' : 'competitor-analysis';
  const prompt = S.lang === 'it'
    ? `Usa ad-library-insights (${skill}, livello ${level === 'plan' ? 3 : 2}) su ${target} in ${r.country}, analizzando ${S.deep} concetti e verifica il report finale con check_report.`
    : `Use ad-library-insights (${skill}, level ${level === 'plan' ? 3 : 2}) on ${target} in ${r.country}, reading ${S.deep} concepts and verify the final draft with check_report.`;
  try {
    await mcpApp.sendMessage({ role: 'user', content: [{ type: 'text', text: prompt }] });
    S.mcpSent = true;
  } catch { S.mcpSent = false; }
  renderResults();
}
function jumpToCompany(name) {
  if (!name) return;
  S.mode = 'company'; S.company = name; S.searchExpandedManual = false;
  submit();
}
async function reopenHistory(key) {
  const row = (S.history || []).find((item) => item.key === key);
  if (!row) return;
  S.home = false; S.mode = row.mode === 'keyword' ? 'keyword' : 'company';
  S.country = row.country || S.country;
  if (S.mode === 'keyword') S.query = row.query || row.label || '';
  else S.company = row.label || '';
  if (!IS_MCP_APP) {
    try {
      const saved = await api(`/api/history/latest?key=${encodeURIComponent(key)}`);
      if (saved && saved.available && saved.result) {
        _resetViewFilters();
        S.pages = null; S.cmp = null; S.notice = null;
        S.result = saved.result; S.resultMode = saved.result.mode; S.jobId = saved.job_id || null;
        S.tab = 'overview'; S.searchExpandedManual = false; render(); return;
      }
    } catch { /* fall back to fresh search */ }
  }
  if (S.mode === 'company' && row.page_id) gate({ mode: 'company', page_id: row.page_id });
  else submit();
}
async function runDurata(fresh = false) {
  const r = S.result;
  if (!r || r.mode !== 'company' || !(r.page && r.page.page_id) || S.durataBusy) return;
  const seq = ++S.durataCancelSeq;
  const t0 = performance.now();
  S.durataBusy = true; S.durataError = false; S.durataElapsed = 0; renderResults();
  try {
    let job = await api('/api/durata', {
      method: 'POST',
      body: { page_id: r.page.page_id, country: r.country, window_days: S.durataWindow, fresh },
    });
    while (job && job.status === 'running' && S.durataCancelSeq === seq) {
      await sleep(700);
      if (S.durataCancelSeq !== seq) break;
      job = await api(`/api/jobs/${job.id}`);
      if (job && job.status === 'running') {
        S.durataElapsed = Math.round((performance.now() - t0) / 1000);
        const el = $('#durata-elapsed');
        if (el) el.textContent = t('dur.elapsed', { sec: S.durataElapsed });
      }
    }
    if (S.durataCancelSeq !== seq) return;
    if (!job || job.status !== 'done' || !job.result || !job.result.durata) throw new Error('durata_failed');
    if (S.result === r) {
      S.result.durata = job.result.durata;
      const hadValidRitmo = Boolean(r.ritmo && r.ritmo.available);
      if (job.result.ritmo && (!hadValidRitmo || job.result.ritmo.available)) {
        S.result.ritmo = job.result.ritmo;
      }
    }
  } catch {
    if (S.result === r && S.durataCancelSeq === seq) S.durataError = true;
  } finally {
    if (S.durataCancelSeq === seq) {
      S.durataBusy = false;
      renderResults();
    }
  }
}
async function makeBrief(options = {}) {
  const r = S.result;
  if (!r) return;
  if (S.stratLevel === 'plan' && !(S.overlay && S.overlay.type === 'brief') && !(await tpKeep())) return;
  const req = r.request || { level: S.stratLevel, deep: S.deep, frames: S.frames };
  const lvl = S.stratLevel === 'plan' ? 'plan' : 'analysis';
  const before = (S.overlay && S.overlay.type === 'brief' && S.overlay.made) || { ads: req.deep || S.deep, frames: Boolean(req.frames) };
  const ads = options.ads ?? before.ads, frames = options.frames ?? before.frames;
  try {
    const made = await api('/api/brief', { method: 'POST', body: { job_id: S.jobId, level: lvl, ads, frames, lang: S.lang } });
    S.overlay = { type: 'brief', made }; renderOverlay();
  } catch (error) {
    if (error.data && error.data.error === 'project_required') { S.stratNeedProject = true; renderResults(); }
  }
}

const ACTIONS = {
  /* The start page, with the result kept for the way back. */
  home() {
    if (S.job || S.busy) return;
    if (S.mode !== 'company' && S.mode !== 'keyword') S.mode = 'company';
    S.home = true; S.pages = null; S.notice = null; render(); loadSaved(); window.scrollTo({ top: 0, behavior: 'instant' }); focusAsk();
  },
  opts() { S.opts = true; S.pick = false; renderSearch(); renderWall(); $('.opts header button').focus(); },
  'opts-close'() { S.opts = false; renderSearch(); renderWall(); ($('.ask-level') || $('#search input')).focus(); },
  'choose-back'() { S.pages = null; S.cmp = null; render(); focusAsk(); },
  'level-menu'() { openMenu('level'); },
/* web only */
  'country-menu'() { openMenu('country'); },
  'country-pick'(value) { setCountry(value); S.pick = false; renderSearch(); appear('.ask-country'); $('.ask-country').focus(); },
/* end web only */
  'deep-menu'() { openMenu('deep'); },
  'deep-pick'(value) { S.pick = false; ACTIONS.deep(value); $('.ask-depth').focus(); },
  'level-pick'(value) {
    S.level = value; S.pick = false;
    store.set(LEVELS_STATE, JSON.stringify({ level: S.level, open: S.levelOpen }));
    renderSearch(); appear('.ask-get'); if ($('.ask-level')) $('.ask-level').focus(); refreshEstimate();
  },
  'level-help'(value) { S.pick = false; renderSearch(); S.overlay = { type: 'tutorial', tab: 1, level: value }; renderOverlay(); $('#g-levels').scrollIntoView({ block: 'start' }); },
  still() { S.still = !S.still; Motion.pause(S.still); renderSearch(); },
  'home-back'() { S.home = false; render(); },
  mode(value) {
    S.home = S.home && (value === 'company' || value === 'keyword'); S.mode = value; S.pages = null; S.cmp = null; S.notice = null;
    S.durataCancelSeq++; S.durataBusy = false; S.durataError = false;
    S.searchExpandedManual = false; S.pick = false;
    render(); appear('#search .home h1');
    if (value === 'news') loadHistory(); else focusAsk();
  },
/* web only */
  'o-again'() { const q = S.result && S.result.request; if (q) { S.pending = { ...q, fresh: true }; launch(); } },
/* end web only */
  'news-open': openNews, 'news-refresh': refreshSubject,
  rtab: setTab,
  'ads-view'(value) { S.adsView = value === 'cards' ? 'cards' : 'table'; renderResults(); },
  'strat-level'(value) { S.stratLevel = value === 'plan' ? 'plan' : 'analysis'; S.stratNeedProject = false; renderSearch(); renderResults(); },
  'search-expand'() { S.searchExpandedManual = true; renderSearch(); renderWall(); const inp = $('#search input[type="text"]'); if (inp) inp.focus(); },
  'search-fresh'() {
    const r = S.result;
    if (!r) return;
    if (r.mode === 'company' && r.page && r.page.page_id) gate({ mode: 'company', page_id: r.page.page_id, fresh: true });
    else if (r.mode === 'keyword' && r.query) gate({ mode: 'keyword', query: r.query, fresh: true });
  },
  'conn-open'() {
    if (S.mode !== 'company' && S.mode !== 'keyword') { S.mode = 'company'; renderTop(); }
    if (!onStage()) S.searchExpandedManual = true;
    S.wayOpen = true; S.opts = true;
    render();
    const way = $('#way');
    if (way && way.scrollIntoView) way.scrollIntoView({ behavior: 'smooth', block: 'start' });
  },
  'quick-reopen': reopenHistory,
  'jump-company': jumpToCompany,
  'ad-step'(value) { stepAd(Number(value || 1)); },
  'video-inspect': runVideoInspect,
  'ai-run': runAi,
  'mcp-send-ai': sendMcpAi,
  async 'copy-ai-report'() {
    if (S.aiJob && S.aiJob.markdown && await copyText(S.aiJob.markdown)) {
      S.aiCopied = true;
      renderResults();
    }
  },
  sort(value) { S.sort = value; renderResults(); },
  theme(value) {
    if (value === S.theme) return;
    const root = document.documentElement, change = () => { S.theme = value; store.set('theme', value); renderTop(); renderWall(); };
/* web only */
    if (document.startViewTransition && !CALM.matches) {
      const b = $('#theme').getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, far = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
      root.classList.add('daybreak');
      const move = document.startViewTransition(change);
      move.ready.then(() => root.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] }, { duration: 640, easing: TRAVEL, pseudoElement: '::view-transition-new(root)' })).catch(() => {});
      move.finished.catch(() => {}).then(() => root.classList.remove('daybreak'));
      return;
    }
/* end web only */
    root.classList.add('theme-transition');
    clearTimeout(themeTimer);
    themeTimer = setTimeout(() => root.classList.remove('theme-transition'), 520);
    change();
  },
  'durata-window'(value) { S.durataWindow = Number(value); S.durataError = false; renderResults(); },
  'durata-run'() { runDurata(false); },
  'durata-cancel'() { S.durataCancelSeq++; S.durataBusy = false; renderResults(); },
  'aud-group'(value) { S.aud = { group: Number(value), more: S.aud && S.aud.more }; renderAudience(`[data-action="aud-group"][data-value="${value}"]`);
    if (window.innerWidth <= 640) $('.aud-match').scrollIntoView({ block: 'start' }); },
  'aud-more'(value) { S.aud.more = value; renderAudience(); },
  'aud-view'(value) { S.aud.view = value; renderAudience(`[data-action="aud-view"][data-value="${value}"]`); },
  'aud-who'(value) { S.aud.who = value; renderAudience(`[data-action="aud-who"][data-value="${value}"]`); },
  'seismo-week'(value) { S.seismoWeek = Number(value); renderResults(); },
  'ritmo-refresh'() {
    const r = S.result;
    if (r && r.mode === 'company' && r.page && r.page.page_id) {
      gate({ mode: 'company', page_id: r.page.page_id, fresh: true });
    }
  },
  lang(value) { S.lang = value; store.set('lang', value); render(); $('#lang [aria-pressed=true]').focus(); },
  level(value) { S.level = value; renderSearch(); refreshEstimate(); },
  /* Opening a row chooses its level; the open row is the chosen one. A row opened again closes. */
  'lv-toggle'(value) {
    if ((S.job || S.busy) && S.level !== value) return;
    const changed = S.level !== value;
    S.levelOpen = changed ? true : !S.levelOpen;
    S.level = value;
    store.set(LEVELS_STATE, JSON.stringify({ level: S.level, open: S.levelOpen }));
    renderSearch();
    if (changed) refreshEstimate();
  },
  'link-open'() { S.overlay = { type: 'link-confirm', overwrite: false }; renderOverlay(); },
  'link-overwrite-open'() { S.overlay = { type: 'link-confirm', overwrite: true }; renderOverlay(); },
  'link-go'() { if (!S.overlay) return; const overwrite = Boolean(S.overlay.overwrite); S.overlay = null; renderOverlay(); runConnect(overwrite); },
  helper(value) { S.link.copied = ''; S.link.error = null; S.overlay = { type: 'helper', id: value }; renderOverlay(); $('.helper .foot .btn:last-child').focus(); },
  'helper-go'(value) { runConnect(false, value); },
  async 'helper-copy'(value) { const text = $(value === 'say' ? '.helper .way-label + .cmdline .command' : '.helper .command').textContent; S.link.copied = (await copyText(text)) ? value : ''; renderOverlay(); },
  'link-test': testLink,
  async 'link-copy'() { S.link.copy = (await copyText(exampleSentence())) ? 'ok' : 'failed'; renderWay(); },
  'way-run'() {
    if (hasModeResult() && S.jobId && S.mode !== 'compare') {
      S.wayHint = false; S.searchExpandedManual = false; S.tab = 'strategy'; render(); runAi(); return;
    }
    S.wayHint = true; renderWay();
  },
  'way-copy'() {
    const r = S.result;
    if (hasModeResult() && S.jobId && S.mode !== 'compare' && r.request && r.request.level !== 'data') { S.link.hint = false; renderWay(); return makeBrief(); }
    S.link.hint = true; renderWay();
  },
  tutorial() { S.overlay = { type: 'tutorial', tab: 1 }; renderOverlay(); $('.g-bar button').focus({ preventScroll: true }); },
  'kpi-open'() { S.overlay = { type: 'tutorial', tab: 2 }; renderOverlay(); },
  'tut-tab'(value) { if (S.overlay && S.overlay.type === 'tutorial') { S.overlay.tab = Number(value); renderOverlay(); $(`.g-bar [data-value="${value}"]`).focus(); } },
  'guide-go'(value) { $(`#g-${value}`).scrollIntoView({ behavior: CALM.matches ? 'auto' : 'smooth', block: 'start' }); },
  'guide-level'(value) { S.overlay.level = value; $('#g-level').innerHTML = guideLevel(value); appear('.g-level'); $(`.g-pick [data-value="${value}"]`).focus({ preventScroll: true }); },
  'guide-join'() { $('#g-join').classList.toggle('on'); },
  'guide-use'(value) {
    S.overlay = null; S.level = value;
    store.set(LEVELS_STATE, JSON.stringify({ level: S.level, open: S.levelOpen }));
    if (S.job || S.busy) { renderOverlay(); return; }
    ACTIONS.home(); refreshEstimate();
  },
  tfilter(value) { S.filter = value; renderResults(); },
  'export-csv'() { if (S.result && (S.result.ads || []).length) exportCsv(S.result); },
  async 'copy-cmp-brief'() {
    if (S.result && S.result.comparison) {
      await copyText(buildCompareBrief(S.result));
      S.cmpCopied = true;
      renderResults();
    }
  },
  deep(value) { S.deep = Number(value); renderSearch(); renderOverlay(); refreshEstimate(); },
  submit, guide() { S.overlay = { type: 'guide' }; renderOverlay(); },
  project() { S.pick = false; S.overlay = { type: 'test' }; renderOverlay(); },
  'df-find': dfFind, 'df-run'() { dfRun(false); }, 'df-fresh'() { dfRun(true); }, 'df-choose'() { DF().choose = true; renderResults(); $('.df-choose input').focus(); }, 'df-promises': dfPromises,
  'df-idea'(value) {
    const at = S.ideas.findIndex((x) => x.key === value), report = DF().report;
    const row = [...report.rows, ...((report.promises && report.promises.rows) || [])].find((x) => x.key === value);
    if (at >= 0) S.ideas.splice(at, 1); else S.ideas.push({ key: value, status: row.status, name: report.subject });
    renderResults();
    const again = document.activeElement === document.body && $(`[data-action="df-idea"][data-value="${value}"]`);
    if (again) again.focus({ preventScroll: true });
  },
/* web only */
  async 'tp-drop'(id) { const p = TP(); if (p.drop) { try { await api(`/api/tests/${id}`, { method: 'DELETE' }); } catch { /* it stays in the list */ } p.drop = p.open = null; await tpBook(); tpPreview(); tpFocus('.tp-book [data-action="tp-open"]'); } else { p.drop = id; tpDraw(); tpFocus('[data-action="tp-drop"]'); } },
/* end web only */
  async 'tp-restart'(id) { TP().top = !TP().seen.plan?.worth; try { await api('/api/tests/restart', { method: 'POST', body: { card: TP().card, id } }); TP().note = id ? '' : 'tp.restarted'; } catch { /* nothing changes */ } await tpBook(); await tpPreview(); tpFocus(id ? `#tp-${id} [data-action="tp-open"]` : '#tp-done'); }, 'tp-save': tpSave, 'tp-open': tpOpen, 'tp-read'(value) { tpRead(value); }, 'tp-picked'(id) { const p = TP(), n = p.book.tests.find((x) => x.id === id).ads; p.file.forEach((row, i) => { row.planned = $(`[data-tp-file="${i}"]`).checked; }); const on = p.file.filter((row) => row.planned); if (on.length && on.length <= n) { p.rows = on; tpRead(id, '', p.column); } else { p.error = ['tp.err.pick', { n }]; tpDraw(); tpFocus('[data-action="tp-picked"]'); } }, 'tp-more'() { TP().rows.push({}); tpDraw(); }, brief() { makeBrief(); },
  'brief-ads'(value) { makeBrief({ ads: Number(value) }); },
  'choose-page'(value) {
    const match = S.pages && (S.pages.pages || []).find((p) => p.page_id === value);
    gate({ mode: 'company', page_id: value, page_name: (match && match.name) || S.company.trim() });
  },
  'retry-all'() {
    const base = (S.notice && S.notice.retryParams) || (S.result && S.result.request);
    if (!base) return;
    S.pending = { ...base, active_status: 'all' };
    launch();
  },
  'retry-active'() {
    const base = S.result && S.result.request;
    if (!base) return;
    S.pending = { ...base, active_status: 'active' };
    launch();
  },
  'cmp-pick'(value, el) {
    if (!S.cmp || !S.cmp.sides || !S.cmp.sides[Number(el.dataset.side)]) return;
    S.cmp.sides[Number(el.dataset.side)].picked = value;
    if (S.cmp.sides.every((side) => side.picked)) launchCompare(); else { renderSearch(); renderWall(); appear('#search .home'); }
  },
  'open-ad'(value) { S.overlay = { type: 'ad', id: value }; renderOverlay(); },
  close() { S.overlay = null; renderOverlay(); },
  async 'copy-brief'() {
    const made = S.overlay && S.overlay.made;
    if (!made) return;
    if (await copyText(made.text)) briefStatus(t('brief.copied'));
    else briefStatus(t('brief.copy.failed', { folder: made.folder_name }), true);
  },
  async 'copy-command'() {
    const made = S.overlay && S.overlay.made;
    if (!made) return;
    if (await copyText(t(`brief.command.${made.level}`, { folder: made.folder }))) briefStatus(t('brief.copied.command'));
    else briefStatus(t('brief.copy.failed.command'), true);
  },
  async 'open-frames'() {
    const made = S.overlay && S.overlay.made;
    if (!made) return;
    try {
      await api('/api/frames/open', { method: 'POST', body: { key: made.frames_key } });
      briefStatus(t('brief.frames.opened'));
    } catch { briefStatus(t('brief.frames.failed'), true); }
  },
};
let _helpAnchor = null;
function positionHelpPop(wrap, btn) {
  const pop = wrap.querySelector('.help-pop');
  if (!pop || !btn) return;
  pop.style.position = 'fixed';
  pop.style.right = 'auto';
  pop.style.zIndex = '60';
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  pop.style.width = `${Math.min(350, vw - 24)}px`;
  const rect = pop.getBoundingClientRect();
  const w = Math.min(rect.width || pop.offsetWidth || 300, vw - 24);
  const h = Math.min(rect.height || pop.offsetHeight || 160, vh - 24);
  const b = btn.getBoundingClientRect();
  _helpAnchor = { btn, left: b.left, top: b.top, at: performance.now() };
  const topbar = $('.topbar');
  const topMin = (topbar && getComputedStyle(topbar).position === 'sticky')
    ? Math.max(12, Math.round(topbar.getBoundingClientRect().bottom) + 8)
    : 12;
  const preferRight = pop.classList.contains('right');
  const rawLeft = preferRight ? b.right - w : b.left;
  const left = Math.max(12, Math.min(rawLeft, vw - w - 12));
  pop.style.width = `${w}px`;
  pop.style.left = `${left}px`;
  let top = b.bottom + 8;
  if (top + h > vh - 12) {
    const aboveTop = b.top - h - 8;
    if (aboveTop >= topMin) top = aboveTop;
    else top = Math.max(topMin, Math.min(top, vh - h - 12));
  } else {
    top = Math.max(topMin, top);
  }
  pop.style.top = `${top}px`;
}
function closeHelp() {
  _helpAnchor = null;
  document.querySelectorAll('.help-wrap.open').forEach((wrap) => {
    wrap.classList.remove('open');
    const btn = wrap.querySelector('.help-btn');
    if (btn) btn.setAttribute('aria-expanded', 'false');
    const pop = wrap.querySelector('.help-pop');
    if (pop) {
      pop.style.position = '';
      pop.style.left = '';
      pop.style.top = '';
      pop.style.right = '';
      pop.style.width = '';
      pop.style.zIndex = '';
    }
  });
  if (document.activeElement && document.activeElement.closest('.help-wrap')) document.activeElement.blur();
}
document.addEventListener('click', (event) => {
  if (IS_MCP_APP && mcpApp) {
    const extLink = event.target.closest('a[href^="http://"], a[href^="https://"]');
    if (extLink) {
      event.preventDefault();
      if (mcpApp.openLink) mcpApp.openLink({ url: extLink.href }).catch(() => {});
      return;
    }
  }
  const helpBtn = event.target.closest('[data-action="help-toggle"]');
  if (helpBtn) {
    event.preventDefault();
    event.stopPropagation();
    const wrap = helpBtn.closest('.help-wrap');
    const willOpen = wrap && !wrap.classList.contains('open');
    closeHelp();
    if (wrap && willOpen) {
      wrap.classList.add('open');
      helpBtn.setAttribute('aria-expanded', 'true');
      positionHelpPop(wrap, helpBtn);
    } else {
      helpBtn.blur();
    }
    return;
  }
  if (event.target.closest('.help-pop')) return;
  if (!event.target.closest('.help-wrap')) closeHelp();
  if (S.pick && !event.target.closest('.pick-wrap')) { S.pick = false; renderSearch(); }
  const el = event.target.closest('[data-action]');
  if (!el || el.disabled) return;
  if (el.tagName === 'A' && el.getAttribute('href').startsWith('#')) event.preventDefault();
  const action = ACTIONS[el.dataset.action];
  if (action) action(el.dataset.value, el);
});
window.addEventListener('resize', closeHelp);
window.addEventListener('scroll', (event) => {
  if (!_helpAnchor) return;
  const b = _helpAnchor.btn.getBoundingClientRect();
  const moved = Math.abs(b.top - _helpAnchor.top) > 3 || Math.abs(b.left - _helpAnchor.left) > 3;
  if (!moved && event.isTrusted && performance.now() - _helpAnchor.at < 250) return;
  closeHelp();
}, true);
document.addEventListener('input', (event) => {
  const el = event.target;
/* web only */
  if (el.id === 'place-find') return filterPlaces(el.value);
/* end web only */
  if (el.dataset.bind) {
    S[el.dataset.bind] = el.value;
    if (el.closest('.home') && document.body.dataset.scene === 'dots') { wallLight(); if (!IS_MCP_APP) Motion.kick(); }
    if (el.dataset.bind === 'tableQuery' && S.result) {
      const tbody = $('#ads-tbody');
      if (tbody) tbody.innerHTML = tableRowsHtml(S.result);
      const grid = $('#ads-grid');
      if (grid) { grid.innerHTML = cardsGridHtml(S.result); hydrateMcpImages(); }
    }
  }
  if ('audAge' in el.dataset) { S.aud.age = AUD_AGES[Number(el.value)]; renderAudience('[data-aud-age]'); }
  if (el.dataset.tp && el.dataset.tp !== 'market') tpInput(el);
  if (el.dataset.tpIdea) { const p = TP(), i = el.dataset.tpIdea; p.names[i] = { ...p.names[i], [el.dataset.part]: el.value }; }
  if (el.dataset.tpRow) TP().rows[el.dataset.tpRow][el.dataset.part] = el.value;
});
document.addEventListener('toggle', (event) => { if (event.target.matches && event.target.matches('details.way')) S.wayOpen = event.target.open; }, true);
document.addEventListener('change', (event) => {
  const el = event.target;
  if (el.dataset.change === 'frames') { S.frames = el.checked; refreshEstimate(); }
  if (el.dataset.change === 'brief-frames') makeBrief({ frames: el.checked });
  if (el.dataset.bind === 'country') setCountry(el.value);
  if (el.dataset.tp === 'market') tpInput(el);
  if (el.dataset.tpKind) { TP().card.kind = el.dataset.tpKind; TP().seen = { ok: false }; TP().last = null; tpDraw(); tpPreview(); const box = $(`[data-tp-kind="${el.dataset.tpKind}"]`); if (box) box.focus(); }
  if (el.dataset.tpCsv && el.files[0]) el.files[0].text().then((text) => tpRead(el.dataset.tpCsv, text));
  if (el.dataset.dfPick) {
    const d = DF(), id = el.dataset.dfPick;
    d.picks = el.checked ? [...d.picks, { page_id: id, name: el.dataset.name }] : d.picks.filter((p) => String(p.page_id) !== id);
    renderResults(); const box = $(`[data-df-pick="${id}"]`); if (box) box.focus();
  }
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    if ($('.help-wrap.open')) { closeHelp(); return; }
    if (S.overlay) { ACTIONS.close(); return; }
    if (S.pick) { const from = { deep: '.ask-depth', level: '.ask-level', country: '.ask-country' }[S.pick]; S.pick = false; renderSearch(); $(from).focus(); return; }
    if (S.opts && $('.opts')) { ACTIONS['opts-close'](); return; }
  }
  if (event.key === 'Enter' && event.target.id === 'df-name') { event.preventDefault(); dfFind(); return; }
  if (event.key === 'Enter' && event.target.dataset && ['query', 'company', 'companyB'].includes(event.target.dataset.bind) && !S.job && !S.busy) { submit(); return; }
/* web only */
  if (event.target.id === 'place-find' && event.key === 'Enter') { event.preventDefault(); const only = $('.place-list button:not([hidden])'); if (only && event.target.value.trim()) ACTIONS['country-pick'](only.dataset.value); return; }
/* end web only */
  const inMenu = S.pick && event.target.closest && event.target.closest('.lmenu');
  if (inMenu && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
    event.preventDefault();
    const items = [...inMenu.querySelectorAll('#place-find, [data-action="country-pick"], [role="menuitemradio"], .pick-more')].filter((el) => el.offsetParent), row = event.target.closest('.pick-row'), at = items.indexOf(row ? row.firstElementChild : event.target);
    items[(at + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus(); return;
  }
  const editing = event.target && event.target.matches && event.target.matches('input, textarea, select, [contenteditable]');
  if (editing || event.ctrlKey || event.metaKey || event.altKey) return;
  if (S.overlay && S.overlay.type === 'ad') {
    if (event.key === 'ArrowRight') { event.preventDefault(); stepAd(1); }
    else if (event.key === 'ArrowLeft') { event.preventDefault(); stepAd(-1); }
    return;
  }
  if (!S.overlay && !S.home && hasModeResult() && (S.mode === 'company' || S.mode === 'keyword')) {
/* web only */
    if ($('#questions')) { if (Number(event.key) >= 1 && Number(event.key) <= Questions.many) { event.preventDefault(); Questions.jump(Number(event.key) - 1); } else if (event.key === '/') { event.preventDefault(); ACTIONS['search-expand'](); } return; }
/* end web only */
    const idx = STUDIO_TABS.indexOf(S.tab);
    if (event.key === 'ArrowRight') { event.preventDefault(); setTab(STUDIO_TABS[(idx + 1) % STUDIO_TABS.length]); return; }
    if (event.key === 'ArrowLeft') { event.preventDefault(); setTab(STUDIO_TABS[(idx - 1 + STUDIO_TABS.length) % STUDIO_TABS.length]); return; }
    if (/^[1-7]$/.test(event.key)) { event.preventDefault(); setTab(STUDIO_TABS[Number(event.key) - 1]); return; }
    if (event.key === '/') { event.preventDefault(); ACTIONS['search-expand'](); }
  }
});

function _applyHostCtx(ctx) {
  if (!ctx || !window.McpExtApps) return;
  if (ctx.theme === 'dark' || ctx.theme === 'light') {
    S.theme = ctx.theme;
    window.McpExtApps.applyDocumentTheme(ctx.theme);
  }
  if (ctx.styles && ctx.styles.variables) window.McpExtApps.applyHostStyleVariables(ctx.styles.variables);
  renderTop();
}

(async function start() {
  if (IS_MCP_APP) {
    try {
      mcpApp = new window.McpExtApps.App({ name: 'Ad Library Insights', version: '0.7.0' }, {});
      mcpApp.onhostcontextchanged = _applyHostCtx;
      mcpApp.ontoolinput = ({ arguments: args }) => {
        if (args && (args.name || args.page_id || args.query)) {
          const targetMode = (args.query && !args.page_id && !args.name) ? 'keyword' : 'company';
          S.mode = targetMode; S.busy = 'tool'; S.busyMode = targetMode;
          S.result = null; S.resultMode = null; S.searchExpandedManual = false;
          render();
        }
      };
      mcpApp.ontoolresult = (res) => hydrateFromMcpPayload(_unwrapMcp(res));
      await mcpApp.connect();
      _applyHostCtx(mcpApp.getHostContext());
    } catch { /* graceful standalone fallback */ }
    try {
      const state = await api('/api/state');
      S.project = state.project;
      if (Array.isArray(state.deep_choices)) S.deepChoices = state.deep_choices;
      if (Array.isArray(state.subjects)) S.history = state.subjects;
    } catch { /* ignore */ }
    render(); loadWall(); focusAsk();
    hydrateMcpImages();
    return;
  }
  if (!Object.keys(T.it || {}).length) {
    T = await (await fetch('/static/strings.json', { cache: 'no-store' })).json();
  }
  try {
    const state = await api('/api/state');
    S.project = state.project; S.deepChoices = state.deep_choices;
  } catch { /* the page still works without the saved card */ }
  try {
    const hist = await api('/api/history');
    S.history = hist.subjects || [];
  } catch { S.history = []; }
  render(); loadWall(); focusAsk();
  refreshEstimate();
  loadLink();
})();
