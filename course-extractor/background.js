chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === 'lesson-asset') {
    (async () => {
      const url = new URL(message.url);
      const page=courseAddress(sender.url);
      const job=(await chrome.storage.local.get('job:'+message.job))['job:'+message.job];
      if (!page || !job || !jobAllowsPage(job,page) || url.protocol!=='https:' || url.username || url.password)
        throw Error('Invalid lesson asset request');
      const skool=['assets.skool.com','files.skool.com'].includes(url.hostname);
      if (!skool && !await chrome.permissions.contains({origins:[url.origin+'/*']})) {
        await notePermission(message.job,sender.url,url.origin);
        throw Error('Allow '+url.hostname+' in the Skool downloads popup, then retry');
      }
      const response = await fetch(url.href, {credentials:skool?'same-origin':'omit',signal: AbortSignal.timeout(120000)});
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      if(message.linkOnly && videoAsset(response.url,response.headers.get('Content-Type') || '',response.headers.get('Content-Disposition') || '')){
        await response.body?.cancel();sendResponse({ok:true,linkedVideo:true});return;
      }
      const bytes = new Uint8Array(await response.arrayBuffer());
      let binary = '';
      for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      sendResponse({ok: true, base64: btoa(binary), type: response.headers.get('content-type'), disposition: response.headers.get('Content-Disposition'), finalUrl: response.url});
    })().catch(error => sendResponse({ok: false, message: error.message}));
    return true;
  }
});

importScripts('assets.js','inventory.js','captions.js','provider-worker.js');

// Bind new-tab resource destinations to the one lesson click being resolved.
const resourceSessions=chrome.storage.session;
chrome.webNavigation?.onCreatedNavigationTarget?.addListener(async event=>{
  const key='resource-click:'+event.sourceTabId;
  const pending=(await resourceSessions?.get(key))?.[key];
  if(!pending || event.sourceFrameId!==0 || Date.now()-pending.started>5000)return;
  await resourceSessions.set({[key]:{...pending,tab:event.tabId,url:event.url}});
});

function permissionKey(job,page,origin){return 'need:'+job+'|'+page+'|'+origin;}
async function notePermission(job,url,origin){
  const page=courseAddress(url)?.href;
  if(page)await chrome.storage.session.set({[permissionKey(job,page,origin)]:{page,origin}});
}
async function permissionItems(id,job){
  const items=Object.entries(await chrome.storage.session.get(null)).filter(([k])=>k.startsWith('need:'+id+'|')).map(([,v])=>v);
  return items.filter(({page,origin})=>{
    const key=job.scope==='classroom'?page:new URL(page).searchParams.get('md');
    return job.results[key]?.missing?.some(reason=>reason.includes(new URL(origin).hostname));
  });
}
async function discard(id){
  const keys=Object.keys(await chrome.storage.session.get(null)).filter(k=>k.startsWith('need:'+id+'|'));
  await chrome.storage.session.remove(keys);
  await chrome.storage.local.remove('job:'+id);
}
async function pruneHistory(){
  const tabs=await chrome.tabs.query({});
  const active=new Set(tabs.map(t=>t.url && new URL(t.url).hash.slice('#sk-download='.length)));
  const keys=await chrome.storage.local.getKeys?.() || Object.keys(await chrome.storage.local.get(null));
  await chrome.storage.local.remove(keys.filter(k=>k.startsWith('asset-origin:') || (k.startsWith('job:') && !active.has(k.slice(4)))));
}
chrome.runtime.onInstalled.addListener(()=>pruneHistory());
chrome.runtime.onStartup.addListener(()=>pruneHistory());
chrome.tabs.onRemoved.addListener(async tab=>{
  const key='workspace:'+tab,id=(await chrome.storage.session.get(key))[key];
  if(id){await discard(id);await chrome.storage.session.remove(key);}
});
async function dispatch(message,sender) {
  const extensionPage=sender.url?.startsWith(chrome.runtime.getURL(''));
  if(message.type==='review-data' && extensionPage){
    const job=(await chrome.storage.local.get('job:'+message.job))['job:'+message.job];
    if(!job || job.stage!=='review')throw Error('This download is no longer awaiting review.');
    const items=await permissionItems(message.job,job);
    return {origins:[...new Set(items.map(i=>i.origin))],tab:job.workspaceTab};
  }
  if(message.type==='prepare' && extensionPage){
    const source=downloadAddress(message.source);
    if(!source)throw new Error('Invalid Skool course link.');
    const id=crypto.randomUUID();
    await chrome.storage.local.set({['job:'+id]:{id,source:source.href,updated:Date.now(),results:{}}});
    return {id};
  }
  if(!/^[0-9a-f-]{36}$/.test(message.job || ''))throw new Error('Unknown download.');
  const key='job:'+message.job;
  const job=(await chrome.storage.local.get(key))[key];
  const here=downloadAddress(sender.url);
  if(!job || !here || !jobAllowsPage(job,here))throw new Error('Open this download from its original Skool course.');
  if(message.type==='discard'){await discard(message.job);return {};}
  if(message.type==='review-site-access'){
    if(job.stage!=='review')throw Error('Finish stage 1 before reviewing permissions.');
    await chrome.tabs.create({url:chrome.runtime.getURL('popup.html#review='+job.id),active:true});return {};
  }
  if(message.type==='review-items'){
    const items=await permissionItems(message.job,job);
    return {items:await Promise.all(items.map(async i=>({...i,granted:await chrome.permissions.contains({origins:[i.origin+'/*']})})))};
  }
  if(message.type==='active-archives'){
    const tabs=await chrome.tabs.query({});
    return {ids:tabs.filter(t=>t.url && downloadAddress(t.url)).map(t=>new URL(t.url).hash.slice('#sk-download='.length)).filter(Boolean)};
  }
  if(message.type==='player-inventory'){
    const url=new URL(message.url);
    if(url.protocol!=='https:' || !sender.tab?.id)return {players:[]};
    const frames=await chrome.webNavigation?.getAllFrames({tabId:sender.tab.id}) || [];
    const match=frames.find(f=>f.parentFrameId===0 && f.url.split('#')[0]===url.href.split('#')[0]);
    if(!match)return {players:[]};
    if(!await chrome.permissions.contains({origins:[url.origin+'/*']})){
      await notePermission(message.job,sender.url,url.origin);
      return {players:[],reason:'Allow '+url.hostname+' in the Skool downloads popup to inspect this player'};
    }
    if(!chrome.scripting?.executeScript)return {players:[]};
    const [capture]=await chrome.scripting.executeScript({target:{tabId:sender.tab.id,frameIds:[match.frameId]},func:()=>{
      return [...document.querySelectorAll('video')].map(v=>({
        url:[v.currentSrc,v.src,...[...v.querySelectorAll('source[src]')].map(s=>s.src)].find(s=>s?.startsWith('https:')) || '',
        tracks:[...v.querySelectorAll('track[src]')].filter(t=>['subtitles','captions'].includes(t.kind)).map(t=>t.src)
      }));
    }});
    return {players:capture?.result || []};
  }
  if(message.type==='resource-click'){
    await resourceSessions?.set({['resource-click:'+sender.tab.id]:{job:message.job,started:message.started}});
    return {};
  }
  if(message.type==='resource-download'){
    const key='resource-click:'+sender.tab.id;
    const pending=(await resourceSessions?.get(key))?.[key];
    await resourceSessions?.remove(key);
    if(pending?.job===message.job && pending.started===message.started && pending.tab!=null){
      let url=pending.url;
      if(!/^https:\/\//.test(url || '')){
        try{url=(await chrome.webNavigation.getFrame({tabId:pending.tab,frameId:0}))?.url;}catch{}
      }
      if(/^https:\/\//.test(url || ''))return {url};
    }
    if(!chrome.downloads?.search || !Number.isFinite(message.started) || Math.abs(Date.now()-message.started)>30000)return {};
    const downloads=await chrome.downloads.search({startedAfter:new Date(message.started).toISOString()});
    const matches=downloads.filter(d=>{
      const ref=courseAddress(d.referrer);
      return ref && ref.href===here.href && here.searchParams.has('md') && /^https:\/\//.test(d.finalUrl || d.url);
    });
    if(matches.length!==1)return {};
    const [file]=matches;
    return {url:file.finalUrl || file.url,name:file.filename?.split(/[\\/]/).pop()};
  }
  if(message.type==='state'){
    job.workspaceTab=sender.tab.id;
    await chrome.storage.session.set({['workspace:'+sender.tab.id]:job.id});
    await chrome.storage.local.set({[key]:job});
    return {job,canDownload:typeof chrome.downloads?.download==='function' && typeof chrome.downloads?.search==='function'};
  }
  if(message.type==='checkpoint'){
    Object.assign(job,message.changes,{id:job.id,source:job.source,updated:Date.now()});
    await chrome.storage.local.set({[key]:job});return {};
  }
  if(message.type==='save-file'){
    if(!job.root || !message.path.startsWith(job.root+'/') || message.path.split('/').some(p=>!p || p==='.' || p==='..'))throw new Error('Invalid output path.');
    const id=await chrome.downloads.download({filename:message.path,url:message.data,saveAs:false,conflictAction:'overwrite'});
    return {id};
  }
  if(message.type==='file-status'){
    const [item]=await chrome.downloads.search({id:message.download});
    return {state:item?.state,error:item?.error,filename:item?.filename,fileSize:item?.fileSize};
  }
  throw new Error('Unknown download action.');
}
chrome.runtime.onMessage.addListener((message,sender,reply)=>{
  if(!['discard','active-archives','review-data','review-items','prepare','state','review-site-access','site-access-status','player-inventory','resource-click','resource-download','checkpoint','save-file','file-status'].includes(message?.type))return;
  dispatch(message,sender).then(value=>reply({ok:true,...value})).catch(e=>reply({ok:false,error:e.message}));
  return true;
});
