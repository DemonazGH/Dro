(() => {
'use strict';
const DATA = __RUNS__;
const GLYPHS = __GLYPHS__;
const SPACING = __SPACING__;
const RUNS = DATA.runs, CELLS = DATA.cells;
const MAX_RATE = 150, CANVAS = 96, SMALL = 32;
const $ = id => document.getElementById(id);
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const count = (n, thing) => `${n} ${thing}${n === 1 ? '' : 's'}`;
const esc = s => s.replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

let C = {};
function readColors() {
  C = {a: css('--a'), b: css('--b'), stage: css('--stage'), stage2: css('--stage-2'), line: css('--stage-line'),
       text: css('--stage-text'), muted: css('--stage-muted'), paper: css('--paper'),
       sans: css('--sans'), mono: css('--mono'), serif: css('--serif')};
}
function rgba(hex, alpha) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${alpha})`;
}
const sprites = {};
function sprite(color) {
  if (!sprites[color]) {
    const cv = document.createElement('canvas'); cv.width = cv.height = 64;
    const g = cv.getContext('2d'), grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, rgba(color, 0.6)); grad.addColorStop(0.35, rgba(color, 0.2)); grad.addColorStop(1, rgba(color, 0));
    g.fillStyle = grad; g.fillRect(0, 0, 64, 64);
    sprites[color] = cv;
  }
  return sprites[color];
}
function fitCanvas(cv, w, h) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
  cv.style.height = h + 'px';
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return ctx;
}
function rounded(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}
function fitText(ctx, text, width) {
  if (ctx.measureText(text).width <= width) return text;
  while (text.length > 1 && ctx.measureText(text + '…').width > width) text = text.slice(0, -1);
  return text + '…';
}
// A page with dark text, shown on the dark stage: bright paper becomes a faint glow, ink stays dark.
function dimmed(source) {
  const cv = document.createElement('canvas'); cv.width = cv.height = CANVAS;
  const g = cv.getContext('2d'); g.drawImage(source, 0, 0, CANVAS, CANVAS);
  const im = g.getImageData(0, 0, CANVAS, CANVAS), d = im.data;
  for (let i = 0; i < d.length; i += 4) { const v = d[i]; d[i] = 244; d[i + 1] = 239; d[i + 2] = 228; d[i + 3] = Math.round(v * 0.15); }
  g.putImageData(im, 0, 0);
  return cv;
}
const cellX = c => (c[0] * (SMALL - 1) + 0.5) / SMALL, cellY = c => (c[1] * (SMALL - 1) + 0.5) / SMALL;
function lastBefore(times, t) {  // the latest moment in a sorted list that is not after t
  let lo = 0, hi = times.length;
  while (lo < hi) { const mid = lo + hi >> 1; if (times[mid] <= t) lo = mid + 1; else hi = mid; }
  return lo ? times[lo - 1] : -1e9;
}
function upTo(times, t) { let lo = 0, hi = times.length; while (lo < hi) { const mid = lo + hi >> 1; if (times[mid] <= t) lo = mid + 1; else hi = mid; } return lo; }
function loadImage(src) { return new Promise(done => { const im = new Image(); im.onload = () => done(im); im.src = src; }); }
async function prepare(run) {
  if (run.img) return;
  const [a, b] = await Promise.all([loadImage(run.pic.a), loadImage(run.pic.b)]);
  run.img = {a, b}; run.under = {a: dimmed(a), b: dimmed(b)};
  run.relayMax = Math.max(...run.trials.flatMap(t => [...t.relayL, ...t.relayR]), 1);
}
function verdict(run) {
  const {a, b} = run.toward, name = o => `<b>${esc(run[o])}</b>`;
  if (run.choice !== 'a' && run.choice !== 'b')
    return `Neither steering neuron fired in either run: no decision that day. The contrast number alone would have picked ${name(run.byInput)} (${run.input[run.byInput]} against ${run.input[run.byInput === 'a' ? 'b' : 'a']} Hz).`;
  const won = run.choice, lost = won === 'a' ? 'b' : 'a';
  const first = `Dro turned to ${name(won)}: ${count(run.toward[won], 'steering spike')} against ${run.toward[lost]}.`;
  if (run.byInput === won)
    return `${first} It is also the picture with more contrast (${run.input[won]} against ${run.input[lost]} Hz of input), which is the rule: of the 34 measured pairs that repeat, 30 go that way.`;
  return `${first} The contrast number alone would have picked ${name(lost)} (${run.input[lost]} against ${run.input[won]} Hz of input); here the brain went the other way.`;
}

/* ---------- 1. Replay ---------- */
const R = {i: 0, t: 0, playing: false, started: false, hold: 0, last: 0, theta: 0, raf: 0, phase: '', ready: false, W: 0};
const REAL_MS_PER_RUN = 6500, HOLD_MS = 1500;
function flicker(run, k, side) {  // moments at which a dot lights up, at the cell's real input rate
  run.flicker = run.flicker || {};
  const key = k + side;
  if (!run.flicker[key]) {
    let s = (run.seed + k * 7919 + (side === 'L' ? 1 : 2)) >>> 0;
    const rand = () => { s = s + 0x6D2B79F5 >>> 0; let x = Math.imul(s ^ s >>> 15, 1 | s); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; };
    const opt = side === 'L' ? run.trials[k].left : run.trials[k].right;
    run.flicker[key] = run.rate[side][opt].map(rate => {
      const out = []; if (rate <= 0) return out;
      for (let t = -Math.log(1 - rand()) / rate * 1000; t < 1000; t += -Math.log(1 - rand()) / rate * 1000) out.push(t);
      return out;
    });
  }
  return run.flicker[key];
}
function geometry(W) {
  if (W >= 760) {
    const pad = 28, col = Math.min(300, Math.round((W - 2 * pad) * 0.3)), top = 64;
    const chartY = top + col + 30, H = chartY + 96 + 24;
    return {wide: true, L: {x: pad, y: top, s: col}, R: {x: W - pad - col, y: top, s: col}, chartY, H,
            centre: {x: W / 2, y: H / 2 + 24, s: Math.min(72, (W - 2 * pad - 2 * col) * 0.17)}};
  }
  const pad = 12, gap = 14, col = Math.floor((W - 2 * pad - gap) / 2), top = 60, chartY = top + col + 28, flyY = chartY + 96 + 116;
  return {wide: false, L: {x: pad, y: top, s: col}, R: {x: pad + col + gap, y: top, s: col}, chartY, H: flyY + 92, centre: {x: W / 2, y: flyY, s: 38}};
}
function drawFly(ctx, s, eyeL, eyeR) {
  ctx.lineCap = 'round'; ctx.strokeStyle = 'rgba(239,234,224,.3)'; ctx.lineWidth = Math.max(1, s * 0.035);
  for (const sx of [-1, 1]) for (const [y0, dx, dy] of [[-0.14, 0.52, -0.34], [0.02, 0.62, 0.06], [0.16, 0.5, 0.44]]) {
    ctx.beginPath(); ctx.moveTo(sx * 0.24 * s, y0 * s);
    ctx.quadraticCurveTo(sx * (0.24 + dx * 0.7) * s, (y0 + dy * 0.15) * s, sx * (0.24 + dx) * s, (y0 + dy) * s); ctx.stroke();
  }
  for (const sx of [-1, 1]) {
    ctx.beginPath(); ctx.ellipse(sx * 0.3 * s, 0.62 * s, 0.24 * s, 0.7 * s, -sx * 0.3, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(239,234,224,.07)'; ctx.fill(); ctx.strokeStyle = 'rgba(239,234,224,.26)'; ctx.lineWidth = 1; ctx.stroke();
  }
  ctx.beginPath(); ctx.ellipse(0, 0.52 * s, 0.26 * s, 0.46 * s, 0, 0, Math.PI * 2); ctx.fillStyle = '#25242c'; ctx.fill();
  ctx.strokeStyle = 'rgba(239,234,224,.12)'; ctx.lineWidth = Math.max(1, s * 0.03);
  for (const y of [0.42, 0.6, 0.76]) { ctx.beginPath(); ctx.ellipse(0, y * s - 0.1 * s, 0.24 * s, 0.14 * s, 0, 0.25, Math.PI - 0.25); ctx.stroke(); }
  ctx.beginPath(); ctx.ellipse(0, 0, 0.33 * s, 0.36 * s, 0, 0, Math.PI * 2); ctx.fillStyle = '#35343e'; ctx.fill();
  ctx.beginPath(); ctx.ellipse(0, -0.46 * s, 0.26 * s, 0.19 * s, 0, 0, Math.PI * 2); ctx.fillStyle = '#2a2931'; ctx.fill();
  for (const [sx, col] of [[-1, eyeL], [1, eyeR]]) {
    ctx.beginPath(); ctx.ellipse(sx * 0.225 * s, -0.47 * s, 0.12 * s, 0.17 * s, sx * 0.25, 0, Math.PI * 2); ctx.fillStyle = col; ctx.fill();
    ctx.beginPath(); ctx.arc(sx * 0.25 * s, -0.53 * s, 0.03 * s, 0, Math.PI * 2); ctx.fillStyle = 'rgba(255,255,255,.55)'; ctx.fill();
  }
}
function drawColumn(ctx, run, k, side, box, tt, G) {
  const trial = run.trials[k], opt = side === 'L' ? trial.left : trial.right, col = C[opt], {x, y, s} = box;
  // What this eye is shown.
  rounded(ctx, x, y - 48, 36, 36, 7); ctx.fillStyle = C.paper; ctx.fill();
  ctx.save(); ctx.clip(); ctx.globalCompositeOperation = 'multiply'; ctx.imageSmoothingEnabled = false; ctx.drawImage(run.img[opt], x, y - 48, 36, 36); ctx.restore();
  ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left';
  ctx.font = `600 10px ${C.mono}`; ctx.fillStyle = C.muted; ctx.fillText(side === 'L' ? 'LEFT EYE IS SHOWN' : 'RIGHT EYE IS SHOWN', x + 46, y - 34);
  ctx.font = `600 15px ${C.sans}`; ctx.fillStyle = col; ctx.fillText(fitText(ctx, run[opt], s - 46), x + 46, y - 16);
  // The LC10a cells of this side, each where it looks.
  rounded(ctx, x, y, s, s, 12); ctx.fillStyle = C.stage2; ctx.fill(); ctx.strokeStyle = C.line; ctx.lineWidth = 1; ctx.stroke();
  ctx.save(); rounded(ctx, x, y, s, s, 12); ctx.clip();
  ctx.imageSmoothingEnabled = false; ctx.drawImage(run.under[opt], x, y, s, s);
  const cells = CELLS[side], rates = run.rate[side][opt], events = flicker(run, k, side), glow = sprite(col);
  const flash = cells.map((c, i) => rates[i] > 0 ? Math.exp(-(tt - lastBefore(events[i], tt)) / 7) : 0);
  ctx.globalCompositeOperation = 'lighter';
  for (let i = 0; i < cells.length; i++) {
    const base = rates[i] / MAX_RATE, r = s * (0.02 + 0.014 * base + 0.034 * flash[i]);
    ctx.globalAlpha = clamp(0.12 * base + 0.6 * flash[i], 0, 1); ctx.drawImage(glow, x + cellX(cells[i]) * s - r, y + cellY(cells[i]) * s - r, r * 2, r * 2);
  }
  ctx.globalCompositeOperation = 'source-over'; ctx.fillStyle = col;
  for (let i = 0; i < cells.length; i++) {
    const base = rates[i] / MAX_RATE;
    ctx.globalAlpha = clamp(0.28 + 0.6 * base + 0.3 * flash[i], 0, 1);
    ctx.beginPath(); ctx.arc(x + cellX(cells[i]) * s, y + cellY(cells[i]) * s, Math.max(1, s * (0.0045 + 0.0065 * base + 0.003 * flash[i])), 0, Math.PI * 2); ctx.fill();
  }
  ctx.restore(); ctx.globalAlpha = 1;
  ctx.font = `600 10px ${C.mono}`; ctx.fillStyle = C.muted; ctx.fillText(`${cells.length} LC10a CELLS`, x + 10, y + s - 10);
  // The rest of this half of the brain, and its steering neuron, on one time axis.
  const cy = G.chartY, px = x + tt / 1000 * s;
  ctx.fillStyle = C.muted; ctx.fillText(fitText(ctx, side === 'L' ? 'REST OF BRAIN, LEFT' : 'REST OF BRAIN, RIGHT', s), x, cy + 9);
  const bins = trial['relay' + side], y1 = cy + 56, h = 40;
  ctx.strokeStyle = C.line; ctx.beginPath(); ctx.moveTo(x, y1 + 0.5); ctx.lineTo(x + s, y1 + 0.5); ctx.stroke();
  ctx.save(); ctx.beginPath(); ctx.rect(x, cy + 12, Math.max(0, px - x), 50); ctx.clip();
  const at = j => [x + (j + 0.5) / bins.length * s, y1 - bins[j] / run.relayMax * h];
  ctx.beginPath(); ctx.moveTo(x, y1); ctx.lineTo(...at(0));
  for (let j = 1; j < bins.length; j++) { const [x0, y0] = at(j - 1), [x1, yb] = at(j); ctx.quadraticCurveTo(x0, y0, (x0 + x1) / 2, (y0 + yb) / 2); }
  ctx.lineTo(...at(bins.length - 1)); ctx.lineTo(x + s, y1);
  const fill = ctx.createLinearGradient(0, y1 - h, 0, y1); fill.addColorStop(0, rgba(col, 0.42)); fill.addColorStop(1, rgba(col, 0.03));
  ctx.fillStyle = fill; ctx.fill(); ctx.strokeStyle = rgba(col, 0.9); ctx.lineWidth = 1.5; ctx.stroke(); ctx.restore();
  const spikes = trial['steer' + side], n = upTo(spikes, tt), y2 = cy + 78;
  ctx.fillStyle = C.muted; ctx.fillText(side === 'L' ? 'DNa02 LEFT' : 'DNa02 RIGHT', x, cy + 73);
  ctx.textAlign = 'right'; ctx.fillStyle = col; ctx.font = `600 11px ${C.mono}`; ctx.fillText(count(n, 'spike'), x + s, cy + 73); ctx.textAlign = 'left';
  rounded(ctx, x, y2, s, 18, 4); ctx.fillStyle = C.stage2; ctx.fill();
  ctx.lineWidth = 1.5;
  for (let j = 0; j < n; j++) {
    const sx = x + spikes[j] / 1000 * s; ctx.strokeStyle = rgba(col, 0.5 + 0.5 * Math.exp(-(tt - spikes[j]) / 60));
    ctx.beginPath(); ctx.moveTo(sx, y2 + 2); ctx.lineTo(sx, y2 + 16); ctx.stroke();
  }
  if (tt > 0 && tt < 1000) { ctx.strokeStyle = 'rgba(239,234,224,.4)'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(px, cy + 14); ctx.lineTo(px, y2 + 18); ctx.stroke(); }
  return {n, pulse: Math.exp(-(tt - lastBefore(spikes, tt)) / 45), col};
}
function drawReplay() {
  const run = RUNS[R.i], cv = $('replay-canvas');
  if (!run.img || !R.W) return;
  const G = geometry(R.W), ctx = fitCanvas(cv, R.W, G.H);
  ctx.clearRect(0, 0, R.W, G.H);
  const k = R.t < 1000 ? 0 : 1, tt = R.t - 1000 * k, trial = run.trials[k];
  const left = drawColumn(ctx, run, k, 'L', G.L, tt, G), right = drawColumn(ctx, run, k, 'R', G.R, tt, G);
  // The fly, the heading it would take, and the two steering neurons.
  const {x, y, s} = G.centre, target = 0.87 * Math.tanh((right.n - left.n) / 28), r = s * 2.15, span = 0.96;
  if (!R.playing || reduced) R.theta = target;
  const grad = ctx.createLinearGradient(x - r, 0, x + r, 0); grad.addColorStop(0, left.col); grad.addColorStop(0.5, rgba('#efeae0', 0.35)); grad.addColorStop(1, right.col);
  ctx.strokeStyle = grad; ctx.lineWidth = 2.5; ctx.lineCap = 'round'; ctx.globalAlpha = 0.75;
  ctx.beginPath(); ctx.arc(x, y, r, -Math.PI / 2 - span, -Math.PI / 2 + span); ctx.stroke(); ctx.globalAlpha = 1;
  ctx.strokeStyle = 'rgba(239,234,224,.5)'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x, y - r - 6); ctx.lineTo(x, y - r + 6); ctx.stroke();
  const hx = x + Math.sin(R.theta) * r, hy = y - Math.cos(R.theta) * r;
  ctx.globalCompositeOperation = 'lighter'; ctx.drawImage(sprite('#efeae0'), hx - 14, hy - 14, 28, 28); ctx.globalCompositeOperation = 'source-over';
  ctx.beginPath(); ctx.arc(hx, hy, 4, 0, Math.PI * 2); ctx.fillStyle = '#fffaf0'; ctx.fill();
  ctx.font = `600 10px ${C.mono}`; ctx.textAlign = 'center'; ctx.fillStyle = C.muted; ctx.fillText('HEADING', x, y - r - 14);
  for (const [side, d, sx] of [['L', left, -1], ['R', right, 1]]) {
    const ox = x + sx * s * 2.05, oy = y + s * 1.25, or = s * 0.3;
    ctx.strokeStyle = rgba(d.col, 0.28); ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(ox, oy); ctx.quadraticCurveTo(x + sx * s * 1.1, y + s * 0.2, x + sx * s * 0.3, y); ctx.stroke();
    ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = clamp(d.pulse, 0, 1);
    ctx.drawImage(sprite(d.col), ox - or * 3.4, oy - or * 3.4, or * 6.8, or * 6.8); ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    ctx.beginPath(); ctx.arc(ox, oy, or, 0, Math.PI * 2); ctx.fillStyle = C.stage2; ctx.fill();
    ctx.fillStyle = rgba(d.col, 0.22 + 0.78 * clamp(d.pulse, 0, 1)); ctx.fill(); ctx.strokeStyle = d.col; ctx.lineWidth = 1.5; ctx.stroke();
    ctx.fillStyle = C.muted; ctx.font = `600 10px ${C.mono}`; ctx.fillText(`DNa02 ${side}`, ox, oy + or + 16);
    ctx.fillStyle = d.col; ctx.font = `600 16px ${C.mono}`; ctx.fillText(String(d.n), ox, oy + or + 34);
  }
  ctx.save(); ctx.translate(x, y); ctx.rotate(R.theta); drawFly(ctx, s, left.col, right.col); ctx.restore();
  ctx.textAlign = 'left';
  if (R.hold > 0) {  // between the runs
    const a = clamp(Math.min(R.hold, HOLD_MS - R.hold) / 280, 0, 1);
    ctx.fillStyle = rgba('#0e0d12', 0.82 * a); ctx.fillRect(0, 0, R.W, G.H);
    ctx.globalAlpha = a; ctx.textAlign = 'center'; ctx.fillStyle = C.text; ctx.font = `600 ${G.wide ? 34 : 26}px ${C.serif}`; ctx.fillText('Run 2', R.W / 2, G.H / 2 - 6);
    ctx.fillStyle = C.muted; ctx.font = `15px ${C.sans}`; ctx.fillText('The pictures swap eyes.', R.W / 2, G.H / 2 + 22); ctx.globalAlpha = 1; ctx.textAlign = 'left';
  }
  // Numbers above the canvas.
  const t0 = run.trials[0], t1 = run.trials[1], n = {a: 0, b: 0};
  const add = (trial, time) => { n[trial.left] += upTo(trial.steerL, time); n[trial.right] += upTo(trial.steerR, time); };
  add(t0, k ? 1000 : tt); if (k) add(t1, tt);
  $('replay-na').textContent = n.a; $('replay-nb').textContent = n.b;
  $('replay-clock').textContent = `run ${k + 1} of 2 · ${(tt / 1000).toFixed(2)} s`;
  return Math.abs(R.theta - target) > 0.003 ? target : null;
}
function replayStatus() {
  const run = RUNS[R.i], k = R.t < 1000 ? 0 : 1, trial = run.trials[k];
  const phase = !R.started ? 'ready' : R.t >= 2000 ? 'done' : k ? 't2' : 't1';
  if (phase === R.phase) return; R.phase = phase;
  const eyes = `the left eye is shown <b>${esc(run[trial.left])}</b>, the right eye <b>${esc(run[trial.right])}</b>`;
  $('replay-status').innerHTML = {
    ready: `Two runs of one simulated second each. In the first, ${eyes}. Press play.`,
    t1: `Run 1: ${eyes}. Each dot is one LC10a cell; it is brighter and flickers faster where its patch of the picture has more contrast. Every tick is a real spike of a steering neuron.`,
    t2: `Run 2: now ${eyes}. The swap is there so that a stronger side of the brain cannot decide alone. A spike on the left counts for the picture on the left.`,
    done: verdict(run),
  }[phase];
  $('replay-play').textContent = phase === 'done' ? 'Play again' : R.playing ? 'Pause' : 'Play';
}
function replayFrame(now) {
  R.raf = 0;
  const dt = Math.min(64, now - R.last); R.last = now;
  if (R.playing) {
    if (R.hold > 0) R.hold = Math.max(0, R.hold - dt);
    else {
      const before = R.t; R.t += dt * 1000 / REAL_MS_PER_RUN;
      if (before < 1000 && R.t >= 1000) { R.t = 1000; R.hold = HOLD_MS; }
      if (R.t >= 2000) { R.t = 2000; R.playing = false; }
    }
    $('replay-scrub').value = R.t;
  }
  const target = drawReplay();
  if (target !== null && target !== undefined) R.theta += (target - R.theta) * Math.min(1, dt / 160);
  replayStatus();
  if (R.playing || (target !== null && target !== undefined)) replayKick();
}
function replayKick() { if (!R.raf) R.raf = requestAnimationFrame(replayFrame); }
async function replayPick(i) {
  R.i = i; R.t = 0; R.playing = false; R.started = false; R.hold = 0; R.theta = 0; R.phase = '';
  const run = RUNS[i];
  [...$('replay-days').children].forEach((b, j) => b.setAttribute('aria-pressed', j === i));
  $('replay-q').textContent = run.question; $('replay-la').textContent = run.a; $('replay-lb').textContent = run.b;
  $('replay-scrub').value = 0;
  await prepare(run);
  R.last = performance.now(); replayKick();
}
function replayInit() {
  if (R.ready) return; R.ready = true;
  const short = run => run.question.length > 26 ? `${run.a[0].toUpperCase()}${run.a.slice(1)} or ${run.b}?` : run.question;
  $('replay-days').innerHTML = RUNS.map((run, i) => `<button data-i="${i}" aria-pressed="false">${esc(short(run))}</button>`).join('');
  $('replay-days').addEventListener('click', e => { const b = e.target.closest('button'); if (b) replayPick(+b.dataset.i); });
  $('replay-play').addEventListener('click', () => {
    if (R.t >= 2000) { R.t = 0; R.theta = 0; }
    R.playing = !R.playing; R.started = true; R.phase = ''; R.last = performance.now(); replayKick();
  });
  $('replay-again').addEventListener('click', () => { R.t = 0; R.hold = 0; R.theta = 0; R.playing = !reduced; R.started = true; R.phase = ''; R.last = performance.now(); replayKick(); });
  $('replay-scrub').addEventListener('input', e => { R.t = +e.target.value; R.hold = 0; R.playing = false; R.started = true; R.phase = ''; R.last = performance.now(); replayKick(); });
  new ResizeObserver(entries => { const w = Math.round(entries[0].contentRect.width); if (w && w !== R.W) { R.W = w; R.last = performance.now(); replayKick(); } }).observe($('replay-canvas'));
  replayPick(0);
}

/* ---------- 2. Through the fly's eyes ---------- */
const L = {data: null, ink: null, eye: 'L', hover: -1, pic: {}, under: {}, rate: {}, mean: {}, ready: false};
const TRUNC = __TRUNC__;  // what the rig's float round trip does to each brightness value
const known = ch => { const code = ch.codePointAt(0); return code >= 32 && code <= 126; };
const glyph = (size, ch) => { const t = GLYPHS[size], i = ch.codePointAt(0) - 32; return {adv: t.adv[i], top: t.top[i], bot: t.bot[i], left: t.left[i], right: t.right[i]}; };
function readInk(file) {  // the glyph bitmaps of the rig's own font library, at every size and half-pixel shift
  const raw = atob(file.data), bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  const table = {}; let p = 0;
  for (const size of file.sizes) {
    table[size] = [];
    for (let shift = 0; shift < 4; shift++) {
      const row = [];
      for (let code = file.first; code <= file.last; code++) {
        const w = bytes[p], h = bytes[p + 1];
        row.push({w, h, ox: bytes[p + 2] - 128, oy: bytes[p + 3] - 128, at: p + 4}); p += 4 + w * h;
      }
      table[size].push(row);
    }
  }
  return {bytes, table};
}
function layoutText(option) {  // dro/drawing.py: the largest font at which the wrapped text fits
  const words = [...option].filter(known).join('').trim().split(/\s+/).filter(Boolean);
  if (!words.length) words.push('');
  const width = (text, size) => { let w = 0; for (const ch of text) w += glyph(size, ch).adv; return w; };
  let out;
  for (let size = 40; size >= 8; size -= 2) {
    const lines = []; let line = '';
    for (const word of words) {
      const candidate = `${line} ${word}`.trim();
      if (width(candidate, size) <= CANVAS - 4 || !line) line = candidate; else { lines.push(line); line = word; }
    }
    lines.push(line);
    const widths = lines.map(text => width(text, size)), widest = Math.max(...widths), step = SPACING[size];
    let top = Infinity, bottom = -Infinity, left = 0, right = 0;
    lines.forEach((text, i) => {
      let pen = 0;  // the rig measures the box with lines flush left; ink may reach past the last advance
      for (const ch of text) { const g = glyph(size, ch); top = Math.min(top, i * step + g.top); bottom = Math.max(bottom, i * step + g.bot); left = Math.min(left, pen + g.left); right = Math.max(right, pen + g.right); pen += g.adv; }
    });
    if (top === Infinity) top = bottom = 0;
    out = {size, lines, widths, widest, left, right, top, bottom, step};
    if (right - left <= CANVAS - 4 && bottom - top <= CANVAS - 4) break;
  }
  return out;
}
function drawOption(option) {  // the 96 x 96 picture, pixel for pixel as the rig draws it
  const lay = layoutText(option), pic = new Uint8Array(CANVAS * CANVAS).fill(255), mask = new Uint8Array(CANVAS * CANVAS);
  const x0 = (CANVAS - (lay.right - lay.left)) / 2 - lay.left, y0 = (CANVAS - (lay.bottom - lay.top)) / 2 - lay.top;
  lay.lines.forEach((text, i) => {
    const lx = x0 + (lay.widest - lay.widths[i]) / 2, ly = y0 + i * lay.step, X = Math.floor(lx), Y = Math.floor(ly);
    const row = L.ink.table[lay.size][(lx % 1 ? 2 : 0) + (ly % 1 ? 1 : 0)];
    // Half a pixel before zero, the library cuts the first row or column of the line. So does this.
    let firstX = -Infinity, firstY = -Infinity, pen = 0;
    if ((lx < 0 && lx % 1) || (ly < 0 && ly % 1)) {
      let lineLeft = Infinity, lineTop = Infinity, p = 0;
      for (const ch of text) { const g = row[ch.codePointAt(0) - 32]; if (g.w && g.h) { lineLeft = Math.min(lineLeft, p + g.ox); lineTop = Math.min(lineTop, g.oy); } p += glyph(lay.size, ch).adv; }
      if (lx < 0 && lx % 1) firstX = X + 1 + lineLeft;
      if (ly < 0 && ly % 1) firstY = Y + 1 + lineTop;
    }
    mask.fill(0);
    for (const ch of text) {
      const g = row[ch.codePointAt(0) - 32];
      for (let r = 0; r < g.h; r++) { const py = Y + g.oy + r; if (py < 0 || py >= CANVAS || py < firstY) continue;
        for (let c = 0; c < g.w; c++) { const px = X + pen + g.ox + c; if (px < 0 || px >= CANVAS || px < firstX) continue;
          const s = L.ink.bytes[g.at + r * g.w + c], at = py * CANVAS + px; mask[at] = s + Math.floor((mask[at] * (255 - s) + 127) / 255); } }
      pen += glyph(lay.size, ch).adv;
    }
    for (let at = 0; at < pic.length; at++) if (mask[at]) { const v = pic[at] * (255 - mask[at]) + 128; pic[at] = ((v >> 8) + v) >> 8; }
  });
  return pic;
}
function toCanvas(pic) {
  const cv = document.createElement('canvas'); cv.width = cv.height = CANVAS;
  const g = cv.getContext('2d'), im = g.createImageData(CANVAS, CANVAS);
  for (let i = 0; i < pic.length; i++) { im.data[i * 4] = im.data[i * 4 + 1] = im.data[i * 4 + 2] = pic[i]; im.data[i * 4 + 3] = 255; }
  g.putImageData(im, 0, 0); return cv;
}
function patches(pic) {  // one eye column sees a 3 x 3 patch: the library's box filter, across and then down
  const third = 1398101, half = 1 << 21, across = new Uint8Array(CANVAS * SMALL), out = new Float64Array(SMALL * SMALL);
  for (let r = 0; r < CANVAS; r++) for (let c = 0; c < SMALL; c++) { const p = r * CANVAS + c * 3; across[r * SMALL + c] = (half + (TRUNC[pic[p]] + TRUNC[pic[p + 1]] + TRUNC[pic[p + 2]]) * third) >> 22; }
  for (let r = 0; r < SMALL; r++) for (let c = 0; c < SMALL; c++) { const p = r * 3 * SMALL + c; out[r * SMALL + c] = ((half + (across[p] + across[p + SMALL] + across[p + 2 * SMALL]) * third) >> 22) / 255; }
  return out;
}
function ratesFor(seen, side) {  // dro/stimulus.py: local contrast within each cell's view, times the maximum rate
  return L.data[side].map(([index, weight]) => {
    let total = 0, mean = 0, spread = 0;  // the table's weights are rounded, so they are made to add up to one again
    for (let j = 0; j < index.length; j++) { total += weight[j]; mean += weight[j] * seen[index[j]]; }
    mean /= total;
    for (let j = 0; j < index.length; j++) spread += weight[j] * (seen[index[j]] - mean) ** 2;
    return MAX_RATE * clamp(Math.sqrt(spread / total) / 0.5, 0, 1);
  });
}
const average = list => list.reduce((s, v) => s + v, 0) / list.length;
function lensDraw(o) {
  const cv = $('lens-canvas-' + o), S = cv.parentElement.clientWidth;
  if (!S || !L.rate[o]) return;
  const ctx = fitCanvas(cv, S, S), col = C[o], cells = CELLS[L.eye], rates = L.rate[o][L.eye], glow = sprite(col);
  cv.style.height = '100%';
  ctx.clearRect(0, 0, S, S); ctx.imageSmoothingEnabled = false; ctx.drawImage(L.under[o], 0, 0, S, S);
  if (L.hover >= 0) {
    const [index, weight] = L.data[L.eye][L.hover], most = Math.max(...weight), p = S / SMALL;
    for (let j = 0; j < index.length; j++) {
      ctx.fillStyle = rgba('#efeae0', 0.05 + 0.45 * weight[j] / most);
      ctx.fillRect((index[j] % SMALL) * p, Math.floor(index[j] / SMALL) * p, p + 0.5, p + 0.5);
    }
  }
  ctx.globalCompositeOperation = 'lighter';
  for (let i = 0; i < cells.length; i++) {
    const base = rates[i] / MAX_RATE, r = S * (0.018 + 0.04 * base);
    ctx.globalAlpha = clamp(0.55 * base, 0, 1); ctx.drawImage(glow, cellX(cells[i]) * S - r, cellY(cells[i]) * S - r, r * 2, r * 2);
  }
  ctx.globalCompositeOperation = 'source-over'; ctx.fillStyle = col;
  for (let i = 0; i < cells.length; i++) {
    const base = rates[i] / MAX_RATE;
    ctx.globalAlpha = clamp(0.28 + 0.72 * base, 0, 1);
    ctx.beginPath(); ctx.arc(cellX(cells[i]) * S, cellY(cells[i]) * S, Math.max(1.2, S * (0.0045 + 0.008 * base)), 0, Math.PI * 2); ctx.fill();
  }
  ctx.globalAlpha = 1;
  if (L.hover >= 0) {
    const c = cells[L.hover]; ctx.strokeStyle = '#fffaf0'; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.arc(cellX(c) * S, cellY(c) * S, Math.max(6, S * 0.03), 0, Math.PI * 2); ctx.stroke();
  }
}
function lensUpdate() {
  if (!L.data || !L.ink) return;
  const text = {a: $('lens-a').value, b: $('lens-b').value};
  const label = {a: text.a.trim() || 'A', b: text.b.trim() || 'B'};
  for (const o of 'ab') {
    L.pic[o] = drawOption(text[o]);
    const shown = toCanvas(L.pic[o]), seen = patches(L.pic[o]);
    L.under[o] = dimmed(shown);
    L.rate[o] = {L: ratesFor(seen, 'L'), R: ratesFor(seen, 'R')};
    const tenth = v => Math.round(v * 10) / 10;  // rounded as the run log rounds: each eye first, then their mean
    L.mean[o] = tenth((tenth(average(L.rate[o].L)) + tenth(average(L.rate[o].R))) / 2);
    $('lens-rate-' + o).textContent = L.mean[o].toFixed(1);
    $('lens-thumb-' + o).getContext('2d').drawImage(shown, 0, 0);
    lensDraw(o);
  }
  const {a, b} = L.mean, total = a + b || 1;
  $('lens-bal-a').style.width = (a / total * 100) + '%'; $('lens-bal-b').style.width = (b / total * 100) + '%';
  const more = a > b ? 'a' : 'b', less = more === 'a' ? 'b' : 'a';
  const left = [...text.a + text.b].some(ch => !known(ch)) ? ' The font table on this page has only basic Latin letters, digits and punctuation; other characters are left out.' : '';
  $('lens-verdict').innerHTML = (a === b
    ? `A tie by the rig's contrast number: ${a.toFixed(1)} Hz each.`
    : `More contrast: <b style="color:${C[more]}">${esc(label[more])}</b>, ${L.mean[more].toFixed(1)} against ${L.mean[less].toFixed(1)} Hz. That is where the simulated brain usually turns. Only a real run can say.`) + left;
  lensCell();
}
function lensCell() {
  const n = CELLS[L.eye].length, eye = L.eye === 'L' ? 'left' : 'right';
  $('lens-cell').textContent = L.hover < 0 || !L.rate.a ? 'Point at a dot to see where that cell looks.'
    : `Cell ${L.hover + 1} of ${n} in the ${eye} eye looks at ${L.data[L.eye][L.hover][0].length} of the picture's 1,024 patches. There it would be driven at ${Math.round(L.rate.a[L.eye][L.hover])} Hz for A and ${Math.round(L.rate.b[L.eye][L.hover])} Hz for B.`;
}
function lensPoint(e) {
  if (!L.data) return;
  const box = e.currentTarget.getBoundingClientRect(), x = (e.clientX - box.left) / box.width, y = (e.clientY - box.top) / box.height;
  let best = -1, near = 0.09 ** 2;
  CELLS[L.eye].forEach((c, i) => { const d = (cellX(c) - x) ** 2 + (cellY(c) - y) ** 2; if (d < near) { near = d; best = i; } });
  if (best !== L.hover) { L.hover = best; lensDraw('a'); lensDraw('b'); lensCell(); }
}
async function lensInit() {
  if (L.ready) return; L.ready = true;
  const examples = [['cat', 'dog'], ['python', 'powershell'], ['yes', 'no'], ['stay', 'go'], ['tea', 'coffee'], ['hug a stranger', 'call home']];
  $('lens-examples').innerHTML = examples.map(([a, b], i) => `<button data-i="${i}">${esc(a)} / ${esc(b)}</button>`).join('');
  $('lens-examples').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; [$('lens-a').value, $('lens-b').value] = examples[+b.dataset.i]; lensUpdate(); });
  for (const o of 'ab') {
    $('lens-' + o).addEventListener('input', lensUpdate);
    const cv = $('lens-canvas-' + o);
    cv.addEventListener('pointermove', lensPoint); cv.addEventListener('pointerdown', lensPoint);
    cv.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && L.hover >= 0) { L.hover = -1; lensDraw('a'); lensDraw('b'); lensCell(); } });
  }
  document.querySelectorAll('[data-eye]').forEach(b => b.addEventListener('click', () => {
    L.eye = b.dataset.eye; L.hover = -1;
    document.querySelectorAll('[data-eye]').forEach(x => x.setAttribute('aria-pressed', x === b));
    lensDraw('a'); lensDraw('b'); lensCell();
  }));
  new ResizeObserver(() => { lensDraw('a'); lensDraw('b'); }).observe($('lens-canvas-a').parentElement);
  // Both tables are built into the page, so it opens from a file. A site would load them when this view opens.
  await new Promise(done => setTimeout(done));
  L.data = __LENS__; L.ink = readInk(__INK__); lensUpdate();
}
window.droLens = {layoutText, drawOption, patches, ratesFor, ready: () => !!(L.data && L.ink)};

/* ---------- 3. Pocket card ---------- */
const K = {i: 0, guess: null, right: 0, played: 0, raf: 0, ready: false};
const CARD_RUN_MS = 1700, CARD_GAP_MS = 500;
function cardNumbers(run, na, nb) {
  const half = Math.max(run.toward.a, run.toward.b, 12);
  $('card-na').textContent = na; $('card-nb').textContent = nb;
  $('card-fa').style.width = (na / half * 50) + '%'; $('card-fb').style.width = (nb / half * 50) + '%';
  $('card-bug').style.left = (50 + clamp((nb - na) / half, -1, 1) * 44) + '%';
}
function cardFinish() {
  const run = RUNS[K.i], won = run.choice === 'a' || run.choice === 'b' ? run.choice : null;
  cardNumbers(run, run.toward.a, run.toward.b);
  for (const o of 'ab') { $('card-' + o).classList.toggle('won', o === won); $('card-tag-' + o).textContent = [o === won ? "the fly's turn" : '', o === K.guess ? 'your guess' : ''].filter(Boolean).join('\n'); }
  K.played += 1; if (won && won === K.guess) K.right += 1;
  const lost = won === 'a' ? 'b' : 'a';
  const head = won ? `Dro turned to ${esc(run[won])}.` : 'Dro did not decide.';
  const you = !won ? 'Neither steering neuron fired, so nobody guessed this one.' : `${count(run.toward[won], 'steering spike')} against ${run.toward[lost]}. ${won === K.guess ? 'You saw it coming.' : `You said ${esc(run[K.guess])}.`}`;
  const why = !won ? '' : run.byInput === won ? 'The picture with more contrast won, as it usually does: the fly cannot read.' : 'The picture with less contrast won this time. It happens, and nobody tuned it away.';
  $('card-result').innerHTML = `<div class="big">${head}</div><p>${you}</p><p>${why}</p>`;
  $('card-tally').textContent = `You: ${K.right} of ${K.played}`;
  $('card-next').hidden = false;
}
function cardPlay() {
  const run = RUNS[K.i], start = performance.now(), total = 2 * CARD_RUN_MS + CARD_GAP_MS;
  const step = now => {
    const e = now - start, k = e < CARD_RUN_MS + CARD_GAP_MS ? 0 : 1;
    const tt = k ? clamp((e - CARD_RUN_MS - CARD_GAP_MS) / CARD_RUN_MS, 0, 1) * 1000 : clamp(e / CARD_RUN_MS, 0, 1) * 1000;
    const n = {a: 0, b: 0}, add = (trial, time) => { n[trial.left] += upTo(trial.steerL, time); n[trial.right] += upTo(trial.steerR, time); };
    add(run.trials[0], k ? 1000 : tt); if (k) add(run.trials[1], tt);
    cardNumbers(run, n.a, n.b);
    const trial = run.trials[k];
    $('card-result').innerHTML = `<div class="big">Run ${k + 1} of 2</div><p>${k ? 'The pictures swap eyes. ' : ''}Left eye: ${esc(run[trial.left])}. Right eye: ${esc(run[trial.right])}.</p>`;
    if (e < total) K.raf = requestAnimationFrame(step); else cardFinish();
  };
  if (reduced) cardFinish(); else K.raf = requestAnimationFrame(step);
}
function cardShow(i) {
  cancelAnimationFrame(K.raf);
  K.i = i; K.guess = null;
  const run = RUNS[i];
  $('card-date').textContent = run.id; $('card-pos').textContent = `${i + 1} / ${RUNS.length}`; $('card-q').textContent = run.question;
  for (const o of 'ab') {
    $('card-img-' + o).src = run.pic[o]; $('card-lab-' + o).textContent = run[o]; $('card-cap-' + o).textContent = run[o];
    $('card-' + o).disabled = false; $('card-' + o).classList.remove('won'); $('card-tag-' + o).textContent = 'tap to guess';
  }
  cardNumbers(run, 0, 0);
  $('card-result').innerHTML = '<p>Which picture will the simulated fly turn to?</p>';
  $('card-next').hidden = true;
}
function cardInit() {
  if (K.ready) return; K.ready = true;
  for (const o of 'ab') $('card-' + o).addEventListener('click', () => {
    K.guess = o; $('card-a').disabled = $('card-b').disabled = true;
    for (const p of 'ab') $('card-tag-' + p).textContent = p === o ? 'your guess' : '';
    cardPlay();
  });
  $('card-next').addEventListener('click', () => cardShow((K.i + 1) % RUNS.length));
  $('card-tally').textContent = 'You: 0 of 0';
  cardShow(0);
}

/* ---------- Switcher ---------- */
const VIEWS = {replay: replayInit, eyes: lensInit, card: cardInit};
function go(name, remember) {
  if (!VIEWS[name]) name = 'replay';
  document.querySelectorAll('[data-view]').forEach(s => { s.hidden = s.dataset.view !== name; });
  document.querySelectorAll('[data-go]').forEach(b => b.setAttribute('aria-selected', b.dataset.go === name));
  if (name !== 'replay') R.playing = false;
  if (remember) try { history.replaceState(null, '', '#' + name); } catch (error) { /* a preview may forbid it */ }
  VIEWS[name]();
}
readColors();
document.querySelectorAll('[data-go]').forEach(b => b.addEventListener('click', () => go(b.dataset.go, true)));
addEventListener('hashchange', () => go(location.hash.slice(1)));
const repaint = () => { readColors(); for (const key in sprites) delete sprites[key]; if (R.ready) replayKick(); lensDraw('a'); lensDraw('b'); };
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', repaint);
new MutationObserver(repaint).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
go(location.hash.slice(1));
})();
