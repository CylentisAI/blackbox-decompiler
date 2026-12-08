const statusLine = document.getElementById('status');
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
let worker;
const progress = document.getElementById('progress');
const counts = document.getElementById('counts');
let filesSaved = 0;
function updateProgress(done, total) {
  progress.max = total;
  progress.value = done;
  counts.textContent = done+' of '+total+' lessons processed · '+filesSaved+' files downloaded';
  document.title = done+'/'+total+' · Skool download';
}
function safeName(value) {
  return (value || '').replace(/[<>:"/\\|?*\x00-\x1f]/g, ' ').trim()
    .replace(/^\.+|[ .]+$/g, '').slice(0, 100).trim() || 'Untitled';
}
async function navigate(url) {
  const target = new URL(url);
  const [nav] = await chrome.scripting.executeScript({
    target:{tabId:worker}, args:[target.href], func: destination => {
      const next = new URL(destination);
      if (location.origin !== next.origin || location.pathname !== next.pathname) return 'changed';
      if (new URL(location.href).searchParams.get('md') !== next.searchParams.get('md')) {
        setTimeout(() => location.assign(destination), 0);
      }
      return 'ok';
    }
  });
  if (nav?.result !== 'ok') throw new Error('The selected lesson tab has moved away from this course.');
  const deadline = Date.now() + 45000;
  while (Date.now() < deadline) {
    try {
      const [page] = await chrome.scripting.executeScript({target:{tabId:worker},func:() =>
        ({url:location.href, ready: document.readyState !== 'loading'})});
      const actual = new URL(page.result.url);
      if (page.result.ready && actual.origin === target.origin && actual.pathname === target.pathname &&
          actual.searchParams.get('md') === target.searchParams.get('md')) return;
    } catch (error) {
      if (/no tab with id/i.test(error.message)) throw new Error('The browser lost the selected lesson tab. Reopen the downloader from the lesson.');
    }
    await wait(250);
  }
  throw new Error('Timed out opening the requested lesson.');
}

async function readLesson(entry) {
  await chrome.scripting.executeScript({target:{tabId:worker}, world:'MAIN', files:['extract.js','package.js']});
  const [frame] = await chrome.scripting.executeScript({
    target:{tabId:worker}, world:'MAIN', args:[entry.id], func:async id => {
      const matches = () => new URL(location.href).searchParams.get('md') === id;
      const rendered = () => document.querySelector('.tiptap.ProseMirror[contenteditable="false"],mux-player,video,iframe[src*="loom.com"],iframe[src*="vimeo.com"],iframe[src*="youtube.com"]');
      for (let i=0; i<40 && !rendered() && matches(); i++) await new Promise(r => setTimeout(r,250));
      if (!matches() || !rendered()) throw new Error('The requested lesson content did not appear.');
      const lesson = await globalThis.__skoolLessonPackage();
      const transcript = await globalThis.__skoolTranscriptSave();
      if (!matches() || lesson.lessonId !== id) throw new Error('The lesson changed during capture.');
      const video = JSON.parse(document.getElementById('__NEXT_DATA__')?.textContent || '{}').props?.pageProps?.video;
      return {...transcript,...lesson,hasVideo:Boolean(lesson.hasVideo || video?.playbackId)};
    }
  });
  if (!frame?.result) throw new Error('Skool did not return lesson content.');
  return frame.result;
}

async function downloadFile(filename, data) {
  const url = URL.createObjectURL(new Blob([data]));
  try {
    const id = await chrome.downloads.download({url, filename, saveAs:false, conflictAction:'uniquify'});
    for (;;) {
      const [item] = await chrome.downloads.search({id});
      if (item?.state === 'complete') return;
      if (!item || item.state === 'interrupted') throw new Error(item?.error || 'Download interrupted.');
      await wait(150);
    }
  } finally { URL.revokeObjectURL(url); }
}

async function run() {
  const params = new URLSearchParams(location.search);
  const scope = params.get('scope');
  const source = new URL(params.get('source'));
  if (!['lesson','module','course'].includes(scope) || source.protocol !== 'https:' ||
      !/(^|\.)skool\.com$/.test(source.hostname) || !/^\/[^/]+\/classroom\/[^/]+\/?$/.test(source.pathname) ||
      !source.searchParams.get('md')) throw new Error('Start the download from a Skool lesson.');
  const tabs = await chrome.tabs.query({currentWindow:true});
  const matches = tabs.filter(tab => tab.url && new URL(tab.url).origin === source.origin &&
    new URL(tab.url).pathname === source.pathname &&
    new URL(tab.url).searchParams.get('md') === source.searchParams.get('md'));
  const selected = params.has('sourceTab') ? matches.find(tab => String(tab.id) === params.get('sourceTab')) : matches[0];
  if (!selected) throw new Error('Open the extension from the Skool lesson you want to capture.');
  worker = selected.id;
  statusLine.textContent = 'Reading the syllabus from your selected lesson tab…';
  await navigate(source.href);
  const [frame] = await chrome.scripting.executeScript({target:{tabId:worker},func:lessonInventory,args:[scope]});
  const inventory = frame?.result;
  if (!inventory?.lessons?.length) throw new Error('Could not identify lessons in this scope. Check the signed-in classroom.');
  const root = ['Skool',safeName(decodeURIComponent(source.pathname.split('/')[1])),safeName(inventory.courseTitle),
    scope+'-'+new Date().toISOString().replace(/[:.]/g,'-')].join('/');
  const report = [];
  updateProgress(0,inventory.lessons.length);
  for (const [i, entry] of inventory.lessons.entries()) {
    statusLine.textContent = 'Saving lesson '+(i+1)+' of '+inventory.lessons.length+'. Keep this tab open.';
    const row = document.createElement('li');
    document.getElementById('log').append(row);
    const record = {title:entry.title || entry.id, url:entry.url};
    try {
      if (i || new URL(entry.url).searchParams.get('md') !== source.searchParams.get('md')) await navigate(entry.url);
      row.textContent = (entry.title || entry.id)+' — reading description and captions…';
      const lesson = await readLesson(entry);
      record.title = entry.title || lesson.title;
      lesson.title = record.title;
      lesson.directories = entry.groups.map(safeName);
      lesson.course = inventory.courseTitle;
      lesson.module = entry.groups.join(' / ');
      lesson.folder = String(i+1).padStart(3,'0')+' - '+safeName(lesson.title);
      const memory = lessonMemoryRoot();
      row.textContent = record.title+' — preparing files…';
      const result = await savePackage(memory.root, lesson);
      for (const [path, bytes] of memory.files) {
        row.textContent = record.title+' — saving '+path.split('/').pop();
        await downloadFile(root+'/'+path, bytes);
        filesSaved++;
        updateProgress(i,inventory.lessons.length);
      }
      record.status = result.partial ? 'partial' : 'saved';
      record.missing = result.missing;
    } catch (error) {
      record.status = 'failed';
      record.error = error.message;
    }
    report.push(record);
    updateProgress(i+1,inventory.lessons.length);
    row.textContent = record.title+' — '+record.status+ (record.error ? ' ('+record.error+')' : '') +
      (record.missing?.length ? ' ('+record.missing.join(', ')+')' : '');
  }
  await downloadFile(root+'/capture-report.json', JSON.stringify({scope, source:source.href, lessons:report}, null, 2));
  const count = state => report.filter(row => row.status === state).length;
  statusLine.textContent = count('saved')+' saved, '+count('partial')+' partial, '+count('failed')+' failed. Downloads / '+root;
}
run().catch(error => {
  statusLine.textContent = 'Download stopped. '+error.message;
  if (!progress.hasAttribute('value')) progress.hidden = true;
});
