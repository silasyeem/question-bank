const assert = require('node:assert/strict');
const { resolve, join } = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

async function run(folder) {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 850 } });
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => {
      if (!/^(file|blob|data):/.test(r.url())) errors.push('External request ' + r.url());
    });
    page.setDefaultTimeout(8000);
    await page.goto(pathToFileURL(join(folder, 'index.html')).href);
    const cards = page.locator('article[data-id]');
    assert.equal(await cards.count(), 3);
    await page.locator('#review').selectOption('warnings');
    assert.equal(await cards.count(), 2);
    await page.click('#reset');
    await page.fill('#search', 'cyclist');
    assert.equal(await cards.count(), 1);
    await page.click('article[data-id="speed/1"] .whole');
    await page.click('#reset');
    await page.locator('#paper').selectOption('trolley');
    await page.click('#transcript');
    await page.locator('article .preview img').evaluateAll(images => Promise.all(images.map(i => i.decode())));
    assert.equal(await page.locator('article .preview img').count(), 1);
    await page.click('article[data-id="trolley/1"] [data-part="b"]');
    await page.click('#list li:last-child .up');
    await page.fill('#title', 'Motion practice');
    await page.screenshot({ path: join(folder, 'worksheet.png') });
    await page.fill('#title', 'Motion & graphs <test>');
    await page.reload();
    assert.equal(await page.locator('#list li:first-child').getAttribute('data-id'), 'trolley/1');
    assert.equal(await page.locator('#list li').count(), 2);
    await page.click('#transcript');
    await page.screenshot({ path: join(folder, 'desktop.png'), fullPage: true });
    for (const type of ['student', 'teacher']) {
      const download = page.waitForEvent('download');
      await page.click('#' + type);
      await (await download).saveAs(join(folder, type + '.docx'));
    }
    await page.setViewportSize({width: 390, height: 844});
    await page.click('#original');
    await page.screenshot({ path: join(folder, 'mobile.png'), fullPage: true });
    assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    await page.click('#clear');
    assert(await page.locator('#student').isDisabled());
    assert.deepEqual(errors, []);
    console.log('Offline search, filters, SVG, part selection, reorder, persistence and both downloads passed.');
  } finally {
    await browser.close();
  }
}

run(resolve(process.argv[2])).catch(error => { console.error(error); process.exitCode = 1; });
