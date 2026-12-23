/* The questions after the first one, on the same page: one sentence, one large drawing each.
   Loaded by the web page only. Uses the helpers of app.js and what now.js read from Google. */
const Questions = (() => {
  const CALM = window.matchMedia('(prefers-reduced-motion: reduce)'), PHONE = window.matchMedia('(max-width: 720px)');
  const seen = new Set();                              // drawings already unfolded: a new render does not play them again
  let shown = null, watch = null;

  /* People in words: 3.494.892 is "3,5 milioni". */
  function people(n) {
    const short = (value, digits) => new Intl.NumberFormat(S.lang, { maximumFractionDigits: digits }).format(value);
    if (n >= 999500) return t('now.w.million', { n: short(n / 1e6, n < 1e7 ? 1 : 0) });
    return n >= 1000 ? t('now.w.thousand', { n: short(Math.round(n / 1000), 0) }) : num(n);
  }
  const text = (ad) => firstLine(ad.said && ad.said[S.lang] ? { ...ad, body: ad.said[S.lang] } : ad) || ad.headline || t('t.notext');       // in the reader's language, when the message was written in it too

  /* ---------- which ads matter ---------- */
  /* Sized by the people reached, where they were read; otherwise by how many ads use the same creative. */
  function weigh(r) {
    const ads = r.ads || [], read = ads.filter((ad) => ad.reach_total > 0), byPeople = read.length > 0;
    const rows = (byPeople ? read.map((ad) => ({ ad, n: ad.reach_total })) : ads.map((ad) => ({ ad, n: (ad.runs || []).length || 1 }))).sort((a, b) => b.n - a.n);
    return { rows, byPeople, total: rows.reduce((sum, row) => sum + row.n, 0), all: ads.length };
  }
  /* Google lists the ads shown last first: with a long list only the latest ones are read. */
  const latest = (r) => { const a = Now.google(r); return a && a.outcome === 'ok' && !a.list.complete ? a.ads.length : 0; };
  const which = (r) => t(Now.google(r).list.more === false ? 'now.which.some' : 'now.which.latest');              // the list stopped before its end, or some of its rows could not be read
  function adsTitle(r, w) {
    if (!w.rows.length) return t('now.w.none');
    const share = (n) => pct(w.rows.slice(0, n).reduce((sum, row) => sum + row.n, 0) / w.total);
    if (w.rows.length === 1) return t('now.w.single');
    const n = w.rows[0].n / w.total >= .3 || w.rows.length < 6 ? 1 : 3, top = w.rows.slice(0, 3).reduce((sum, row) => sum + row.n, 0) / w.total;
    if (n === 3 && top < .2) return t(w.byPeople ? 'now.w.reach.even' : 'now.w.used.even', { share: share(3) });              // a small share says that none stands out
    if (!w.byPeople) return t(n === 1 ? 'now.w.used.one' : 'now.w.used', { share: share(n) });
    return t(n === 1 ? 'now.w.reach.one' : 'now.w.reach', { share: share(n) });
  }
  function adsRead(w) {
    if (!w.byPeople) return '';
    const opened = w.rows.reduce((sum, { ad }) => sum + (ad.reach_cards_read || 1), 0), own = w.rows.reduce((sum, { ad }) => sum + Math.max((ad.runs || []).length, ad.reach_cards_read || 1), 0);
    return opened < own ? ` ${t('now.w.opened', { read: num(opened), all: num(own) })}` : '';
  }
  function adsLine(r, w) {
    const f = (r.struttura || {}).copy_families, more_ = w.rows.length > 1 && f && f.measurable && tongues(f, r) > 1 ? ` ${t('now.w.tongues')}` : '';
    if (!w.rows.length) return '';
    return t(!w.byPeople ? 'now.w.unread' : w.rows.length < w.all ? 'now.w.read' : adsRead(w) ? 'now.w.whole.part' : 'now.w.whole', { read: num(w.rows.length), all: num(w.all) }) + more_;
  }
  const lasting = (a) => (a && a.outcome === 'ok' ? a.ads.filter((x) => x.days_shown).sort((x, y) => y.days_shown - x.days_shown) : []);
  function adsGoogle(r) {
    const top = lasting(Now.google(r))[0];
    return top ? t(latest(r) ? 'now.w.google.latest' : top.days_shown === 1 ? 'now.w.google.one' : 'now.w.google', { n: num(top.days_shown), read: num(latest(r)), days: days(top.days_shown), which: latest(r) ? which(r) : '' }) : '';
  }
  /* The ads on Google shown on the most days, as they look: their picture, or their words. Those Google gives nothing of are left out. */
  function googleShelf(r) {
    const a = Now.google(r), all = lasting(a), rows = all.filter((x) => x.image || Now.wrote(x)).slice(0, 6); if (!rows.length) return '';
    const own = Now.makers(a), most = rows[0].days_shown;
    const face = (x) => { const said = x.text || {}, item = (said.products || [])[0], under = (said.descriptions || [])[0] || (item && item.price ? new Intl.NumberFormat(S.lang, { style: 'currency', currency: item.currency || 'EUR', currencyDisplay: 'narrowSymbol' }).format(item.price) : '');
      return `<em><strong>${esc(Now.headline(x))}</strong>${under ? `<span>${esc(under)}</span>` : ''}</em>${x.image ? `<img src="/google-picture/${encodeURIComponent(x.id)}" alt="" loading="lazy">` : ''}`; };
    return `${Now.fig('google', t('now.fig.days'))}<ol class="g-shelf">${rows.map((x) => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener"><span class="g-face">${face(x)}</span><i class="${Now.live(r, x) ? 'on' : ''}" style="--long:${(x.days_shown / most).toFixed(3)}"></i><b>${esc(days(x.days_shown))}</b><small>${esc(Now.ran(r, x))}${own.others && x.advertiser && x.advertiser !== own.main ? `<br>${esc(x.advertiser)}` : ''}</small></a></li>`).join('')}</ol>`;
  }
  const tiles = (w, many) => w.rows.slice(0, many).map(({ ad, n }) => `<button type="button" data-action="open-ad" data-value="${esc(ad.library_id)}" aria-label="${esc(`${text(ad)}. ${w.byPeople ? t('now.w.people', { n: num(n) }) : count(n, 'n.ads')}`)}">${ad.thumbnail ? mediaImg(ad.thumbnail, '') : `<em>${esc(text(ad))}</em>`}<b>${esc(w.byPeople ? people(n) + (ad.reach_cards_read < (ad.runs || []).length ? '+' : '') : count(n, 'n.ads'))}</b></button>`).join('');
  function adsHtml(r) {
    const w = weigh(r), google = adsGoogle(r), count_ = PHONE.matches ? 7 : 12;
    return `<section class="q" id="q-ads" aria-labelledby="q-ads-a">
      <p class="now-q">${esc(t('now.ask.ads'))}</p>
      ${Now.duo('q-ads-a', Now.say('meta', esc(adsTitle(r, w))), Now.say('google', esc(google), 'data-google="title"'), esc(adsLine(r, w)))}
      ${w.rows.length ? `${Now.fig('meta', t(w.byPeople ? 'now.fig.reach' : 'now.fig.used'))}<div class="q-map" data-map>${tiles(w, count_)}</div>
      <p class="q-said" id="q-said">${esc(t(w.byPeople ? 'now.w.key' : 'now.w.key.ads'))}${w.rows.length > count_ ? esc(t('now.w.rest', { shown: num(count_), n: num(w.rows.length - count_) })) : ''}</p>` : ''}
      <div class="q-google" data-google="list">${googleShelf(r)}</div>
      <details class="now-how"><summary>${esc(t('now.w.how'))}</summary><p>${esc(t('now.w.message') + adsRead(w))}</p><p>${esc(t(w.byPeople ? 'now.w.how.reach' : 'now.w.how.ads'))}</p>${r.mode === 'keyword' ? '' : `<p>${esc(t('now.w.how.google'))}</p>`}</details>
      ${more('ads')}
    </section>`;
  }

  /* Squarified treemap: areas in proportion, sides as even as they can be. */
  function squares(values, w, h) {
    const sum = values.reduce((a, b) => a + b, 0), areas = values.map((v) => v / sum * w * h), out = [];
    let x = 0, y = 0, left = w, tall = h, row = [];
    const worst = (list, side) => { const s = list.reduce((a, b) => a + b, 0); return Math.max(...list.map((v) => Math.max(side * side * v / (s * s), s * s / (side * side * v)))); };
    const place = () => {
      const s = row.reduce((a, b) => a + b, 0), across = left >= tall, thick = s / (across ? tall : left);
      let along = 0;
      row.forEach((v) => { const long = v / thick; out.push(across ? { x, y: y + along, w: thick, h: long } : { x: x + along, y, w: long, h: thick }); along += long; });
      if (across) { x += thick; left -= thick; } else { y += thick; tall -= thick; }
      row = [];
    };
    areas.forEach((v) => { const side = Math.min(left, tall); if (row.length && worst([...row, v], side) > worst(row, side)) place(); row.push(v); });
    if (row.length) place();
    return out;
  }
  /* The pictures start as large as each other and take their size when they are looked at. */
  function lay(map, r, open) {
    place(map, weigh(r).rows.slice(0, map.childElementCount).map((row) => row.n), open);
  }
  function place(map, values, open) {
    const tiles = [...map.children], wide = map.clientWidth, high = map.clientHeight, gap = 4, least = values.reduce((a, b) => a + b, 0) / 400;
    const cells = squares(open ? values.map((v) => Math.max(v, least)) : values.map(() => 1), wide, high);
    tiles.forEach((tile, i) => {
      const c = cells[i];
      tile.style.cssText = `left:${c.x + gap / 2}px;top:${c.y + gap / 2}px;width:${Math.max(0, c.w - gap)}px;height:${Math.max(0, c.h - gap)}px`;
      const big = c.w > 260 && c.h > 200, words = $('em', tile);
      tile.classList.toggle('tiny', c.w < 84 || c.h < 48); tile.classList.toggle('big', big);
      if (words) words.style.webkitLineClamp = Math.max(1, Math.floor((c.h - gap - (big ? 66 : 46)) / (parseFloat(getComputedStyle(words).fontSize) * 1.35)));      // whole lines, clear of the label
    });
  }

  /* ---------- who sees them ---------- */
  const BANDS = ['18-24', '25-34', '35-44', '45-54', '55-64', '65+'];
  /* Every ad opened, added up by age and gender (lab/pubblico.py). */
  function crowd(r) {
    const { women = [], men = [], ads = 0, countries = [] } = r.people || {}, sum = (list) => list.reduce((x, y) => x + y, 0), total = sum(women) + sum(men);
    return { women, men, ads, countries, total, share: total ? sum(women) / total : 0 };
  }
  /* Dots shared out by largest remainder: first between women and men, as the title says, then by age. */
  function hundred(values, all = 100) {
    const sum = values.reduce((x, y) => x + y, 0) || 1, exact = values.map((v) => all * v / sum), out = exact.map(Math.floor);
    exact.map((v, i) => [v - out[i], i]).sort((x, y) => y[0] - x[0]).slice(0, all - out.reduce((x, y) => x + y, 0)).forEach(([, i]) => { out[i] += 1; });
    return out;
  }
  const age = (i) => (i === 5 ? '65+' : BANDS[i].replace('-', '–'));
  function peopleTitle(x) {
    const all = x.women.map((n, i) => n + x.men[i]), top = age(all.indexOf(Math.max(...all))), w = Math.round(100 * x.share);
    return t(w >= 56 ? 'now.p.women' : w <= 44 ? 'now.p.men' : 'now.p.both', { n: num(w >= 56 ? w : 100 - w), age: top });
  }
  function peopleLine(r) {
    const asked = (r.signals || {}).audience, first = asked && (asked.age_ranges || [])[0], out = [];
    if (first) {
      const g = asked.genders || {}, who = Object.keys(g).length === 1 ? Object.keys(g)[0] : 'mixed';
      const same = asked.age_ranges.length === 1;
      out.push(t(same ? 'now.p.asked' : 'now.p.asked.most', { who: t(`now.p.who.${who}`), age: ageRange(first.age_min, first.age_max), n: num(first.ads), of: num(asked.ads_with_audience) }));
    }
    const all = crowd(r), sum = all.countries.reduce((x, [, n]) => x + n, 0), places = all.countries.filter(([, n]) => n / sum >= .01);
    if (places.length > 1) out.push(t('now.p.where', { list: places.slice(0, 3).map(([code, n]) => `${region(code)} ${pct(n / sum)}`).join(', ') }));
    if (all.ads) out.push(count(all.ads, 'now.p.from'));
    return out.join(' ');
  }
  const peopleGoogle = (r) => (Now.known(r) ? t('now.p.google') : '');            // not read: nothing to add about it here
  function peopleHtml(r) {
    const x = crowd(r);
    const why = ((r.pubblico || {}).reason) === 'not_read' || !r.deep || r.deep.failed && r.deep.failed.length ? 'now.p.unread.x' : 'now.p.none.x';
    const google = Now.say('google', esc(peopleGoogle(r)), 'data-google="people"', true);
    if (!x.total) return `${Now.duo('q-people-a', Now.say('meta', esc(t('now.p.unread'))), google, esc(t(why)))}${why === 'now.p.unread.x' ? `<p class="q-try"><button type="button" class="btn quiet" data-action="search-fresh">${esc(t('now.p.read'))}</button></p>` : ''}`;
    const w = Math.round(100 * x.share), dots = [...hundred(x.women, w), ...hundred(x.men, 100 - w)], side = (kind, i) => { const n = dots[kind === 'women' ? i : i + 6]; return `<span class="${kind}">${Array.from({ length: n }, (_, k) => `<i style="--k:${k + i * 3}"></i>`).join('')}</span>`; };
    return `${Now.duo('q-people-a', Now.say('meta', esc(peopleTitle(x))), google, esc(peopleLine(r)))}
      ${Now.fig('meta', t('now.fig.people'))}
      <p class="now-key">${audTag('women', t('now.p.key.women'))}${audTag('men', t('now.p.key.men'))}<span>${esc(t('now.p.key'))}</span></p>
      <ol class="q-crowd" data-play>${BANDS.map((_, i) => `<li><div role="img" aria-label="${esc(t('now.p.age.alt', { age: age(i), w: num(dots[i]), m: num(dots[i + 6]) }))}">${side('women', i)}${side('men', i)}</div><b>${esc(age(i))}</b><small>${esc(pct((x.women[i] + x.men[i]) / x.total))}</small></li>`).join('')}</ol>`;
  }

  /* The dots grow until the tallest column fills the drawing. */
  /* The close button stays below the header, whatever the header's height. */
  const bar = () => { const top = $('.topbar'); if (top) document.documentElement.style.setProperty('--bar', `${getComputedStyle(top).position === 'sticky' ? top.offsetHeight : 0}px`); };
  function crowdSize() {
    bar();
    const box = $('.q-crowd'); if (!box) return;
    const cell = $('div', box), gap_ = innerWidth <= 640 ? 3 : 5, wide = (cell.clientWidth - 8) / 2, high = cell.clientHeight - 14;
    const most = Math.max(...[...box.querySelectorAll('span')].map((side) => side.childElementCount)); let best = 0, cols = 1;
    for (let k = 1; k <= 6; k++) { const d = Math.min((wide - gap_ * (k - 1)) / k, (high - gap_ * (Math.ceil(most / k) - 1)) / Math.ceil(most / k), 46); if (d > best) { best = d; cols = k; } }
    const d = Math.floor(best); box.style.setProperty('--d', `${d}px`); box.style.setProperty('--w', `${cols * d + (cols - 1) * gap_ + 1}px`);
  }

  /* ---------- how long they last ---------- */
  const gap = (from, to) => Math.round((Date.parse(to) - Date.parse(from)) / 864e5);
  /* The ads of the year, one length each; those still active have the days they have run so far. */
  function lengths(r) {
    const today = r.spinta.as_of, ended = [], on = [];
    (r.ads || []).forEach((ad) => (ad.runs && ad.runs.length ? ad.runs : [[ad.library_id, ad.ad_started || ad.started, ad.ended, ad.status === 'active']]).forEach(([, start, end, active]) => {
      if (!start || gap(start, today) >= 365 || gap(start, today) < 0) return;
      if (active) on.push(gap(start, today)); else if (end && end <= today && end >= start) ended.push(gap(start, end));
    }));
    return { ended: ended.sort((a, b) => b - a), on: on.sort((a, b) => b - a) };
  }
  function lengthsGoogle(r) {
    const a = Now.google(r), rows = lasting(a).filter((x) => x.first_shown && gap(x.first_shown, a.status.as_of || r.spinta.as_of) < 365);        // the same year as on Meta
    const older = lasting(a).filter((x) => Now.live(r, x)).length - rows.filter((x) => Now.live(r, x)).length;      // still active, started before the year of the drawing
    return { older, was: Now.asOf(r), part: latest(r), which: latest(r) ? which(r) : '', ended: rows.filter((x) => !Now.live(r, x)).map((x) => x.days_shown), on: rows.filter((x) => Now.live(r, x)).map((x) => x.days_shown) };
  }
  const middle = (list) => list[Math.floor(list.length / 2)];                       // from the longest down: the lower of the two in the middle
  function lastTitle(r, x) {
    if (r.spinta.lasted != null) { const tail = x.ended[Math.floor(x.ended.length / 10)], over = x.ended.filter((n) => n > tail).length / x.ended.length; return t(tail > r.spinta.lasted && over >= .015 ? 'now.d.meta' : 'now.d.meta.flat', { days: days(r.spinta.lasted), tail: num(tail) }); }
    return t(x.ended.length && r.spinta.complete ? 'now.d.few' : 'now.d.unknown');
  }
  function lastGoogle(r) { const x = lengthsGoogle(r); return x.part ? t('now.d.google.part', { read: num(x.part), which: which(r) }) : x.ended.length >= 10 ? t('now.d.google', { days: days(middle(x.ended)) }) : x.ended.length + x.on.length ? t('now.d.google.few') : ''; }
  const lastSoft = (r) => { const x = lengthsGoogle(r); return Boolean(x.part || x.ended.length < 10); };
  const panel = (name, x) => (x.ended.length + x.on.length ? `<figure class="q-lines"><figcaption>${Now.mark(name.toLowerCase())} ${esc([x.on.length && t(x.on.length === 1 ? 'now.d.on.one' : 'now.d.on', { n: num(x.on.length) }) + (x.was ? t('now.d.on.was', { date: x.was }) : ''), x.ended.length && t(x.ended.length === 1 ? 'now.d.over.one' : 'now.d.over', { n: num(x.ended.length) })].filter(Boolean).join(', '))}${x.part ? `. ${esc(t('now.d.latest', { n: num(x.part), which: x.which }))}` : ''}${x.older ? `. ${esc(t(x.older === 1 ? 'now.d.older.one' : 'now.d.older', { n: num(x.older) }))}` : ''}</figcaption><canvas role="img" aria-label="${esc(t('now.d.alt', { name, n: num(x.on.length + x.ended.length) }))}${x.ended.length >= 10 && !x.part ? `. ${esc(t('now.d.half', { days: days(middle(x.ended)) }))}` : ''}"></canvas></figure>` : '');
  const span = (x) => { const every = [...x.on, ...x.ended].sort((a, b) => b - a); return every.length ? Math.max(14, Math.ceil(every[Math.floor(every.length * .03)] / 10) * 10) : 0; };
  const daysKey = (x, g, was = Now.asOf(shown || S.result)) => `${x.on.length + g.on.length ? `<span><i class="line on"></i>${esc(t(was ? 'now.key.on.was' : 'now.d.key.on'))}</span>` : ''}${x.ended.length + g.ended.length ? `<span><i class="line"></i>${esc(t('now.d.key.off'))}</span>` : ''}<span>${esc(t('now.d.key'))}${span(x) && span(g) && span(x) !== span(g) ? ` ${esc(t('now.d.key.scale'))}` : ''}</span>`;
  function daysHtml(r) {
    const x = lengths(r), g = lengthsGoogle(r);
    return `${Now.duo('q-days-a', Now.say('meta', esc(lastTitle(r, x))), Now.say('google', esc(lastGoogle(r)), 'data-google="last"', lastSoft(r)))}
      <p class="now-key" data-google="key">${daysKey(x, g, Now.asOf(r))}</p>
      <div class="q-two" data-play>${panel('Meta', x)}<div data-google="lines">${panel('Google', g)}</div></div>`;
  }
  /* One line for each ad, the longest on top; with more ads than lines on the screen each line stands for a few. */
  function lines(canvas, x, grown) {
    const w = canvas.clientWidth, h = canvas.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1); if (!w || !h) return;
    canvas.width = w * dpr; canvas.height = h * dpr; const d = canvas.getContext('2d'); d.scale(dpr, dpr);
    const tone = (name) => getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim();
    const every = [...x.on, ...x.ended].sort((a, b) => b - a), cap = span(x), foot = 26, tall = h - foot, all = every.length;
    const part = x.on.length ? Math.max(8, Math.round((tall - 10) * x.on.length / all)) : 0, px = (n) => Math.min(1, Math.max(n, .4) / cap) * w;
    const block = (list, top, high, colour) => {
      if (!list.length) return; d.fillStyle = colour;
      const step = Math.max(list.length <= high / 4 ? high / list.length : 3, 3), n = Math.floor(high / step), thick = Math.min(14, step * .66);
      for (let i = 0; i < n; i++) d.fillRect(0, top + i * step, px(list[Math.floor(i * list.length / n)]) * Math.min(1, Math.max(0, grown * 1.6 - i / n * .6)), thick);
    };
    const start = part ? part + 10 : 0; block(x.on, 0, part, tone('accent')); block(x.ended, start, tall - start, tone('now-dot'));
    d.font = `13px ${getComputedStyle(document.body).fontFamily}`; d.fillStyle = tone('muted'); d.strokeStyle = tone('line'); d.beginPath(); d.moveTo(0, tall + .5); d.lineTo(w, tall + .5); d.stroke();
    d.textAlign = 'left'; d.fillText('0', 0, h - 6); d.textAlign = 'center'; d.fillText(num(cap / 2), w / 2, h - 6); d.textAlign = 'right'; d.fillText(t(every[0] > cap ? 'now.d.beyond' : 'now.d.end', { days: days(cap) }), w, h - 6);
    if (x.ended.length >= 10 && !x.part && grown >= 1) {
      const at = start + (tall - start) / 2, mid = middle(x.ended), text_ = t('now.d.half', { days: days(mid) }), end = px(mid);
      d.strokeStyle = tone('text'); d.beginPath(); d.moveTo(end + 4, at + .5); d.lineTo(end + 34, at + .5); d.stroke();
      d.font = `600 14px ${getComputedStyle(document.body).fontFamily}`; const wide_ = d.measureText(text_).width; d.textAlign = 'left';
      d.fillStyle = tone('page'); d.fillRect(end + 36, at - 12, wide_ + 10, 24); d.fillStyle = tone('text'); d.fillText(text_, end + 41, at + 5);
    }
  }
  function drawLines(play) {
    const box = $('#q-days'); if (!box || !shown) return;
    const list = [...box.querySelectorAll('canvas')].map((canvas) => [canvas, canvas.closest('[data-google]') ? lengthsGoogle(shown) : lengths(shown)]);
    if (!play || CALM.matches) { list.forEach(([canvas, x]) => lines(canvas, x, 1)); return; }
    const from = performance.now(), step = (now) => { const u = Math.min(1, (now - from) / 1100), k = 1 - Math.pow(1 - u, 3); list.forEach(([canvas, x]) => { if (canvas.isConnected) lines(canvas, x, u < 1 ? Math.min(.999, k) : 1); }); if (u < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  }

  /* ---------- how many different ideas ---------- */
  /* The comparison looks at the words: a translated text would count as a new idea. */
  function tongues(f, r) {
    const by = {}; (r.ads || []).filter((ad) => ad.body).slice(0, f.evaluated).forEach((ad) => (ad.languages || []).forEach((code) => { by[code] = (by[code] || 0) + 1; }));
    const used = Object.values(by).sort((a, b) => b - a);                             // one or two texts may only be a wrong guess of the language
    return used.length > 1 && used[1] >= f.evaluated / 4 ? used.length : used.filter((n) => n >= 3).length >= 3 || used.filter((n) => n >= 2).length >= 4 ? used.length : 1;
  }
  function ideasTitle(f, r) {
    if (!f || !f.measurable) return t((r.ads || []).length < 2 ? 'now.i.single' : 'now.i.unknown');
    const n = f.evaluated, k = f.families_count;
    if (tongues(f, r) > 1) return t('now.i.tongues', { n: num(n), k: num(k) });
    return t(k === n ? 'now.i.each' : k / n >= .85 ? 'now.i.many' : k === 1 ? 'now.i.one' : 'now.i.some', { n: num(n), k: num(k) });
  }
  function ideasGoogle(r) {
    const a = Now.google(r); if (!a || a.outcome !== 'ok' || !a.ads.length) return '';
    const by = {}; a.ads.forEach((x) => { by[x.format] = (by[x.format] || 0) + 1; });
    const [format, n] = Object.entries(by).sort((x, y) => y[1] - x[1])[0];
    return hasT(`now.i.g.${format}`) ? t(`now.i.g.${format}${latest(r) ? '.latest' : ''}`, { n: num(n), of: num(a.ads.length), which: latest(r) ? which(r) : '' }) : '';
  }
  function ideasHtml(r) {
    const f = (r.struttura || {}).copy_families, groups = f && f.measurable ? f.top_families || [] : [], of = (id) => (r.ads || []).find((ad) => ad.library_id === id), rest = f && f.measurable ? f.families_count - groups.length : 0;
    const under = f && f.measurable ? `${esc(t(f.capped ? 'now.i.line.first' : 'now.i.line', { n: num(f.evaluated), all: num(f.total_with_text) }))}${!f.capped && (r.ads || []).length > f.total_with_text ? ` ${esc(count(r.ads.length - f.total_with_text, 'now.i.notext'))}` : ''}${tongues(f, r) > 1 ? ` ${esc(t('now.i.tongues.x'))}` : ''}` : '';
    return `${Now.duo('q-ideas-a', Now.say('meta', esc(ideasTitle(f, r))), Now.say('google', esc(ideasGoogle(r)), 'data-google="formats"', true), under)}
      ${groups.length ? `${Now.fig('meta', t('now.fig.ideas'))}<div class="q-piles" data-play>${groups.map((g) => { const ads = g.member_ids.map(of).filter(Boolean), pics = ads.filter((ad) => ad.thumbnail).slice(0, 5); return `<button type="button" data-action="open-ad" data-value="${esc((ads[0] || {}).library_id || g.representative_id)}"><span class="pile">${pics.length ? '' : `<span class="blank">${esc(t('now.i.nopic'))}</span>`}${pics.map((ad, i) => `<span style="--i:${i};--n:${pics.length}">${mediaImg(ad.thumbnail, '')}</span>`).reverse().join('')}</span><strong>${esc(g.opening || t('t.notext'))}</strong><small>${esc(t(g.size === 1 ? 'now.i.size.one' : 'now.i.size', { n: num(g.size) }))}</small></button>`; }).join('')}</div>
      ${rest > 0 && groups[0].size > 1 ? `<p class="q-said">${esc(t(rest === 1 ? 'now.i.rest.one' : 'now.i.rest', { n: num(rest) }))}</p>` : ''}` : ''}
      <div data-google="forms">${formsGoogle(r)}</div>`;
  }
  /* Text, picture, video: one bar shared out among the ads read. */
  function formsGoogle(r) {
    const a = Now.google(r); if (!a || a.outcome !== 'ok' || !a.ads.length) return '';
    const rows = ['text', 'image', 'video'].map((k) => [k, a.ads.filter((x) => x.format === k).length]).filter(([, n]) => n);
    return rows.length ? `${Now.fig('google', t('now.fig.forms'))}<ul class="q-forms">${rows.map(([k, n]) => `<li style="flex-grow:${n}"><i></i><b>${esc(num(n))}</b> ${esc(t(`now.form.${k}`))}</li>`).join('')}</ul>` : '';
  }

  /* ---------- the page ---------- */
  const more = (tab) => `<div class="q-more" data-more="${tab}"><div class="q-bar"><button type="button" class="btn quiet" data-q-more="${tab}" aria-expanded="false" aria-controls="q-more-${tab}">${esc(t(`now.more.${tab}`))}</button></div><div id="q-more-${tab}"></div></div>`;
  /* No button towards an empty panel. */
  const has = (r, tab) => (tab === 'seismo' ? !r.ritmo || r.ritmo.available : !r.durata || r.durata.available || !/^too_few|country/.test(r.durata.reason || ''));
  /* The first ad to look at, whether it still runs, and what its place does not prove. */
  function first(r) {
    const w = weigh(r), top = w.rows[0], line = top && text(top.ad).trim();
    return top && line !== t('t.notext') && (w.byPeople || top.n > 1) ? { ad: top.ad, byPeople: w.byPeople, tied: !w.byPeople && w.rows[1] && w.rows[1].n === top.n, line: line.length > 70 ? `${line.slice(0, 70).replace(/[\s,.;:–-]+\S*$/, '')}…` : line } : null;
  }
  /* On Google: the ad shown on the most days, among those still running if there are any, by the main advertiser. */
  function doGoogle(r) {
    const a = Now.google(r), made = a && a.outcome === 'ok' ? Now.makers(a) : {}, own = made.main, rows = lasting(a).filter((x) => !own || x.advertiser === own), on = rows.filter((x) => Now.live(r, x)), list = on.length ? on : rows;
    if (!list.length) return ['', ''];
    const same = list.filter((x) => x.days_shown === list[0].days_shown), top = same.find(Now.wrote) || same[0], wrote = Now.wrote(top), tied = same.length > 1;       // among equals, one that can be told by its words
    const ad = wrote ? `«${wrote}»` : t(`now.do.ad.${top.format === 'unknown' ? 'text' : top.format}`, { date: Now.day(top.first_shown, r) });
    return [esc(t(`now.do.google${!on.length ? '.over' : Now.asOf(r) ? '.was' : ''}${tied ? '.tied' : ''}`, { by: made.others > 0 ? t('now.do.by', { name: own }) : '', date: Now.asOf(r), ad: S.lang === 'it' ? ad : ad.replace('«', '“').replace('»', '”') })),
      `${esc(t('now.do.google.why', { days: days(top.days_shown) }))} <a href="${esc(top.url)}" target="_blank" rel="noopener">${esc(t('now.do.google.open'))}</a>`];
  }
  function doHtml(r) {
    const x = first(r), [google, why] = doGoogle(r), gx = `<p class="duo-g" data-google="why">${why}</p>`, sayG = Now.say('google', google, 'data-google="do"');
    if (!x) return Now.duo('q-do-a', Now.say('meta', esc(t('now.do'))), sayG, '', gx);
    const f = (r.struttura || {}).copy_families, own = (x.ad.languages || []).length === 1 && x.ad.languages[0], day_ = (r.fetched_at || '').slice(0, 10);
    const language = own && own !== S.lang && f && f.measurable && tongues(f, r) > 1 ? ` ${t('now.do.in', { language: new Intl.DisplayNames(S.lang, { type: 'language' }).of(own) })}` : '';
    const state = x.ad.status === 'active' ? (day_ && day_ < new Date().toISOString().slice(0, 10) ? t('now.do.was', { date: day(day_) }) : t('now.do.on')) : x.ad.ended ? t('now.do.over', { date: day(x.ad.ended) }) : '';
    return `${Now.duo('q-do-a', Now.say('meta', esc(t(x.byPeople ? 'now.do.reach' : x.tied ? 'now.do.tied' : 'now.do.used', { text: x.line }))), sayG, `${esc(`${state} ${t(x.byPeople ? 'now.do.why' : 'now.do.why.used')}${language}`)} <button type="button" class="linklike" data-action="open-ad" data-value="${esc(x.ad.library_id)}">${esc(t('now.do.open'))}</button>`, gx)}
      <p class="q-line">${esc(t('now.do'))}</p>`;
  }
  /* The figures behind the words, for those who know them. */
  function stats(r, tab) {
    const out = [], put = (name, value) => { if (value != null) out.push(`${name} ${value.toLocaleString(S.lang, { maximumSignificantDigits: 3 })}`); };
    const c_ = (r.struttura || {}).reach_concentration || {}, says = { structure: [c_.hhi != null && 'conc', ((r.struttura || {}).copy_families || {}).median_pairwise_ncd != null && 'ncd'], seismo: ['stalta', 'cusum'] }[tab] || [];
    if (tab === 'structure') { const s = r.struttura || {}, c = s.reach_concentration || {}, f = s.copy_families || {}; put('HHI', c.hhi); put('N eff.', c.effective_n); put('Gini', c.gini); put('NCD', f.median_pairwise_ncd); }
    if (tab === 'durata') { const w = (r.durata || {}).weibull || {}; put('Weibull k', w.shape_k); put('Weibull λ', w.scale_days); }
    if (tab === 'seismo') { const m = r.ritmo || {}, p = (m.cusum || {}).primary || {}; put('p', (m.sta_lta || {}).p_value); put('CUSUM', p.cusum_peak); put('h', p.threshold); }
    return out.length ? `<details class="now-how"><summary>${esc(t('now.more.stats'))}</summary><p>${esc(out.join(' · '))}</p>${tab === 'durata' ? `<p>${esc(t('now.more.stats.life'))}</p>` : ''}${says.filter(Boolean).map((k) => `<p><b>${esc(t(`help.${k}.title`))}.</b> ${esc(t(`help.${k}.body`))}</p>`).join('')}</details>` : '';
  }
  const how = (...keys) => `<details class="now-how"><summary>${esc(t('now.w.how'))}</summary>${keys.map((k) => `<p>${esc(t(k))}</p>`).join('')}</details>`;
  const ask = (id) => t(LIST === WORD && hasT(`now.k.ask.${id}`) ? `now.k.ask.${id}` : `now.ask.${id}`);
  const part = (id, body, after) => `<section class="q" id="q-${id}" aria-labelledby="q-${id}-a"><p class="now-q">${esc(ask(id))}</p>${body}${after}</section>`;
  let LIST = ['now', 'q-ads', 'q-people', 'q-days', 'q-ideas', 'q-do']; const COMPANY = LIST, WORD = ['o-first', 'q-ads', 'q-ideas', 'q-do'];
  const html = (r) => { LIST = r.mode === 'keyword' ? WORD : COMPANY;
    const nav = `<nav class="q-index" aria-label="${esc(t(r.mode === 'keyword' ? 'now.k.index' : 'now.index'))}">${LIST.map((id) => `<a href="#${id}"><span>${esc(id === 'now' ? t('now.q') : id === 'o-first' ? t('now.k.ask') : ask(id.slice(2)))}</span></a>`).join('')}</nav>`;
    if (r.mode === 'keyword') return `<div class="qs" id="questions">${nav}${adsHtml(r)}${part('ideas', ideasHtml(r), how('now.i.how') + more('structure'))}${part('do', doHtml(r), `<div class="q-do" data-do></div>`)}
    <footer class="q-foot"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(t('link.meta'))}</a><button class="linklike" data-action="kpi-open">${esc(t('kpi.btn'))}</button><button class="linklike" data-action="guide">${esc(t('link.guide'))}</button></footer></div>`;
    return `<div class="qs" id="questions">${nav}${has(r, 'seismo') ? `<div class="q first">${more('seismo')}</div>` : ''}${adsHtml(r)}${part('people', peopleHtml(r), how('now.p.how', 'now.p.how.g') + (audGroups(r).length ? more('audience') : ''))}${part('days', daysHtml(r), how('now.d.how', 'now.d.how.g') + (has(r, 'durata') ? more('durata') : ''))}${part('ideas', ideasHtml(r), how('now.i.how') + more('structure'))}${part('do', doHtml(r), `<div class="q-do" data-do></div>`)}
    <footer class="q-foot"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(t('link.meta'))}</a><a href="${googleLink(r)}" target="_blank" rel="noopener">${esc(t('link.ads.google'))}</a><button class="linklike" data-action="kpi-open">${esc(t('kpi.btn'))}</button><button class="linklike" data-action="guide">${esc(t('link.guide'))}</button></footer></div>`; };
  /* The full figures of one question, under it: one at a time. */
  function fill(tab, body, plan) {
    const box = $('#questions'); if (!box) return;
    bar(); requestAnimationFrame(bar);                                  // once more when the header has its final height
    box.querySelectorAll('[data-more]').forEach((el) => {
      const open = el.dataset.more === tab, button = $('button', el); button.setAttribute('aria-expanded', open); button.textContent = t(open ? 'now.more.close' : `now.more.${el.dataset.more}`);
      el.lastElementChild.innerHTML = open ? `<div class="sheet">${hasT(`now.more.${tab}.x`) ? `<p class="q-line">${esc(t(`now.more.${tab}.x`))}</p>` : ''}${body}${stats(shown || S.result, tab)}</div>` : '';
      const table = open && $('.table-scroll, .ads-grid', el);
      if (table && $('table.ads', table)) table.dataset.by = S.sort, table.style.cssText = [4, 5, 7, 8].map((n) => `--l${n}: ${JSON.stringify($(`th:nth-child(${n})`, table).firstChild.textContent.replace(/^./, (x) => x.toLowerCase()))}`).join(';');                // on a phone the two figures say their name
      if (table && $('tbody', table) && $('tbody', table).childElementCount > 10 || table && table.matches('.ads-grid') && table.childElementCount > 10) { if (S.rowsOf === shown) table.classList.add('all'); else table.insertAdjacentHTML('afterend', `<button type="button" class="btn quiet q-rows">${esc(t('now.more.rows'))}</button>`); }
    });
    $('[data-do]', box).innerHTML = plan;
  }
  function mount(r) {
    const box = $('#questions'); shown = r; if (watch) watch.disconnect(); if (!box) return;
    const key = `${r.page && r.page.page_id}:${r.fetched_at}`, map = $('[data-map]', box);
    crowdSize();
    if (map) lay(map, r, CALM.matches || seen.has(`${key}:q-ads`));
    watch = new IntersectionObserver((entries) => entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      const q = entry.target.closest('.q'); watch.unobserve(entry.target); q.classList.add('in'); seen.add(`${key}:${q.id}`);
      if (map && entry.target === map) requestAnimationFrame(() => { map.classList.add('moves'); lay(map, r, true); });
      if (q.id === 'q-days') drawLines(true);
    }), { threshold: .3 });
    box.querySelectorAll('[data-map], [data-play]').forEach((el) => {
      const q = el.closest('.q'); if (!CALM.matches && !seen.has(`${key}:${q.id}`)) { watch.observe(el); return; }
      q.classList.add('in', 'still'); if (q.id === 'q-days') drawLines(false);
    });
    if (map) {
      const said = $('#q-said'), rest = said.textContent, w = weigh(r);
      const tell = (event) => { const tile = event.target.closest('button'), row = tile && w.rows.find(({ ad }) => ad.library_id === tile.dataset.value); said.textContent = row ? `${text(row.ad)} · ${w.byPeople ? t('now.w.people', { n: num(row.n) }) : count(row.n, 'n.ads')}` : rest; };
      map.addEventListener('pointerover', tell); map.addEventListener('focusin', tell);
      map.addEventListener('pointerleave', () => { said.textContent = rest; }); map.addEventListener('focusout', () => { said.textContent = rest; });
    }
    where();
    const index = $('.q-index', box); index.classList.add('named'); setTimeout(() => index.classList.remove('named'), 3000);                 // the names of the questions, for a moment
  }
  /* The index on the side marks the question on the screen. */
  let asked = 0;
  function where() {
    const links = [...document.querySelectorAll('.q-index a')]; if (!links.length) return;
    let at = 0; LIST.forEach((id, i) => { const el = document.getElementById(id); if (el && el.getBoundingClientRect().top < innerHeight * .45) at = i; });
    links.forEach((a, i) => { if (i === at) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current'); });
  }
  window.addEventListener('scroll', () => { const index = $('.q-index.named'); if (index) index.classList.remove('named'); if (asked) return; asked = requestAnimationFrame(() => { asked = 0; where(); }); }, { passive: true });
  function jump(i) { const el = document.getElementById(LIST[i]); if (!el) return; el.setAttribute('tabindex', '-1'); el.focus({ preventScroll: true }); el.scrollIntoView({ behavior: CALM.matches ? 'auto' : 'smooth' }); }
  document.addEventListener('click', (event) => {
    const link = event.target.closest('.q-index a'), button = event.target.closest('[data-q-more]'), rows = event.target.closest('.q-rows');
    if (rows) { S.rowsOf = shown; const table = rows.previousElementSibling; table.classList.add('all'); rows.remove(); const next = $('tbody tr:nth-child(11), :scope > :nth-child(11)', table); if (next) { next.setAttribute('tabindex', '-1'); next.focus({ preventScroll: true }); } }
    if (link) { event.preventDefault(); jump([...link.parentElement.children].indexOf(link)); }
    if (button) { const tab = button.dataset.qMore; const open = S.more !== tab, place = () => $(`[data-more=${tab}]`).getBoundingClientRect().top, before = place(); setTab(open ? tab : 'overview');
      const now = $(`[data-q-more=${tab}]`), hold = () => { const moved = place() - before; if (open && Math.abs(moved) > 1) scrollBy({ top: moved, behavior: 'instant' }); };
      hold(); requestAnimationFrame(hold);                               // what was open above has closed: the button stays under the finger
      const top = now.getBoundingClientRect().top;
      if (!open && (top < 70 || top > innerHeight - 60)) now.scrollIntoView({ block: 'center' }); }
  });
  new MutationObserver(() => { if ($('#q-days.in')) drawLines(false); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  document.addEventListener('google-read', () => {
    const box = $('#questions'); if (!box || !shown) return;
    const put = (name, html) => { const el = $(`[data-google=${name}]`, box); if (el) el.innerHTML = html; return el; }, [first_, why] = doGoogle(shown);
    put('title', esc(adsGoogle(shown))); put('list', googleShelf(shown)); put('people', esc(peopleGoogle(shown)));
    put('last', esc(lastGoogle(shown))).parentElement.classList.toggle('soft', lastSoft(shown)); put('formats', esc(ideasGoogle(shown))); put('forms', formsGoogle(shown));
    put('do', first_); put('why', why);
    if (!$('[data-google=key]', box)) return;
    $('[data-google=key]', box).innerHTML = daysKey(lengths(shown), lengthsGoogle(shown));
    $('[data-google=lines]', box).innerHTML = panel('Google', lengthsGoogle(shown)); if ($('#q-days.in')) drawLines(false);
  });
  let wide = innerWidth, turn = 0;
  window.addEventListener('resize', () => { if (innerWidth === wide) return; wide = innerWidth; clearTimeout(turn); turn = setTimeout(() => { const map = $('#questions [data-map]'); crowdSize(); if (map && shown) lay(map, shown, true); if ($('#q-days.in')) drawLines(false); }, 160); });
  return { html, mount, fill, jump, tongues, weigh, adsTitle, tiles, place, people, crowd, age, get many() { return LIST.length; } };
})();
