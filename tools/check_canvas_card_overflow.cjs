// Run with Playwright installed: node tools/check_canvas_card_overflow.cjs path/to/workflow-map.html
const assert = require('node:assert/strict');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

async function checkCards(page, file) {
  await page.goto(pathToFileURL(path.resolve(file)).href);
  const cards = page.locator('#rail > article');
  assert.ok(await cards.count(), 'Expected a rendered canvas card');
  const overflowing = await cards.evaluateAll(cards => cards.flatMap(card => {
    const hasScrollArea = card.scrollWidth > card.clientWidth || card.scrollHeight > card.clientHeight;
    const scrollbarsEnabled = ['auto', 'scroll'].includes(getComputedStyle(card).overflowX);
    return hasScrollArea || scrollbarsEnabled ? [card.innerText.slice(0, 60)] : [];
  }));
  assert.deepEqual(overflowing, [], file + ' at ' + JSON.stringify(page.viewportSize()));
  for (const card of await page.locator('#rail > article[id^="stage-"]').all()) {
    assert.equal(await card.locator('h2 + ol').count(), 1, 'Expected the list immediately after the title');
    const list = await card.locator('ol').boundingBox();
    const button = await card.locator('.copy').boundingBox();
    const hint = await card.locator('.hint').boundingBox();
    assert.ok(button.y >= list.y + list.height + 28, 'Expected space above the copy button');
    assert.ok(hint.x >= button.x + button.width && Math.abs(hint.y - button.y) < 1,
      'Expected the chat hint to the right of the copy button with their top edges aligned');
  }
  const gap = page.locator('#rail > .stage-gap.linked').first();
  if (await gap.count()) {
    assert.ok(await gap.evaluate(el => {
      const bounds = el.getBoundingClientRect();
      const left = el.previousElementSibling.getBoundingClientRect().right;
      const right = el.nextElementSibling.getBoundingClientRect().left;
      return bounds.width > 0 && Math.abs(bounds.left - left) < 1 && Math.abs(bounds.right - right) < 1;
    }), 'Expected connector to fit between cards');
  }
  await page.locator('main').focus();
  const before = await cards.first().boundingBox();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowDown');
  const after = await cards.first().boundingBox();
  assert.ok(after.x < before.x && after.y < before.y, 'Expected the canvas to pan on both axes');
}

(async () => {
  const files = process.argv.slice(2);
  assert.ok(files.length, 'Supply a rendered canvas HTML file');
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage();
    for (const [width, height] of [[320, 520], [430, 640], [480, 830], [900, 720], [1280, 900]]) {
      await page.setViewportSize({ width, height });
      for (const file of files) await checkCards(page, file);
    }
    console.log('Passed card overflow and canvas panning at five viewport sizes:', files.join(', '));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
