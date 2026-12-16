// Two trials, one clock. Pause time is never added to the simulated time.
const R = {time:0, playing:false, frame:0, last:0, hold:0};
function signal() {
  const cv = $('signal'), w = cv.clientWidth;
  if (!w) return;
  const g = fitCanvas(cv,w,56);
  g.clearRect(0,0,w,56);
  for (const [j,side] of ['L','R'].entries()) {
    const bins = current.trials[0]['relay'+side], peak = Math.max(...bins,1);
    const col = C[current.trials[0][j ? 'right' : 'left']];
    const start = j*w/2;
    g.strokeStyle = col; g.lineWidth = 2;
    bins.forEach((v,i)=>{
      const x = start + i*w/2/bins.length, y = 1+v/peak*24;
      g.globalAlpha = .65;
      g.beginPath(); g.moveTo(x,28-y); g.lineTo(x,28+y); g.stroke();
    });
  }
  g.globalAlpha = 1;
}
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
function drawColumn(ctx, run, k, side, box, tt, G) {
  const trial = run.trials[k], opt = side === 'L' ? trial.left : trial.right, col = C[opt], {x, y, s} = box;
  // What this eye is shown.
  rounded(ctx, x, y - 48, 36, 36, 7); ctx.fillStyle = C.paper; ctx.fill();
  ctx.save(); ctx.clip(); ctx.globalCompositeOperation = 'multiply'; ctx.imageSmoothingEnabled = false; ctx.drawImage(run.img[opt], x, y - 48, 36, 36); ctx.restore();
  ctx.textBaseline = 'alphabetic'; ctx.textAlign = 'left';
  ctx.font = `600 11px ${C.mono}`; ctx.fillStyle = C.muted; ctx.fillText(side === 'L' ? tr('ЛЕВЫЙ','LEFT') : tr('ПРАВЫЙ','RIGHT'), x + 46, y - 34);
  ctx.font = `600 15px ${C.sans}`; ctx.fillStyle = col; ctx.fillText(fitText(ctx, run[opt], s - 46), x + 46, y - 16);
  // The LC10a cells of this side, each where it looks.
  rounded(ctx, x, y, s, s, 12); ctx.fillStyle = C.stage2; ctx.fill(); ctx.strokeStyle = C.line; ctx.lineWidth = 1; ctx.stroke();
  ctx.save(); rounded(ctx, x, y, s, s, 12); ctx.clip();
  ctx.imageSmoothingEnabled = false; ctx.drawImage(run.under[opt], x, y, s, s);
  const cells = CELLS[side], rates = run.rate[side][opt], events = flicker(run, k, side), glow = sprite(col);
  const flash = cells.map((c, i) => !motion.matches && rates[i] > 0 ? Math.exp(-(tt - lastBefore(events[i], tt)) / 7) : 0);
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
  ctx.font = `600 10px ${C.mono}`; ctx.fillStyle = C.muted; ctx.fillText(`${cells.length} LC10a`, x + 10, y + s - 10);
  // The rest of this half of the brain, and its steering neuron, on one time axis.
  const cy = G.chartY, px = x + tt / 1000 * s;
  ctx.fillStyle = C.muted; ctx.fillText(fitText(ctx, tr('АКТИВНОСТЬ','ACTIVITY'), s), x, cy + 9);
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
  ctx.fillStyle = C.muted; ctx.fillText('DNa02', x, cy + 73);
  ctx.textAlign = 'right'; ctx.fillStyle = col; ctx.font = `600 11px ${C.mono}`; ctx.fillText(String(n), x + s, cy + 73); ctx.textAlign = 'left';
  rounded(ctx, x, y2, s, 18, 4); ctx.fillStyle = C.stage2; ctx.fill();
  ctx.lineWidth = 1.5;
  for (let j = 0; j < n; j++) {
    const sx = x + spikes[j] / 1000 * s; ctx.strokeStyle = rgba(col, 0.5 + 0.5 * Math.exp(-(tt - spikes[j]) / 60));
    ctx.beginPath(); ctx.moveTo(sx, y2 + 2); ctx.lineTo(sx, y2 + 16); ctx.stroke();
  }
  if (tt > 0 && tt < 1000) { ctx.strokeStyle = 'rgba(239,234,224,.4)'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(px, cy + 14); ctx.lineTo(px, y2 + 18); ctx.stroke(); }
  return n;
}
function drawReplay() {
  const cv = $('replay-canvas'), w = cv.clientWidth;
  if (!w || !current.img) return;
  const wide = w >= 565, gap = 14, top = 56;
  const size = Math.floor(wide ? Math.min(w*.285,245) : Math.min((w-gap)/2,200));
  const chartY = size + top + 14, flyer = wide ? Math.min(196,w*.24) : 88;
  const h = chartY + (wide ? 103 : 108+flyer);
  const x = wide ? 0 : (w-gap-2*size)/2;
  const ctx = fitCanvas(cv,w,h);
  ctx.clearRect(0,0,w,h);
  const second = R.time >= 1000 && !R.hold;
  const k = second ? 1 : 0, tt = R.time - k*1000;
  const left = drawColumn(ctx,current,k,'L',{x,y:top,s:size},tt,{chartY});
  const right = drawColumn(ctx,current,k,'R',{x:w-size-x,y:top,s:size},tt,{chartY});
  const img = $('replay-fly');
  img.style.left = '50%';
  img.style.top = (wide ? h*.46 : h-flyer/2)+'px';
  img.style.width = flyer+'px';
  img.style.setProperty('--angle',angleOf({a:left,b:right})+'deg');
  ctx.textAlign = 'center'; ctx.fillStyle = C.muted; ctx.font = '14px '+C.sans;
  if (wide) ctx.fillText(tr('Проба ','Trial ')+(k+1), w/2, h*.46+flyer*.75,w*.3);
}
function finalState() {
  const r = current;
  $('replay-final').dataset.choice = r.choice;
  put('decision',outcome(r));
  const earlier = tr(`Входной сигнал · ${r.a} ${fmt(r.input.a)} Гц, ${r.b} ${fmt(r.input.b)} Гц.`,
                     `Mean input · ${r.a} ${fmt(r.input.a)} Hz, ${r.b} ${fmt(r.input.b)} Hz.`);
  const explanation = r.choice === 'undecided'
    ? tr('Итог по импульсам одинаковый.', 'Both images received equal spike totals.')
    : r.choice === r.byInput
      ? tr('Победила более контрастная картинка.', 'The higher-contrast picture won.')
      : tr('На этот раз победила менее контрастная картинка.', 'The lower-contrast picture won this time.');
  put('contrast',earlier+' '+explanation);
  const rows = r.trials.map((trial,i) => {
    const n = {[trial.left]: trial.steerL.length, [trial.right]: trial.steerR.length};
    return `<tr><th scope="row">${tr('Проба','Trial')} ${i+1}</th><td>${n.a}</td><td>${n.b}</td></tr>`;
  });
  $('sums').innerHTML = `<thead><tr><th>${tr('Импульсы','Spikes')}</th><th class="a">${esc(r.a)}</th><th class="b">${esc(r.b)}</th></tr></thead>
    <tbody>${rows.join('')}</tbody><tfoot><tr><th scope="row">${tr('Итог','Total')}</th><td>${r.toward.a}</td><td>${r.toward.b}</td></tr></tfoot>`;
}
function playLabel() {
  const label = R.playing ? tr('Пауза','Pause') : R.time===2000 ? tr('Ещё раз','Replay') : tr('Пуск','Play');
  if ($('replay-play').textContent !== label) put('replay-play',label);
}
function renderReplay() {
  const done = R.time === 2000, k = R.time>=1000 && !R.hold ? 1 : 0;
  const trial = current.trials[k];
  $('replay-scrub').value = Math.floor(R.time);
  put('clock',`${(R.time/1000).toFixed(2)} / 2.00 ${tr('с','s')}`);
  $('replay-stage').hidden = done;
  $('replay-final').hidden = !done;
  if (done) finalState();
  else if ($('replay').open) drawReplay();
  const status = done ? tr('Итог двух проб','Both trials combined')
    : R.hold ? tr('Теперь поменяем картинки местами','Now the images swap sides')
    : tr(`Проба ${k+1} · слева ${current[trial.left]}, справа ${current[trial.right]}`,
         `Trial ${k+1} · left ${current[trial.left]}, right ${current[trial.right]}`);
  if ($('replay-status').textContent !== status) put('replay-status',status);
  playLabel();
}
function pause() {
  R.playing = false;
  cancelAnimationFrame(R.frame);
  playLabel();
}
function seek(time) {
  pause();
  R.time = time; R.hold = 0;
  renderReplay();
}
function play(restart = false) {
  if (restart || R.time === 2000) seek(0);
  pause();
  R.playing = true; R.last = performance.now();
  function frame(now) {
    if (!R.playing) return;
    const dt = Math.min(80,now-R.last);
    R.last = now;
    if (R.hold) R.hold = Math.max(0,R.hold-dt);
    else {
      const wasFirst = R.time < 1000;
      R.time = Math.min(2000,R.time+dt/4.5);
      if (wasFirst && R.time>=1000) { R.time = 1000; R.hold = 950; }
    }
    if (R.time===2000) pause();
    renderReplay();
    if (R.playing) R.frame = requestAnimationFrame(frame);
  }
  R.frame = requestAnimationFrame(frame);
}
function initReplay() {
  $('replay-fly').src = $('fly').src;
  $('replay-play').onclick = () => R.playing ? pause() : play();
  $('replay-scrub').oninput = e => seek(e.target.valueAsNumber);
  $('replay-again').onclick = () => seek(0);
  // A direct click on the play symbol starts the replay once the panel is in view.
  $('replay-toggle').addEventListener('click', () => {
    if ($('replay').open) return;
    requestAnimationFrame(() => {
      if (!$('replay').open) return;
      $('replay').scrollIntoView({block:'start'});
      if (!motion.matches && R.time===0) play();
    });
  });
  $('replay').ontoggle = () => {
    if (!$('replay').open) pause();
    renderReplay();
  };
  document.addEventListener('visibilitychange',() => { if (document.hidden) pause(); });
  new IntersectionObserver(([entry]) => { if (!entry.isIntersecting) pause(); }).observe($('replay'));
  const resize = new ResizeObserver(() => { signal(); if ($('replay').open) renderReplay(); });
  resize.observe($('replay'));
}
