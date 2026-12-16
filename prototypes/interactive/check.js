// node prototypes/interactive/check.js [reference-directory]
// Put Playwright on NODE_PATH if needed. PLAYWRIGHT_EXECUTABLE_PATH selects a local Chromium.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const read = (dir, name) => JSON.parse(fs.readFileSync(path.join(dir, name + '.json'), 'utf8'));
const { runs, cells } = read(path.join(__dirname, 'tables'), 'runs');
const first = runs.find(r => r.a === 'cat' && r.b === 'dog');
const url = pathToFileURL(path.join(__dirname, 'index.html')).href;

async function fits(page, stage) {
  const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  assert.ok(extra <= 0, stage + ' overflows horizontally by ' + extra + ' px');
}

async function cards(page, fullDeck) {
  const seen = new Set();
  const question = page.locator('#card-q');
  const next = page.locator('#card-next');
  assert.equal(await question.getAttribute('data-run'), first.id);
  let right = 0, played = 0, undecided = 0;
  for (let i = 0; i < (fullDeck ? 8 : 1); i++) {
    const id = await question.getAttribute('data-run');
    const run = runs.find(r => r.id === id);
    assert.ok(run && !seen.has(id), 'Unknown or repeated question ' + id);
    assert.equal(await page.locator('#replay').getAttribute('data-run'), id, 'Replay out of sync');
    seen.add(id);
    const guess = i === 0 || run.choice === 'undecided' ? 'a' : run.choice;
    await page.click('#card-' + guess);
    await page.waitForFunction(count => {
      const { played, undecided } = document.querySelector('#card-tally').dataset;
      return Number(played) + Number(undecided) >= count;
    }, i + 1);
    if (run.choice === 'undecided') undecided++;
    else played++;
    if (guess === run.choice) right++;
    const score = await page.locator('#card-tally').evaluate(({ dataset: d }) =>
      [Number(d.right), Number(d.played), Number(d.undecided)]);
    assert.deepEqual(score, [right, played, undecided], 'Tally after ' + id);
    await fits(page, 'Card ' + id);
    await replay(page, run, i === 0);
    await next.click();
    await page.waitForFunction(old => document.querySelector('#card-q').dataset.run !== old, id);
  }
  if (fullDeck) assert.equal(await question.getAttribute('data-run'), first.id, 'Deck did not wrap');
}

async function replay(page, recorded, play) {
  const panel = page.locator('details#replay');
  assert.equal(await panel.evaluate(el => el.open), false);
  await page.click('#replay-toggle');
  assert.equal(await panel.getAttribute('data-run'), recorded.id);
  const scrub = page.locator('#replay-scrub');
  assert.deepEqual(await scrub.evaluate(el => [Number(el.min), Number(el.max)]), [0, 2000]);
  await scrub.press('Home');
  if (play) {
    await page.click('#replay-play');
    await page.waitForFunction(() => document.querySelector('#replay-scrub').valueAsNumber > 0);
  }
  await scrub.press('End');
  const final = page.locator('#replay-final');
  await final.waitFor({ state: 'visible' });
  assert.equal(await final.getAttribute('data-choice'), recorded.choice);
  const numbers = (await final.innerText()).match(/\d+/g)?.map(Number) || [];
  for (const n of Object.values(recorded.toward)) {
    assert.ok(numbers.includes(n), 'Missing steering total ' + n + ' in ' + recorded.id);
    numbers.splice(numbers.indexOf(n), 1);
  }
  await fits(page, 'Replay');
}

async function lens(page) {
  await page.locator('#eyes').scrollIntoViewIfNeeded();
  await page.waitForFunction(() => window.droLens?.ready());
  const set = async (a, b, choice) => {
    await page.fill('#lens-a', a);
    await page.fill('#lens-b', b);
    await page.locator('#lens-verdict[data-choice="' + choice + '"]').waitFor();
  };
  await set('кошка', 'dog', 'invalid');
  await set('', 'dog', 'invalid');
  await set('W'.repeat(40), 'dog', 'invalid');
  await set('a heart', 'a maze', 'tie');
  await set('dog', 'dog', 'tie');
  // The recorded steering choice for call/text goes against the input.
  for (const run of [runs.find(r => r.a === 'call'), first]) {
    await set(run.a, run.b, run.byInput);
    for (const key of ['a', 'b']) {
      const rate = await page.locator('#lens-rate-' + key).innerText();
      assert.equal(Number(rate.replace(',', '.')), run.input[key], 'Displayed mean for ' + run[key]);
    }
  }
  const index = page.locator('#lens-index');
  for (const eye of ['R', 'L']) {
    const button = page.locator('[data-eye="' + eye + '"]');
    await button.click();
    assert.equal(await button.getAttribute('aria-pressed'), 'true');
    assert.equal(Number(await index.getAttribute('max')), cells[eye].length);
  }
  await index.press('End');
  assert.ok(await index.evaluate(el => el.valueAsNumber === Number(el.max) && Number(el.max) > Number(el.min)));
  await index.press('Home');
  assert.ok(await index.evaluate(el => el.valueAsNumber === Number(el.min)));
  await fits(page, 'Eyes');
}

async function compare(page, dir) {
  const pictures = read(dir, 'pictures'), rates = read(dir, 'rates'), display = read(dir, 'display');
  const labels = Object.keys(pictures).sort();
  assert.ok(labels.length, 'Empty reference');
  assert.deepEqual(Object.keys(rates).sort(), labels);
  assert.deepEqual(Object.keys(display).sort(), labels);
  let worst = 0;
  // Keep the 96 x 96 images out of Playwright's per-element argument serialization.
  for (let i = 0; i < labels.length; i += 40) {
    const batch = labels.slice(i, i + 40).map(label => [label, pictures[label]]);
    const results = await page.evaluate(json => {
      const { drawOption, patches, ratesFor, meanHz } = window.droLens;
      const mean = values => values.reduce((a, b) => a + b, 0) / values.length;
      return JSON.parse(json).map(([label, pixels]) => {
        const pic = drawOption(label), seen = patches(pic);
        const left = ratesFor(seen, 'L'), right = ratesFor(seen, 'R');
        const same = pic.length === pixels.length && pic.every((v, j) => v === pixels[j]);
        return { label, same, counts: [left.length, right.length], hz: [mean(left), mean(right)], shown: meanHz(left, right) };
      });
    }, JSON.stringify(batch));
    for (const { label, same, counts, hz, shown } of results) {
      assert.ok(same, 'Picture differs for ' + JSON.stringify(label));
      assert.deepEqual(counts, [cells.L.length, cells.R.length]);
      for (let eye = 0; eye < 2; eye++) {
        const error = Math.abs(hz[eye] - rates[label][eye]);
        assert.ok(error <= 1e-8, JSON.stringify(label) + ' mean differs by ' + error + ' Hz');
        worst = Math.max(worst, error);
      }
      assert.equal(shown, display[label], 'Rounded mean for ' + JSON.stringify(label));
    }
  }
  console.log(labels.length + ' exact pictures and displayed means. Maximum eye mean error ' + worst + ' Hz.');
}

async function check(browser, width, height, phone, reference) {
  const page = await browser.newPage({ viewport: { width, height }, hasTouch: phone, isMobile: phone,
    reducedMotion: phone ? 'reduce' : 'no-preference' });
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(e.message));
  await page.route(/^https?:/i, route => {
    errors.push('Unexpected request ' + route.request().url());
    return route.abort();
  });
  try {
    await page.goto(url);
    for (const id of ['card', 'replay', 'eyes', 'day']) await page.locator('#' + id).waitFor();
    await fits(page, 'Initial page');
    assert.equal(await page.locator('html').getAttribute('lang'), 'ru');
    const heading = await page.locator('h1').innerText();
    await page.click('#lang');
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
    assert.notEqual(await page.locator('h1').innerText(), heading);
    await fits(page, 'English page');
    await page.click('#lang');
    assert.equal(await page.locator('html').getAttribute('lang'), 'ru');
    assert.equal(await page.locator('h1').innerText(), heading);
    if (!phone) {
      await page.click('#replay-toggle');
      await page.waitForFunction(() => document.getElementById('replay-scrub').valueAsNumber > 0);
      await page.click('#replay-toggle');
      await page.waitForFunction(() => document.getElementById('replay-play').textContent === 'Пуск');
      const time = await page.inputValue('#replay-scrub');
      await page.click('#replay-toggle');
      await page.waitForTimeout(150);
      assert.equal(await page.inputValue('#replay-scrub'), time, 'Playback resumed without asking');
      assert.equal(await page.innerText('#replay-play'), 'Пуск');
      await page.click('#replay-toggle');
    }
    await cards(page, phone);
    await lens(page);
    for (const step of [1, 2, 3, 0]) {
      const button = page.locator('[data-step="' + step + '"]');
      await button.click();
      assert.equal(await button.getAttribute('aria-pressed'), 'true');
      assert.equal(await page.locator('[data-step][aria-pressed=true]').count(), 1);
      await fits(page, 'Step ' + step);
    }
    if (reference) await compare(page, reference);
    assert.deepEqual(errors, [], 'Browser errors or network requests');
    console.log(width + ' x ' + height + ' passed');
  } finally {
    if (errors.length) console.error(errors.join('\n'));
    await page.close();
  }
}

(async () => {
  assert.equal(runs.length, 8);
  const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH || undefined });
  try {
    await check(browser, 1280, 900, false, process.argv[2]);
    await check(browser, 390, 844, true);
    await check(browser, 320, 680, true);
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
