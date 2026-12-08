// Inventory the selected lesson before saving any files.
globalThis.__skoolLessonPackage = async function (captureVideoFiles=false,selection={}) {
  const {item, props} = selectedLessonData();
  const meta = item?.metadata || {};
  const editor = document.querySelector('.tiptap[contenteditable="false"],.ProseMirror[contenteditable="false"],[data-lesson-content]');
  const fallback = document.createElement('div');
  const description = meta.description || meta.desc || meta.body;
  if (typeof description === 'string') {
    if (/^\s*</.test(description)) fallback.innerHTML = description;
    else fallback.textContent = description;
  }
  const body = editor || fallback;
  let rawHtml=body.innerHTML;
  if(!captureVideoFiles && /data:video\//i.test(rawHtml)){
    const copy=body.cloneNode(true);
    for(const node of copy.querySelectorAll('[src],[href],[data]')){
      for(const attr of ['src','href','data'])if(/^data:video\//i.test(node.getAttribute(attr) || ''))node.removeAttribute(attr);
    }
    rawHtml=copy.innerHTML;
  }
  const links = [...body.querySelectorAll('a[href]')].map(a=>({text:a.textContent.trim(),url:assetAddress(a.getAttribute('href'))})).filter(a=>a.url && (captureVideoFiles || !/^data:video\//i.test(a.url)));
  const images = [...body.querySelectorAll('img')].map(im=>Object.defineProperty({
    label:im.alt || im.title || 'image',
    url:['originalsrc','data-original','data-src'].map(k=>assetAddress(im.getAttribute(k))).find(Boolean)
      || assetAddress(im.currentSrc) || assetAddress(im.getAttribute('src'))
      || assetAddress((im.dataset.srcset || im.srcset || '').trim().split(/[ ,]+/)[0])
  },'element',{value:editor ? im : undefined}));
  const resources = [];
  function add(row) {
    const existing = resources.find(x=>row.url ? x.url===row.url || (!x.url && x.label && x.label===row.label) : x.label===row.label);
    if (!existing) resources.push(row);
    else if (row.url && !existing.url) Object.assign(existing,row);
    else if (!row.reference) delete existing.reference;
  }
  for (const row of [...lessonResources(meta), ...lessonResources(item), ...lessonResources({resources:props.resources,attachments:props.attachments})]) add(row);
  for (const a of body.querySelectorAll('a[href]')) {
    const url=assetAddress(a.getAttribute('href'));
    if (!url || videoProvider(url) || /\.(mp4|webm|mov|m4v|m3u8|og[gv])$/i.test(new URL(url).pathname)) continue;
    if (a.hasAttribute('download') || /\/[^/?#]+\.[a-z][a-z0-9]{0,11}$/i.test(new URL(url).pathname) && !/\.html?$/i.test(new URL(url).pathname) || ['files.skool.com','assets.skool.com'].includes(new URL(url).hostname))
      add({label:a.textContent.trim(),url,name:a.download});
    else if (!resources.some(r=>r.url===url)) add({label:a.textContent.trim(),url,reference:true});
  }
  for (const node of body.querySelectorAll('object[data],embed[src],audio[src],audio source[src],track[src]')) {
    add({label:node.title || node.label || node.localName, url:assetAddress(node.getAttribute('data') || node.getAttribute('src'))});
  }
  const rows = [...document.querySelectorAll('[data-resource-id],[data-attachment-id],div[class*="sc-902d74cb-0"]')];
  for (const row of rows) {
    if(selection.resources===false){add({label:row.innerText.trim(),url:''});continue;}
    const label = row.innerText.trim();
    const anchor = row.matches('a[href]') ? row : row.querySelector('a[href]');
    const direct = assetAddress(anchor?.getAttribute('href') || row.dataset.downloadUrl || row.dataset.url);
    if (direct) { add({label,url:direct,name:anchor?.download}); continue; }
    if (resources.some(r=>r.label===label && r.url)) continue;
    const media='iframe[src],embed[src],object[data],a[download][href]';
    const address=n=>n.src || n.data || n.href;
    function candidates(){
      const scoped=[...row.querySelectorAll(media)];
      for(const modal of document.querySelectorAll('[role="dialog"],dialog[open],[aria-modal="true"]')){
        if(modal.getClientRects().length)scoped.push(...modal.querySelectorAll(media+',a[href]'));
      }
      // Skool also renders its file preview outside a semantic dialog.
      return [...new Set([...scoped,...document.querySelectorAll('iframe[src^="https://files.skool.com/"]')])];
    }
    const openedAt=performance.now();
    const started=Date.now();
    const job=new URLSearchParams(location.hash.slice(1)).get('sk-download');
    await chrome.runtime.sendMessage({type:'resource-click',job,started}).catch(()=>{});
    const previous=new Set(candidates().map(address));
    (row.querySelector('button,span') || row).click();
    const end=Date.now()+4000;
    let addr='';
    while (Date.now()<end && !addr) {
      await new Promise(r=>setTimeout(r,100));
      addr=candidates().map(address).find(url=>url && !previous.has(url));
    }
    let name='';
    if(!addr){
      const result=await chrome.runtime.sendMessage({type:'resource-download',job,started}).catch(()=>null);
      if(result?.ok && result.url){addr=result.url;name=result.name;}
    }
    // For non-previewable files Skool renders a download button. Use only the
    // file-id request made by the selected resource's own preview.
    const metadata=resources.find(r=>r.label===label && r.fileId);
    if(!addr && metadata){
      const observed=performance.getEntriesByType('resource').find(r=>{
        const u=new URL(r.name);
        return r.startTime>=openedAt && u.protocol==='https:' && /(^|\.)skool\.com$/.test(u.hostname) &&
          u.pathname.endsWith('/files/'+encodeURIComponent(metadata.fileId)+'/download-url');
      });
      if(observed){
        try{
          const response=await fetch(observed.name,{method:'POST',credentials:'include',signal:AbortSignal.timeout(12000)});
          if(response.ok){
            const raw=await response.text();let data;
            try{data=JSON.parse(raw);}catch{data=raw.trim();}
            const resolved=typeof data==='string'?data:data?.url || data?.data;
            if(typeof resolved==='string' && /^https:\/\//i.test(resolved))addr=resolved;
          }
        }catch{}
      }
    }
    add({label,url:assetAddress(addr),name:name || metadata?.name});
    const preview=candidates().find(n=>addr && address(n)===addr);
    const modal=preview?.closest('[role="dialog"],dialog') || preview?.parentElement?.parentElement?.parentElement;
    const close=modal?.querySelector('button[aria-label*="close" i],button[title*="close" i]') ||
      [...modal?.querySelectorAll('button') || []].find(b=>b.querySelector('svg path')?.getAttribute('d')?.startsWith('M40 4.02857'));
    close?.click();
  }
  const lessonId=new URL(location.href).searchParams.get('md');
  const title=meta.title || document.title;
  return {title,course:'Skool',module:'',folder:filePart(title),directories:[],lessonId,url:location.href.split('#')[0],
    capturedAt:new Date().toISOString(),rawHtml,description:body.innerText || body.textContent,
    images,resources,links,missing:[],hasVideo:Boolean(props.video || meta.videoId || meta.videoLink)};
};
