/* The first screen of a company's report: is it pushing now?
   Every dot is one ad on the day it started, Meta above the months and Google below. The two are
   never added up: Meta is one Facebook page, Google is a whole site. Web app only: the page
   embedded in an assistant is built without this file. */
'use strict';

const Now = (() => {
  const FLY = 1500, SPREAD = 900, RISE = 900;            // milliseconds: flight of a dot, wait of the last one, Google
  let V = null;                                          // the view on screen, or null
  let seen = '';                                         // the report whose dots have already arrived
  const google = {};                                     // answers of Google by report

  const chance = (i) => { const v = Math.sin(i * 127.1 + 31.7) * 43758.5453; return v - Math.floor(v); };
  const ease = (u) => (u < .5 ? 4 * u * u * u : 1 - Math.pow(2 - 2 * u, 3) / 2);
  const at = (iso) => Date.UTC(+iso.slice(0, 4), iso.slice(5, 7) - 1, +iso.slice(8, 10));
  const DAY = 864e5;
  const keyOf = (r) => `${r.country}:${r.page && r.page.page_id}:${r.fetched_at}`;

  /* ---------- words ---------- */
  function date(iso, r) {
    const far = iso.slice(0, 4) !== r.spinta.as_of.slice(0, 4);
    return new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'long', ...(far ? { year: 'numeric' } : {}), timeZone: 'UTC' }).format(at(iso));
  }
  const whole = (n) => num(Math.round(n));
  const place = (r) => t(r.country === 'EU' ? 'now.in.eu' : r.country === 'ALL' ? 'now.in.all' : 'now.in', { country: region(r.country) });
  function answer(r) {
    const p = r.spinta, active = t(p.at_least ? 'now.active.floor' : p.active === 1 ? 'now.active.one' : 'now.active', { n: num(p.active) });
    if (p.state === 'stopped') return t('now.stopped', { date: date(p.last_end || p.last_start, r) });
    if (p.state === 'none') return t('now.none');
    if (p.state === 'unknown') return t('now.unknown');
    if (p.state === 'on_air') return t('now.on_air', { active, date: date(p.last_start, r) });
    return t(`now.${p.state}`, { n: num(p.recent), usual: p.usual < 1 ? t('now.under1') : whole(p.usual) });
  }
  function detail(r) {
    const p = r.spinta, out = [];
    if (['pushing', 'slowing', 'steady'].includes(p.state)) out.push(t(p.active === 1 ? 'now.also.one' : 'now.also', { n: num(p.active) }));
    if (p.peak) out.push(t('now.peak', { n: num(p.peak.ads), of: num(p.peak.of), from: date(p.peak.from, r), to: date(p.peak.to, r) }));
    else if (p.complete && p.year && p.state !== 'none') out.push(t(p.year === 1 ? 'now.year.one' : 'now.year', { n: num(p.year) }));
    if (!p.complete) out.push(p.loaded_share == null ? t('now.part.none') : t('now.part', { share: pct(p.loaded_share) }));
    if (r.outside_area) out.push(t(r.outside_area === 1 ? 'now.outside.one' : r.outside_active ? 'now.outside.on' : 'now.outside', { n: num(r.outside_area), on: num(r.outside_active) }));
    return out.join(' ');
  }
  function googleSays(r) {
    const g = google[keyOf(r)];
    if (!g || g.state === 'reading') return g && g.domain ? t('now.g.reading') : '';
    const a = g.answer;
    if (!a) return t('now.g.failed');
    const where = a.country === 'ALL' ? t('now.g.everywhere') : t('now.in', { country: region(a.country) });
    if (a.outcome === 'empty') return t('now.g.empty', { where });
    if (a.outcome !== 'ok') return a.problem && a.problem.retry_at ? t('now.g.blocked', { time: clock(a.problem.retry_at) }) : t('now.g.failed');
    const st = a.status, many = a.total.exact ? count(a.total.max, 'n.ads') : t('now.g.range', { min: num(a.total.min), max: num(a.total.max) });
    const state = st.state === 'running' ? t('now.g.running') : st.state === 'stopped' ? t('now.g.stopped', { date: date(st.last_shown, r) }) : '';
    const line = t(a.list.complete ? 'now.g.all' : 'now.g.last', { many, where, read: num(a.list.read) });
    return `${state} ${line.charAt(0).toUpperCase()}${line.slice(1)}`.trim();
  }

  /* ---------- the page ---------- */
  function html(r) {
    const page = r.page || {}, p = r.spinta, g = google[keyOf(r)] || {};
    const about = [page.category, page.followers != null && t('now.followers', { n: num(page.followers) }), region(r.country)].filter(Boolean).join(' · ');
    return `<section class="now" id="now" aria-labelledby="now-a">
      <header class="now-top">${avatar(page.logo, page.name, true)}<div class="now-who"><strong>${esc(page.name || r.query)}</strong><small>${esc(about)}</small></div>
        <p class="now-read"><span>${esc(t('now.read', { time: clock(r.fetched_at) }))}</span><button type="button" class="linklike" data-action="search-fresh">${esc(t('now.again'))}</button><button type="button" class="linklike" data-action="search-expand">${esc(t('now.other'))}</button></p></header>
      <p class="now-q">${esc(t('now.q'))}</p>
      <h1 id="now-a">${esc(answer(r)).replace('. ', '.<br>')}</h1>
      <p class="now-sub">${esc(detail(r))}</p>
      <div class="now-stage" id="now-stage">
        <p class="now-src up"><b>${esc(t('now.meta'))}</b> <span>${esc(t('now.meta.x', { where: place(r) }))}${esc(before(r))}</span></p>
        <canvas aria-hidden="true"></canvas>
        <div class="now-months" role="group" aria-label="${esc(t('now.months'))}"></div>
        <div class="now-src down" id="now-google">${googleHtml(r, g)}</div>
        <div class="now-tip" id="now-tip" hidden></div>
      </div>
      <div class="now-picks" id="now-picks" aria-live="polite"></div>
      <details class="now-how"><summary>${esc(t('now.how'))}</summary><p>${esc(t('now.how.meta'))}</p><p>${esc(t('now.how.pace'))}</p><p>${esc(t('now.how.google'))}</p></details>
    </section>`;
  }
  function googleHtml(r, g) {
    if (!g.domain || g.edit) {
      return `<form class="now-site" data-now-site><label for="now-site">${esc(t(g.edit ? 'now.g.which' : 'now.g.ask'))}</label><span><input id="now-site" name="site" value="${esc(g.domain || '')}" placeholder="${esc(t('now.g.hint'))}" autocomplete="off" spellcheck="false"><button class="btn quiet small">${esc(t('now.g.go'))}</button></span>${g.wrong ? `<small role="alert">${esc(t('now.g.wrong'))}</small>` : ''}</form>`;
    }
    return `<p><b>${esc(t('now.google'))}</b> <span>${esc(t('now.google.x', { site: g.domain }))}</span> <button type="button" class="linklike" data-now-edit>${esc(t('now.g.change'))}</button></p><p class="now-g" aria-live="polite">${esc(googleSays(r))}</p>`;
  }

  /* ---------- where each dot goes ---------- */
  function events(r) {
    const rows = [];
    (r.ads || []).forEach((ad, idea) => {
      const runs = ad.runs && ad.runs.length ? ad.runs : [[ad.library_id, ad.ad_started || ad.started, ad.ended, ad.status === 'active']];
      runs.forEach(([id, start, end, on]) => { if (start) rows.push({ id, start, end, on, idea, ad }); });
    });
    return rows;
  }
  // ads still running from more than a year ago have no place on the axis: they are said in words
  function before(r) {
    const { from } = span(r), n = events(r).filter((e) => at(e.start) < from).length;
    return n ? ` ${t(n === 1 ? 'now.before.one' : 'now.before', { n: num(n) })}` : '';
  }
  const googleRows = (r) => { const a = (google[keyOf(r)] || {}).answer; return a && a.outcome === 'ok' ? a.ads.filter((x) => x.first_shown).map((x) => ({ id: x.id, start: x.first_shown, end: x.last_shown, on: (at(a.status.as_of) - at(x.last_shown)) / DAY <= a.status.delay_days, g: x })) : []; };
  function span(r) {
    const end = r.spinta.as_of, y = +end.slice(0, 4), m = end.slice(5, 7) - 1;
    return { from: Date.UTC(y - 1, m, 1), to: Date.UTC(y, m + 1, 1), today: at(end) };
  }
  /* Google keeps its half of the drawing only when it has something to put there. */
  function measure() {
    const { from, today } = V;
    // the weeks are counted back from today, so that the last one ends with it
    V.bins = [V.meta, V.google].map((rows) => { const got = {}; rows.forEach((e) => { const time = at(e.start); e.out = time < from || time > today; if (!e.out) (got[Math.floor((today - time) / DAY / 7)] ||= []).push(e); }); return got; });
    const [up, down] = V.bins.map((got) => Math.max(1, ...Object.values(got).map((list) => list.length)));
    const g = google[keyOf(V.r)] || {}, wanted = V.google.length || g.state === 'reading' || (!g.state && V.r.site);
    V.head = $('.now-src.up', V.el).offsetHeight + 12; V.foot = $('#now-google').offsetHeight + 14;
    V.axis = Math.round(wanted ? V.head + (V.h - V.head - V.foot - V.band) * (V.google.length ? Math.min(.76, Math.max(.45, up / (up + down))) : .64) : V.h - V.foot - V.band);
    const box = $('.now-months', V.el); box.style.top = `${V.axis}px`; box.style.height = `${V.band}px`;
  }
  /* One bin a week. The same size for both sources, the largest that lets the fullest week fit. */
  function layout() {
    const { w, h, axis, band, from, to, today } = V, scale = (time) => (time - from) / (to - from) * w;
    const bin = scale(from + 7 * DAY), bins = V.bins, across0 = (d) => Math.max(1, Math.floor(bin / (d * 1.16)));
    const room = [axis - V.head - 30, Math.max(0, h - axis - band - V.foot)];
    let size = Math.min(16, bin * .8);
    const fits = (d) => bins.every((got, i) => Object.values(got).every((list) => Math.ceil(list.length / across0(d)) * d * 1.16 <= room[i]));
    while (size > 1.6 && !fits(size)) size *= .94;
    const step = size * 1.16, across = across0(size);
    bins.forEach((got, side) => Object.entries(got).forEach(([week, list]) => {
      list.sort((a, b) => (b.on - a.on) || (a.start < b.start ? -1 : a.start > b.start ? 1 : 0));
      const wide = Math.min(across, list.length);
      list.forEach((e, i) => {
        const row = Math.floor(i / across), col = i % across;
        e.x = Math.min(w - size / 2, Math.max(size / 2, scale(today + DAY - (+week + .5) * 7 * DAY) + (col - (wide - 1) / 2) * step));
        e.y = side ? axis + band + step * (row + .5) + 6 : axis - step * (row + .5) - 6;
      });
    }));
    V.size = size; V.nowX = scale(today); V.peak = null;
    const p = V.r.spinta.peak;
    if (p) {
      const top = V.meta.filter((e) => { e.top = !e.out && e.start >= p.from && e.start <= p.to; return e.top; });
      if (top.length) V.peak = { x: (Math.min(...top.map((e) => e.x)) + Math.max(...top.map((e) => e.x))) / 2, y: Math.min(...top.map((e) => e.y)) - size / 2 - 12, text: t('now.peak.mark', { n: num(p.ads), days: days((at(p.to) - at(p.from)) / DAY + 1) }) };
    }
    V.dots = [...V.meta, ...V.google].filter((e) => !e.out);
  }

  /* ---------- drawing ---------- */
  function draw(clockNow) {
    if (!V) return;
    const { d, w, h, dpr, size, look, hover, over } = V;
    d.setTransform(dpr, 0, 0, dpr, 0, over * dpr); d.clearRect(0, -over, w, h + over);
    d.strokeStyle = look.line; d.lineWidth = 1; d.beginPath();
    [V.axis + .5, V.axis + V.band - .5].forEach((y) => { d.moveTo(0, y); d.lineTo(w, y); });
    V.marks.forEach((x) => { d.moveTo(x + .5, V.axis); d.lineTo(x + .5, V.axis + 6); });
    d.stroke();
    d.strokeStyle = look.line; d.beginPath(); d.moveTo(V.nowX + .5, V.axis - 46); d.lineTo(V.nowX + .5, V.axis); d.stroke();
    d.fillStyle = look.muted; d.font = `13px ${look.font}`; d.textAlign = V.nowX > w - 40 ? 'right' : 'center'; d.fillText(t('now.today'), V.nowX > w - 40 ? w : V.nowX, V.axis - 53);
    if (V.peak) { d.textAlign = V.peak.x > w - 120 ? 'right' : V.peak.x < 120 ? 'left' : 'center'; d.globalAlpha = V.shown; d.fillStyle = look.text; d.font = `600 14px ${look.font}`; d.fillText(V.peak.text, Math.min(w, Math.max(0, V.peak.x)), V.peak.y); d.globalAlpha = 1; }
    let moving = false;
    V.dots.forEach((e) => {
      const u = Math.min(1, Math.max(0, (clockNow - e.t0) / e.long)), k = ease(u);
      if (u < 1) moving = true;
      const x = e.fx + (e.x - e.fx) * k, y = e.fy + (e.y - e.fy) * k - Math.sin(Math.PI * u) * e.arc, s = e.fs + (size - e.fs) * k;
      const same = !hover || hover === e || (!e.g && !hover.g && hover.idea === e.idea);
      const picked = !V.chosen || e.g || e.start.slice(0, 7) === V.month;
      d.globalAlpha = (same ? 1 : .16) * (picked || hover ? 1 : .3) * (e.g ? k : 1);
      d.fillStyle = e.on ? look.accent : e.top ? look.strong : look.soft;
      if (e.g) d.fillRect(x - s * .44, y - s * .44, s * .88, s * .88);
      else { d.beginPath(); d.arc(x, y, s / 2, 0, 7); d.fill(); }
      if (hover === e) { d.globalAlpha = 1; d.strokeStyle = look.text; d.lineWidth = 2; d.beginPath(); d.arc(x, y, s / 2 + 3, 0, 7); d.stroke(); }
    });
    d.globalAlpha = 1;
    return moving;
  }
  function run() {
    cancelAnimationFrame(V.frame);
    // the dots first, then the words about them
    const mine = V, step = (stamp) => { if (V !== mine) return; const flying = draw(stamp); if (!flying && !V.settled) { V.settled = stamp; if (CALM.matches) V.shown = 1; } if (V.shown < 1 && V.settled) V.shown = Math.min(1, (stamp - V.settled) / 350); if (flying || V.shown < 1) V.frame = requestAnimationFrame(step); else draw(stamp); };
    V.frame = requestAnimationFrame(step);
  }
  const paint = () => { if (V && V.settled) draw(Infinity); };
  /* The dots of the opening gather here: from a wave as wide as the page to the day of each ad. */
  function depart(list, still, rise) {
    const { w, h, axis, over } = V, start = performance.now() + 60;
    list.forEach((e, i) => {
      const d = chance(i + 5);
      e.fx = rise ? e.x : chance(i * 3 + 1) * w; e.fy = rise ? h + 30 : -over + (over + axis) * (.04 + .9 * d); e.fs = rise ? V.size : 3 + 4 * chance(i + 8);
      e.arc = rise ? 0 : 26 * chance(i + 2); e.long = still ? 1 : rise ? RISE : FLY; e.t0 = still ? -9 : start + (e.x / w) * (rise ? 500 : SPREAD);
    });
  }

  /* ---------- months and pictures ---------- */
  function months() {
    const box = $('.now-months', V.el), { from, to, w } = V, list = [];
    for (let at0 = new Date(from); +at0 < to; at0 = new Date(Date.UTC(at0.getUTCFullYear(), at0.getUTCMonth() + 1, 1))) list.push(at0);
    V.marks = list.slice(1).map((m) => (m - from) / (to - from) * w);
    const short = w < 720;
    box.innerHTML = list.map((m) => {
      const iso = m.toISOString().slice(0, 7), n = V.meta.filter((e) => !e.out && e.start.slice(0, 7) === iso).length, name = new Intl.DateTimeFormat(S.lang, { month: 'long', timeZone: 'UTC' }).format(m);
      const label = short ? name.slice(0, 1).toUpperCase() : new Intl.DateTimeFormat(S.lang, { month: 'short', timeZone: 'UTC' }).format(m);
      return `<button type="button" data-now-month="${iso}" ${n ? '' : 'disabled'} aria-pressed="${V.month === iso}" aria-label="${esc(t(n === 1 ? 'now.month.one' : 'now.month', { month: name, n: num(n) }))}">${esc(label)}${m.getUTCMonth() || short ? '' : `<i>${m.getUTCFullYear()}</i>`}</button>`;
    }).join('');
  }
  /* The month whose pictures open the page: the latest one, or the fullest one for a page that has stopped. */
  function opening(shown) {
    if (!shown.length) return null;
    const last = shown[shown.length - 1].slice(0, 7);
    if (V.r.spinta.state !== 'stopped') return last;
    const n = {}; shown.forEach((d) => { n[d.slice(0, 7)] = (n[d.slice(0, 7)] || 0) + 1; });
    return Object.keys(n).reduce((a, b) => (n[b] >= n[a] ? b : a));
  }
  function picks() {
    const box = $('#now-picks'); if (!box || !V) return;
    if (!V.month) { box.innerHTML = ''; return; }
    const ideas = new Map();
    V.meta.forEach((e) => { if (!e.out && e.start.slice(0, 7) === V.month) ideas.set(e.ad, (ideas.get(e.ad) || 0) + 1); });
    const rows = [...ideas].sort((a, b) => Boolean(b[0].thumbnail) - Boolean(a[0].thumbnail) || b[1] - a[1]), total = [...ideas.values()].reduce((a, b) => a + b, 0);
    const name = new Intl.DateTimeFormat(S.lang, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(at(`${V.month}-01`));
    box.innerHTML = `<h2>${esc(t(total === 1 ? 'now.picks.one' : 'now.picks', { month: name, n: num(total), ideas: count(rows.length, 'now.ideas') }))}</h2>
      <div class="now-row">${rows.slice(0, 6).map(([ad, n]) => `<button type="button" class="now-pick" data-action="open-ad" data-value="${esc(ad.library_id)}">
        ${ad.thumbnail ? mediaImg(ad.thumbnail, 'now-pic', '', true) : `<span class="now-pic none">${esc(firstLine(ad).slice(0, 90) || t('t.notext'))}</span>`}
        <strong>${esc(firstLine(ad) || t('t.notext'))}</strong><small>${esc(`${t(n === 1 ? 'now.n.one' : 'now.n', { n: num(n) })} · ${ad.status === 'active' ? t('now.live', { days: days(ad.days_running) }) : t('now.ran', { days: days(ad.days_running) })}`)}</small></button>`).join('')}</div>
      ${rows.length > 6 ? `<p><button type="button" class="linklike" data-now-all>${esc(t('now.all', { n: num(rows.length) }))}</button></p>` : ''}`;
  }

  /* ---------- pointing at a dot ---------- */
  function find(event) {
    const b = V.el.getBoundingClientRect(), x = event.clientX - b.left, y = event.clientY - b.top;
    let best = null, near = Math.max(12, V.size) ** 2;
    V.dots.forEach((e) => { const far = (e.x - x) ** 2 + (e.y - y) ** 2; if (far < near) { near = far; best = e; } });
    return best;
  }
  function tip(e) {
    const box = $('#now-tip'); if (!box) return;
    if (!e) { box.hidden = true; return; }
    const r = V.r, long = Math.max(1, Math.round((at(e.end || r.spinta.as_of) - at(e.start)) / DAY)), same = e.g ? 0 : V.meta.filter((x) => x.idea === e.idea).length;
    const when = e.g ? t(e.on ? 'now.tip.g.on' : 'now.tip.g', { start: date(e.start, r), end: date(e.end, r), days: days(e.g.days_shown) })
      : e.on || !e.end ? t('now.tip.on', { start: date(e.start, r), days: days(long) }) : t('now.tip', { start: date(e.start, r), end: date(e.end, r), days: days(long) });
    const words = e.g ? (e.g.text && e.g.text.headlines && e.g.text.headlines[0]) || t(`now.format.${e.g.format}`) : firstLine(e.ad) || t('t.notext');
    box.innerHTML = `${e.ad && e.ad.thumbnail ? mediaImg(e.ad.thumbnail, 'now-tip-pic') : ''}<span><strong>${esc(words)}</strong><small>${esc(when)}${same > 1 ? `<br>${esc(t('now.tip.same', { n: num(same) }))}` : ''}</small></span>`;
    box.hidden = false;
    const wide = box.offsetWidth, tall = box.offsetHeight, above = e.y - tall - V.size - 10;
    box.style.left = `${Math.max(0, Math.min(V.w - wide, e.x - wide / 2))}px`;
    box.style.top = `${above > -40 ? above : e.y + V.size + 10}px`;
  }
  function point(e) { if (!V || V.hover === e) return; V.hover = e; V.el.style.cursor = e ? 'pointer' : ''; tip(e); paint(); }

  /* ---------- Google ---------- */
  async function askGoogle(r, domain, fresh) {
    const key = keyOf(r), reach = ((r.signals || {}).reach || {}).top_countries || [];
    // Google has no list for Europe: the country where most of the people were reached, or every country
    const country = !['EU', 'ALL'].includes(r.country) ? r.country : reach[0] && reach[0].share >= .5 ? reach[0].country : 'ALL';
    google[key] = { domain, state: 'reading' }; refreshGoogle(r);
    try { google[key] = { domain, state: 'done', answer: await api('/api/google', { method: 'POST', body: { domain, country, fresh } }) }; }
    catch { google[key] = { domain, state: 'done', edit: true, wrong: true }; }
    refreshGoogle(r);
    if (!V || keyOf(V.r) !== key) return;
    V.google = googleRows(r);
    // the dots of Meta that already landed slide to their new place; the others are on their way there
    const time = performance.now(), size = V.size, were = V.meta.map((e) => [e.x, e.y]);
    measure(); layout();
    V.meta.forEach((e, i) => { if (!e.out && e.t0 + e.long < time) { [e.fx, e.fy] = were[i]; e.fs = size; e.arc = 0; e.t0 = time; e.long = CALM.matches ? 1 : 500; } });
    depart(V.google.filter((e) => !e.out), CALM.matches, true);
    V.settled = 0; run();
  }
  function refreshGoogle(r) {
    const box = $('#now-google');
    if (box && V && V.r === r) box.innerHTML = googleHtml(r, google[keyOf(r)] || {});
  }

  /* ---------- life ---------- */
  function mount(r) {
    const el = $('#now-stage'); if (!el) { stop(); return; }
    stop();
    const w = el.clientWidth, h = el.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1), canvas = $('canvas', el);
    if (!w || !h) return;
    const now = $('#now'), over = Math.round(el.getBoundingClientRect().top - now.getBoundingClientRect().top);
    canvas.width = w * dpr; canvas.height = (h + over) * dpr; canvas.style.top = `${-over}px`; canvas.style.height = `${h + over}px`;
    const tone = (name) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim(), key = keyOf(r), arrived = seen === key;
    V = { r, el, canvas, d: canvas.getContext('2d'), w, h, dpr, over, band: 34, shown: 0, ...span(r), lang: S.lang, theme: S.theme, meta: events(r), google: googleRows(r), marks: [], hover: null, settled: 0, chosen: arrived && mount.chosen,
      look: { accent: tone('accent'), soft: tone('now-dot'), strong: tone('now-peak'), line: tone('line'), text: tone('text'), muted: tone('muted'), font: getComputedStyle(document.body).fontFamily } };
    measure(); layout();
    const shown = V.meta.filter((e) => !e.out).map((e) => e.start).sort(); V.month = arrived ? mount.month : opening(shown); mount.month = V.month;
    months(); picks();
    const still = CALM.matches || arrived; seen = key; mount.chosen = V.chosen;
    depart(V.meta.filter((e) => !e.out), still, false); depart(V.google.filter((e) => !e.out), still, true);
    run();
    el.onpointermove = (event) => { if (V && V.settled && event.pointerType !== 'touch') point(find(event)); };
    el.onpointerleave = () => point(null);
    el.onclick = (event) => { if (!V || event.target.closest('button, a, form')) return; const e = find(event); if (!e) return point(null); if (V.hover !== e) return point(e); if (e.g) window.open(e.g.url, '_blank', 'noopener'); else { point(null); ACTIONS['open-ad'](e.ad.library_id); } };
    if (!google[key] && r.site) askGoogle(r, r.site);
  }
  function stop() { if (V) cancelAnimationFrame(V.frame); V = null; }

  document.addEventListener('click', (event) => {
    if (!V) return;
    const month = event.target.closest('[data-now-month]'), key = keyOf(V.r);
    if (month) { V.month = mount.month = month.dataset.nowMonth; V.chosen = mount.chosen = true; $('.now-months').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b === month)); picks(); paint(); }
    else if (event.target.closest('[data-now-edit]')) { google[key] = { ...google[key], edit: true }; refreshGoogle(V.r); $('#now-site').focus(); }
    else if (event.target.closest('[data-now-all]')) { setTab('ads'); const tabs = $('.studio-tabs'); if (tabs) tabs.scrollIntoView({ behavior: CALM.matches ? 'auto' : 'smooth' }); }
  });
  document.addEventListener('submit', (event) => {
    const form = event.target.closest('[data-now-site]'); if (!form || !V) return;
    event.preventDefault(); const site = form.site.value.trim(); if (site) askGoogle(V.r, site);
  });
  let turn; window.addEventListener('resize', () => { clearTimeout(turn); turn = setTimeout(() => { if (V && $('#now-stage')) mount(V.r); }, 160); });

  return { html, mount, stop, shows: (r) => Boolean(V && V.r === r && V.lang === S.lang && V.theme === S.theme), can: (r) => Boolean(r && r.mode === 'company' && r.spinta && r.fetched_at) };
})();
