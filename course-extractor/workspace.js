(() => {
  // A classroom tab can contribute courses without becoming a download workspace.
  chrome.runtime.onMessage.addListener((m,_sender,reply)=>{
    if(m?.type!=='classroom-courses')return;
    const courses=[];
    for(const a of document.querySelectorAll('a[href]')){
      const url=courseAddress(a.href);
      if(url)courses.push({url:url.href,title:a.innerText.trim().split('\n')[0]});
    }
    const props=JSON.parse(document.getElementById('__NEXT_DATA__')?.textContent || '{}').props?.pageProps;
    for(const item of props?.allCourses || []){
      const c=item.course || item;
      const slug=c.name || c.slug;
      if(!slug || !/^[\w-]+$/.test(slug))continue;
      const url=new URL(location.pathname.replace(/\/$/,'')+'/'+slug,location.origin);
      if(courseAddress(url.href))courses.push({url:url.href,title:c.metadata?.title || slug});
    }
    reply({courses});
  });
  const source=downloadAddress(location.href);
  if(!source)return;
  const token=new URLSearchParams(location.hash.slice(1)).get('sk-download');
  if(!token || !/^[0-9a-f-]{36}$/.test(token))return;
  const delay=ms=>new Promise(r=>setTimeout(r,ms));
  const host=document.createElement('div');
  host.style.cssText='all:initial;position:fixed;inset:0;z-index:2147483647;background:#f4f6f9';
  const view=host.attachShadow({mode:'closed'});
  view.innerHTML=`<style>
    *{box-sizing:border-box}main{height:100%;overflow:auto;padding:clamp(18px,6vw,72px) 18px;background:#f4f6f9;color:#202c3b;font:15px/1.5 system-ui}
    article{max-width:760px;margin:auto;padding:clamp(20px,4vw,42px);background:white;border:1px solid #d9e0e8;border-radius:16px}header{display:flex;justify-content:space-between;align-items:center;gap:16px}h1{font-size:clamp(22px,4vw,32px);margin:12px 0}h2{font-size:17px;margin:16px 0 8px}p{margin:8px 0}
    label{display:block;margin-top:14px;font-weight:600}select,button{font:inherit;border-radius:8px;padding:9px 12px}select{width:100%;background:white;border:1px solid #a9b5c4}button{cursor:pointer;background:#22538a;color:white;border:0;margin:10px 8px 0 0}button.alt{background:#e9eef4;color:#273b53}button:disabled{opacity:.5}summary{cursor:pointer}ol{padding-left:24px;max-height:35vh;overflow:auto}li{padding:3px 0}progress{width:100%;accent-color:#245eaa}small{color:#4b5a6d}[hidden]{display:none!important}
    article{max-width:860px}.course-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:18px 0}
    .course-card,.options{border:1px solid #c9dcea;border-radius:12px;padding:16px 18px;background:#eff6fc}
    .course-card.unavailable{background:#fff4f3;border-color:#ecd3cf}
    .course-card h2,.options h2{margin:0 0 10px}.course-card h2{color:#204f79;display:flex;align-items:center;gap:8px}
    .unavailable h2{color:#833f36}.count{font-size:12px;font-weight:600;border:1px solid currentColor;border-radius:20px;padding:0 7px}
    .course-card ul{list-style:none;padding:0;margin:0}.course-card li{display:flex;gap:8px;align-items:baseline;line-height:1.4;padding:4px 0;overflow-wrap:anywhere}
    .course-card li span:first-child{color:#176b4d;font-weight:700}.unavailable li span:first-child{color:#925046}
    .options{margin:16px 0 4px;background:white;border-color:#d9e0e8}.options fieldset{min-width:0;margin:0;padding:0;border:0}
    .options legend{font-size:13px;font-weight:650;color:#516579;padding:0}.checks{display:grid;grid-template-columns:1fr 1fr;gap:3px 12px}
    .options label{display:flex;align-items:center;gap:9px;cursor:pointer;margin:0;padding:6px 0;font-weight:500}.options input{accent-color:#22538a;width:16px;height:16px;margin:0}
    .video-option{border-top:1px solid #dfe5eb;margin-top:10px;padding-top:8px}.video-option small{display:block;margin-left:25px}.advice{color:#78501c;font-size:12px}
    @media(max-width:580px){.course-grid,.checks{grid-template-columns:1fr}.course-card,.options{padding:14px}}
    </style>
    <main><article><header><strong>Skool downloads</strong><small id="community"></small></header><h1 id="title">Reading course…</h1><p id="status" role="status"></p><section id="controls"></section><section id="progress"></section><section id="actions"></section></article></main>`;
  document.documentElement.append(host);
  const el=id=>view.getElementById(id);
  el('community').textContent=source.pathname.split('/')[1];
  let job, inventory, archiveMode, busy=false;
  async function message(type,fields={}){
    const response=await chrome.runtime.sendMessage({type,job:token,...fields});
    if(!response?.ok)throw new Error(response?.error || 'Extension disconnected. Reopen Skool downloads to resume.');
    return response;
  }
  async function checkpoint(changes){
    await message('checkpoint',{changes});Object.assign(job,changes);
  }
  function button(parent,text,handler,alt=false){
    const b=document.createElement('button');b.textContent=text;if(alt)b.className='alt';
    b.onclick=async()=>{b.disabled=true;try{await handler();}catch(e){stopped(e);}finally{b.disabled=false;}};
    parent.append(b);return b;
  }
  function select(parent,label,items,value){
    const l=document.createElement('label'),s=document.createElement('select');l.textContent=label;
    for(const item of items)s.add(new Option(item.title,item.id));
    if(items.some(item=>item.id===value))s.value=value;
    l.append(s);parent.append(l);return s;
  }
  function setStatus(text){el('status').textContent=text;}
  function stopped(error){
    busy=false;
    setStatus(error.message==='USER_CANCELED'
      ? 'Paused. The browser canceled the file download. You can retry or save the lesson folders in one ZIP.'
      : 'Paused. '+error.message);
    el('actions').replaceChildren();
    button(el('actions'),'Try again',()=>location.reload());
    if(job?.entries?.length && job.mode==='files'){
      button(el('actions'),'Save as one ZIP instead',async()=>{
        await checkpoint({mode:'archive',results:{},finished:false,paused:false});location.reload();
      },true);
    }
    button(el('actions'),'View classroom',()=>location.assign(courseKey(source)),true);
  }
  function locate(entry){
    const url=new URL(entry.url);url.hash='sk-download='+token;location.replace(url.href);
  }
  function courseCards(parent,courses){
    const grid=document.createElement('div');grid.className='course-grid';
    for(const available of [true,false]){
      const items=courses.filter(c=>(c.status==='Included')===available);
      const card=document.createElement('section'), heading=document.createElement('h2'), count=document.createElement('span');
      card.className='course-card'+(available?'':' unavailable');
      count.className='count';count.textContent=items.length;heading.append(available?'Available':'Unavailable',count);
      const list=document.createElement('ul');
      for(const course of items){
        const li=document.createElement('li'),mark=document.createElement('span'),name=document.createElement('span');
        mark.setAttribute('aria-hidden','true');mark.textContent=available?'✓':'–';
        name.textContent=course.title+(available?'':' — '+course.status.replace(/^Unavailable · /,''));
        li.append(mark,name);list.append(li);
      }
      card.append(heading,list);grid.append(card);
    }
    parent.append(grid);
  }
  function extractionOptions(parent){
    const panel=document.createElement('section');panel.className='options';
    panel.innerHTML='<h2>What to extract</h2><fieldset><legend>Recommended set</legend><div class="checks"></div></fieldset><div class="video-option"></div>';
    const inputs={};
    function option(group,key,title,checked){
      const label=document.createElement('label'),input=document.createElement('input');
      input.type='checkbox';input.name=key;input.checked=checked;
      label.append(input,title);group.append(label);inputs[key]=input;return label;
    }
    for(const [key,title] of Object.entries({description:'Lesson descriptions',transcripts:'Transcripts and captions',images:'Lesson images',resources:'Resource files and attachments'}))
      option(panel.querySelector('.checks'),key,title,job.selection?.[key]!==false);
    const extra=panel.querySelector('.video-option');
    const label=option(extra,'videos','Video files',job.captureVideoFiles===true);
    const advice=document.createElement('span');advice.className='advice';advice.textContent='Not recommended';label.append(advice);
    const note=document.createElement('small');note.id='video-size-note';note.textContent='Including video files will significantly increase the size of your extraction.';
    inputs.videos.setAttribute('aria-describedby',note.id);extra.append(note);parent.append(panel);
    const stages=document.createElement('small');
    stages.textContent='Stage 1 captures selected content. Stage 2 reviews access for work files and players found in this download.';
    panel.append(stages);
    const empty=document.createElement('small');empty.textContent='Only the lesson index, inventory and source links will be saved.';
    const update=()=>{empty.hidden=Object.values(inputs).some(input=>input.checked);};
    panel.append(empty);panel.addEventListener('change',update);update();
    return ()=>{
      const {videos,...formats}=inputs;
      const selection=Object.fromEntries(Object.entries(formats).map(([key,input])=>[key,input.checked]));
      return {captureVideoFiles:videos.checked,selection};
    };
  }
  function preview(){
    const c=el('controls');c.replaceChildren();el('actions').replaceChildren();
    const current=inventory.lessons.find(l=>l.id===new URL(job.source).searchParams.get('md'));
    const groups=new Map();
    for(const l of inventory.lessons)for(const [i,g] of l.groups.entries())groups.set(g.id,l.groups.slice(0,i+1).map(p=>p.title).join(' / '));
    const scopes=[{id:'lesson',title:'One lesson'},...(groups.size?[{id:'module',title:'One module'}]:[]),{id:'course',title:'Entire course'}];
    const scope=select(c,'Download',scopes,current?'lesson':'course');
    const target=document.createElement('div'),summary=document.createElement('details');
    const summaryTitle=document.createElement('summary'),list=document.createElement('ol');
    summary.append(summaryTitle,list);c.append(target,summary);
    const formats=[{id:'archive',title:'One ZIP with lesson folders'}];
    if(!archiveMode)formats.push({id:'files',title:'Individual files in Downloads'});
    const format=select(c,'Save as',formats,'archive');
    const options=extractionOptions(c);
    let entries;
    function choices(){
      target.replaceChildren();
      let s;
      if(scope.value==='lesson')s=select(target,'Lesson',inventory.lessons,current?.id);
      if(scope.value==='module')s=select(target,'Module',[...groups].map(([id,title])=>({id,title})),current?.groups.at(-1)?.id);
      function refresh(){
        entries=inventory.lessons.filter(l=>scope.value==='course' || (scope.value==='lesson'?l.id===s.value:l.groups.some(g=>g.id===s.value)));
        list.replaceChildren();
        for(const e of entries){const li=document.createElement('li');li.textContent=e.title;list.append(li);}
        summaryTitle.textContent=entries.length+' lesson'+(entries.length===1?'':'s')+' selected';
        start.textContent='Download '+entries.length+' lesson'+(entries.length===1?'':'s');
      }
      if(s)s.onchange=refresh;refresh();
    }
    const start=button(el('actions'),'Download',async()=>{
      if(busy)return;busy=true;
      const root=['Skool',filePart(source.pathname.split('/')[1]),filePart(inventory.title),scope.value+'-'+new Date().toISOString().replace(/[:.]/g,'-')+'-'+token.slice(0,8)].join('/');
      await checkpoint({...options(),scope:scope.value,entries,root,mode:format.value,results:{},finished:false,paused:false});
      await run();
    });
    scope.onchange=choices;choices();
    function describeFormat(){
      setStatus(format.value==='archive'?'The ZIP contains the selected lessons in course and module folders.':'Files will be saved under Downloads / Skool in course and module folders.');
    }
    format.onchange=describeFormat;describeFormat();
  }
  async function dataURL(bytes){
    return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(r.error);r.readAsDataURL(new Blob([bytes]));});
  }
  async function writeFile(path,bytes){
    if(job.mode==='archive'){
      const db=await openArchive();
      await new Promise((resolve,reject)=>{const tx=db.transaction('files','readwrite');tx.objectStore('files').put(bytes,token+'/'+path);tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});
      return;
    }
    if(path.endsWith('/inventory.json') || path.endsWith('/lesson.md')){
      const db=await openArchive();await new Promise((resolve,reject)=>{
        const tx=db.transaction('files','readwrite');tx.objectStore('files').put(bytes,token+'/'+path);
        tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);
      });
    }
    const {id}=await message('save-file',{path:job.root+'/'+path,data:await dataURL(bytes)});
    const timeout=Date.now()+90000;
    while(Date.now()<timeout){
      const result=await message('file-status',{download:id});
      if(result.state==='complete'){
        if(result.fileSize>0 && result.fileSize!==bytes.byteLength)throw new Error('Downloaded size differs from the prepared file.');
        const requested='/'+job.root+'/'+path;
        if(!result.filename?.replaceAll('\\','/').endsWith(requested))throw new Error('Your browser changed the output folder. Use the ZIP option to preserve lesson folders.');
        return;
      }
      if(!result.state || result.state==='interrupted')throw new Error(result.error || 'The browser interrupted the download.');
      await delay(250);
    }
    throw new Error('The browser has not confirmed the file. Check your downloads, then resume.');
  }
  let database;
  function openArchive(){
    if(!database)database=new Promise((resolve,reject)=>{
      const req=indexedDB.open('skool-downloader-archives-v2',1);
      req.onupgradeneeded=()=>req.result.createObjectStore('files');
      req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
    });
    return database;
  }
  function archiveParts(){
    const parts=[[]];let size=0;
    for(const [path,stored,proof] of archiveEntries()){
      const bytes=proof?.bytes || 0;
      if(parts.at(-1).length && (size+bytes>200*1024*1024 || parts.at(-1).length>=20000)){parts.push([]);size=0;}
      parts.at(-1).push({path,stored,proof});size+=bytes;
    }
    return parts;
  }
  function* archiveEntries(){
    for(const path of ['README.md','capture-report.json']) yield [path,path,null];
    for(const record of Object.values(job.results)){
      const proofs=new Map((record.verification || []).map(p=>[p.path,p]));
      for(const path of record.artifacts || [])yield [path,record.overrides?.[path] || (record.storagePrefix || '')+path,proofs.get(path)];
    }
  }
  async function deliverPart(part,index,total){
    const db=await openArchive(), files=new Map();
    for(const {path,stored,proof} of part){
      const content=await new Promise((resolve,reject)=>{
        const req=db.transaction('files').objectStore('files').get(token+'/'+stored);
        req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
      });
      if(!content || (proof && (content.byteLength!==proof.bytes || await packageHash(content)!==proof.sha256)))
        throw Error('Archive verification failed for '+path);
      files.set(job.root+'/'+path,content);
    }
    const a=document.createElement('a'),href=URL.createObjectURL(lessonZip(files));
    a.href=href;a.download=filePart(job.title)+'-'+token.slice(0,8)+(total>1?'-part-'+(index+1):'')+'.zip';
    view.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(href),60000);
  }
  async function repair(previous,options={}){
    const repairKeys=Object.keys(job.results).filter(k=>previous?job.results[k].inventoryVersion!==2:job.results[k].status==='partial');
    await checkpoint({...options,stage:'retry',repairKeys,finished:false,paused:false});await run();
  }
  function resultKey(e){return job.scope==='classroom'?e.url:e.id;}
  function renderProgress(){
    el('controls').replaceChildren();const p=el('progress');p.replaceChildren();
    const records=Object.values(job.results),total=job.entries.length;
    const bar=document.createElement('progress');bar.max=total;bar.value=records.length;bar.setAttribute('aria-label','Lessons processed');
    const tally=document.createElement('p'),saved=records.filter(r=>r.status==='saved').length;
    tally.textContent=records.length+'/'+total+' lessons processed · '+saved+' complete · '+records.filter(r=>r.status==='partial').length+' partial · '+(records.some(r=>r.status==='reviewed')?records.filter(r=>r.status==='reviewed').length+' reviewed with omissions · ':'')+records.reduce((n,r)=>n+r.files,0)+(job.mode==='archive'?' files packaged':' files saved');
    const log=document.createElement('ol');
    for(const entry of job.entries){
      const r=job.results[resultKey(entry)];if(!r)continue;
      const li=document.createElement('li');li.textContent=entry.title+' — '+r.status+(r.ignored?.length?' · '+r.ignored.length+' ignored':'')+(r.missing.length?' · '+r.missing.join(' / '):'');log.append(li);
    }
    p.append(bar,tally,log);
    document.title=records.length+'/'+total+' · Skool downloads';
  }
  async function pruneArchives(activeIds){
    const db=await openArchive(),active=new Set(activeIds);
    await new Promise((resolve,reject)=>{
      const tx=db.transaction('files','readwrite'),req=tx.objectStore('files').openKeyCursor();
      req.onsuccess=()=>{const cursor=req.result;if(!cursor)return;
        if(!active.has(String(cursor.key).split('/')[0]))tx.objectStore('files').delete(cursor.key);
        cursor.continue();
      };tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
    });
  }
  async function retryApproved(){
    const {items}=await message('review-items');
    const pages=new Set(items.filter(i=>i.granted).map(i=>i.page));
    const repairKeys=job.entries.filter(e=>pages.has(e.url)).map(resultKey);
    if(!repairKeys.length)return review();
    await checkpoint({stage:'retry',repairKeys,paused:false});await run();
  }
  chrome.runtime.onMessage.addListener((m,_sender,respond)=>{
    if(m.type==='approved-resources' && m.job===token && job?.stage==='review'){
      respond({ok:true});retryApproved().catch(stopped);
    }
  });
  async function missingItems(entry,record){
    let assets=record.unresolved;
    if(!assets && job.mode==='archive'){
      const path=record.artifacts?.find(p=>p.endsWith('/inventory.json'));
      if(path){
        const db=await openArchive();
        const bytes=await new Promise((resolve,reject)=>{
          const request=db.transaction('files').objectStore('files').get(token+'/'+(record.overrides?.[path] || (record.storagePrefix || '')+path));
          request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);
        });
        if(bytes){
          const inventory=JSON.parse(new TextDecoder().decode(bytes));
          assets=inventory.assets.filter(a=>a.reason).map(a=>{
            const matches=(inventory.links || []).filter(l=>{try{const u=new URL(l.url);return u.origin+u.pathname===a.source;}catch{return false;}});
            const match=matches.find(l=>l.text===a.label) || (matches.length===1?matches[0]:null);
            return {label:a.label,reason:a.reason,url:a.attemptedUrl || match?.url || a.source};
          });
        }
      }
    }
    return record.missing.map(reason=>{
      const a=assets?.find(a=>a.label+' — '+a.reason===reason);
      const url=a?.url && /^https:\/\//i.test(a.url)?a.url:entry.url;
      return {label:a?.label || entry.title,reason:a?.reason || reason,message:reason,url,lessonLink:url===entry.url};
    });
  }
  let applyingRecovery=false;
  async function applyRecovery(prepare){
    if(applyingRecovery)return;
    applyingRecovery=true;
    const controls=el('controls'),actions=el('actions');controls.inert=true;actions.inert=true;
    try{
      const fixes=await prepare(),results=structuredClone(job.results),db=await openArchive();
      const stamp='repairs/'+crypto.randomUUID()+'/';
      for(const {entry,gap,file,provenance} of fixes){
        const record=results[resultKey(entry)];
        if(!record.missing.includes(gap.message))continue;
        const bytes=new Uint8Array(await file.arrayBuffer());
        if(!bytes.length)throw Error('The selected file is empty. Zip a folder before adding it.');
        const isPdf=/\.pdf$/i.test(file.name) || /\.pdf(?:[?#]|$)/i.test(gap.url);
        if(isPdf && new TextDecoder().decode(bytes.subarray(0,5))!=='%PDF-')throw Error('This item needs a PDF. The selected file has no PDF header.');
        const base=record.markdown.slice(0,record.markdown.lastIndexOf('/')+1);
        async function readText(path){
          const full=base+path, proof=record.verification.find(p=>p.path===full);
          const raw=await new Promise((resolve,reject)=>{
            const req=db.transaction('files').objectStore('files').get(token+'/'+(record.overrides?.[full] || (record.storagePrefix || '')+full));
            req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
          });
          if(!raw || !proof || await packageHash(raw)!==proof.sha256)throw Error('The staged '+path+' could not be verified. Retry the lesson to rebuild its files.');
          return new TextDecoder().decode(raw);
        }
        const inv=JSON.parse(await readText('inventory.json'));
        let markdown=await readText('lesson.md');
        record.overrides ||= {};
        async function save(path,data){
          const content=typeof data==='string'?new TextEncoder().encode(data):data;
          const full=base+path,stored=stamp+crypto.randomUUID()+'/'+full;
          await new Promise((resolve,reject)=>{
            const tx=db.transaction('files','readwrite');tx.objectStore('files').put(content,token+'/'+stored);
            tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
          });
          if(job.mode==='files')await writeFile(full,content);
          const proof={path:full,bytes:content.byteLength,sha256:await packageHash(content)};
          record.verification=record.verification.filter(p=>p.path!==full).concat(proof);
          if(!record.artifacts.includes(full))record.artifacts.push(full);
          record.overrides[full]=stored;
          inv.files=inv.files.filter(f=>f.path!==path);
          if(path!=='inventory.json')inv.files.push({...proof,path});
        }
        const source=inv.assets.find(a=>a.label===gap.label && a.reason===gap.reason);
        const path='recovered/'+(await packageHash(new TextEncoder().encode(gap.message))).slice(0,12)+'/'+filePart(file.name);
        const videoNumber=gap.message.match(/^Video (\d+) \([^)]*\):/);
        if(videoNumber){
          const index=Number(videoNumber[1])-1,video=record.videos[index];
          if(!video)throw Error('Could not identify the video for this transcript.');
          const raw=new TextDecoder().decode(bytes);
          let spoken;
          if(/\.(srt|vtt)$/i.test(file.name))spoken=timestampedTranscript(readCaptionFile(raw,'Manually supplied captions').captions);
          else if(/\.txt$/i.test(file.name) && raw.trim() && !raw.includes('\0') && !/^\s*</.test(raw))spoken=raw.trim();
          else throw Error('Choose the matching transcript as VTT, SRT or plain text.');
          markdown=markdown.replace('Transcript unavailable. '+video.reason,()=>spoken);
          Object.assign(video,{status:'captured',method:'Manually supplied transcript',transcriptFile:path});delete video.reason;
          inv.videos=record.videos;
          record.coverage=record.videos.filter(v=>v.status==='captured').length+'/'+record.videos.length+' video transcripts';
        }
        await save(path,bytes);
        const recovered={kind:source?.kind || 'resources',label:gap.label,status:'saved',source:gap.url,path,bytes:bytes.length,manual:true};
        if(provenance)recovered.retrievedFrom=provenance;
        if(source){delete source.reason;Object.assign(source,recovered);}else inv.assets.push(recovered);
        markdown=markdown.split('\n').filter(line=>line!=='- '+gap.message).join('\n');
        markdown+='\n- ['+mdLabel(gap.label)+']('+mdPath(path)+')\n';
        record.missing=record.missing.filter(m=>m!==gap.message);inv.missing=record.missing;
        if(record.unresolved)record.unresolved=record.unresolved.filter(a=>a.label+' — '+a.reason!==gap.message);
        await save('lesson.md',markdown);await save('inventory.json',JSON.stringify(inv,null,2));
        record.status=record.missing.length?'partial':record.ignored?.length?'reviewed':'saved';record.files=record.artifacts.length;
      }
      await checkpoint({results,finished:false});await review();
    }catch(error){setStatus('Recovery needs attention. '+error.message);}
    finally{controls.inert=false;actions.inert=false;applyingRecovery=false;}
  }
  function markIgnored(record,gap){
    record.ignored ||= [];
    record.ignored.push(gap);
    record.missing=record.missing.filter(message=>message!==gap.message);
    if(record.unresolved)record.unresolved=record.unresolved.filter(a=>a.label+' — '+a.reason!==gap.message);
    if(!record.missing.length)record.status='reviewed';
  }
  async function ignoreItem(entry,gap){
    if(applyingRecovery)return;
    applyingRecovery=true;
    el('controls').inert=true;el('actions').inert=true;
    try{
      const key=resultKey(entry),record=structuredClone(job.results[key]);
      if(!record.missing.includes(gap.message))return;
      markIgnored(record,gap);
      await checkpoint({results:{...job.results,[key]:record}});
      await review();
    }finally{
      el('controls').inert=false;el('actions').inert=false;applyingRecovery=false;
    }
  }
  async function renderMissing(){
    const rows=[];
    for(const entry of job.entries){
      const record=job.results[resultKey(entry)];
      if(record?.missing.length)for(const gap of await missingItems(entry,record))rows.push({entry,gap});
    }
    if(!rows.length)return;
    const panel=document.createElement('section');panel.className='options';
    const title=document.createElement('h2');title.textContent='Still missing ('+rows.length+')';panel.append(title);
    const instructions=document.createElement('p');
    instructions.textContent='Open the source, save the requested file, then drop it beside the matching item. For a folder, choose its ZIP. Choose Ignore to leave this item out of the export.';
    panel.append(instructions);
    const bundle=document.createElement('input');bundle.type='file';bundle.accept='.json';bundle.setAttribute('aria-label','Import recovery bundle');
    const packLabel=document.createElement('label');packLabel.textContent='Import a prepared recovery bundle';packLabel.append(bundle);panel.append(packLabel);
    bundle.onchange=()=>applyRecovery(async()=>{
      const pack=JSON.parse(await bundle.files[0].text());
      if(pack.format!=='skool-recovery-1' || !Array.isArray(pack.items))throw Error('Choose a Skool recovery bundle.');
      const fixes=[];
      for(const part of pack.items){
        const row=rows.find(r=>r.entry.url===part.lesson && r.gap.url===part.source && r.gap.label===part.label);
        if(!row)continue;
        if(!part.name || !part.bytes || !part.sha256)throw Error('Incomplete recovery entry');
        const bytes=Uint8Array.from(atob(part.bytes),c=>c.charCodeAt(0));
        if(await packageHash(bytes)!==part.sha256)throw Error('Recovery file checksum mismatch');
        fixes.push({...row,file:new File([bytes],part.name),provenance:part.retrievedFrom});
      }
      if(!fixes.length)throw Error('No bundle entries match the unresolved items in this run.');
      return fixes;
    });
    const list=document.createElement('ul');panel.append(list);
    for(const {entry,gap} of rows){
      const li=document.createElement('li'),text=document.createElement('div'),link=document.createElement('a'),copy=document.createElement('button');
      text.textContent=entry.title+' · '+gap.label+' — '+gap.reason;
      link.textContent=gap.lessonLink?'Open lesson':'Open resource';link.href=gap.url;link.target='_blank';link.rel='noopener noreferrer';
      copy.type='button';copy.className='alt';copy.textContent=gap.lessonLink?'Copy lesson link':'Copy resource link';
      copy.onclick=async()=>{
        try{await navigator.clipboard.writeText(gap.url);copy.textContent='Copied';}
        catch{const field=document.createElement('input');field.readOnly=true;field.value=gap.url;copy.replaceWith(field);field.focus();field.select();}
      };
      const zone=document.createElement('label'),picker=document.createElement('input');
      picker.type='file';picker.setAttribute('aria-label','Add file for '+gap.label);
      zone.style.cssText='display:block;border:1px dashed #7992aa;padding:10px;border-radius:6px;margin:6px 0 14px';
      zone.append('Drop the matching file or choose it here ',picker);
      const accept=file=>{if(file)applyRecovery(async()=>[{entry,gap,file}]);};
      picker.onchange=()=>accept(picker.files[0]);
      zone.ondragover=e=>{e.preventDefault();e.dataTransfer.dropEffect='copy';};
      zone.ondrop=e=>{e.preventDefault();if(e.dataTransfer.files.length===1)accept(e.dataTransfer.files[0]);else setStatus('Choose one matching file. Zip folders before adding them.');};
      li.append(text,link,' ',copy);
      button(li,'Ignore',()=>ignoreItem(entry,gap),true);
      li.append(zone);list.append(li);
    }
    el('controls').append(panel);
  }
  async function review(){
    const transient=Object.keys(job.results).filter(k=>job.results[k].missing.some(m=>/Failed to fetch|No download address exposed|timed? out|HTTP 5\d\d/i.test(m)) && !job.results[k].overrides);
    if(!job.autoRetried && transient.length){
      await checkpoint({autoRetried:true,stage:'retry',repairKeys:transient,paused:false});return run();
    }
    if(job.stage!=='review')await checkpoint({stage:'review'});
    renderProgress();el('controls').replaceChildren();el('actions').replaceChildren();
    const {items}=await message('review-items');
    const origins=[...new Set(items.map(i=>i.origin))];
    const videos=Object.values(job.results).flatMap(r=>r.videos || []).filter(v=>v.status!=='excluded');
    const captured=videos.filter(v=>v.status==='captured').length;
    setStatus('Stage 2 of 2 · '+captured+'/'+videos.length+' detected video transcripts saved. '+(origins.length?origins.length+' resource site'+(origins.length===1?' needs':'s need')+' review.':'No site permissions needed.'));
    for(const origin of origins){
      const detail=document.createElement('details'),heading=document.createElement('summary'),list=document.createElement('ul');
      heading.textContent=new URL(origin).hostname;detail.append(heading,list);el('controls').append(detail);
      for(const e of job.entries.filter(e=>items.some(i=>i.origin===origin && i.page===e.url))){
        const row=document.createElement('li');row.textContent=e.title+' — '+job.results[resultKey(e)].missing.filter(m=>m.includes(new URL(origin).hostname)).join(' / ');list.append(row);
      }
    }
    await renderMissing();
    if(items.some(i=>!i.granted))button(el('actions'),'Review and grant access',()=>message('review-site-access'));
    if(items.some(i=>i.granted))button(el('actions'),'Retry approved resources',retryApproved);
    const remaining=Object.values(job.results).reduce((n,r)=>n+r.missing.length,0);
    if(remaining){
      setStatus('Stage 2 of 2 · '+captured+'/'+videos.length+' transcripts saved · '+remaining+' unresolved items. Add or ignore each remaining item to export.');
      button(el('actions'),'Retry missing items',()=>repair(false),true);
    }else{
      const ignored=Object.values(job.results).reduce((n,r)=>n+(r.ignored?.length || 0),0);
      if(ignored)setStatus('Ready to export · '+ignored+' item'+(ignored===1?'':'s')+' ignored.');
      button(el('actions'),'Export download',complete);
    }

  }
  async function complete(){
    if(Object.values(job.results).some(r=>r.missing?.length))return review();
    const fresh=!job.finished;
    if(!job.finished){
      const report=job.entries.map(e=>({lessonId:e.id,title:e.title,module:e.groups.map(g=>g.title).join(' / '),url:e.url,...job.results[resultKey(e)]}));
      await writeFile('README.md',new TextEncoder().encode(courseMarkdown(job.title,report)+(job.courses?'\n## Classroom coverage\n\n'+job.courses.map(c=>'- '+c.title+' — '+c.status).join('\n')+'\n':'')));
      await writeFile('capture-report.json',new TextEncoder().encode(JSON.stringify(report,null,2)));

      await checkpoint({finished:true,paused:false});
    }
    renderProgress();el('actions').replaceChildren();
    const videos=Object.values(job.results).flatMap(record=>record.videos || []).filter(v=>v.status!=='excluded');
    const missingVideos=videos.filter(video=>video.status!=='captured').length;
    const summary=videos.length?' '+(videos.length-missingVideos)+'/'+videos.length+' video transcripts captured.':'';
    setStatus((job.mode==='archive'?'Archive prepared and sent to your browser.':'Download complete. '+job.root)+summary);
    if(job.mode==='archive'){
      const parts=archiveParts();
      if(parts.length>1)setStatus('Extract all '+parts.length+' ZIP parts into the same folder.'+summary);
      for(const [i,part] of parts.entries())button(el('actions'),parts.length===1?'Save archive again':'Save ZIP part '+(i+1),()=>deliverPart(part,i,parts.length),true);
      if(fresh && parts.length===1)await deliverPart(parts[0],0,1);
    }
    if(job.mode==='archive' && Object.values(job.results).some(r=>r.inventoryVersion!==2))button(el('actions'),'Re-inventory earlier captures',()=>repair(true),true);
    if(Object.values(job.results).some(r=>r.status==='partial'))button(el('actions'),'Retry partial lessons',()=>repair(false),true);
    button(el('actions'),'Finish and clear this run',async()=>{
      const {ids}=await message('active-archives');await pruneArchives(ids.filter(id=>id!==token));
      await message('discard');location.replace(job.source);
    },true);
    busy=false;
  }
  async function run(){
    busy=true;renderProgress();el('actions').replaceChildren();
    if(job.finished)return complete();
    if(job.stage==='review')return review();
    if(job.paused){
      const gap=job.results[job.blockedLesson];
      const entry=gap && job.entries.find(e=>resultKey(e)===job.blockedLesson);
      setStatus(entry?'Paused at '+entry.title+' · '+gap.missing.join(' / '):'Paused. Your completed lessons are saved.');
      const options=extractionOptions(el('controls'));
      if(entry)button(el('actions'),'Retry this lesson',async()=>{
        const repairKeys=[job.blockedLesson,...(job.repairKeys || []).filter(k=>k!==job.blockedLesson)];
        await checkpoint({...options(),repairKeys,blockedLesson:null,paused:false});await run();
      });
      button(el('actions'),entry?'Continue with gap recorded':'Resume',async()=>{await checkpoint({...options(),blockedLesson:null,paused:false});await run();});
      if(job.mode==='archive' && !job.repairKeys?.length){
        if(Object.values(job.results).some(r=>r.inventoryVersion!==2))button(el('actions'),'Re-inventory earlier captures',()=>repair(true,options()),true);
        if(Object.values(job.results).some(r=>r.status==='partial'))button(el('actions'),'Repair partial lessons',()=>repair(false,options()),true);
      }
      return;
    }
    const index=job.entries.findIndex(e=>job.repairKeys?.length?resultKey(e)===job.repairKeys[0]:!job.results[resultKey(e)]);
    if(index<0)return review();
    const entry=job.entries[index];
    if(job.scope==='classroom' && courseKey(new URL(entry.url))!==courseKey(source)){locate(entry);return;}
    if(!courseAddress(entry.url) || courseKey(new URL(entry.url))!==courseKey(source))throw new Error('Course mismatch. Start a new preview.');
    if(source.searchParams.get('md')!==entry.id){setStatus('Opening '+entry.title+'…');locate(entry);return;}
    let pause=false;
    button(el('actions'),'Pause after this lesson',()=>{pause=true;setStatus('Will pause after this lesson.');},true);
    setStatus((job.stage==='retry'?'Stage 2 · Retrying ':'Stage 1 · Reading ')+entry.title+'…');
    const waitUntil=Date.now()+15000;
    while (!document.querySelector('.tiptap[contenteditable="false"],.ProseMirror[contenteditable="false"],[data-lesson-content],mux-player,video,main iframe,[data-resource-id],div[class*="sc-902d74cb-0"]') && Date.now()<waitUntil) await delay(250);
    const lesson=await globalThis.__skoolLessonPackage(job.captureVideoFiles===true,job.selection);
    lesson.selection=job.selection || {};
    lesson.captureVideoFiles=job.captureVideoFiles===true;
    const db=await openArchive(),cacheKey=token+'/transcripts/'+index;
    const cached=job.stage==='retry'?await new Promise((resolve,reject)=>{
      const req=db.transaction('files').objectStore('files').get(cacheKey);
      req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
    }):null;
    lesson.videos=await collectVideoTranscripts(lesson,token,setStatus,cached || []);
    await new Promise((resolve,reject)=>{
      const tx=db.transaction('files','readwrite');
      tx.objectStore('files').put(lesson.videos.map(({mediaUrl,...v})=>v),cacheKey);
      tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);
    });
    if (!lesson.rawHtml.trim() && !lesson.resources.length && !lesson.videos.length && !lesson.images.length)
      lesson.missing.push('No lesson body, assets or player could be confirmed for this lesson.');
    if(lesson.lessonId!==entry.id || courseAddress(location.href)?.searchParams.get('md')!==entry.id)throw new Error('The classroom changed during capture.');
    Object.assign(lesson,{title:entry.title,course:entry.courseTitle||job.title,module:entry.groups.map(g=>g.title).join(' / '),
      directories:entry.groups.map(g=>filePart(g.title)),folder:String(index+1).padStart(3,'0')+' - '+filePart(entry.title),
      url:entry.url});
    const storagePrefix=job.mode==='archive'?'attempts/'+crypto.randomUUID()+'/':'';
    const previous=job.results[resultKey(entry)];
    if(job.stage==='retry' && previous?.storagePrefix && job.mode==='archive'){
      async function stored(path){
        const full=[...lesson.directories,lesson.folder,path].join('/');
        const proof=previous.verification.find(p=>p.path===full);
        if(!proof)return null;
        const bytes=await new Promise((resolve,reject)=>{
          const req=db.transaction('files').objectStore('files').get(token+'/'+(previous.overrides?.[full] || previous.storagePrefix+full));
          req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);
        });
        return bytes && bytes.byteLength===proof.bytes && await packageHash(bytes)===proof.sha256?bytes:null;
      }
      const inventory=await stored('inventory.json');
      if(inventory){
        const old=JSON.parse(new TextDecoder().decode(inventory)).assets;
        lesson.reuseAsset=async(record,index)=>{
          const prefix=record.kind+'/'+String(index+1).padStart(3,'0')+' - ';
          const match=old.find(a=>a.status==='saved' && a.kind===record.kind && a.label===record.label &&
            (a.manual || (a.source===record.source && a.path?.startsWith(prefix))));
          if(!match)return;
          const bytes=await stored(match.path);if(bytes)return {match,bytes};
        };
      }
    }
    const memory=lessonMemoryRoot();
    const result=await savePackage(memory.root,lesson,job.mode==='archive'?async(path,bytes)=>{
      setStatus((job.stage==='retry'?'Stage 2':'Stage 1')+' · '+entry.title+' · '+path.split('/').pop());
      await writeFile(storagePrefix+path,bytes);
    }:null);
    for(const [path,bytes] of memory.files){
      try { await writeFile(path,bytes); }
      catch(error){
        if(path!==memory.files.keys().next().value || Object.keys(job.results).length || job.mode!=='files' ||
            !/not supported|unsupported|not implemented|is not a function/i.test(error.message))throw error;
        await checkpoint({mode:'archive'});await writeFile(path,bytes);
      }
    }
    const record={inventoryVersion:2,unresolved:result.unresolved,storagePrefix,status:result.partial?'partial':'saved',missing:result.missing,files:result.files,markdown:result.markdown,coverage:result.coverage,videos:result.videos,artifacts:result.artifacts,verification:result.verification};
    for(const gap of previous?.ignored || []){
      if(record.missing.includes(gap.message))markIgnored(record,gap);
    }
    const repairKeys=(job.repairKeys || []).slice(1);
    await checkpoint({results:{...job.results,[resultKey(entry)]:record},repairKeys,blockedLesson:null,paused:pause || (job.repairKeys?.length===1 && Object.keys(job.results).length<job.entries.length)});
    await run();
  }
  async function prepareClassroom(){
    const room=classroomAddress(job.source);
    let cards=[];
    for(let attempt=0;attempt<20;attempt++){
      cards=classroomInventory(document,room);
      if(cards.some(c=>c.visible))break;
      await delay(250);
    }
    if(!cards.length)throw Error('No classroom cards appeared. Open the signed-in classroom and retry.');
    const entries=[],courses=[],seen=new Set();
    for(const [index,card] of cards.entries()){
      const item={title:card.title,url:card.url};courses.push(item);
      if(card.locked||!card.visible){item.status=card.locked?'Locked':'Access unconfirmed';continue}
      setStatus('Checking course '+(index+1)+' of '+cards.length+' · '+card.title);
      try{
        let res=await fetch(card.url,{credentials:'same-origin',signal:AbortSignal.timeout(25000)});
        if(res.status>=500){await delay(800);res=await fetch(card.url,{credentials:'same-origin',cache:'reload',signal:AbortSignal.timeout(25000)});}
        if(!res.ok)throw Error('HTTP '+res.status);
        if(courseAddress(res.url)?.pathname!==new URL(card.url).pathname)throw Error('Redirected to '+new URL(res.url).pathname);
        const doc=new DOMParser().parseFromString(await res.text(),'text/html');
        const outline=syllabus(doc,new URL(card.url));
        if(!outline.lessons.length)throw Error('No readable syllabus');
        item.status='Included';
        for(const lesson of outline.lessons){
          if(seen.has(lesson.url))continue;
          seen.add(lesson.url);
          entries.push({...lesson,courseTitle:card.title,groups:[{id:card.url,title:String(index+1).padStart(2,'0')+' - '+card.title},...lesson.groups]});
        }
      }catch(error){item.status='Unavailable · '+error.message}
    }
    const title=room.pathname.split('/')[1]+' classroom';
    el('title').textContent=title;
    courseCards(el('controls'),courses);
    setStatus(entries.length+' lessons in '+courses.filter(c=>c.status==='Included').length+' accessible courses.');
    if(!entries.length)return;
    const options=extractionOptions(el('controls'));
    button(el('actions'),'Download '+entries.length+' lessons',async()=>{
      const root='Skool/'+filePart(title)+'/classroom-'+token.slice(0,8);
      await checkpoint({...options(),scope:'classroom',title,entries,courses,root,mode:'archive',results:{},finished:false,paused:false});
      await run();
    });
  }
  async function init(){
    const state=await message('state');job=state.job;archiveMode=!state.canDownload;
    if(!job.entries){const {ids}=await message('active-archives');await pruneArchives([...ids,token]);}
    if(!job.entries&&classroomAddress(job.source))return prepareClassroom();
    if(!job.entries){
      for(let i=0;i<20;i++){
        inventory=syllabus(document,source);if(inventory.lessons.length)break;await delay(250);
      }
      if(!inventory.lessons.length)throw new Error('The syllabus is unavailable here. Check your Skool sign-in and course access.');
      await checkpoint({title:inventory.title});el('title').textContent=inventory.title;
      preview();
    }else{el('title').textContent=job.title;await run();}
  }
  // A reopened run takes over when the previous workspace has closed.
  navigator.locks.request('sk-download-'+token,{ifAvailable:true},async lock=>{
    if(!lock){
      setStatus('This download is open in another tab. Continue there, or close it and resume here.');
      button(el('actions'),'Resume here',()=>location.reload());return;
    }
    try {await init();}catch(e){stopped(e);}
    await new Promise(resolve=>window.addEventListener('pagehide',resolve,{once:true}));
  }).catch(stopped);
})();
