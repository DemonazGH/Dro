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
function lensPoint(e) {
  if (!L.data) return;
  const box = e.currentTarget.getBoundingClientRect(), x = (e.clientX - box.left) / box.width, y = (e.clientY - box.top) / box.height;
  let best = -1, near = 0.09 ** 2;
  CELLS[L.eye].forEach((c, i) => { const d = (cellX(c) - x) ** 2 + (cellY(c) - y) ** 2; if (d < near) { near = d; best = i; } });
  if (best >= 0 && best !== L.hover) highlight(best);
}
function highlight(i) {
  L.hover = i;
  $('lens-index').value = i+1;
  for (const o of 'ab') lensDraw(o);
  const hz = key => L.rate[key] ? Math.round(L.rate[key][L.eye][i]) : '—';
  const label = `№${i+1} · A ${hz('a')} / B ${hz('b')} ${tr('Гц','Hz')}`;
  $('lens-index').setAttribute('aria-valuetext',label);
  put('lens-cell',label);
}
function lensError(text) {
  if (!text.trim()) return tr('Введи слово','Enter a word');
  if (![...text].every(known)) return tr('Введи слово латиницей без диакритики','Use basic Latin characters');
  const box = layoutText(text);
  if (box.right-box.left>CANVAS || box.bottom-box.top>CANVAS)
    return tr('Сократи надпись','Shorten the text');
  return '';
}
function lensUpdate() {
  const values = {a:$('lens-a').value,b:$('lens-b').value};
  const recorded = RUNS.find(r => r.a===values.a && r.b===values.b);
  for (const o of 'ab') {
    const input = $('lens-'+o), issue = lensError(values[o]);
    input.setAttribute('aria-invalid',!!issue);
    put('error-'+o,issue);
    if (issue) {
      L.rate[o] = null;
      const canvas = $('lens-canvas-'+o);
      canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
      put('lens-rate-'+o,'—');
      continue;
    }
    const pic = drawOption(values[o]), seen = patches(pic);
    L.under[o] = dimmed(toCanvas(pic));
    L.rate[o] = {L:ratesFor(seen,'L'),R:ratesFor(seen,'R')};
    L.mean[o] = recorded ? recorded.input[o] : meanHz(L.rate[o].L,L.rate[o].R);
    put('lens-rate-'+o,fmt(L.mean[o]));
  }
  highlight($('lens-index').valueAsNumber-1);
  const {a,b} = L.mean;
  const more = !L.rate.a || !L.rate.b ? 'invalid' : a===b ? 'tie' : a>b ? 'a' : 'b';
  $('lens-verdict').dataset.choice = more;
  const message = more==='invalid' ? tr('Для сравнения нужны две картинки.','Enter two valid pictures to compare.')
    : more==='tie' ? tr('Средние сигналы одинаковы.','Both mean inputs are equal.')
    : tr(`Сильнее входной сигнал у «${values[more]}».`, `“${values[more]}” produces the stronger input.`);
  clearTimeout(L.notice);
  L.notice = setTimeout(()=>put('lens-verdict',message),210);
  const note = $('archive-note');
  note.replaceChildren();
  if (recorded) {
    const words = recorded.choice === 'undecided'
      ? tr('В архивном запуске у Dro ничья.', 'Dro had no preference in the archived run.')
      : tr(`В архивном запуске Dro выбрала «${recorded[recorded.choice]}».`,
           `In the archived run, Dro chose “${recorded[recorded.choice]}”.`);
    const detail = recorded.a === 'yaml' ? tr(' При проверке пары JSON победил в 19 из 20 запусков.', ' JSON won 19 of 20 screening runs.') : '';
    note.textContent = words + ' ' + `${recorded.a} ${recorded.toward.a} — ${recorded.toward.b} ${recorded.b}.` + detail;
    const link = document.createElement('a');
    link.href = source+'runs/'+recorded.id+'.json';
    link.target = '_blank'; link.rel = 'noopener';
    link.textContent = tr('Проверить по журналу ↗','Check the run log ↗');
    note.append(link);
  } else {
    note.textContent = tr('У 30 из 34 устойчивых пар в первом тесте побеждала более контрастная картинка. У своей пары ты видишь только вход модели.',
      'In the initial test, stronger contrast won in 30 of 34 repeatable pairs. Your own words show only the model input.');
  }
}
function setLens(run) {
  for (const o of 'ab') $('lens-'+o).value = run[o];
  lensUpdate();
}
function initLab() {
  L.data = __LENS__;
  L.ink = readInk(__INK__);
  $('use-card').onclick = () => setLens(current);
  $('yaml').onclick = () => setLens(deck[1]);
  $('lens-index').oninput = e => highlight(e.target.valueAsNumber-1);
  for (const key of 'ab') {
    $('lens-'+key).oninput = lensUpdate;
    const cv = $('lens-canvas-'+key);
    cv.onpointermove = cv.onpointerdown = lensPoint;
  }
  document.querySelectorAll('[data-eye]').forEach(btn => btn.onclick = () => {
    L.eye = btn.dataset.eye;
    document.querySelectorAll('[data-eye]').forEach(b=>b.setAttribute('aria-pressed',b===btn));
    $('lens-index').max = CELLS[L.eye].length;
    highlight(Math.min(L.hover,CELLS[L.eye].length-1));
  });
  const resize = new ResizeObserver(() => { for (const o of 'ab') lensDraw(o); });
  resize.observe($('lens-canvas-a').parentElement);
  window.droLens = {layoutText,drawOption,patches,ratesFor,meanHz,ready:()=>!!L.ink};
}
