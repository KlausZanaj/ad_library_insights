/* The drawing under the search field: a few thousand dots that take the shape of what the app does.
   They roll as a wave, become ads, become the people those ads reached, become a ranking.
   Everything moves on the graphics card; without one, or with reduced motion, one still picture is drawn. */
'use strict';

const Motion = (() => {
  const MOVE = 1.9, HOLD = { wave: 1.5, ads: 3.1, people: 3.1, rank: 3.6 }, ORDER = ['wave', 'ads', 'people', 'rank'];
  const MOST = 15000, FLOATS = 17;                       // a(4) b(4) colour a(4) colour b(4) chance(1)
  const VERTEX = `
    attribute vec4 a, b, ca, cb; attribute float r;
    uniform float p, t, dpr, kick; uniform vec2 size, ptr; uniform vec3 crest;
    varying vec4 c;
    vec3 place(vec4 q, inout vec4 col) {
      if (q.z < 0.) return vec3(q.x, q.y + sin(t * 1.1 + q.x * .011) * 2.2, q.w);
      float s = sin(q.x * .0058 + t * .75 + q.z * 3.4) + .55 * sin(q.x * .0123 - t * .5 + q.z * 5.2);
      col.rgb = mix(col.rgb, crest, smoothstep(.5, 1.4, s));
      return vec3(q.x, q.y - s * size.y * (.045 + .1 * q.z), q.w * (1. + .22 * s));
    }
    void main() {
      vec4 one = ca, two = cb;
      vec3 from = place(a, one), to = place(b, two);
      float late = .62 * clamp(a.x / size.x, 0., 1.) + .38 * r, u = clamp(p * 1.7 - .7 * late, 0., 1.);
      float k = u < .5 ? 4. * u * u * u : 1. - pow(2. - 2. * u, 3.) / 2.;
      vec3 q = mix(from, to, k);
      float arc = sin(3.14159 * u), turn = r * 43.;
      q.xy += vec2(cos(turn), sin(turn) - .5) * arc * size.y * .2 * fract(r * 7.3);
      q.y -= kick * sin(q.x * .018 - t * 9.) * 9.;
      vec2 away = q.xy - ptr; float near = exp(-dot(away, away) / 5200.);
      q.xy += away / (length(away) + 1.) * near * 30.;
      c = mix(one, two, k);
      gl_Position = vec4(q.x / size.x * 2. - 1., 1. - q.y / size.y * 2., 0., 1.);
      gl_PointSize = q.z * dpr * (1. + near * .5);
    }`;
  const FRAGMENT = `
    precision mediump float; varying vec4 c;
    void main() { float a = c.a * (1. - smoothstep(.4, .5, length(gl_PointCoord - .5))); gl_FragColor = vec4(c.rgb * a, a); }`;

  let S = null;                                          // the running scene, or null
  let turn = 0;

  const chance = (i) => { const v = Math.sin(i * 127.1 + 31.7) * 43758.5453; return v - Math.floor(v); };
  const rgb = (value) => { const d = document.createElement('canvas').getContext('2d', { willReadFrequently: true }); d.fillStyle = value; d.fillRect(0, 0, 1, 1); return [...d.getImageData(0, 0, 1, 1).data].slice(0, 3).map((v) => v / 255); };

  /* ---------- the drawings ---------- */
  const count = (w) => (w < 640 ? 4 : w < 1100 ? 6 : 8);
  function ads(w, h, look) {
    const n = count(w), gap = w < 640 ? 14 : 34, c = Math.min(h * .6, (w * .9 - gap * (n - 1)) / n), left = (w - n * c - gap * (n - 1)) / 2;
    return Array.from({ length: n }, (_, i) => {
      const x = left + i * (c + gap), y = h * .5 - c * .66 + (i % 2 ? h * .035 : -h * .035);
      return `${look.art(PICK[i], x, y, c)}<rect x="${x}" y="${y + c + c * .1}" width="${c * .84}" height="${c * .075}" fill="${look.ink}"/><rect x="${x}" y="${y + c + c * .24}" width="${c * .56}" height="${c * .075}" fill="${look.soft}"/>`;
    }).join('');
  }
  function people(w, h, look) {
    const rows = h > 210 || w < 640 ? 2 : 1, s = h * (rows > 1 ? .43 : .8), step = s * .74, n = Math.ceil(w / step) + 1;
    return Array.from({ length: rows * n }, (_, k) => {
      const row = k / n | 0, x = (k % n - .25 + row / 2) * step, foot = h * (rows > 1 ? .5 + row * .5 : .97) - s * .06 * chance(k + 11), r = s * .165, half = s * .27;
      return `<g fill="${chance(k * 2 + 5) < .42 ? look.women : look.men}"><circle cx="${x}" cy="${foot - s + r + 2}" r="${r}"/><path d="M${x - half} ${foot}v${-s * .22}q0 ${-s * .32} ${half} ${-s * .32}t${half} ${s * .32}v${s * .22}z"/></g>`;
    }).join('');
  }
  function rank(w, h, look) {
    const n = count(w) + (w < 640 ? 1 : 2), gap = w < 640 ? 10 : 26, c = Math.min(h * .27, (w * .86 - gap * (n - 1)) / n), left = (w - n * c - gap * (n - 1)) / 2;
    return Array.from({ length: n }, (_, i) => {
      const x = left + i * (c + gap), tall = (h - c * 1.35) * Math.pow(.79, i);
      return `${look.art(PICK[(i + 1) % 10], x, h - tall - c * 1.16, c)}<path d="M${x} ${h}v${8 - tall}q0-8 8-8h${c - 16}q8 0 8 8v${tall}z" fill="${i ? look.bar : look.accent}"/>`;
    }).join('');
  }
  // which drawn products: the pale ones would vanish on a light page
  const PICK = [0, 5, 7, 4, 6, 1, 13, 8, 14, 12];
  const DRAW = { ads, people, rank };

  /* A drawing becomes dots: one for every step of a staggered grid that falls on ink. */
  async function sample(name, w, h, look) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${DRAW[name](w, h, look)}</svg>`;
    const img = new Image(); img.src = `data:image/svg+xml,${encodeURIComponent(svg)}`; await img.decode();
    const board = document.createElement('canvas'); board.width = w; board.height = h;
    const d = board.getContext('2d', { willReadFrequently: true }); d.drawImage(img, 0, 0, w, h);
    const px = d.getImageData(0, 0, w, h).data;
    for (let g = w < 640 ? 3.6 : 4.4; ; g *= 1.08) {
      const dots = [];
      for (let y = g / 2, row = 0; y < h; y += g * .87, row++) for (let x = row % 2 ? g : g / 2; x < w; x += g) {
        const at = ((y | 0) * w + (x | 0)) * 4;
        if (px[at + 3] > 140) dots.push([x, y, -1, g * .86, px[at] / 255, px[at + 1] / 255, px[at + 2] / 255, 1]);
      }
      if (dots.length <= MOST) return dots;
    }
  }
  function wave(w, h, look, total) {
    const rows = 24, across = Math.ceil(total / rows), [r, g, b] = look.waveInk;
    return Array.from({ length: total }, (_, i) => {
      const row = i % rows, d = row / (rows - 1), x = ((i / rows | 0) + (row % 2) / 2) / (across - 1) * w * 1.06 - w * .03;
      return [x, h * (.3 + .56 * Math.pow(d, 1.25)), d, 1.5 + 2.3 * d, r, g, b, .16 + .62 * d];
    });
  }

  /* ---------- the stage ---------- */
  function program(gl) {
    const made = gl.createProgram();
    [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]].forEach(([kind, text]) => { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(made, s); });
    gl.linkProgram(made);
    return gl.getProgramParameter(made, gl.LINK_STATUS) ? made : null;
  }
  function load(from, to) {
    const { gl, total, data } = S;
    for (let i = 0; i < total; i++) {
      const a = from[i], b = to[i], at = i * FLOATS;
      data.set(a.slice(0, 4), at); data.set(b.slice(0, 4), at + 4); data.set(a.slice(4), at + 8); data.set(b.slice(4), at + 12); data[at + 16] = chance(i);
    }
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
  }
  function go(name) {
    if (!S || S.now === name) return;
    load(S.shapes[S.now], S.shapes[name]);
    S.now = name; S.since = S.clock; S.say(name);
  }
  function frame(stamp) {
    if (!S) return;
    const step = Math.min(.05, (stamp - (S.last || stamp)) / 1000); S.last = stamp;
    if (!S.paused) {
      S.clock += step; S.kick *= Math.pow(.02, step);
      S.ptr[0] += (S.aim[0] - S.ptr[0]) * Math.min(1, step * 9); S.ptr[1] += (S.aim[1] - S.ptr[1]) * Math.min(1, step * 9);
      if (!S.held && S.clock - S.since > MOVE + HOLD[S.now]) go(ORDER[(ORDER.indexOf(S.now) + 1) % ORDER.length]);
      draw();
    }
    S.frame = requestAnimationFrame(frame);
  }
  function draw(p = Math.min(1, (S.clock - S.since) / MOVE)) {
    const { gl, u } = S;
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1f(u.p, p); gl.uniform1f(u.t, S.clock); gl.uniform1f(u.kick, S.kick); gl.uniform2f(u.ptr, S.ptr[0], S.ptr[1]);
    gl.drawArrays(gl.POINTS, 0, S.total);
  }
  function still(canvas, w, h, dots) {
    const d = canvas.getContext('2d'); if (!d) return;
    d.setTransform(canvas.width / w, 0, 0, canvas.height / h, 0, 0);
    dots.forEach(([x, y, , s, r, g, b]) => { d.fillStyle = `rgb(${r * 255 | 0},${g * 255 | 0},${b * 255 | 0})`; d.beginPath(); d.arc(x, y, s / 2, 0, 7); d.fill(); });
  }

  /* `look`: colours, art(i, x, y, size) and wave ink. `say(name)` is told which drawing is forming. */
  async function start(holder, look, { calm, say, from }) {
    stop();
    const mine = ++turn, w = holder.clientWidth, h = holder.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1);
    if (!w || !h) return;
    const canvas = document.createElement('canvas'); canvas.width = w * dpr; canvas.height = h * dpr;
    let shapes;
    try { shapes = Object.fromEntries(await Promise.all(['ads', 'people', 'rank'].map(async (name) => [name, await sample(name, w, h, look)]))); } catch { return; }
    if (mine !== turn) return;
    holder.replaceChildren(canvas);
    const gl = !calm && canvas.getContext('webgl', { antialias: false, premultipliedAlpha: true }), made = gl && program(gl);
    if (!made) { still(gl ? holder.appendChild(Object.assign(document.createElement('canvas'), { width: w * dpr, height: h * dpr })) : canvas, w, h, shapes.rank); if (gl) canvas.remove(); say('rank'); return; }
    const total = Math.max(5200, ...Object.values(shapes).map((dots) => dots.length));
    // the same dot goes to a near place in the next drawing: all are ordered from left to right, loosely
    const spread = (dots) => { const even = Array.from({ length: total }, (_, i) => dots[Math.floor(i * dots.length / total)]); return even.map((dot, i) => [dot[0] + (chance(i + 9) - .5) * w * .1, dot]).sort((a, b) => a[0] - b[0]).map(([, dot]) => dot); };
    Object.keys(shapes).forEach((name) => { shapes[name] = spread(shapes[name]); });
    shapes.wave = spread(wave(w, h, look, total));
    shapes.none = shapes.wave.map((dot, i) => [dot[0], dot[1] + h * (.35 + .5 * chance(i)), dot[2], dot[3], dot[4], dot[5], dot[6], 0]);
    gl.viewport(0, 0, canvas.width, canvas.height); gl.useProgram(made);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.clearColor(0, 0, 0, 0);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    [['a', 4, 0], ['b', 4, 4], ['ca', 4, 8], ['cb', 4, 12], ['r', 1, 16]].forEach(([name, n, at]) => { const id = gl.getAttribLocation(made, name); gl.enableVertexAttribArray(id); gl.vertexAttribPointer(id, n, gl.FLOAT, false, FLOATS * 4, at * 4); });
    const u = Object.fromEntries(['p', 't', 'dpr', 'kick', 'size', 'ptr', 'crest'].map((name) => [name, gl.getUniformLocation(made, name)]));
    gl.uniform1f(u.dpr, dpr); gl.uniform2f(u.size, w, h); gl.uniform3f(u.crest, ...rgb(look.accent));
    S = { holder, gl, u, w, h, total, shapes, say, data: new Float32Array(total * FLOATS), now: 'none', clock: 0, since: 0, kick: 0, held: false, paused: false, ptr: [-999, -999], aim: [-999, -999] };
    go(from && shapes[from] ? from : 'wave');
    if (from) S.since = -MOVE;                           // new colours or a new size: the drawing is already formed
    draw(); S.frame = requestAnimationFrame(frame);
  }
  function stop() { turn++; if (S) { cancelAnimationFrame(S.frame); const lost = S.gl.getExtension('WEBGL_lose_context'); S = null; if (lost) lost.loseContext(); } }
  return {
    start, stop,
    now: () => S && S.now,
    kick() { if (S) S.kick = 1; },
    hold(on) { if (!S || S.held === on) return; S.held = on; if (on) go('wave'); else S.since = S.clock - MOVE; },
    pause(on) { if (S) S.paused = on; },
    point(x, y) { if (S) { const b = S.holder.getBoundingClientRect(); S.aim = [x - b.left, y - b.top]; if (S.ptr[0] < -900) S.ptr = [...S.aim]; } },
    /* Where `n` of the dots are now, in page coordinates: the pictures of the wall start from there. */
    places(n) { if (!S) return []; const b = S.holder.getBoundingClientRect(), dots = S.shapes[S.now]; return Array.from({ length: n }, (_, i) => { const dot = dots[Math.floor(chance(i + 3) * dots.length)]; return { left: b.left + dot[0], top: b.top + dot[1], width: 5, height: 5 }; }); },
  };
})();
