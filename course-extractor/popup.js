const el = id => document.getElementById(id);

async function openPage(source,job) {
  const url = downloadAddress(source);
  if (!url) throw new Error('Choose a course or paste a Skool course or lesson link.');
  const pages=await chrome.tabs.query({});
  const existing=pages.find(tab=>tab.url && new URL(tab.url).hash==='#sk-download='+job);
  if(existing){
    try{
      await chrome.tabs.update(existing.id,{active:true});
      if(chrome.windows?.update)await chrome.windows.update(existing.windowId,{focused:true});
      window.close();return;
    }catch{/* A closed workspace can be resumed from its saved course link. */}
  }
  url.hash = 'sk-download='+job;
  await chrome.tabs.create({url:url.href,active:true});
  window.close();
}
function showError(error) { el('status').textContent=error.message; }
function selection() { return el('link').value.trim() || el('courses').value; }
function validate() { el('open').disabled=!downloadAddress(selection()); }
el('copy-prompt').onclick = async () => {
  const prompt = 'Use this course download to extract the workflow taught in the course. Then ask me what I want to create first using that workflow.';
  const status = el('prompt-status');
  try {
    await navigator.clipboard.writeText(prompt);
    status.textContent = 'Prompt copied.';
  } catch {
    status.textContent = 'Could not copy the prompt. Try again.';
  }
  status.hidden = false;
};
el('link').oninput=validate;
el('courses').onchange=()=>{el('link').value='';validate();};
el('open').onclick=async()=>{
  el('open').disabled=true;
  try {
    const source=downloadAddress(selection());
    const reply=await chrome.runtime.sendMessage({type:'prepare',source:source.href});
    if (!reply?.ok) throw new Error(reply?.error || 'Could not open a preview.');
    await openPage(source.href,reply.id);
  } catch(error){showError(error);validate();}
};
async function init() {
  const id=location.hash.slice('#review='.length);
  const reviewing=location.hash.startsWith('#review=');
  const tabs=await chrome.tabs.query({});
  const history=reviewing?await chrome.runtime.sendMessage({type:'review-data',job:id}):{ok:true,origins:[]};
  if(!history.ok)throw Error(history.error);
  if(reviewing){
    document.title='Stage 2 · Resource permissions';document.querySelector('h1').textContent=document.title;
    document.body.style.cssText='width:min(100%,520px);margin:40px auto';
    for(const key of ['jobs','found','manual','open','browse','prompt'])el(key).hidden=true;
    el('site-count').parentElement.open=true;
  }
  const pending=new Map();
  function renderAccess(){
    el('site-access').hidden=!reviewing && !pending.size && !el('permission-status').textContent;
    el('site-count').textContent=pending.size+' resource site'+(pending.size===1?' needs':'s need')+' access';
    el('site-count').parentElement.hidden=!pending.size;
    el('allow-sites').hidden=!pending.size;
    el('allow-sites').textContent='Allow '+pending.size+' listed site'+(pending.size===1?'':'s');
  }
  async function grant(origins){
    try{
      if(await chrome.permissions.request({origins:origins.map(origin=>origin+'/*')})){
        for(const origin of origins){
          if(await chrome.permissions.contains({origins:[origin+'/*']})){pending.get(origin)?.remove();pending.delete(origin);}
        }
        el('permission-status').textContent=pending.size?pending.size+' listed sites still need approval.':'All listed sites are approved.';
        if(!pending.size){
          await chrome.tabs.sendMessage(history.tab,{type:'approved-resources',job:id});
          await chrome.tabs.update(history.tab,{active:true});window.close();
        }
      }else el('permission-status').textContent='Access was declined. You can allow individual sites below.';
    }catch(error){el('permission-status').textContent=error.message;}
    renderAccess();
  }
  for(const origin of history.origins || []){
    const site=new URL(origin);
    if(site.protocol!=='https:' || site.origin!==origin || site.hostname.includes('*'))continue;
    if(await chrome.permissions.contains({origins:[origin+'/*']}))continue;
    const button=document.createElement('button');
    button.textContent='Allow '+site.hostname;
    button.onclick=()=>grant([origin]);
    el('site-list').append(button);pending.set(origin,button);
  }
  el('allow-sites').onclick=()=>grant([...pending.keys()]);
  if(reviewing && !pending.size){
    el('permission-status').textContent='The requested sites are already allowed.';
    const retry=document.createElement('button');retry.textContent='Return and retry approved resources';
    retry.onclick=async()=>{
      try{await chrome.tabs.sendMessage(history.tab,{type:'approved-resources',job:id});await chrome.tabs.update(history.tab,{active:true});window.close();}
      catch(error){showError(error);}
    };
    el('site-access').append(retry);
  }
  renderAccess();
  if(reviewing)return;
  const urls=new Map();
  function add(value,title) {
    const url=downloadAddress(value);
    if (!url || urls.has(courseKey(url))) return;
    urls.set(courseKey(url),url.href);
    el('courses').add(new Option(title || url.pathname,url.href));
  }
  const [active]=await chrome.tabs.query({active:true,currentWindow:true});
  if(active?.url && courseAddress(active.url)?.searchParams.has('md') && !active.url.includes('#sk-download=')){
    initImageScreenshots(active).catch(showError);
  }
  for(const tab of [active,...tabs].filter(Boolean)){
    if(!tab.url) continue;
    const page=new URL(tab.url);
    const room=classroomAddress(page.href)||(courseAddress(page.href)&&new URL(page.origin+'/'+page.pathname.split('/')[1]+'/classroom'));

    const source=courseAddress(tab.url);
    if(source){
      const label=(tab.title || '').split(' - ').pop().split(' · ')[0];
      add(tab.url,label);
    }
    if(room)add(room.href,'Entire classroom · '+room.pathname.split('/')[1]);
  }

  for(const tab of tabs){
    if(!tab.url || !/^https:\/\/(?:[\w-]+\.)*skool\.com\/[\w-]+\/classroom\/?(?:[?#]|$)/.test(tab.url))continue;
    try {
      const response=await chrome.tabs.sendMessage(tab.id,{type:'classroom-courses'});
      for(const course of response?.courses || [])add(course.url,course.title);
    }catch{}
  }
  el('found').hidden=!urls.size;
  if(!urls.size){el('manual').open=true;el('status').textContent='Paste a course or lesson link, or open your Skool classroom.';}
  if(!urls.size){
    const groups=new Map();
    for(const tab of tabs){
      if(!tab.url)continue;
      const u=new URL(tab.url);
      const slug=u.pathname.split('/')[1];
      if(u.protocol==='https:' && /(^|\.)skool\.com$/.test(u.hostname) && /^[\w-]+$/.test(slug) && !['login','signup','settings','discovery','about'].includes(slug))groups.set(slug,u.origin+'/'+slug+'/classroom');
    }
    for(const [name,url] of groups){
      const b=document.createElement('button');b.textContent='Browse '+name+' classroom';
      b.onclick=()=>chrome.tabs.create({url,active:true}).catch(showError);el('browse').append(b);
    }
  }
  validate();
}
init().catch(showError);
