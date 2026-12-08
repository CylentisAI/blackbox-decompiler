// Session storage survives service-worker suspension. Only the initiating lesson can
// collect the result and only its allocated tab can supply a transcript.
const viewerStore = chrome.storage.session || chrome.storage.local;
const readViewer = async token => (await viewerStore.get('viewer:'+token))['viewer:'+token];

async function requestViewer(m, sender) {
  const course = courseAddress(sender.url);
  const jobKey = 'job:'+m.job;
  const job = (await chrome.storage.local.get(jobKey))[jobKey];
  if (!course || !job || !jobAllowsPage(job,course)) throw new Error('Invalid lesson context.');
  if (m.type==='viewer-start') {
    let address;
    if (m.provider==='YouTube' && /^[\w-]{11}$/.test(m.videoId)) address='https://www.youtube.com/watch?v='+m.videoId;
    if (m.provider==='Loom' && /^[\w-]{1,100}$/.test(m.videoId)) address='https://www.loom.com/share/'+m.videoId;
    if (!address) throw new Error('Unrecognised provider video.');
    // Also clean up a request whose originating lesson closed before its deadline.
    const entries=await viewerStore.get(null);
    for(const [key,value] of Object.entries(entries)){
      if(key.startsWith('viewer:') && value.started<Date.now()-120000)await closeViewer(key.slice(7),value);
    }
    const token=crypto.randomUUID();
    // Open the final address directly. Owl can issue a different tab identifier
    // after creation, and Loom removes fragments when it hydrates the viewer.
    const url=address+'#sk-transcript='+token;
    await viewerStore.set({['viewer:'+token]:{courseTab:sender.tab.id,job:m.job,id:m.videoId,provider:m.provider,started:Date.now()}});
    try {
      let tab;
      try {tab=await chrome.tabs.create({url,active:false});}
      catch(e){
        if(!/must be active/i.test(e.message))throw e;
        tab=await chrome.tabs.create({url,active:true});
      }
      await viewerStore.set({['viewer-tab:'+tab.id]:token,['viewer-created:'+token]:tab.id});
    } catch(e) {await viewerStore.remove('viewer:'+token);throw e;}
    return {token};
  }
  const state=await readViewer(m.token);
  if(!state || state.job!==m.job || state.courseTab!==sender.tab.id)throw new Error('The provider request has expired.');
  if(m.type==='viewer-cancel'){await closeViewer(m.token,state);return {};}
  const resultKey='viewer-result:'+m.token;
  const result=(await viewerStore.get(resultKey))[resultKey];
  if(!result)return {pending:true};
  await closeViewer(m.token,state);
  return result;
}

async function closeViewer(token,state){
  // Closure is safe after either same-video navigation or a stripped fragment.
  // tabs.get does not expose external URLs without global tabs permissions. Ask the
  // owned content script for confirmation and preserve tabs navigated elsewhere.
  const bindings=await viewerStore.get(['viewer-bound:'+token,'viewer-created:'+token]);
  const bound=bindings['viewer-bound:'+token];
  const created=bindings['viewer-created:'+token];
  try {
    const tab=bound ?? created;
    const info=await Promise.race([chrome.tabs.sendMessage(tab,{type:'viewer-identity',token}),
      new Promise(resolve=>setTimeout(resolve,1200))]);
    if(info?.id===state.id && info?.provider===state.provider)await chrome.tabs.remove(tab);
  } catch {}
  await viewerStore.remove(['viewer:'+token,'viewer-bound:'+token,'viewer-created:'+token,
    'viewer-tab:'+created,'viewer-tab:'+bound,'viewer-result:'+token]);

}

async function answerViewer(m,sender){
  const tab=sender.tab?.id;
  const marker=new URL(sender.url || '').hash.slice('#sk-transcript='.length);
  const mapped=(await viewerStore.get('viewer-tab:'+tab))['viewer-tab:'+tab];
  const token=mapped || (m.type==='viewer-ready' && /^[a-f0-9-]{36}$/.test(marker) && marker);
  if(!token || (m.token && token!==m.token))return {ok:false};
  const state=await readViewer(token);
  const actual=videoProvider(sender.url || '');
  if(!state || actual?.id!==state.id || actual.provider!==state.provider)return {ok:false};
  const bound=(await viewerStore.get('viewer-bound:'+token))['viewer-bound:'+token];
  if(bound!=null && bound!==tab)return {ok:false};
  if(m.type==='viewer-ready')await viewerStore.set({['viewer-bound:'+token]:tab,['viewer-tab:'+tab]:token});
  if(m.type==='viewer-done') {
    await viewerStore.set({['viewer-result:'+token]:m.copy?{copy:m.copy}:{error:m.error || 'No usable transcript was available.'}});
  }
  return {token};
}

chrome.runtime.onMessage.addListener((m,sender,reply)=>{
  let run;
  if(['viewer-start','viewer-status','viewer-cancel'].includes(m?.type))run=requestViewer;
  if(['viewer-ready','viewer-done'].includes(m?.type))run=answerViewer;
  if(!run)return;
  run(m,sender).then(r=>reply({ok:true,...r}),e=>reply({ok:false,error:e.message}));
  return true;
});
