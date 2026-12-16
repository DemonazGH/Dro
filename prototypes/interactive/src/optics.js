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
function ratesFor(seen, side) {
  // Match dro.stimulus.local_contrast, including the original weights' precision.
  // Compute E[x^2] - E[x]^2 before clipping very small negative variances.
  return L.data[side].map(([index, weight]) => {
    let mean = 0, secondMoment = 0;
    for (let j = 0; j < index.length; j++) {
      const brightness = seen[index[j]];
      mean += weight[j] * brightness;
      secondMoment += weight[j] * (brightness * brightness);
    }
    const variance = Math.max(0, secondMoment - mean * mean);
    return MAX_RATE * clamp(Math.sqrt(variance) / 0.5, 0, 1);
  });
}
const average = list => list.reduce((s, v) => s + v, 0) / list.length;
function roundHz(value) {
  // For nonnegative Hz, toFixed(1) matches Python round(value, 1) except
  // at exact quarter fractions. Only .25 and .75 are binary-exact ties
  // between tenths, and ties-to-even rounds .25 down and .75 up.
  return value % 1 === 0.25 ? Math.floor(value) + 0.2 : Number(value.toFixed(1));
}
function meanHz(leftRates, rightRates) {
  // dro.decide records a rounded mean per eye before it averages the two.
  return roundHz((roundHz(average(leftRates)) + roundHz(average(rightRates))) / 2);
}
