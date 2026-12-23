/* The first screen of a company's report: is it pushing now?
   Every circle is one ad on Meta in the week it started, above the months; every square one ad on
   Google, below them. The two are never added up: Meta is one Facebook page, Google is a whole site.
   Web app only: the page embedded in an assistant is built without this file. */
'use strict';

const Now = (() => {
  const FLY = 1500, SPREAD = 900, RISE = 900, SLIDE = 600;     // milliseconds: flight, wait of the last one, Google, a new layout
  let V = null;                                          // the view on screen, or null
  let seen = '';                                         // the report whose dots have already arrived
  let opener = null;                                     // the picture that opened a card: the keyboard goes back to it
  let tiles = [];                                        // where the pictures of the loading were: the dots leave from there
  const NARROW = matchMedia('(max-width: 955px)'), PHONE = matchMedia('(max-width: 720px)');       // no room for names beside the drawing; the drawing before the words
  const google = {}, sites = {};                         // answers of Google by report; the site typed by hand for a page, kept when it is updated

  const chance = (i) => { const v = Math.sin(i * 127.1 + 31.7) * 43758.5453; return v - Math.floor(v); };
  const ease = (u) => (u < .5 ? 4 * u * u * u : 1 - Math.pow(2 - 2 * u, 3) / 2);
  const at = (iso) => Date.UTC(+iso.slice(0, 4), iso.slice(5, 7) - 1, +iso.slice(8, 10));
  const DAY = 864e5;
  const keyOf = (r) => `${r.country}:${r.page && r.page.page_id}:${r.fetched_at}`;

  /* ---------- the two halves ---------- */
  /* Every question says Meta first and Google second, each beside its own mark: a circle and a square, as in the drawings. */
  const mark = (source) => `<b class="src"><i class="${source === 'google' ? 'sq' : 'dot'}"></i>${source === 'google' ? 'Google' : 'Meta'}</b>`;
  const say = (source, words, attr = '', soft = false) => `<span class="say${soft ? ' soft' : ''}">${mark(source)}<span ${attr}>${words}</span></span>`;
  /* The two answers of a question, with what each was read on under it. */
  const duo = (id, meta, google_, under = '', underGoogle = '') => `<div class="duo"><h2 class="q-a" id="${id}">${meta}${google_}</h2><p class="duo-m">${under}</p>${underGoogle}</div>`;
  const fig = (source, words) => `<h3 class="fig">${mark(source)}<span>${esc(words)}</span></h3>`;

  /* ---------- words ---------- */
  function date(iso, r) {
    const far = iso.slice(0, 4) !== r.spinta.as_of.slice(0, 4);
    return new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'long', ...(far ? { year: 'numeric' } : {}), timeZone: 'UTC' }).format(at(iso));
  }
  const place = (r) => t(r.country === 'EU' ? 'now.in.eu' : r.country === 'ALL' ? 'now.in.all' : 'now.in', { country: region(r.country) });
  const activeAds = (p) => t(p.at_least ? (p.active === 1 ? 'now.active.floor.one' : 'now.active.floor') : p.active === 1 ? 'now.active.one' : 'now.active', { n: num(p.active) });
  // above the usual but falling, or below it but rising: the answer says so
  const turned = (p) => p.previous != null && (p.state === 'above' ? p.recent < p.previous : p.state === 'below' && p.recent > p.previous);
  function answer(r) {
    const p = r.spinta, away = r.outside_active && r.area_known !== false;        // on air elsewhere: the title says so
    if (p.state === 'stopped') return t(`now.stopped${away ? '.area' : ''}${p.last_end && p.complete ? '' : '.undated'}`, { where: place(r), date: p.last_end && date(p.last_end, r) });       // a day is told only when the whole list was read
    if (p.state === 'none') return t('now.none');
    if (p.state === 'unknown') return t(p.reason === 'area' ? 'now.unknown.area' : 'now.unknown');
    if (p.state === 'on_air') return t(`now.on_air${!p.last_start ? '.undated' : p.active === 1 && !p.at_least ? '.one' : ''}`, { active: activeAds(p), where: away ? ` ${place(r)}` : '', date: p.last_start && date(p.last_start, r) });
    const usual = Math.round(p.usual);
    return t(`now.${p.state}${turned(p) ? '.turn' : ''}`, { before: p.previous ? num(p.previous) : t('now.nobody'), fresh: p.recent > 1 ? t('now.new', { n: num(p.recent) }) : t(`now.new.${p.recent}`), usual: usual ? num(usual) : t('now.nobody') });
  }
  /* One short line. What else there is to know goes under "how it is calculated". */
  function detail(r) {
    const p = r.spinta, out = [], compared = !['on_air', 'stopped', 'none', 'unknown'].includes(p.state);
    const usual = p.usual ? num(p.usual) : t('now.nobody');
    if (compared) out.push(t(`now.also${p.at_least ? '.floor' : ''}${p.lasted ? '.lasted' : ''}`, { n: num(p.active), days: p.lasted && days(p.lasted) }));
    if (turned(p)) out.push(t('now.usual', { usual }));
    if (compared && p.state !== 'steady') out.push(t('now.nospend'));            // more or fewer new ads is not more or less money
    if (p.state === 'stopped' && p.peak) out.push(t('now.peak', { n: num(p.peak.ads), of: num(p.peak.of), from: date(p.peak.from, r), to: date(p.peak.to, r) }));
    if (p.reason && ['on_air', 'stopped', 'unknown'].includes(p.state)) out.push(why(r));
    if (r.outside_active && r.area_known !== false) out.push(t('now.elsewhere', { n: num(r.outside_active) }));
    return out.join(' ') || (p.year ? t(p.year === 1 ? 'now.year.one' : 'now.year', { n: num(p.year) }) : '');
  }
  const why = (r) => { const p = r.spinta; return t(`now.why.${p.reason === 'partial' ? p.loaded_share == null ? 'missing' : p.state === 'stopped' ? 'partial.stopped' : 'partial' : p.reason}`, { share: pct(p.loaded_share), recent: num(p.recent), usual: p.usual ? num(p.usual) : t('now.nobody') }); };
  // the rest about Meta: the year, its extremes, the ads left out
  function more(r) {
    const p = r.spinta, out = [];
    if (p.year) out.push(t(p.year === 1 ? 'now.year.one' : 'now.year', { n: num(p.year) }));
    if (p.state === 'above') out.push(t('now.most', { n: num(p.most) }));
    else if (p.state === 'below') out.push(t(p.least ? 'now.least' : 'now.least.0', { n: num(p.least) }));
    else if (p.state === 'steady' && p.previous > 1) out.push(t('now.prior', { n: num(p.previous) }));
    if (r.outside_area) {
      if (r.area_known === false) out.push(t('now.outside.maybe', { n: num(r.outside_area) }));
      else out.push(t(r.outside_area === 1 ? 'now.outside.one' : r.outside_active === r.outside_area ? 'now.outside.all' : r.outside_active ? 'now.outside.on' : 'now.outside', { n: num(r.outside_area), on: num(r.outside_active) }));
    }
    return out.length ? [`Meta. ${out.join(' ')}`] : [];
  }
  const between = (total) => (total.exact || total.min === total.max ? num(total.max) : t('now.g.between', { min: num(total.min), max: num(total.max) }));
  /* Google's own page on the same site and country: what the app could not read, a person can. */
  const official = (r) => { const { domain, answer: a, country } = google[keyOf(r)] || {}, where_ = (a && a.country) || country || where(r); return domain || r.site ? `https://adstransparency.google.com/?region=${where_ === 'ALL' ? 'anywhere' : encodeURIComponent(where_)}&domain=${encodeURIComponent(domain || r.site)}` : 'https://adstransparency.google.com/'; };
  const visit = (r, words) => `<a href="${esc(official(r))}" target="_blank" rel="noopener">${esc(t(words))}</a>`;
  /* Why nothing was read: the app's own limit, a refusal, a silence, an answer in another shape, no site to look up. */
  function silent(r) {
    const a = (google[keyOf(r)] || {}).answer, kind = a && (a.problem || {}).kind;
    return !a ? (google[keyOf(r)] || {}).domain ? 'failed' : 'ask' : kind === 'own_limit' ? 'limit' : a.outcome === 'blocked' ? 'refused' : a.outcome === 'changed' ? 'changed' : 'failed';
  }
  /* The half of the answer that is about Google. Not read is as normal as read: one quiet line and the way to Google's page. */
  function googleHead(r) {
    const g = google[keyOf(r)] || {}, a = g.answer;
    if (g.state === 'reading') return t('now.g.h.reading');
    if (!known(r)) return t(`now.g.h.${silent(r)}`);
    const where = a.country === r.country ? '' : ` ${a.country === 'ALL' ? t('now.in.all') : t('now.in', { country: region(a.country) })}`, st = a.status || {}, one = st.running_ads === 1 ? '.one' : '';
    const active = st.running_ads ? activeAds({ active: st.running_ads, at_least: !surely(a, st.delay_days) }) : '';
    const own = st.running_ads ? ownShare(r, a) : '', there = a.country === 'ALL' || !where ? where : t('now.g.among', { where: where.trim() });      // the dates of Google hold for every country: shown there, active anywhere
    if (aged(a)) return t(`now.g.h.was${a.outcome === 'empty' ? '.empty' : st.state === 'stopped' ? '.off' : one}`, { where: st.running_ads ? there : where, active, own, date: date(readDay(a), r), last: st.last_shown && date(st.last_shown, r) });
    if (a.outcome === 'empty') return t('now.g.h.empty', { where });
    // how many are new depends on how far the list was read: when that is not the whole month, it is not said
    if (st.state === 'running') return t(`now.g.h.on${one}`, { where: there, fresh: own || freshGoogle(a, r), active });
    return st.state === 'stopped' ? t('now.g.h.off', { where, date: date(st.last_shown, r) }) : t('now.g.h.some', { where });
  }
  /* The ads that are active now may be those of a reseller: how many are by the main advertiser, when not all. */
  function ownShare(r, a) {
    const on = a.ads.filter((x) => live(r, x)), name = makers(a).main, n = on.filter((x) => x.advertiser === name).length; if (!name || n === on.length) return '';
    return t(n ? `now.g.own${surely(a, a.status.delay_days) ? '' : '.floor'}` : `now.g.own.0${on.length === 1 ? '.one' : ''}`, { n: num(n), name: name.replace(/\.$/, '') });             // it closes the sentence: "S.R.L." brings its own full stop
  }
  /* New on Google in the same four weeks as Meta. The ads not read were last shown before a certain day: when that
     day is older than the four weeks none of them can be new, and the count is exact. */
  // the half about Meta names the four weeks when it compares them: not said twice in one title
  const weeks = (r) => (['stopped', 'none', 'unknown', 'on_air'].includes(r.spinta.state) ? t('now.g.weeks') : '');
  function freshGoogle(a, r) {
    const { n, on, floor } = newOnGoogle(a), active = a.status.running_ads;
    if (floor) return '';
    if (active === 1 && n === 1 && on === 1) return '';
    return t(n > 1 ? 'now.g.fresh' : n && active < 5 ? 'now.g.fresh.1.few' : `now.g.fresh.${n}`, { n: num(n), weeks: weeks(r) });
  }
  function newOnGoogle(a) {
    const today = at(a.status.as_of), since = today - 27 * DAY, born = a.ads.filter((x) => x.first_shown && at(x.first_shown) >= since);
    return { n: born.length, on: born.filter((x) => today - at(x.last_shown) <= a.status.delay_days * DAY).length, floor: !surely(a, 27) };
  }
  /* Nothing shown in the last `days` can be missing: the whole list was read, or only its older end was not. */
  const surely = (a, days) => a.list.complete || !a.list.unreadable && a.list.more !== false && Boolean(a.total) && a.list.read < a.total.max && at(lastRead(a)) < at(a.status.as_of) - days * DAY;
  const lastRead = (a) => (a.list.complete ? null : a.ads.map((x) => x.last_shown).filter(Boolean).sort()[0]);
  const many = (n) => (n === 1 ? count(n, 'n.ads') : t('now.fate.many', { n: num(n) }));
  /* The day and the time of the reading: Google may have been read before Meta, and a list kept from days ago is not today's. */
  const readDay = (a) => (a.read_at || '').slice(0, 10), today_ = () => new Date().toDateString();
  const aged = (a) => Boolean(a.stale && a.read_at && new Date(a.read_at).toDateString() !== today_());
  function age(r, a) {
    if (!a.read_at) return '';
    const day_ = new Date(a.read_at).toDateString() !== today_(), said = { time: clock(a.read_at), date: date(readDay(a), r) };
    if (a.stale) return t(`now.g.stale${day_ ? '.day' : ''}`, said);
    return day_ || Math.abs(Date.parse(a.read_at) - Date.parse(r.fetched_at)) > 6e5 ? t(`now.g.age${day_ ? '.day' : ''}`, said) : '';
  }
  /* The ads that lead to a site are not all by the company: agencies and resellers publish them too. */
  function makers(a) {
    const by = {}; a.ads.forEach((x) => { if (x.advertiser) by[x.advertiser] = (by[x.advertiser] || 0) + 1; });
    const names = Object.keys(by).sort((x, y) => by[y] - by[x]); return { main: names[0], n: by[names[0]], others: names.length - 1 };
  }
  const known = (r) => { const a = (google[keyOf(r)] || {}).answer; return Boolean(a && answered(a)); };
  /* What was read on Google, in one line. */
  function googleSays(r) {
    const g = google[keyOf(r)] || {}, a = g.answer, site = g.domain;
    if (g.state === 'reading') return t('now.g.reading', { site });
    if (!known(r)) return paused(a || {}) ? t(`now.g.off.retry${new Date(a.problem.retry_at).toDateString() === today_() ? '' : '.day'}`, { site, time: clock(a.problem.retry_at), date: new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'long' }).format(new Date(a.problem.retry_at)) }) : t('now.g.off', { site });
    if (a.outcome === 'empty') return `${t('now.g.empty', { site, where: a.country === 'ALL' ? t('now.in.all') : t('now.in', { country: region(a.country) }) })} ${age(r, a)}`.trim();
    const by = makers(a), read = a.list.complete ? t(a.list.read === 1 ? 'now.g.all.one' : 'now.g.all', { site, n: num(a.list.read) }) : t(surely(a, a.status.delay_days) ? 'now.g.part' : 'now.g.part.maybe', { site, read: num(a.list.read), total: between(a.total), date: date(lastRead(a), r) });
    const st = a.status || {}, { n: new_, floor } = st.as_of ? newOnGoogle(a) : { floor: true }, apart = st.running_ads && !aged(a) && !floor && ownShare(r, a);           // the title names the advertiser: what is new is said here
    return [read, apart && t(`now.g.new${new_ > 1 ? '' : `.${new_}`}`, { n: num(new_) }), by.others > 0 && t(`now.g.by${by.others === 1 ? '.one' : ''}`, { n: num(by.n), of: num(a.ads.length), name: by.main, k: num(by.others) }), a.problem && !a.stale && t('now.g.cut'), age(r, a)].filter(Boolean).join(' ');
  }
  /* The rest of the list is offered only when it can be read to its end: up to the five pages the app asks for. */
  const rest = (a) => a.outcome === 'ok' && !a.list.complete && a.list.more !== false && !a.stale && !paused(a) && a.total && a.total.max <= 500;

  /* ---------- the page ---------- */
  function when(r) {
    const d = new Date(r.fetched_at), today = d.toDateString() === new Date().toDateString();
    return today ? t('now.read', { time: clock(r.fetched_at) }) : t('now.read.day', { time: clock(r.fetched_at), day: new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'long' }).format(d) });
  }
  function html(r) {
    if (!google[keyOf(r)] && r.site) google[keyOf(r)] = { domain: sites[(r.page || {}).page_id] || r.site, state: 'reading', first: true };        // asked as soon as the page is up
    const page = r.page || {}, about = [t('now.page'), page.category, page.followers != null && t('now.followers', { n: num(page.followers) }), region(r.country)].filter(Boolean).join(' · ');
    return `<section class="now${seen === keyOf(r) || CALM.matches ? '' : ' fresh'}" id="now" aria-labelledby="now-a">
      <canvas aria-hidden="true"></canvas>
      <header class="now-top">${avatar(page.logo, page.name, true)}<div class="now-who"><strong>${esc(page.name || r.query)}</strong><small>${esc(about)}</small></div>
        <p class="now-read"><span>${esc(when(r))}</span><button type="button" class="linklike" data-action="search-fresh">${esc(t('now.again'))}</button><button type="button" class="linklike" data-action="search-expand">${esc(t('now.other'))}</button></p></header>
      <p class="now-q">${esc(t('now.q'))}</p>
      <div class="duo" id="now-say"><h1 id="now-a">${say('meta', esc(answer(r)))}${say('google', headHtml(r), 'id="now-ga"', !known(r))}</h1>
        <div class="now-lines"><div class="duo-m">${mark('meta')}${esc(detail(r))}</div><div class="duo-g" id="now-google">${googleHtml(r)}</div></div></div>
      <div class="now-stage" id="now-stage">
        <p class="now-key"><span><i class="dot on"></i><i class="sq on"></i><span class="k-on">${esc(t('now.key.on'))}</span></span><span><i class="dot"></i><i class="sq"></i>${esc(t('now.key.off'))}</span><span class="blind"><i class="hatch"></i>${esc(t('now.key.blind'))}</span><span>${esc(t('now.key.when'))}<span class="sum"> ${esc(t('now.key.sum'))}</span></span></p>
        <p class="now-lab up">${mark('meta')}${labelNote(r, 'meta')}</p>
        <div class="now-months" role="group" aria-label="${esc(t('now.months'))}"></div>
        <p class="now-lab down"></p>
        <div class="now-tip" id="now-tip" hidden></div>
      </div>
      <div class="now-picks" id="now-picks" aria-live="polite"></div>
      <details class="now-how"><summary>${esc(t('now.how'))}</summary>${['meta', 'pace', 'google', 'sum'].map((k) => `<p>${esc(t(`now.how.${k}`))}</p>`).join('')}${r.country === 'EU' ? `<p>${esc(t('ask.eu'))}</p>` : ''}<div id="now-out">${before(r)}</div></details>
    </section>`;
  }
  const headHtml = (r) => esc(googleHead(r)) + (known(r) || (google[keyOf(r)] || {}).state === 'reading' ? '' : ` ${visit(r, (google[keyOf(r)] || {}).domain ? 'now.g.open' : 'now.g.open.any')}`);
  /* Beside the name of each half: how much of it is drawn, when it is not all. */
  function labelNote(r, side) {
    const a = (google[keyOf(r)] || {}).answer, notes = [];
    if (side === 'meta') { if (r.spinta.loaded_share != null && r.spinta.loaded_share < .9) notes.push(t('now.lab.part', { share: pct(r.spinta.loaded_share) })); }
    else if ((google[keyOf(r)] || {}).state === 'reading') return '';
    else if (!a || !answered(a)) notes.push(t('now.lab.none'));
    else if (a.outcome === 'empty') notes.push(t('now.lab.empty'));
    else if (!a.list.complete) notes.push(t('now.lab.g', { read: num(a.list.read) }));
    if (side !== 'meta' && a && aged(a)) notes.push(t('now.lab.at', { date: date(readDay(a), r) }));
    return notes.map((note) => `<small>${esc(note)}</small>`).join('');
  }
  // ads that started before the drawing begins: how many, and how many of them are still active
  function early(r, side) {
    const { from } = span(r), out = (side === 'meta' ? events(r) : googleRows(r)).filter((e) => at(e.start) < from);
    return { n: out.length, on: out.filter((e) => e.on).length };
  }
  /* Where the drawing is blank because the list was not read, and not because there were no ads: until when, or null. */
  function unread(r, side) {
    const g = google[keyOf(r)] || {}, a = g.answer, p = r.spinta;
    if (side === 'meta') return p.complete ? null : at(p.as_of);
    if (g.state === 'reading' || !a || !answered(a)) return null;            // nothing read: Google is not in the drawing at all
    return a.outcome === 'ok' && !a.list.complete ? at(lastRead(a) || p.as_of) : null;
  }
  // what is not in the drawing, in words
  function before(r) {
    const a = (google[keyOf(r)] || {}).answer, out = [];
    [['meta', 'Meta'], ['google', 'Google']].forEach(([side, source]) => {
      const { n, on } = early(r, side);
      if (side === 'meta') out.push(...more(r));
      if (n) out.push(t(n === 1 ? 'now.before.one' : 'now.before', { n: num(n), source }) + (on ? ` ${t('now.before.on', { on: num(on) })}` : ''));
    });
    const last = a && a.outcome === 'ok' && lastRead(a);
    if (last) out.push(t('now.g.missing', { date: date(last, r) }));
    return out.map((line) => `<p>${esc(line)}</p>`).join('');
  }
  const paused = (a) => Boolean(a.problem && a.problem.retry_at && Date.parse(a.problem.retry_at) > Date.now());
  const answered = (a) => a.outcome === 'ok' || a.outcome === 'empty';
  function googleHtml(r) {
    const g = google[keyOf(r)] || {}, a = g.answer, name = mark('google');
    if (g.domain && !g.edit) return `${name}<span class="now-g" aria-live="polite">${esc(googleSays(r))}</span> <span class="acts">${a && rest(a) ? `<button type="button" class="linklike" data-now-rest ${g.more ? 'disabled' : ''}>${esc(t(g.more ? 'now.g.busy' : 'now.g.more'))}</button>` : ''}<button type="button" class="linklike" data-now-edit>${esc(t('now.g.change'))}</button>${a && !answered(a) && !paused(a) ? `<button type="button" class="linklike" data-now-retry>${esc(t('now.g.retry'))}</button>` : ''}${known(r) ? visit(r, 'now.g.open.short') : ''}</span>`;
    return `${name}<form class="now-site" data-now-site><label for="now-site">${esc(t(g.domain ? 'now.g.which' : 'now.g.ask'))}</label><span><input id="now-site" name="site" value="${esc(g.typed || g.domain || '')}" placeholder="${esc(t('now.g.hint'))}" autocomplete="off" spellcheck="false" ${g.busy ? 'readonly' : ''}><button class="btn quiet small" ${g.busy ? 'disabled' : ''}>${esc(t(g.busy ? 'now.g.busy' : 'now.g.go'))}</button>${g.answer ? `<button type="button" class="btn quiet small" data-now-keep>${esc(t('now.g.keep'))}</button>` : ''}</span>${g.wrong ? `<small role="alert">${esc(g.wrong)}</small>` : ''}</form>`;
  }

  /* ---------- where each dot goes ---------- */
  function events(r) {
    const rows = [];
    (r.ads || []).forEach((ad, idea) => {
      const runs = ad.runs && ad.runs.length ? ad.runs : [[ad.library_id, ad.ad_started || ad.started, ad.ended, ad.status === 'active']];
      runs.forEach(([id, start, end, on]) => { if (start) rows.push({ id, start, end: on ? null : end, on, idea, ad }); });
    });
    return rows;
  }
  const googleRows = (r) => { const a = (google[keyOf(r)] || {}).answer; return a && a.outcome === 'ok' ? a.ads.filter((x) => x.first_shown).map((x) => ({ id: x.id, start: x.first_shown, end: x.last_shown, on: (at(a.status.as_of) - at(x.last_shown)) / DAY <= a.status.delay_days, g: x })) : []; };
  function span(r) {
    const end = r.spinta.as_of, y = +end.slice(0, 4), m = end.slice(5, 7) - 1;
    return { from: at(end) - 364 * DAY, to: Date.UTC(y, m + 1, 1), today: at(end) };        // the same 365 days the sentences count
  }
  const scale = (time) => V.gut + (time - V.from) / (V.to - V.from) * (V.w - V.gut);
  /* How the height is shared: in proportion to the fullest week of each half, and all to Meta when Google has nothing to draw. */
  function measure() {
    const { from, today } = V, g = google[keyOf(V.r)] || {};
    V.el.classList.toggle('lone', !V.google.length); V.el.classList.toggle('blind', Boolean(unread(V.r, 'meta') || unread(V.r, 'google')));
    $('.k-on', V.el).textContent = t(g.answer && aged(g.answer) ? 'now.key.on.was' : 'now.key.on');        // an old list says nothing about today: its day is beside the name
    V.head = $('.now-key', V.el).offsetHeight + (V.gut ? 4 : 26);              // the legend can take another line
    // the weeks are counted back from today, so that the last one ends with it
    V.bins = [V.meta, V.google].map((rows) => { const got = {}; rows.forEach((e) => { const time = at(e.start); e.out = time < from || time > today; if (!e.out) (got[Math.min(51, Math.floor((today - time) / DAY / 7))] ||= []).push(e); }); return got; });
    const [up, down] = V.bins.map((got) => Math.max(1, ...Object.values(got).map((list) => list.length)));
    const off = !known(V.r) && g.state !== 'reading' && !(!g.state && V.r.site), wide = V.google.length || g.state === 'reading' || (!g.state && V.r.site), low = V.gut || off ? 0 : 24;       // on a phone the name of Google sits under the months
    V.el.classList.toggle('off', off);
    V.low = low;
    V.axis = Math.round(wide ? V.head + (V.h - V.head - V.band - low) * (V.google.length ? Math.min(.74, Math.max(.45, up / (up + down))) : .62) : V.h - V.band - low - (off ? 2 : 46));         // no ads on Google: a strip says so; not read: Meta alone, whole
    const lab = $('.now-lab.down', V.el);
    V.blind = ['meta', 'google'].map((side) => { const until = unread(V.r, side); return until && until > from ? scale(Math.min(until, today)) : 0; });
    lab.innerHTML = `${mark('google')}${labelNote(V.r, 'google')}`;
  }
  /* One bin a week. The same size for both sources, the largest that lets the fullest week fit. */
  function layout() {
    const { w, h, axis, band, from, today, gut, bins } = V, bin = scale(from + 7 * DAY) - gut, across = (d) => Math.max(1, Math.floor(bin / (d * 1.16)));
    const room = [axis - V.head - 34, Math.max(0, h - axis - band - V.low - 8)];
    let size = Math.min(16, bin * .8);
    const fits = (d) => bins.every((got, i) => Object.values(got).every((list) => Math.ceil(list.length / across(d)) * d * 1.16 <= room[i]));
    while (size > 1.6 && !fits(size)) size *= .94;
    const step = size * 1.16;
    bins.forEach((got, side) => Object.entries(got).forEach(([week, list]) => {
      list.sort((a, b) => (b.on - a.on) || (a.start < b.start ? -1 : a.start > b.start ? 1 : 0));
      const wide = Math.min(across(size), list.length), middle = scale(today + DAY - (+week + .5) * 7 * DAY);
      list.forEach((e, i) => {
        const row = Math.floor(i / wide), col = i % wide;
        e.x = middle + (col - (wide - 1) / 2) * step;
        e.y = side ? axis + band + V.low + step * (row + .5) + 6 : axis - step * (row + .5) - 6;
      });
    }));
    // few ads, low columns: the drawing gives back the height it does not use
    const ys = (rows) => rows.filter((e) => !e.out).map((e) => e.y), spare = Math.max(0, Math.round(Math.min(axis - 60, ...ys(V.meta)) - size / 2 - 58 - V.head)), under = V.google.length ? Math.max(0, Math.round(h - Math.max(axis + band + 60, ...ys(V.google)) - size / 2 - 12)) : 0;
    if (spare + under > 24) {
      [...V.meta, ...V.google].forEach((e) => { e.y -= spare; }); V.axis -= spare; V.h -= spare + under; V.el.style.height = `${V.h}px`;
    }
    finish(size);
  }
  /* The words of the drawing: today, the busiest weeks, the day it stopped. */
  function finish(size) {
    const { w, axis, from, today } = V;
    V.size = size; V.nowX = scale(today); V.peak = null;
    const high = (from_, to_) => Math.min(axis, ...V.meta.filter((e) => !e.out && e.x >= from_ && e.x <= to_).map((e) => e.y - size / 2));
    V.nowY = Math.min(axis - 40, high(V.nowX - 40, w) - 10);
    const p = V.r.spinta.peak;
    if (p) {
      const top = V.meta.filter((e) => !e.out && e.start >= p.from && e.start <= p.to).map((e) => e.x);
      if (top.length) { const a = Math.min(...top) - size / 2, b = Math.max(...top) + size / 2; V.peak = { a, b, y: high(a, b) - 12, text: t('now.peak.mark', { n: num(p.ads), days: days((at(p.to) - at(p.from)) / DAY + 1) }) }; }
    }
    const st = ((google[keyOf(V.r)] || {}).answer || {}).status || {}, ends = [V.r.spinta.state === 'stopped' && V.r.spinta.complete && V.r.spinta.last_end, st.state === 'stopped' && st.last_shown];
    V.ends = ends.map((iso, side) => iso && at(iso) >= from && { x: scale(at(iso)), side, text: V.gut ? t('now.still', { date: date(iso, V.r) }) : t('now.still.short', { date: new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(at(iso)) }) }).filter(Boolean);
    V.dots = [...V.meta, ...V.google].filter((e) => !e.out);
  }

  /* ---------- drawing ---------- */
  function draw(stamp) {
    if (!V) return;
    const { d, w, h, dpr, size, look, hover, over, left } = V;
    const s = V.slid ? ease(Math.min(1, Math.max(0, (stamp - V.slid) / SLIDE))) : 1, axis = V.was + (V.axis - V.was) * s;       // a new layout: the months slide with the dots
    V.box.style.transform = V.labDown.style.transform = `translateY(${axis}px)`; V.labUp.style.transform = `translateY(calc(${axis}px - 100%))`;
    d.setTransform(dpr, 0, 0, dpr, left * dpr, over * dpr); d.clearRect(-left, -over, w + 2 * left, h + over);
    d.lineWidth = 1;
    V.blind.forEach((until, side) => {               // hatched: not read, which is not the same as no ads
      if (!until) return;
      const top = side ? axis + V.band + V.low + 4 : V.head + 6, tall = (side ? h - 2 : axis - 2) - top;
      if (tall < 4) return;
      d.save(); d.beginPath(); d.rect(V.gut, top, until - V.gut, tall); d.clip(); d.strokeStyle = look.muted; d.globalAlpha = V.shown * .34; d.beginPath();
      for (let x = V.gut - tall; x < until; x += 9) { d.moveTo(x, top + tall); d.lineTo(x + tall, top); }
      d.stroke(); d.restore();
    });
    d.strokeStyle = look.line; d.beginPath();
    [axis + .5, axis + V.band - .5].forEach((y) => { d.moveTo(V.gut, y); d.lineTo(w, y); });
    V.marks.forEach((x) => { d.moveTo(x + .5, axis); d.lineTo(x + .5, axis + 6); });
    d.stroke();
    let moving = s < 1;
    V.dots.forEach((e) => {
      const u = Math.min(1, Math.max(0, (stamp - e.t0) / e.long)), k = ease(u);
      if (u < 1) moving = true;
      const drift = e.free * (1 - k), x = e.fx + (e.x - e.fx) * k + drift * Math.sin(stamp / 700 + e.free * 9), y = e.fy + (e.y - e.fy) * k - Math.sin(Math.PI * u) * e.arc + drift * Math.cos(stamp / 800 + e.free * 5), z = e.fs + (size - e.fs) * k;
      const same = !hover || hover === e || (!e.g && !hover.g && hover.idea === e.idea), picked = !V.chosen || e.start.slice(0, 7) === V.month;
      d.globalAlpha = (same ? 1 : .22) * (picked || hover ? 1 : .6) * (e.y > 0 && y < 0 && PHONE.matches ? .3 : 1) * (e.g ? k : e.born ? Math.min(1, Math.max(0, (stamp - e.born) / 420)) : 1);
      d.fillStyle = e.on ? look.accent : look.soft;
      if (e.g) d.fillRect(x - z * .44, y - z * .44, z * .88, z * .88);
      else { d.beginPath(); d.arc(x, y, z / 2, 0, 7); d.fill(); }
      if (hover === e) { d.globalAlpha = 1; d.strokeStyle = look.text; d.lineWidth = 2; d.beginPath(); d.arc(x, y, z / 2 + 3, 0, 7); d.stroke(); }
    });
    // the words about the dots come when these have landed
    d.globalAlpha = V.shown; d.lineWidth = 1; d.strokeStyle = look.muted; d.fillStyle = look.muted; d.font = `13px ${look.font}`;
    if (V.shown) {
      const y = V.nowY + axis - V.axis, edge = V.nowX > w - 26;
      d.beginPath(); d.moveTo(V.nowX + .5, y); d.lineTo(V.nowX + .5, axis); d.stroke();
      d.textAlign = edge ? 'right' : 'center'; d.fillText(t('now.today'), edge ? w : V.nowX, y - 7);
      V.ends.forEach(({ x, side, text }) => {          // the answer says when it stopped: the drawing shows where that is
        const base = side ? axis + V.band : axis, sign = side ? 1 : -1, wide = d.measureText(text).width;
        const free = (from_, to_, low, high) => from_ >= V.gut && to_ <= (side ? w : V.nowX - 24) && !V.dots.some((e) => { const away = Math.abs(e.y + axis - V.axis - base); return Boolean(e.g) === Boolean(side) && e.x + size / 2 > from_ && e.x - size / 2 < to_ && away + size / 2 > low && away - size / 2 < high; });
        if (!free(x - 3, x + 3, 0, 38)) return;       // the line never crosses the dots
        // the words above it, or on the side with room; without room no line either: the title says it
        const [from_, up] = [[x - wide / 2, 41], [x + 7, 24], [x - wide - 7, 24]].find(([at_, away]) => free(at_ - 4, at_ + wide + 4, away - 6, away + 14)) || [];
        if (up) { d.beginPath(); d.moveTo(x + .5, base); d.lineTo(x + .5, base + sign * 34); d.stroke(); d.textAlign = 'left'; d.fillText(text, from_, base + sign * up + (side ? 10 : 0)); }
      });
      if (V.peak) {
        const { a, b, text } = V.peak, py = V.peak.y + axis - V.axis, wide = V.shown ? (d.font = `600 14px ${look.font}`, d.measureText(text).width) : 0;
        d.beginPath(); d.moveTo(a, py + 5); d.lineTo(a, py); d.lineTo(b, py); d.lineTo(b, py + 5); d.stroke();
        d.fillStyle = look.text; d.textAlign = 'left'; d.fillText(text, Math.min(w - wide, Math.max(0, (a + b - wide) / 2)), py - 8);
      }
    }
    d.globalAlpha = 1;
    return moving;
  }
  function run() {
    cancelAnimationFrame(V.frame);
    const mine = V;
    const step = (stamp) => {
      if (V !== mine) return;
      const flying = draw(stamp);
      if (!flying && !V.settled) V.settled = stamp;
      if (V.settled && V.shown < 1) V.shown = CALM.matches ? 1 : Math.min(1, V.shown + .06);
      if (flying || V.shown < 1) V.frame = requestAnimationFrame(step); else draw(stamp);
    };
    V.frame = requestAnimationFrame(step);
  }
  const paint = () => { if (V && V.settled) draw(performance.now() + 1e6); };       // everything has landed
  /* The dots leave from the pictures of the loading, one for each ad, and fall on their week. */
  function depart(list, still, rise) {
    const { w, h, axis, over } = V, start = performance.now() + 60;
    list.forEach((e, i) => {
      const d = chance(i + 5), tile = !rise && tiles.length ? tiles[i % tiles.length] : null;
      e.fx = rise ? e.x : tile ? tile.x + tile.w * (.15 + .7 * chance(i * 3 + 1)) : chance(i * 3 + 1) * w;
      e.fy = rise ? h + 30 : tile ? tile.y + tile.h * (.15 + .7 * d) : -over + (over + axis) * (.04 + .9 * d);
      e.fs = rise ? V.size : 3 + 4 * chance(i + 8); e.free = still || rise ? 0 : 3 + 6 * chance(i + 4);
      e.arc = rise || still ? 0 : 26 * chance(i + 2); e.long = still ? 1 : rise ? RISE : FLY; e.born = still || rise ? 0 : start + 120 * chance(i + 6);
      e.t0 = still ? -9 : start + (e.x / w) * (rise ? 500 : SPREAD);
    });
  }
  /* The search has ended: the pictures of the loading shrink to points where the dots are born. */
  function gather() {
    tiles = []; const wall = $('#wall');
    if (CALM.matches || !wall || document.body.dataset.scene !== 'wall') return;
    const all = [...wall.children]; if (!all.length) return;
    tiles = all.map((el) => el.getBoundingClientRect()).map((b) => ({ x: b.left, y: b.top, w: b.width, h: b.height })).filter((b) => b.y < innerHeight);
    const top = wall.getBoundingClientRect().top, ghost = wall.cloneNode(true);
    [...ghost.children].forEach((el, i) => el.style.setProperty('--seen', getComputedStyle(all[i]).opacity));       // as bright as it was a moment ago
    ghost.id = ''; ghost.className = 'now-ghost'; ghost.style.top = `${top}px`; ghost.setAttribute('aria-hidden', 'true');
    document.body.append(ghost); setTimeout(() => ghost.remove(), 900);
  }

  /* ---------- months and pictures ---------- */
  function months() {
    const { from, to, gut } = V, list = [], both = [...V.meta, ...V.google].filter((e) => !e.out);
    for (let m = new Date(from); +m < to; m = new Date(Date.UTC(m.getUTCFullYear(), m.getUTCMonth() + 1, 1))) list.push(m);
    const long = list.map((m, i) => ((list[i + 1] || to) - m) / DAY);              // the first month can be a few days only
    V.marks = list.slice(1).map((m) => scale(+m));
    V.box.style.left = `${gut}px`; V.box.style.height = `${V.band}px`;
    const px = list.map((m, i) => long[i] / (to - from) * DAY * (V.w - gut)), first = px.findIndex((x) => x >= 22);       // a name that does not fit is left out
    V.box.innerHTML = list.map((m, i) => {
      const iso = m.toISOString().slice(0, 7), here = both.filter((e) => e.start.slice(0, 7) === iso), g = here.filter((e) => e.g).length, n = here.length - g, until = unread(V.r, 'google'), told = !known(V.r) ? '.none' : until && +m < until ? '.part' : '';        // not read is not zero
      const say = (style) => new Intl.DateTimeFormat(S.lang, { month: style, timeZone: 'UTC' }).format(m);
      return `<button type="button" style="flex-grow:${long[i]}" data-now-month="${iso}" ${here.length ? '' : 'disabled'} aria-pressed="${V.month === iso}" aria-label="${esc(t(`now.month${told}`, { month: named(iso), n: num(n), g: num(g) }))}">${px[i] < 22 ? '' : `${esc(say('short'))}${!m.getUTCMonth() || i === first && px[i] > 34 ? `<i>${m.getUTCFullYear()}</i>` : ''}`}</button>`;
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
  /* How the ads of that month went: theirs alone, not the whole life of the idea. */
  function fate(list) {
    const on = list.filter((e) => e.on).length, n = list.length;
    if (on === n) return t(n === 1 ? 'now.fate.on.one' : 'now.fate.on', { n: num(n) });
    if (on) return t(on === 1 ? 'now.fate.some.one' : 'now.fate.some', { n: num(n), on: num(on) });
    const ran = list.filter((e) => e.end).map((e) => Math.round((at(e.end) - at(e.start)) / DAY)).sort((a, b) => a - b);
    if (!ran.length) return t(n === 1 ? 'now.fate.over.one' : 'now.fate.over', { n: num(n) });
    const a = ran[0], b = ran[ran.length - 1];
    if (!b) return `${many(n)}, ${t(n === 1 ? 'now.fate.same.one' : 'now.fate.same')}`;
    return `${many(n)}, ${t(n === 1 ? 'now.fate.ran.one' : a === b ? 'now.fate.ran' : 'now.fate.within', { days: days(b) })}`;
  }
  // "December 2025", or "from 18 to 31 December 2025" when the drawing begins inside the month
  function named(iso) {
    const day1 = at(`${iso}-01`), say = (time, style) => new Intl.DateTimeFormat(S.lang, { ...style, timeZone: 'UTC' }).format(time), full = { day: 'numeric', month: 'long', year: 'numeric' };
    return day1 >= V.from ? say(day1, { month: 'long', year: 'numeric' }) : t('now.month.from', { a: say(V.from, { day: 'numeric' }), b: say(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7), 0), full) });
  }
  function picks() {
    const box = $('#now-picks'); if (!box || !V) return;
    if (!V.month) { box.innerHTML = ''; return; }
    const ideas = new Map(), here = (e) => !e.out && e.start.slice(0, 7) === V.month;
    V.meta.filter(here).forEach((e) => ideas.set(e.ad, [...(ideas.get(e.ad) || []), e]));
    const fits = V.w < 700 ? 6 : Math.max(2, Math.min(6, Math.floor((V.w + 22) / 232))), live = (list) => list.some((e) => e.on);
    const rows = [...ideas].sort((a, b) => Boolean(b[0].thumbnail) - Boolean(a[0].thumbnail) || live(b[1]) - live(a[1]) || b[1].length - a[1].length), total = rows.reduce((sum, [, list]) => sum + list.length, 0);
    const name = named(V.month), g = V.google.filter(here);
    const meta = total ? `<h2><i class="dot"></i>${esc(t(total === 1 ? 'now.picks.one' : 'now.picks', { month: name, n: num(total), ideas: count(rows.length, 'now.ideas') }))}</h2>
      <div class="now-row">${rows.slice(0, fits).map(([ad, list]) => `<button type="button" class="now-pick" data-action="open-ad" data-value="${esc(ad.library_id)}">
        ${ad.thumbnail ? mediaImg(ad.thumbnail, 'now-pic', '', true) : `<span class="now-pic none">${esc(firstLine(ad).slice(0, 90) || t('t.notext'))}</span>`}
        <strong>${esc(firstLine(ad) || t('t.notext'))}</strong><small>${esc(fate(list))}</small></button>`).join('')}</div>
      ${rows.length > fits ? `<p><button type="button" class="linklike" data-now-all>${esc(t('now.all'))}</button></p>` : ''}` : '';
    const sites = g.length ? `<h2><i class="sq"></i>${esc(t(g.length === 1 ? 'now.picks.g.one' : 'now.picks.g', { month: name, n: num(g.length) }))}</h2>
      <div class="now-row text">${[...g].sort((a, b) => Boolean(b.g.text) - Boolean(a.g.text) || (a.end < b.end ? 1 : -1)).slice(0, fits).map((e) => `<a class="now-pick" href="${esc(e.g.url)}" target="_blank" rel="noopener"><strong>${esc(headline(e.g))}</strong>${e.g.text && e.g.text.descriptions ? `<span>${esc(e.g.text.descriptions[0] || '')}</span>` : ''}<small>${esc(ran(V.r, e.g))}</small></a>`).join('')}</div>` : '';
    box.innerHTML = meta + sites;
  }
  // a shopping ad has no headline: the product it shows says what it is
  const wrote = (x) => (x.text && ((x.text.headlines || [])[0] || ((x.text.products || [])[0] || {}).title)) || '';
  const headline = (x) => wrote(x) || t(`now.format.${x.format || 'text'}`);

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
    const r = V.r, long = Math.round((at(e.end || r.spinta.as_of) - at(e.start)) / DAY), same = e.g ? 0 : V.meta.filter((x) => x.idea === e.idea).length;
    const said = e.g ? ran(r, e.g)
      : e.on ? long < 1 ? t('now.tip.today') : t('now.tip.on', { start: date(e.start, r), days: days(long) }) : e.end ? t(long < 1 ? 'now.tip.same.day' : 'now.tip', { start: date(e.start, r), end: date(e.end, r), days: days(long) }) : t('now.tip.over', { start: date(e.start, r) });
    box.innerHTML = `${e.ad && e.ad.thumbnail ? mediaImg(e.ad.thumbnail, 'now-tip-pic') : ''}<span><strong>${esc(e.g ? headline(e.g) : firstLine(e.ad) || t('t.notext'))}</strong><small>${esc(said)}${same > 1 ? `<br>${esc(t('now.tip.same', { n: num(same) }))}` : ''}${e.g ? `<br>${esc(t('now.tip.out'))}` : ''}</small></span>`;
    box.hidden = false;
    const wide = box.offsetWidth, tall = box.offsetHeight, above = e.y - tall - V.size - 10;
    const small = PHONE.matches, over = above > V.head - 20 || V.w < wide * 2 + 80;                 // no room above: beside its column, which stays in sight
    box.style.left = `${Math.max(0, Math.min(V.w - wide, over ? e.x - wide / 2 : e.x > V.w / 2 ? e.x - wide - 34 : e.x + 34))}px`;
    box.style.top = `${small ? (e.g ? V.head - 20 : V.axis + V.band + 6) : over ? above > V.head - 20 ? above : e.y + V.size + 10 : e.g ? Math.max(V.axis + V.band + 6, Math.min(V.h - tall, e.y - tall / 2)) : Math.max(V.head - 20, Math.min(V.axis - tall - 6, e.y - tall / 2))}px`;
    const below = small ? box.getBoundingClientRect().bottom - innerHeight + 8 : 0;
    if (below > 0) box.style.top = `${parseFloat(box.style.top) - below}px`;                        // whole on the screen of a phone
  }
  function point(e) { if (!V || V.hover === e) return; V.hover = e; V.el.style.cursor = e ? 'pointer' : ''; tip(e); paint(); }

  /* ---------- Google ---------- */
  let asks = 0, again = '';                              // the page whose update was asked for: Google is read again too
  // Google has no list for Europe: the country where most of the people were reached, or every country
  function where(r) { const reach = ((r.signals || {}).reach || {}).top_countries || []; return !['EU', 'ALL'].includes(r.country) ? r.country : reach[0] && reach[0].share >= .5 ? reach[0].country : 'ALL'; }
  /* The rest of a list already read in part: what is on the page stays until it comes. */
  async function askRest(r) {
    const key = keyOf(r), old = google[key], a = old.answer; if (old.more) return;
    google[key] = { ...old, more: true }; refreshGoogle(r);
    let got = null; try { got = await api('/api/google', { method: 'POST', body: { domain: old.domain, country: a.country, all: true } }); } catch (error) { got = null; }
    if ((google[key] || {}).answer !== a) return;
    google[key] = { ...google[key], more: false, answer: got && got.outcome === 'ok' && !got.stale && got.list.read >= a.list.read ? got : { ...a, problem: { kind: 'rest', detail: '' } } };
    refreshGoogle(r); if (V && keyOf(V.r) === key) arrive(r);
  }
  async function askGoogle(r, domain, fresh = false) {
    const key = keyOf(r), old = google[key] || {}, country = where(r);
    const keeps = old.answer && answered(old.answer), base = { ...old, busy: false, first: false };
    google[key] = keeps ? { ...old, edit: true, busy: true, wrong: '', typed: domain } : { domain, country, state: 'reading' };        // a site already read stays until the new one answers
    const ticket = google[key].ticket = ++asks, late = () => (google[key] || {}).ticket !== ticket;        // cancelled, or asked again
    refreshGoogle(r);
    try {
      const got = await api('/api/google', { method: 'POST', body: { domain, country, fresh } });
      if (late()) return;
      if (answered(got) && r.page) sites[r.page.page_id] = domain;
      google[key] = answered(got) || !keeps ? { domain, country, state: 'done', answer: got }
        : { ...base, edit: true, typed: domain, wrong: `${paused(got) ? t('now.g.later', { site: domain, time: clock(got.problem.retry_at) }) : t('now.g.failed', { site: domain })} ${t('now.g.kept', { site: old.domain })}` };
    } catch (error) { if (late()) return; google[key] = { ...base, state: old.answer ? 'done' : 'asked', edit: true, wrong: t(error.status === 400 ? 'now.g.wrong' : 'now.g.offline'), typed: domain }; }
    refreshGoogle(r);
    const again = google[key].answer;
    if (paused(again || {})) setTimeout(() => { if (V && V.r === r && google[key].answer === again && !google[key].edit) askGoogle(r, domain); }, Date.parse(again.problem.retry_at) - Date.now() + 1500);        // asked again by itself
    if (!V || keyOf(V.r) !== key || google[key].wrong && old.answer) return;
    arrive(r);
  }
  /* What Google sent takes its place in the drawing. */
  function arrive(r) {
    V.h = tall(V.el);
    V.google = googleRows(r);
    // the dots that already landed slide with the months to their new place; the others are on their way there
    const time = performance.now(), size = V.size, were = V.meta.map((e) => [e.x, e.y]), axis = V.axis;
    measure(); layout(); fit(); months();
    V.meta.forEach((e, i) => { if (!e.out && e.t0 + e.long < time) { [e.fx, e.fy] = were[i]; e.fs = size; e.arc = e.free = 0; e.t0 = time; e.long = CALM.matches ? 1 : SLIDE; } });
    V.was = CALM.matches ? V.axis : axis; V.slid = time;
    depart(V.google.filter((e) => !e.out), CALM.matches, true);
    if (V.month == null) V.month = mount.month = opening(shownDays());
    V.settled = 0; V.shown = 0; months(); picks(); run();
  }
  const shownDays = () => (V.meta.some((e) => !e.out) ? V.meta : V.google).filter((e) => !e.out).map((e) => e.start).sort();
  function refreshGoogle(r) {
    const box = $('#now-google');
    if (V && V.r === r) queueMicrotask(() => document.dispatchEvent(new Event('google-read')));
    if (box && V && V.r === r) { const held = box.contains(document.activeElement), title = PHONE.matches ? $('#now-a') : $('#now-say'), before_ = title.offsetHeight;
      box.innerHTML = googleHtml(r); const next = held && $('#now-site, [data-now-edit]', box); if (next) next.focus({ preventScroll: true });          // the keyboard stays where it was
      $('#now-out').innerHTML = before(r); const head = $('#now-ga'), said = headHtml(r), fresh = head.dataset.said !== said; head.innerHTML = said; head.dataset.said = said; head.parentElement.classList.toggle('soft', !known(r));
      if (fresh && !CALM.matches) head.animate(title.offsetHeight === before_ ? [{ opacity: 0 }, { opacity: 1 }] : [{ opacity: 0 }, { opacity: 0, offset: .6 }, { opacity: 1 }], { duration: title.offsetHeight === before_ ? 300 : SLIDE + 400 }); }        // another line: once what is under it has made room
  }

  /* ---------- life ---------- */
  /* The drawing covers the whole first screen: the dots fly over it, behind the words. */
  function fit() {
    const box = $('#now'), { el, w, h, dpr, canvas } = V;
    const over = el.offsetTop, left = el.offsetLeft;               // where it rests, whatever is sliding now
    if (over === V.over && left === V.left && h === V.was_h) return;
    // what is above took or left a line: the drawing slides to its new place
    const parts = [canvas, el, ...['#now-google', '#now-picks', '.now-how'].map((x) => $(x, box))].map((x) => [x, x === canvas ? over : x.offsetTop]), tops = V.tops; V.tops = parts;
    if (tops && !CALM.matches) parts.forEach(([x, top], i) => { const moved = tops[i][1] - top; if (moved && Math.abs(moved) < 200) x.animate([{ translate: `0 ${moved}px` }, { translate: '0 0' }], { duration: SLIDE, easing: 'cubic-bezier(.65, 0, .35, 1)' }); });
    V.over = over; V.left = left; V.was_h = h;
    canvas.width = (w + 2 * left) * dpr; canvas.height = (h + over) * dpr; canvas.style.width = `${w + 2 * left}px`; canvas.style.height = `${h + over}px`;
    paint();
  }
  const lines = new ResizeObserver(() => { if (V && $('#now-stage') === V.el) fit(); });       // the answers above it can take another line
  // as tall as what is left of the screen, so that the drawing is whole at first sight
  function tall(el) {
    el.style.height = PHONE.matches ? '' : `${Math.round(Math.max(280, Math.min(660, innerHeight - ($('#now').getBoundingClientRect().top + scrollY + el.offsetTop) - 14)))}px`;
    return el.clientHeight;
  }
  function colours() {
    const tone = (name) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();
    return { accent: tone('accent'), soft: tone('now-dot'), line: tone('line'), text: tone('text'), muted: tone('muted'), font: getComputedStyle(document.body).fontFamily };
  }
  // light or dark while the page is open: the drawing takes the new colours where it is
  new MutationObserver(() => { if (V) { V.look = colours(); V.theme = S.theme; paint(); } }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  function mount(r) {
    const el = $('#now-stage'); stop(); if (!el) return;
    tall(el);
    const w = el.clientWidth, h = el.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1), box = $('#now'), canvas = $('canvas', box);
    if (!w || !h) return;
    const s = el.getBoundingClientRect();
    tiles = tiles.map((q) => ({ ...q, x: q.x - s.left, y: q.y - s.top })).filter((q) => q.y < h);
    const key = keyOf(r), arrived = seen === key;
    V = { r, el, canvas, d: canvas.getContext('2d'), w, h, dpr, gut: NARROW.matches ? 0 : 104, band: 42, shown: 0, ...span(r), lang: S.lang, theme: S.theme, meta: events(r), google: googleRows(r), marks: [],
      hover: null, settled: 0, chosen: arrived && mount.chosen, slid: 0, box: $('.now-months', el), labUp: $('.now-lab.up', el), labDown: $('.now-lab.down', el),
      look: colours() };
    fit(); lines.disconnect(); ['#now-say', 'h1', '.now-lines'].forEach((q) => lines.observe($(q, box)));
    measure(); layout(); fit(); V.was = V.axis;
    V.month = arrived ? mount.month : opening(shownDays()); mount.month = V.month;
    months(); picks();
    const still = CALM.matches || arrived; seen = key; mount.chosen = V.chosen;
    depart(V.meta.filter((e) => !e.out), still, false); depart(V.google.filter((e) => !e.out), still, true); tiles = [];
    run();
    el.onpointermove = (event) => { if (V && V.settled && event.pointerType !== 'touch') point(find(event)); };
    el.onpointerleave = () => point(null);
    el.onclick = (event) => { if (!V || event.target.closest('button, a, form')) return; const e = find(event); if (!e) return point(null); if (V.hover !== e) return point(e); if (e.g) window.open(e.g.url, '_blank', 'noopener'); else { point(null); ACTIONS['open-ad'](e.ad.library_id); } };
    if ((google[key] || {}).first) { const fresh = Boolean(again) && again === (r.page || {}).page_id; again = ''; askGoogle(r, google[key].domain, fresh); }
  }
  function stop() { if (V) cancelAnimationFrame(V.frame); V = null; }
  function keep() { const key = keyOf(V.r), { edit, wrong, typed, busy, ticket, ...g } = google[key] || {}; if (!g.answer) return; google[key] = g; refreshGoogle(V.r); $('[data-now-edit]').focus();
    if (!answered(g.answer) && (g.answer.problem || {}).retry_at && !paused(g.answer)) askGoogle(V.r, g.domain); }        // the pause ended while the site was being typed

  document.addEventListener('click', (event) => {
    if (!V) return;
    const month = event.target.closest('[data-now-month]'), key = keyOf(V.r);
    if (month) { V.month = mount.month = month.dataset.nowMonth; V.chosen = mount.chosen = true; V.box.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b === month)); picks(); paint(); }
    else if (event.target.closest('[data-now-edit]')) { google[key] = { ...google[key], edit: true }; refreshGoogle(V.r); $('#now-site').focus(); }
    else if (event.target.closest('[data-now-keep]')) keep();
    else if (event.target.closest('[data-now-rest]')) askRest(V.r);
    else if (event.target.closest('[data-now-retry]')) askGoogle(V.r, google[key].domain);
    else if (event.target.closest('.now-pick[data-action]')) opener = event.target.closest('.now-pick');
    else if (event.target.closest('[data-action=close]')) back();
    else if (event.target.closest('[data-now-all]')) { setTab('ads'); const table = $('[data-more=ads]'); if (table) table.scrollIntoView({ behavior: CALM.matches ? 'auto' : 'smooth' }); }
  });
  document.addEventListener('click', (event) => { if (V && event.target.closest('[data-action=search-fresh]')) again = (V.r.page || {}).page_id || ''; }, true);      // before the search takes the page away
  function back() { const to = opener; opener = null; setTimeout(() => { if (to && to.isConnected && !S.overlay) to.focus({ preventScroll: true }); }); }
  document.addEventListener('keydown', (event) => { if (V && event.key === 'Escape' && S.overlay) back(); }, true);
  document.addEventListener('keydown', (event) => { if (V && event.key === 'Escape' && event.target.id === 'now-site') { event.stopPropagation(); keep(); } }, true);
  document.addEventListener('submit', (event) => {
    const form = event.target.closest('[data-now-site]'); if (!form || !V) return;
    event.preventDefault(); const site = form.site.value.trim(); if (site) askGoogle(V.r, site);
  });
  let turn, wide = innerWidth;       // on a phone the height changes at every scroll: only the width counts
  window.addEventListener('resize', () => { if (innerWidth === wide) return; wide = innerWidth; clearTimeout(turn); turn = setTimeout(() => { if (V && $('#now-stage')) mount(V.r); }, 160); });

  /* From when to when an ad was shown on Google; whether it still is, on the day of the reading. */
  const asOf = (r) => { const a = (google[keyOf(r)] || {}).answer; return a && aged(a) ? date(readDay(a), r) : ''; };
  const ran = (r, x) => t(live(r, x) ? asOf(r) ? 'now.g.on.was' : 'now.g.on' : 'now.g.ran', { start: date(x.first_shown, r), end: date(x.last_shown, r), date: asOf(r) });
  const live = (r, x) => { const a = google[keyOf(r)].answer; return at(a.status.as_of) - at(x.last_shown) <= a.status.delay_days * DAY; };
  return { html, mount, stop, gather, headline, live, ran, asOf, mark, say, duo, wrote, fig, makers, known, day: date, askRest: () => V && askRest(V.r), rest: (r) => { const g = google[keyOf(r)] || {}; return Boolean(g.answer && rest(g.answer)); }, google: (r) => (google[keyOf(r)] || {}).answer, shows: (r) => Boolean(V && V.r === r && V.lang === S.lang && V.theme === S.theme), can: (r) => Boolean(r && r.mode === 'company' && r.spinta && r.fetched_at) };
})();
