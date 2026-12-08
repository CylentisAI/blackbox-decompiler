// Run with Playwright and Chrome available. Supply a generated case map as an optional argument.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');

(async () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'chat-canvas-'));
  const shell = fs.readFileSync(path.join(__dirname, '../assets/workflow-canvas/canvas.html'), 'utf8');
  const sample = {
    groups: [{key:'one', title:'Define the offer', deliver:'Offer overview',
      nodes:{in:{}, O1:{answer:'A single book'}, O2:{}, end:{}}}],
    records: {O1:{title:'What is sold?',description:'The scoped offer.'}, O2:{title:'What does it cost?',description:'The applicable price.',markdown:'## Offer terms\n\nRecord **who qualifies**.\n\n- Include the term.'}},
    workflows:[{key:'book',title:'Book research',stages:['one']}],
    outputs:{one:{label:'Offer overview',href:'overview.md'}}
  };
  const input = path.join(root, 'map.html');
  const render = () => fs.writeFileSync(input, shell.replace('__WORKFLOW_DATA__', JSON.stringify(sample)));
  const browser = await chromium.launch({channel:'chrome'});
  try {
    const page = await browser.newPage({viewport:{width:420,height:670}});
    await page.addInitScript(() => Object.defineProperty(navigator, 'clipboard', {
      value:{writeText: async text => {window.copiedPrompt = text;}}
    }));
    render();
    await page.goto(pathToFileURL(input).href);
    const rows = page.locator('.row');
    await rows.first().click();
    assert.equal(await page.locator('#detail').innerText(),'The scoped offer.');
    assert.equal(await page.locator('#detail-note').innerText(),'A single book');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('article a.output').count(),0);
    await rows.nth(1).click();
    assert.equal(await page.locator('#detail').innerText(),'The applicable price.');
    assert.equal(await page.locator('#detail-note h3').innerText(),'Offer terms');
    assert.equal(await page.locator('#detail-note strong').innerText(),'who qualifies');
    assert.equal(await page.locator('#detail-note li').count(),1);
    await page.keyboard.press('Escape');
    await page.getByRole('button',{name:'Copy prompt'}).click();
    assert.match(await page.evaluate(()=>window.copiedPrompt),/1\. What is sold\?/);
    assert.equal(await page.locator('.tick.pending').count(),1);
    sample.groups[0].nodes.O2.answer='AUD 12';
    render();
    await page.reload();
    assert.equal(await page.locator('.tick.pending').count(),0);
    assert.equal(await page.locator('article a.output').getAttribute('href'),'overview.md');
    sample.records.O1.check='Compare the offer to the agreed scope.';
    sample.records.O1.onFail='Return to the offer brief.';
    sample.verificationEvidence={O1:{href:'review.md',observation:'The book matches the scope.'}};
    render();
    await page.reload();
    assert.equal(await page.locator('.tick.done').count(),1);
    assert.equal(await page.locator('article a.output').count(),0);
    await rows.first().click();
    assert.match(await page.locator('#detail-note').innerText(),/Return to the offer brief/);
    assert.equal(await page.getByRole('link',{name:'Verification evidence'}).getAttribute('href'),'review.md');
    await page.keyboard.press('Escape');
    await page.getByRole('button',{name:'Copy prompt'}).click();
    assert.match(await page.evaluate(()=>window.copiedPrompt),/Compare the offer to the agreed scope/);
    for(const file of process.argv.slice(2)){
      await page.goto(pathToFileURL(path.resolve(file)).href);
      assert.equal(await page.locator('input,textarea,[contenteditable="true"],[role="checkbox"]').count(),0);
      for(const [index,card] of (await page.locator('article[id^="stage-"]').all()).entries()){
        assert.equal(await card.locator(':scope > small').innerText(),'Stage '+(index+1));
        // Move the shared rail to the card just as following a stage deep link would.
        const stageId=(await card.getAttribute('id')).slice('stage-'.length);
        await page.evaluate(id=>{location.hash=id;},stageId);
        await page.waitForFunction(id=>Math.abs(document.getElementById('stage-'+id).getBoundingClientRect().left-16)<1,stageId);
        assert.equal(await card.locator('.row .number').count(),0);
        for (const row of await card.locator('.row').all()) {
          assert.equal(await row.locator('.tick').innerText(),'✓');
          assert.equal(await row.evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(41, 73, 104)');
        }
        await card.getByRole('button',{name:'Copy prompt'}).click();
        assert.ok((await page.evaluate(()=>window.copiedPrompt)).trim());
      }
    }
    console.log('Read-only rows, copy prompt, recorded ticks and handoff visibility passed.');
  } finally {
    await browser.close();
    fs.rmSync(root,{force:true,recursive:true});
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
