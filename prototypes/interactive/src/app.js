(() => {
'use strict';
const DATA = __RUNS__;
const GLYPHS = __GLYPHS__;
const SPACING = __SPACING__;
const RUNS = DATA.runs, CELLS = DATA.cells;
const MAX_RATE = 150, CANVAS = 96, SMALL = 32;
const $ = id => document.getElementById(id);
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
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
const motion = matchMedia('(prefers-reduced-motion: reduce)');
let english = new URLSearchParams(location.search).get('lang') === 'en';
const tr = (ru, en) => english ? en : ru;
const fmt = value => value.toFixed(1).replace('.',tr(',', '.'));
const put = (id, value) => { $(id).textContent = value; };
const source = 'https://github.com/DemonazGH/Dro/blob/main/';
const deck = ['cat','yaml','call','python','stay','hug a stranger','ask','pizza']
  .map(label => RUNS.find(r => r.a === label));
const questions = [
  'Кот или собака?', 'YAML или JSON?', 'Позвонить или написать?', 'Python или PowerShell?',
  'Остаться или уйти?', 'Победа на последней секунде! Обнять незнакомца или позвонить домой?',
  'Спросить или поискать?', 'Пицца или салат?'
];
const labels = [...document.querySelectorAll('[data-en]')].map(el => [el,el.textContent]);
let index = 0, current = deck[0], guess = null, cardFrame = 0;
const answers = new Map();
const question = () => tr(questions[index], current.question);
const shortDate = () => current.id.split('-').reverse().join('.');
const date = () => new Date(current.id+'T12:00:00Z').toLocaleDateString(tr('ru-RU','en-GB'),
  {day:'2-digit', month:'short',year:'numeric', timeZone:'UTC'});
const outcome = run => run.choice === 'undecided'
  ? tr('Без решения','No decision') : tr('Выбор Dro — ','Dro chose ') + run[run.choice];

// Each pulse belongs to the image on its side at the time, including after the swap.
function totals(run, time = 2000) {
  const sums = {a:0, b:0};
  run.trials.forEach((trial, i) => {
    const t = time - i * 1000;
    if (t < 0) return;
    sums[trial.left] += upTo(trial.steerL, t);
    sums[trial.right] += upTo(trial.steerR, t);
  });
  return sums;
}

function updateScore() {
  let played = 0, right = 0, undecided = 0;
  for (const [run, pick] of answers) {
    if (run.choice === 'undecided') undecided++;
    else { played++; if (pick === run.choice) right++; }
  }
  Object.assign($('card-tally').dataset,{played,right,undecided});
  put('card-tally', tr(`Угадано ${right} из ${played}`, `${right} of ${played} correct`)
    + (undecided ? tr(` · без решения ${undecided}`,` · ${undecided} undecided`) : ''));
  [...$('dots').children].forEach((btn, i) => {
    const r = deck[i], attempted = answers.has(r);
    const state = !attempted ? '' : r.choice === 'undecided' ? 'tie' : answers.get(r)===r.choice ? 'right' : 'wrong';
    btn.dataset.answer = state;
    btn.setAttribute('aria-current',i===index);
    const status = {right:tr('верно','correct'),wrong:tr('мимо','missed'),tie:tr('без решения','undecided')};
    btn.setAttribute('aria-label', tr(questions[i],r.question)+(state ? ' '+status[state] : ''));
  });
}

function angleOf(sums) {
  const difference = sums.b - sums.a;
  return Math.sign(difference) * (22 + 37 * Math.tanh(Math.abs(difference) / 18));
}
function moveFly(sums) {
  const angle = angleOf(sums);
  $('fly').style.setProperty('--angle',angle+'deg');
  $('fly').style.setProperty('--shift', Math.sign(angle) * 13 + '%');
}
function cardState() {
  const done = answers.has(current);
  const pick = answers.get(current) || guess;
  for (const o of 'ab') {
    const el = $('card-'+o), won = done && current.choice === o;
    el.disabled = !!pick;
    el.dataset.picked = pick === o;
    el.dataset.won = won;
    const tag = !pick ? tr('Выбрать','Choose') :
      [pick === o ? tr('Ты','You') : '',won ? 'Dro' : ''].filter(Boolean).join(' + ');
    put('tag-'+o, done ? `${current.toward[o]}${tag ? ' · '+tag : ''}` : tag);
    el.setAttribute('aria-label', `${current[o]} · ${$('tag-'+o).textContent}`);
  }
  if (!done) {
    put('card-result', pick ? tr('Первая проба…','First trial…') :
      matchMedia('(pointer:coarse)').matches
        ? tr('Коснись картинки, чтобы выбрать','Tap a picture to guess')
        : tr('Выбери картинку или нажми A / B','Choose a picture or press A / B'));
    moveFly({a:0,b:0});
  } else {
    moveFly(current.toward);
    const correct = pick === current.choice;
    const undecided = current.choice === 'undecided';
    const title = document.createElement('strong');
    title.textContent = undecided ? tr('Ничья. Счёт игры не меняется.','No decision. Your score is unchanged.') :
      (correct ? tr('Верно! ','You got it! ') : tr('Мимо. ','Not this time. ')) + outcome(current) + '.';
    const explain = document.createElement('span');
    const {a,b} = current.toward;
    explain.textContent = tr(`Импульсы поворота · ${current.a} ${a} — ${b} ${current.b}`,
                              `Steering spikes · ${current.a} ${a} — ${b} ${current.b}`);
    const action = document.createElement('button');
    action.textContent = tr('Посмотреть этот запуск ↓','Watch this run ↓');
    action.onclick = () => {
      $('replay').open = true;
      $('replay-play').focus({preventScroll:true});
      $('replay').scrollIntoView({block:'start'});
      if (!motion.matches) play(true);
      else seek(2000);
    };
    $('card-result').replaceChildren(title,explain,action);
    if (answers.size === deck.length) {
      const again = document.createElement('button');
      again.textContent = tr('Сыграть заново','New game');
      again.onclick = () => { answers.clear(); selectRun(0); $('card-a').focus(); };
      $('card-result').append(again);
    }
  }
  updateScore();
}
function pickCard(o) {
  if (guess || answers.has(current)) return;
  guess = o; cardState();
  const start = performance.now();
  let swapped = false;
  function tick(now) {
    const elapsed = (now - start) / 1.1;
    if (elapsed >= 2300 || motion.matches) {
      answers.set(current,guess); guess = null; cardFrame = 0;
      cardState();
      return;
    }
    const second = elapsed >= 1300;
    if (!swapped && elapsed >= 1000) {
      swapped = true;
      put('card-result', tr('Вторая проба. Картинки меняются местами…','Second trial. The pictures swap eyes…'));
    }
    const sums = totals(current,second ? elapsed-300 : Math.min(1000,elapsed));
    for (const key of 'ab') put('tag-'+key,String(sums[key]));
    moveFly(sums);
    cardFrame = requestAnimationFrame(tick);
  }
  tick(start);
}
function presentCard() {
  put('card-pos',`${String(index+1).padStart(2,'0')} / 08`);
  put('card-date',shortDate());
  put('card-q',question());
  $('card-q').dataset.run = $('replay').dataset.run = current.id;
  for (const o of 'ab') $('pic-'+o).src = current.pic[o];
  cardState();
  signal();
}
function selectRun(i) {
  cancelAnimationFrame(cardFrame);
  guess = null;
  pause();
  $('replay').open = false;
  index = (i + deck.length) % deck.length;
  current = deck[index];
  $('log').href = source+'runs/'+current.id+'.json';
  presentCard();
  seek(0);
  prepare(current).then(() => renderReplay());
  setLens(current);
  showStep(0);
}

const L = {eye:'L', hover:-1, rate:{}, mean:{}, under:{}};
__OPTICS__
__REPLAY__
__LAB__
__DAY__

function localize() {
  document.documentElement.lang = tr('ru','en');
  document.title = tr('Dro · Куда повернёт муха?', 'Dro · Which way will the fly turn?');
  labels.forEach(([el, ru]) => { el.textContent = tr(ru, el.dataset.en); });
  $('lang').lang = tr('en','ru');
  put('lang',tr('EN','RU'));
  $('lang').setAttribute('aria-label',tr('English','Русский'));
  $('replay-scrub').setAttribute('aria-label',tr('Время двух проб, мс','Two trials, milliseconds'));
  for (const side of ['prev','next']) {
    const btn = $('card-'+side);
    btn.setAttribute('aria-label',btn.querySelector('span').textContent);
  }
}
$('lang').onclick = () => {
  english = !english;
  localize(); presentCard(); renderReplay(); lensUpdate(); showStep(jobIndex);
};
for (const o of 'ab') $('card-'+o).onclick = () => pickCard(o);
$('card-next').onclick = () => selectRun(index+1);
$('card-prev').onclick = () => selectRun(index-1);
deck.forEach((_,i) => {
  const dot = document.createElement('button');
  dot.onclick = () => selectRun(i);
  $('dots').append(dot);
});
document.addEventListener('keydown', e => {
  if (e.altKey || e.ctrlKey || e.metaKey || e.repeat || e.target.closest('input,textarea,select,[contenteditable]')) return;
  const r = $('fly').getBoundingClientRect();
  if (r.bottom < 0 || r.top > innerHeight) return;
  if (e.code === 'KeyA' || e.code === 'KeyB') pickCard(e.code === 'KeyA' ? 'a' : 'b');
});
readColors();
localize();
initReplay();
initLab();
selectRun(0);
if (location.hash === '#replay') $('replay').open = true;
})();
