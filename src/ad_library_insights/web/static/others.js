/* Two companies, what changed since the last search, a keyword: the same language as the six questions,
   one sentence and one large drawing each. Loaded by the web page only. Uses app.js and questions.js. */
const Others = (() => {
  const CALM = window.matchMedia('(prefers-reduced-motion: reduce)');
  const seen = new Set(), tried = new Set();
  let watch = null, opening = false;                     // while the first news are being compared, nothing is said about them

  /* ---------- pieces ---------- */
  const today = (iso) => new Date(iso).toDateString() === new Date().toDateString();
  const read = (iso) => (iso ? t(today(iso) ? 'now.read' : 'now.read.day', { time: clock(iso), day: day(iso) }) : '');
  const least = (n, floor) => (floor ? t('now.v.floor', { n: num(n) }) : num(n));
  const question = (id, ask, title, line, body) => `<section class="q" id="o-${id}" aria-labelledby="o-${id}-a"><p class="now-q">${esc(ask)}</p><${id === 'first' ? 'h1' : 'h2'} class="o-a" id="o-${id}-a">${esc(title)}</${id === 'first' ? 'h1' : 'h2'}>${line ? `<p class="q-line">${esc(line)}</p>` : ''}${body}</section>`;
  const how = (...keys) => `<details class="now-how"><summary>${esc(t('now.w.how'))}</summary>${keys.map((k) => `<p>${esc(t(k))}</p>`).join('')}</details>`;
  const detail = (id, title, lines) => `<details class="now-how" id="o-${id}"><summary>${esc(t(title))}</summary>${lines.filter(Boolean).map((line) => `<p>${esc(line)}</p>`).join('')}</details>`;
  /* "women 25–34, Italy": one group of the public, with its share on both sides. */
  const group = (x, words, a, b) => t(words, { who: x.gender === 'unknown' ? t('now.g.unknown') : genderLabel(x.gender).toLowerCase(), age: whole(x.age_range.replace('-', '–')), place: region(x.country), a: pct(a), b: pct(b) });
  const groups = (key, rows, words, a, b, more = {}) => (rows && rows.length ? t(key, { ...more, list: rows.map((x) => group(x, words, x[a], x[b])).join('; ') }) : '');
  const head = (who, about, when, buttons) => `<header class="now-top">${who}<p class="now-read"><span>${esc(when)}</span>${buttons}</p></header>`;
  const link = (action, words, value = '') => `<button type="button" class="linklike" data-action="${action}"${value ? ` data-value="${esc(value)}"` : ''}>${esc(t(words))}</button>`;
  /* One dot for each ad. The same dots on both sides, so that the areas can be compared. */
  const STEPS = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];
  const unit = (most) => STEPS.find((k) => most / k <= 420) || 5000;
  const dots = (n, each, off) => `<div class="o-dots${off ? ' off' : ''}" role="img" aria-label="${esc(count(n, 'n.ads'))}">${Array.from({ length: Math.ceil(n / each) }, (_, k) => `<i style="--k:${k}"></i>`).join('')}</div>`;
  const pair = (left, right, cls = '') => `<div class="o-two ${cls}" data-o-play><div>${left}</div><div>${right}</div></div>`;
  const name = (words, figure = '', under = '') => `<h3 class="o-name">${esc(words)}</h3>${figure ? `<p class="o-n">${esc(figure)}${under ? ` <small>${esc(under)}</small>` : ''}</p>` : ''}`;

  const quoted = (words) => (S.lang === 'it' ? `«${words}»` : `“${words}”`);
  const whole = (span) => span.replace('–', '\u2060–\u2060');                        // 55–64 stays on one line
  /* "2,5 milioni di persone": the short form is for the drawings. */
  const persons = (n, noun) => { const size = n >= 999500 ? 'million' : n >= 1000 ? 'thousand' : 'few', x = size === 'million' ? n / 1e6 : size === 'thousand' ? Math.round(n / 1000) : n; return t(`now.v.persons.${size}${noun ? '' : '.bare'}`, { n: new Intl.NumberFormat(S.lang, { maximumFractionDigits: size === 'million' && x < 10 ? 1 : 0 }).format(x) }); };

  /* ---------- two companies ---------- */
  const sideName = (r, i) => r.comparison.names[i ? 'b' : 'a'];
  const history = (r) => Boolean(r.request && r.request.active_status === 'all');
  function active(r) {
    const n = r.sides.map((side) => (side.signals || {}).active_ads), floor = r.sides.map((side) => Boolean((side.signals || {}).active_ads_at_least)), names = [0, 1].map((i) => sideName(r, i));
    if (n.some((x) => x == null)) return [n, t('now.v.active.unknown', { name: names[n[0] == null ? 0 : 1] }), ''];
    if (!n[0] && !n[1]) return [n, t('now.v.active.none'), ''];
    if (n[0] === n[1] && !floor[0] && !floor[1]) return [n, t('now.v.active.same', { n: num(n[0]) }), t('now.nospend')];
    const [x, y] = n[0] >= n[1] ? [0, 1] : [1, 0], some = (i) => (floor[i] ? t('now.v.floor', { n: num(n[i]) }) : n[i] ? num(n[i]) : t('now.nobody'));
    const times = n[y] ? n[x] / n[y] : 0;
    return [n, t(n[x] === 1 && !floor[x] ? 'now.v.active.one' : 'now.v.active', { a: names[x], n: some(x), b: names[y], m: some(y) }), `${times >= 1.5 && !floor[x] && !floor[y] ? `${t('now.v.times', { n: num(Math.round(times * 10) / 10) })} ` : ''}${t('now.nospend')}`];
  }
  function pace(r) {
    const s = r.sides.map((side) => side.spinta || {}), known = s.every((p) => p.complete && p.recent != null), names = [0, 1].map((i) => sideName(r, i));
    if (!known) return { known, title: t(s.some((p) => ['country', 'active_only'].includes(p.reason)) ? 'now.v.pace.active' : 'now.v.pace.unknown'), line: '' };
    const [x, y] = s[0].recent >= s[1].recent ? [0, 1] : [1, 0], some = (i) => (s[i].recent ? num(s[i].recent) : t('now.nobody'));
    return { known, s, title: s[0].recent === s[1].recent ? t(s[0].recent ? 'now.v.pace.same' : 'now.v.pace.none', { n: num(s[0].recent) }) : t(s[x].recent === 1 ? 'now.v.pace.one' : 'now.v.pace', { a: names[x], n: some(x), b: names[y], m: some(y) }), line: '' };
  }
  const weeksOf = (side) => (side.signals || {}).weekly_launches || [];
  function bars(side, most, all) {
    const list = weeksOf(side);
    return `<ol class="o-bars${all ? ' off' : ''}">${list.map((w, i) => `<li style="--h:${(w.ads / most).toFixed(4)}" title="${esc(t('now.v.week', { day: day(w.week_start) }))}"><b>${esc(num(w.ads))}</b><i></i><small>${i === list.length - 1 ? esc(t('now.v.week.now')) : esc(short(w.week_start))}</small></li>`).join('')}</ol>`;
  }
  const short = (iso) => new Intl.DateTimeFormat(S.lang, { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(Date.parse(iso));
  function best(r) {
    const w = r.sides.map((side) => Questions.weigh(side)), names = [0, 1].map((i) => sideName(r, i));
    if (w.some((x) => !x.rows.length)) return { w, title: t('now.v.best.missing', { name: names[w[0].rows.length ? 1 : 0] }), line: '' };
    if (w[0].byPeople !== w[1].byPeople) return { w, title: t('now.v.best.mixed'), line: t('now.v.best.mixed.x', { name: names[w[0].byPeople ? 1 : 0] }) };
    const [x, y] = w[0].rows[0].n >= w[1].rows[0].n ? [0, 1] : [1, 0], by = w[0].byPeople, part = (i) => { const { ad } = w[i].rows[0]; return by && ad.reach_cards_read < (ad.runs || []).length; }, big = (i) => { const said = by ? persons(w[i].rows[0].n, i === x) : num(w[i].rows[0].n); return part(i) ? t('now.v.floor', { n: said }) : said; };
    return { w, title: t(by ? 'now.v.best.reach' : w[x].rows[0].n === 1 ? 'now.v.best.used.one' : 'now.v.best.used', { a: names[x], n: big(x), b: names[y], m: big(y) }), line: t(by ? 'now.v.best.reach.x' : 'now.w.unread') };
  }
  /* The same ages one beside the other: the first company to the left, the second to the right. */
  function ages(r) {
    const x = r.sides.map((side) => Questions.crowd(side)), names = [0, 1].map((i) => sideName(r, i)), missing = x.findIndex((c) => !c.total);
    const empty = r.sides.findIndex((side) => side.spinta && side.spinta.state === 'none');
    if (empty >= 0) return { title: t('now.v.people.noads', { name: names[empty] }), line: '', body: '' };
    if (missing >= 0) return { title: t(x[0].total || x[1].total ? 'now.v.people.missing' : 'now.v.people.none', { name: names[missing] }), line: t('now.v.people.none.x'), body: '' };
    const band = x.map((c) => c.women.map((n, i) => (n + c.men[i]) / c.total)), most = Math.max(...band[0], ...band[1]), top = band.map((b) => b.indexOf(Math.max(...b))), w = x.map((c) => Math.round(100 * c.share));
    const title = t(top[0] === top[1] ? 'now.v.people.same' : 'now.v.people', { a: names[0], b: names[1], age: whole(Questions.age(top[0])), other: whole(Questions.age(top[1])) });
    const body = `<div class="o-ages" data-o-play><h3 class="o-name">${esc(names[0])}</h3><span></span><h3 class="o-name">${esc(names[1])}</h3>${band[0].map((n, i) => `<p class="l"><b>${esc(pct(n))}</b><i style="--w:${(n / most).toFixed(4)}"></i></p><strong>${esc(Questions.age(i))}</strong><p><i style="--w:${(band[1][i] / most).toFixed(4)}"></i><b>${esc(pct(band[1][i]))}</b></p>`).join('')}</div>`;
    return { title, line: `${t('now.v.people.women', { a: names[0], n: num(w[0]), b: names[1], m: num(w[1]) })} ${t('now.v.people.from', { n: num(x[0].ads), m: num(x[1].ads) })}`, body };
  }
  /* How alike the two publics are: Pianka's index (lab/struttura.py). */
  function alike(r) {
    const x = r.comparison.audience_overlap || {}, names = [0, 1].map((i) => sideName(r, i)), both = ['now.v.group', 'share_a', 'share_b'];
    if (!x.measurable) return '';
    return detail('alike', 'now.v.alike.t', [t('now.v.alike', { n: num(Math.round(x.overlap * 100)) }), t('now.v.alike.base', { a: names[0], b: names[1], n: num(x.ads_a), m: num(x.ads_b) }),
      groups('now.v.alike.both', x.shared_segments, ...both), groups('now.v.alike.more', x.distinct_a, ...both, { name: names[0] }), groups('now.v.alike.more', x.distinct_b, ...both, { name: names[1] })]);
  }
  const FORMS = ['image', 'video', 'carousel', 'text'];
  function forms(r) {
    const share = r.sides.map((side) => (side.signals || {}).format_share || {}), names = [0, 1].map((i) => sideName(r, i));
    if (share.some((x) => !FORMS.some((k) => x[k] > 0))) return null;
    const top = share.map((x) => FORMS.slice().sort((p, q) => (x[q] || 0) - (x[p] || 0))[0]), gap = FORMS.slice().sort((p, q) => Math.abs((share[0][q] || 0) - (share[1][q] || 0)) - Math.abs((share[0][p] || 0) - (share[1][p] || 0)))[0];
    const some = (i) => (share[i][gap] >= .005 ? t('now.v.in', { n: pct(share[i][gap]) }) : t(gap in share[i] ? 'now.v.in.few' : 'now.v.in.none'));       // the server rounds: a zero that is there is not a never
    const wide = Math.abs((share[0][gap] || 0) - (share[1][gap] || 0)) >= .1, [x, y] = (share[0][gap] || 0) >= (share[1][gap] || 0) ? [0, 1] : [1, 0];
    const title = wide ? t(`now.v.form.${gap}`, { a: names[x], n: pct(share[x][gap] || 0), b: names[y], m: some(y) }) : t(top[0] === top[1] ? `now.v.form.same.${top[0]}` : 'now.v.form.same');
    const strip = (s) => `<ul class="q-forms">${FORMS.filter((k) => s[k] >= .005).map((k) => `<li style="flex-grow:${Math.round(s[k] * 1000)}"><i></i><b>${esc(pct(s[k]))}</b> ${esc(t(`now.v.k.${k}`))}</li>`).join('')}</ul>`;
    return { title, body: pair(name(names[0]) + strip(share[0]), name(names[1]) + strip(share[1])) };
  }
  /* The figures behind the words. A row with nothing on either side is left out; an "active" row says when it holds ended ads too. */
  function table(r) {
    const c = r.comparison, all = history(r), empty = (v) => v == null || Array.isArray(v) && !v.length, out = []; let group = null, bare = 0;
    c.rows.forEach((row) => {
      if (empty(row.a) && empty(row.b)) { bare += 1; return; }
      if (row.group !== group) { group = row.group; out.push(`<tr class="group"><td colspan="3">${esc(t(`cmp.group.${group}`))}</td></tr>`); }
      const own = `now.v.row.${row.key}`, key = all && hasT(own) ? own : `cmp.row.${row.key}`, figure = ['number', 'percent'].includes(row.kind) ? ' class="num"' : '';
      out.push(`<tr><td>${esc(t(key, { country: region(r.country) }))}</td><td${figure}>${cmpValue(row, row.a)}</td><td${figure}>${cmpValue(row, row.b)}</td></tr>`);
    });
    return `<div class="table-scroll"><table class="cmp"><thead><tr><th></th><th>${esc(c.names.a)}</th><th>${esc(c.names.b)}</th></tr></thead><tbody>${out.join('')}</tbody></table></div>${bare ? `<p class="q-said">${esc(count(bare, 'now.v.bare'))}</p>` : ''}`;
  }
  function compare(r) {
    const names = [0, 1].map((i) => sideName(r, i)), [n, title, line] = active(r), each = unit(Math.max(n[0] || 0, n[1] || 0)), p = pace(r), b = best(r), a = ages(r), f = forms(r), all = history(r);
    const most = Math.max(1, ...r.sides.flatMap((side) => weeksOf(side).map((w) => w.ads)));
    const who = `<div class="o-who">${r.sides.map((side, i) => { const page = side.page || {}; return `<div>${avatar(page.logo, names[i], true)}<div class="now-who"><strong>${esc(names[i])}</strong><small>${esc([page.category, page.followers != null && t('now.followers', { n: num(page.followers) })].filter(Boolean).join(' · '))}</small></div></div>`; }).join('')}</div>`;
    const when = [region(r.country), read(r.sides.map((side) => side.fetched_at).filter(Boolean).sort()[0])].filter(Boolean).join(' · ');
    const partial = r.sides.map((side, i) => [names[i], ...listSize(side)]).filter(([, got, total]) => got > 0 && total > got).map(([who_, got, total]) => t('now.v.partial.side', { name: who_, loaded: num(got), total: num(total) }));
    const side = (i) => name(names[i], n[i] == null ? '?' : least(n[i], (r.sides[i].signals || {}).active_ads_at_least), t(n[i] === 1 ? 'now.v.unit.one' : 'now.v.unit')) + (n[i] ? dots(n[i], each) : n[i] == null ? `<p class="o-void">${esc(t('now.v.void.unknown'))}</p>` : '');
    const shelf = (i) => { const w = b.w[i]; return `${name(names[i])}<p class="q-line">${esc(Questions.adsTitle(r.sides[i], w))}</p>${w.rows.length ? `<div class="q-map" data-o-map="${i}">${Questions.tiles(w, 5)}</div>` : ''}`; };
    const usual = (i) => (!p.known ? '' : p.s[i].usual == null ? t('now.v.usual.none') : t('now.v.usual', { n: num(Math.round(p.s[i].usual)) }));
    return `<div class="qs o" id="others" data-o="compare">
      <div class="now">${head(who, '', when, link('o-again', 'now.again') + link('search-expand', 'now.v.other'))}</div>
      ${question('first', t('now.v.ask.active'), title, line, pair(side(0), side(1)) + `${n[0] || n[1] ? `<p class="now-key"><span>${esc(t(each === 1 ? 'now.v.key' : 'now.v.key.many', { n: num(each) }))}</span></p>` : ''}${!all && r.sides.some((x) => !(x.ads || []).length) ? `<p class="q-try"><button type="button" class="btn quiet" data-action="retry-all">${esc(t('button.retry_all'))}</button></p>` : ''}`)}
      ${question('pace', t('now.v.ask.pace'), p.title, '', (weeksOf(r.sides[0]).length ? pair(name(names[0], p.known ? num(p.s[0].recent) : '', usual(0)) + bars(r.sides[0], most, all), name(names[1], p.known ? num(p.s[1].recent) : '', usual(1)) + bars(r.sides[1], most, all)) + `<p class="q-said">${esc(t(all ? 'now.v.weeks' : 'now.v.weeks.active'))}</p>` : '') + how('now.v.how.pace'))}
      ${question('best', t('now.ask.ads'), b.title, b.line, pair(shelf(0), shelf(1)) + `<p class="q-said">${esc(t('now.v.best.key'))}</p>` + how('now.w.message', ...(b.w.some((w) => w.byPeople) ? ['now.w.how.reach'] : ['now.w.how.ads'])))}
      ${question('people', t('now.ask.people'), a.title, a.line, a.body + (a.body ? how('now.p.how') : '') + alike(r))}
      ${f ? question('forms', t('now.v.ask.forms'), f.title, '', f.body) : ''}
      <section class="q" id="o-all"><details class="o-all"><summary class="btn quiet">${esc(t('now.v.all'))}</summary>${partial.length ? `<p class="q-line">${esc(t('now.v.partial', { list: partial.join(', ') }))}</p>` : ''}${table(r)}</details>
        <p class="q-line">${esc(t(S.cmpCopied ? 'cmp.brief.copied' : 'cmp.brief.ready'))}</p><p class="q-try"><button type="button" class="btn quiet" data-action="copy-cmp-brief">${esc(t('cmp.brief.btn'))}</button></p>
        <p class="q-line">${esc(t('cmp.note'))}</p></section>
      <footer class="q-foot">${r.sides.map((x, i) => (x.url ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(t('now.v.official', { name: names[i] }))}</a>` : '')).join('')}${link('guide', 'link.guide')}</footer></div>`;
  }

  /* ---------- what changed ---------- */
  const said = (ad) => ad.opening || ad.headline || t('t.notext');
  function shelf(kind, ads, line) {
    if (!ads.length) return '';
    const cards = ads.map((ad) => {
      const what = kind === 'changed' ? ad.fields.map((f) => t(`field.${f}`)).join(', ') : kind === 'new' ? [ad.started && t('now.n.from', { day: day(ad.started) }), ].filter(Boolean).join('') : kind === 'again' ? [ad.started && t('now.n.from', { day: day(ad.started) })].filter(Boolean).join('') : ad.days_running != null ? t('now.n.ran', { days: days(ad.days_running) }) : '';
      const was = kind === 'changed' && ad.fields.includes('text') && ad.before.opening ? `<span>${esc(t('news.before', { value: ad.before.opening }))}</span>` : '';
      return `<a class="now-pick" href="${esc(ad.ad_url)}" target="_blank" rel="noopener">${ad.thumbnail ? mediaImg(ad.thumbnail, 'now-pic', '', true) : `<span class="now-pic none">${esc(said(ad))}</span>`}<strong>${esc(said(ad))}</strong><small>${esc(what)}</small>${was}</a>`;
    });
    return `<section class="q o-shelf" aria-label="${esc(count(ads.length, `now.n.${kind}`))}"><h3 class="o-a">${esc(count(ads.length, `now.n.${kind}`))}</h3><p class="q-line">${esc(line)}</p><div class="now-row${ads.length > 12 ? ' cut' : ''}">${cards.join('')}</div>${ads.length > 12 ? `<button type="button" class="btn quiet q-rows" data-o-all>${esc(t('now.n.rest', { n: num(ads.length) }))}</button>` : ''}</section>`;
  }
  /* How far the public has moved since the first search kept: the Jensen-Shannon distance (lab/struttura.py). */
  function moved(c) {
    const x = c.audience_drift || {}, both = ['now.n.group', 'before', 'after'];
    if (!x.measurable) return '';
    return `<section class="q">${detail('moved', 'now.n.moved.t', [t('now.n.far', { n: new Intl.NumberFormat(S.lang, { maximumFractionDigits: 2, minimumFractionDigits: 2 }).format(x.js_distance) }),
      t('now.n.far.base', { from: stamp(x.from_taken_at), to: stamp(x.to_taken_at), n: num(x.ads_before), m: num(x.ads_after) }), groups('now.n.far.up', x.top_gainers, ...both), groups('now.n.far.down', x.top_losers, ...both)])}</section>`;
  }
  function changed(c) {
    const { previous: p, current: q, subject } = c, parts = [], word = subject.mode === 'keyword', whole_ = !word && (c.survival || {}).measurable;
    // a message is its words: launched again under another ad it is neither new nor over
    const fresh = c.new.filter((ad) => ad.new_text), again = c.new.filter((ad) => !ad.new_text), over = c.stopped.filter((ad) => !ad.text_goes_on);
    const counts = { new: fresh.length, again: again.length, stopped: over.length, changed: c.changed.length };
    [['new', 'new'], ['again', 'again'], ['stopped', word ? 'left' : 'stopped']].forEach(([k, words]) => { if (counts[k]) parts.push(count(counts[k], `now.n.t.${words}`)); });
    const title = parts.length ? `${parts.join(', ').replace(/^./, (x) => x.toUpperCase())}.` : t(counts.changed ? 'now.n.only' : 'now.n.none', { n: num(counts.changed) });
    const both = !word && p.active_ads != null && q.active_ads != null, line = [];
    if (both) line.push(p.active_ads === q.active_ads ? t(p.at_least || q.at_least ? 'now.n.same.floor' : 'now.n.same', { n: num(q.active_ads) }) : t('now.n.moved', { n: least(p.active_ads, p.at_least), m: least(q.active_ads, q.at_least) }));
    if (both && whole_ && p.active_ads !== q.active_ads && !parts.length) line.push(t('now.n.moved.x'));
    if (word) line.push(t('now.n.sample')); else if (!whole_) line.push(t('now.n.partial'));
    const each = both ? unit(Math.max(p.active_ads, q.active_ads)) : 1, side = (x, off) => name(stamp(x.taken_at), least(x.active_ads, x.at_least), t(x.active_ads === 1 ? 'now.v.unit.one' : 'now.v.unit')) + (x.active_ads ? dots(x.active_ads, each, off) : '');
    const hours = (Date.parse(c.current.taken_at) - Date.parse(c.previous.taken_at)) / 36e5, gap = hours < 1 ? t('now.n.gap.short') : hours < 24 ? oneOrMore('gap.hours', Math.round(hours)) : days(Math.round(c.days_between));
    return `<div class="now">${head(`<div class="now-who"><strong>${esc(word ? quoted(subject.label) : subject.label)}</strong><small>${esc(region(subject.country))}</small></div>`, '', t('now.n.span', { gap }), link('news-refresh', 'now.again', subject.key))}</div>
      ${question('first', t('now.n.ask'), title, line.join(' '), both ? pair(side(p, true), side(q)) + `<p class="now-key"><span><i class="dot"></i>${esc(t('now.n.key.was'))}</span><span><i class="dot on"></i>${esc(t('now.n.key.is'))}</span><span>${esc(t(each === 1 ? 'now.v.key' : 'now.v.key.many', { n: num(each) }))}</span></p>` : '')}
      ${shelf('new', fresh, t('now.n.new.x'))}${shelf('again', again, t('now.n.again.x'))}${shelf(word ? 'left' : 'stopped', over, t('now.n.stopped.x'))}${shelf('changed', c.changed, t('news.changed.x'))}${moved(c)}`;
  }
  function news() {
    const rows = S.history || [], on = S.news && S.news.subject.key, first = !on && rows.find((row) => row.snapshots > 1 && !tried.has(row.key + row.last_taken_at));
    if (first) { tried.add(first.key + first.last_taken_at); opening = true; setTimeout(async () => { if (S.mode === 'news' && !S.news) await openNews(first.key); opening = false; if (S.mode === 'news' && !S.news) renderResults(); }); }
    const list = rows.map((row) => `<li${on === row.key ? ' aria-current="true"' : ''}><strong>${esc(row.mode === 'keyword' ? quoted(row.label) : row.label)}</strong><span>${esc(region(row.country))}</span><span>${esc(row.mode === 'company' && row.active_ads != null ? row.active_ads_at_least ? t('now.n.active.other', { n: least(row.active_ads, true) }) : count(row.active_ads, 'now.n.active') : '')}</span><span>${esc(t('now.n.last', { when: stamp(row.last_taken_at) }))}</span>
      <span class="acts">${on === row.key ? `<em>${esc(t('now.n.here'))}</em>` : row.snapshots > 1 ? link('news-open', 'news.view', row.key) : `<em>${esc(t('now.n.once'))}</em>`}${link('news-refresh', 'news.refresh', row.key)}</span></li>`).join('');
    const some = rows.length ? `<section class="q o-saved"><h2 class="o-name">${esc(t('news.saved'))}</h2><ul>${list}</ul></section>` : '';
    return `<div class="qs o" id="others" data-o="news">${S.news ? changed(S.news) : opening ? `<section class="q" id="o-first"><p class="now-q" role="status">${esc(t('now.n.reading'))}</p></section>` : question('first', t('now.n.ask'), t(rows.length ? 'now.n.wait' : 'now.n.empty'), t('now.n.wait.x'), rows.length ? '' : `<p class="q-try"><button type="button" class="btn" data-action="mode" data-value="company">${esc(t('now.n.start'))}</button></p>`)}${some}</div>`;
  }

  /* ---------- a keyword: who advertises ---------- */
  const can = (r) => Boolean(r && r.mode === 'keyword' && r.fetched_at && (r.ads || []).length);
  /* Every ad read once, under its advertiser. */
  function sellers(r) {
    const by = {};
    r.ads.forEach((ad) => { const who = ad.advertiser || '?', n = (ad.runs || []).length || 1, x = by[who] = by[who] || { who, n: 0, most: 0, ad }; x.n += n; x.on = x.on || ad.status === 'active'; if (n > x.most && ad.thumbnail || !x.ad.thumbnail && ad.thumbnail) { x.most = n; x.ad = ad; } });
    const rows = Object.values(by).sort((a, b) => b.n - a.n); return { rows, total: rows.reduce((sum, x) => sum + x.n, 0) };
  }
  function keyword(r) {
    const x = sellers(r), [got, total] = listSize(r), n = x.rows.length, share = (k) => pct(x.rows.slice(0, k).reduce((sum, row) => sum + row.n, 0) / x.total), many = window.matchMedia('(max-width: 720px)').matches ? 7 : 14, off = (r.signals || {}).off_query || 0;
    const title = n === 1 ? t('now.k.one', { name: x.rows[0].who }) : n <= 4 ? t('now.k.few', { n: num(n), name: x.rows[0].who, share: share(1) }) : t(x.rows[0].n / x.total >= .3 ? 'now.k.lead' : 'now.k.many', { n: num(n), name: x.rows[0].who, share: share(x.rows[0].n / x.total >= .3 ? 1 : 3) });
    const on = x.rows.filter((row) => row.on).length, listed = (r.signals || {}).listed_ads, line = [t(listed == null ? 'now.k.sample.area' : total > got ? 'now.k.sample' : history(r) ? 'now.k.whole.all' : 'now.k.whole', { n: num(got), all: num(total) })]; if (history(r)) line.push(tOne(on ? on === n ? 'now.k.on.all' : 'now.k.on' : 'now.k.on.none', { n: num(on) })); if (off) line.push(count(off, 'now.k.off'));
    return `<div class="qs o" id="others" data-o="keyword"><div class="now">${head(`<div class="now-who"><strong>${esc(quoted(r.query))}</strong><small>${esc([t('news.kind.keyword'), region(r.country)].join(' · '))}</small></div>`, '', read(r.fetched_at), link('search-fresh', 'now.again') + link('search-expand', 'now.other'))}</div>
      ${question('first', t('now.k.ask'), title, line.join(' '), `<div class="q-map" data-o-map="who">${x.rows.slice(0, many).map((row) => `<button type="button" data-action="jump-company" data-value="${esc(row.who)}" aria-label="${esc(`${row.who}, ${count(row.n, 'n.ads')}`)}">${row.ad.thumbnail ? mediaImg(row.ad.thumbnail, '') : `<em>${esc(t('now.k.nopic'))}</em>`}<b>${esc(row.who)} <span>${esc(num(row.n))}</span></b></button>`).join('')}</div><p class="q-said">${esc(t('now.k.key'))}${n > many ? esc(oneOrMore('now.k.rest', n - many)) : ''}</p>`)}</div>`;
  }

  /* ---------- on the page ---------- */
  /* The dots are as large as the fuller side allows, and equal on both sides. */
  function fit() {
    document.querySelectorAll('#others .o-two').forEach((box) => {
      const all = [...box.querySelectorAll('.o-dots')]; if (!all.length) return;
      const wide = Math.min(...all.map((el) => el.clientWidth)), high = Math.max(210, Math.min(innerHeight - 430, 420)), most = Math.max(...all.map((el) => el.childElementCount));
      let d = Math.min(44, wide); while (d > 5 && Math.ceil(most / Math.max(1, Math.floor((wide + d * .28) / (d * 1.28)))) * d * 1.28 > high) d -= .5;
      box.style.setProperty('--d', `${d}px`);
    });
  }
  function maps(open) {
    document.querySelectorAll('#others [data-o-map]').forEach((map) => {
      const which = map.dataset.oMap, values = (which === 'who' ? sellers(S.result).rows : Questions.weigh(S.result.sides[which]).rows).slice(0, map.childElementCount).map((row) => row.n);
      Questions.place(map, values, open);
    });
  }
  function mount(key) {
    const box = $('#others'); if (watch) watch.disconnect(); if (!box) return;
    fit(); const fresh = !CALM.matches && !seen.has(key); seen.add(key); maps(!fresh);
    const list = [...box.querySelectorAll('[data-o-play], [data-o-map]')];
    if (!fresh) { list.forEach((el) => el.closest('.q').classList.add('in', 'still')); return; }
    watch = new IntersectionObserver((entries) => entries.forEach((entry) => {
      if (!entry.isIntersecting) return; watch.unobserve(entry.target); entry.target.closest('.q').classList.add('in');
      const map = entry.target.matches('[data-o-map]') ? [entry.target] : [...entry.target.querySelectorAll('[data-o-map]')];
      if (map.length) requestAnimationFrame(() => { map.forEach((el) => el.classList.add('moves')); maps(true); });
    }), { threshold: .2 });
    list.forEach((el) => watch.observe(el));
  }
  document.addEventListener('click', (event) => {
    const all = event.target.closest('[data-o-all]');
    if (all) { all.previousElementSibling.classList.remove('cut'); const next = all.previousElementSibling.children[12]; all.remove(); if (next) next.focus({ preventScroll: true }); }
  });
  let wide = innerWidth, turn = 0;
  window.addEventListener('resize', () => { if (innerWidth === wide) return; wide = innerWidth; clearTimeout(turn); turn = setTimeout(() => { if ($('#others')) { fit(); maps(true); } }, 160); });
  return { compare, news, keyword, can, mount };
})();
