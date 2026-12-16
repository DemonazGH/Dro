// Compare what the page draws and computes with the Python rig, and look for page errors.
//   node prototypes/interactive/check.js /tmp/reference
// The folder comes from `export.py --reference`. Needs Playwright with Chromium.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
(async () => {
  const reference = process.argv[2];
  const pictures = JSON.parse(fs.readFileSync(path.join(reference, 'pictures.json')));
  const rates = JSON.parse(fs.readFileSync(path.join(reference, 'rates.json')));
  const browser = await chromium.launch(), url = 'file://' + path.join(__dirname, 'index.html');
  const errors = [];
  let failed = false;
  for (const [name, width, height] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
    const page = await browser.newPage({ viewport: { width, height } });
    page.on('console', m => { if (m.type() === 'error') errors.push(`${name}: ${m.text()}`); });
    page.on('pageerror', e => errors.push(`${name}: ${e.message}`));
    for (const view of ['replay', 'eyes', 'card']) {
      await page.goto(`${url}#${view}`); await page.reload(); await page.waitForTimeout(400);
      if (view === 'replay') { await page.click('#replay-play'); await page.waitForTimeout(600); }
      if (view === 'card') { await page.click('#card-b'); await page.waitForTimeout(4600); }
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (over > 0) { failed = true; console.log(`${name} ${view}: ${over} px wider than the screen`); }
    }
    if (name === 'desktop') {
      await page.goto(`${url}#eyes`); await page.waitForFunction(() => window.droLens.ready());
      const result = await page.evaluate(({ pictures, rates }) => {
        const mean = list => list.reduce((s, v) => s + v, 0) / list.length;
        let different = 0, worst = 0;
        for (const text of Object.keys(pictures)) {
          const picture = window.droLens.drawOption(text), seen = window.droLens.patches(picture);
          if (picture.some((v, i) => v !== pictures[text][i])) different++;
          ['L', 'R'].forEach((side, i) => { worst = Math.max(worst, Math.abs(mean(window.droLens.ratesFor(seen, side)) - rates[text][i])); });
        }
        return { texts: Object.keys(pictures).length, different, worst };
      }, { pictures, rates });
      console.log(`${result.texts} texts, ${result.different} pictures differ, largest difference of the mean input ${result.worst.toFixed(4)} Hz`);
      if (result.different || result.worst > 0.05) failed = true;
    }
    await page.close();
  }
  await browser.close();
  console.log(errors.length ? errors.join('\n') : 'no page errors');
  process.exit(failed || errors.length ? 1 : 0);
})();
