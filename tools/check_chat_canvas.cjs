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
    records: {O1:{title:'What is sold?'}, O2:{title:'What does it cost?',description:'The applicable price.'}},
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
    assert.equal(await page.locator('#detail').innerText(),'A single book');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('article a.output').count(),0);
    await rows.nth(1).click();
    assert.equal(await page.locator('#detail').innerText(),'The applicable price.');
    await page.keyboard.press('Escape');
    await page.getByRole('button',{name:'Copy prompt'}).click();
    assert.match(await page.evaluate(()=>window.copiedPrompt),/1\. What is sold\?/);
    assert.equal(await page.locator('.tick.pending').count(),1);
    sample.groups[0].nodes.O2.answer='AUD 12';
    render();
    await page.reload();
    assert.equal(await page.locator('.tick.pending').count(),0);
    assert.equal(await page.locator('article a.output').getAttribute('href'),'overview.md');
    for(const file of process.argv.slice(2)){
      await page.goto(pathToFileURL(path.resolve(file)).href);
      assert.equal(await page.locator('input,textarea,[contenteditable="true"],[role="checkbox"]').count(),0);
      for(const card of await page.locator('article').all()){
        // Move the shared rail to the card just as following a stage deep link would.
        const stageId=(await card.getAttribute('id')).slice('stage-'.length);
        await page.evaluate(id=>{location.hash=id;},stageId);
        await page.waitForFunction(id=>Math.abs(document.getElementById('stage-'+id).getBoundingClientRect().left-16)<1,stageId);
        const rowNumbers=await card.locator('.row .number').allTextContents();
        assert.deepEqual(rowNumbers,rowNumbers.map((_,i)=>(i+1)+'.'));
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
