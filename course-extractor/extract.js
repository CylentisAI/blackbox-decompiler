function courseVideoSources(lesson) {
  const list = new Map();
  const props = JSON.parse(document.getElementById('__NEXT_DATA__')?.textContent || '{}').props?.pageProps || {};
  const pageVideo = props.video;
  function add(key, item) {
    const old=list.get(key);
    if(old) Object.assign(old,Object.fromEntries(Object.entries(item).filter(([k,v])=>v && !old[k])));
    else list.set(key,item);
    return list.get(key);
  }
  function addUrl(value,label,kind='') {
    if(!value)return;
    let url;
    try {url=new URL(value,location.href);} catch {return;}
    if(!['https:','blob:'].includes(url.protocol))return;
    const known=videoProvider(url.href);
    if(known)return add(known.provider+':'+known.id,{...known,label,viewer:url.href});
    const mediaFile=/\.(?:mp4|webm|mov|m4v|m3u8|og[gv])$/i.test(url.pathname);
    if(!kind && !mediaFile)return;
    const safe=url.protocol==='https:' ? url.origin+url.pathname : lesson.url.split('#')[0];
    return add(url.href,{provider:kind==='embed'?'Embedded player':'HTML video',source:safe,label,
      viewer:kind==='embed' && !mediaFile ? url.href : '', downloadUrl:kind==='video' || mediaFile ? url.href : '',
      master: /\.m3u8$/i.test(url.pathname)?url.href:null});
  }
  function native(id,token,media) {
    const urls=performance.getEntriesByType('resource').map(r=>r.name);
    const master=urls.find(value=>{
      try { const u=new URL(value);return u.hostname.endsWith('.skool.com') && u.pathname.split('/').pop()===id+'.m3u8'; } catch{return false;}
    }) || ('https://stream.video.skool.com/'+encodeURIComponent(id)+'.m3u8'+(token?'?token='+encodeURIComponent(token):''));
    return add('skool:'+id,{provider:'Skool',source:lesson.url.split('#')[0],label:'Skool video',id,master,media});
  }
  if(pageVideo?.playbackId)native(pageVideo.playbackId,pageVideo.playbackToken);
  for(const player of document.querySelectorAll('mux-player')){
    const id=player.playbackId || player.getAttribute('playback-id') || pageVideo?.playbackId;
    if(id)native(id,player.playbackToken || player.getAttribute('playback-token') || (pageVideo?.playbackId===id && pageVideo?.playbackToken),
      player.media || player.shadowRoot?.querySelector('video'));
    else add('mux:'+list.size,{provider:'Skool',source:lesson.url.split('#')[0],label:'Skool player'});
  }
  function lessonNode(node){
    const current=node.course || node;
    if(current.id===lesson.lessonId)return current;
    for(const child of node.children || []){
      const found=lessonNode(child);if(found)return found;
    }
  }
  const meta=(props.course && lessonNode(props.course)?.metadata) || {};
  for(const url of [meta.videoLink,pageVideo?.videoLink,pageVideo?.url]) addUrl(url,'Lesson video','embed');
  const videos=Array.from(document.querySelectorAll('video')).filter(v=>!v.closest('nav,aside,mux-player'));
  for(const [i,media] of videos.entries()){
    const url=media.currentSrc || media.getAttribute('src') || media.querySelector('source[src]')?.src;
    const nativeItem=[...list.values()].find(item=>item.provider==='Skool' &&
      (item.media===media || (url && url.includes(item.id)) || (videos.length===1 && (!url || url.startsWith('blob:')))));
    if(nativeItem){nativeItem.media=media;continue;}
    const label=media.title || media.getAttribute('aria-label') || 'Video '+(i+1);
    const item=addUrl(url,label,'video') || add('video:'+i,{provider:'HTML video',source:lesson.url.split('#')[0],label});
    item.media=media;
  }
  const editor=document.querySelector('.tiptap.ProseMirror[contenteditable="false"]');
  for(const frame of document.querySelectorAll('iframe[src],iframe[data-src]')){
    if(frame.closest('nav,aside') || /files\.skool\.com\/|recaptcha|consent\./i.test(frame.src))continue;
    const url=frame.getAttribute('data-src') || frame.src;
    const kind=editor?.contains(frame) || /video|player/i.test(frame.title+' '+url) ? 'embed':'';
    const nested=frame.contentDocument;
    const embeddedVideos=Array.from(nested?.querySelectorAll('video') || []);
    if(!embeddedVideos.length){
      addUrl(url,frame.title,kind);
    }else{
      for(const [index,media] of embeddedVideos.entries()){
        const address=media.currentSrc || media.src || media.querySelector('source[src]')?.src;
        const label=media.title || frame.title || 'Embedded video '+(index+1);
        const item=addUrl(address,label,'video') || add('frame:'+url+':'+index,
          {provider:'HTML video',source:new URL(url,location.href).origin+new URL(url,location.href).pathname,label});
        item.media=media;
      }
    }
  }
  let supplied=[];
  for(const link of lesson.links){
    addUrl(link.url,link.text);
    try {
      const u=new URL(link.url);
      if(/\.(vtt|srt)$/i.test(u.pathname) || (/transcript/i.test(link.text) && /\.txt$/i.test(u.pathname)))supplied.push(u.href);
    }catch{}
  }
  const identifiedNative=[...list.values()].some(v=>v.provider==='Skool' || v.provider==='HTML video');
  if((!identifiedNative && !meta.videoLink && (meta.videoId || pageVideo?.id)) || (!list.size && lesson.hasVideo)){
    add('unresolved',{provider:'Unidentified video',source:lesson.url.split('#')[0],label:'Lesson video'});
  }
  const items=[...list.values()];
  if(items.length===1)items[0].supplied=supplied;
  return items;
}

async function readHlsCaptions(masterUrl) {
  const manifest=await fetchCaptionText(masterUrl);
  if(!manifest.trimStart().startsWith('#EXTM3U'))throw new Error('Invalid video playlist.');
  const tracks=[];
  for(const line of manifest.split(/\r?\n/)){
    if(!line.startsWith('#EXT-X-MEDIA:') || !/\bTYPE=SUBTITLES\b/.test(line))continue;
    const uri=line.match(/\bURI="([^"]+)"/)?.[1];
    if(uri)tracks.push({url:new URL(uri,masterUrl).href,language:line.match(/\bLANGUAGE="([^"]+)"/)?.[1] || ''});
  }
  if(!tracks.length)throw new Error('No subtitles advertised in the video playlist.');
  let error;
  for(const track of tracks.sort((a,b)=>Number(/^en/i.test(b.language))-Number(/^en/i.test(a.language)))){
    try{
      const data=await fetchCaptionText(track.url);
      if(!data.trimStart().startsWith('#EXTM3U'))return readCaptionFile(data,'Player subtitle track',track.language);
      if(!data.includes('#EXT-X-ENDLIST'))throw new Error('Subtitle playlist is still live or incomplete.');
      const chunks=[];
      for(const line of data.split(/\r?\n/).map(s=>s.trim()).filter(s=>s && !s.startsWith('#'))){
        const piece=await fetchCaptionText(new URL(line,track.url).href);
        if(!piece.trimStart().startsWith('WEBVTT'))throw new Error('A subtitle segment is unreadable.');
        chunks.push(piece);
      }
      return readCaptionFile(chunks.join('\n\n'),'Player subtitle playlist',track.language);
    }catch(e){error=e;}
  }
  throw error;
}

async function collectVideoTranscripts(lesson,job,onProgress,cached=[]) {
  const videos=courseVideoSources(lesson),results=[];
  for(const [i,video] of videos.entries()){
    onProgress('Checking '+video.provider+' transcript '+(i+1)+'/'+videos.length+'…');
    const record={provider:video.provider,source:video.source,label:video.label || video.provider+' video',status:'missing',cueCount:0};
    if(lesson.selection?.transcripts===false){
      record.status='excluded';
      if(!lesson.captureVideoFiles){results.push(record);continue;}
    }
    const prior=cached[i];
    if(!lesson.captureVideoFiles && record.status!=='excluded' && prior?.status==='captured' &&
        prior.provider===record.provider && prior.source===record.source && prior.label===record.label){
      results.push(prior);continue;
    }
    const reasons=[];
    if (video.viewer && !video.downloadUrl && !video.master) {
      try {
        const res=await fetch(video.viewer,{signal:AbortSignal.timeout(10000),credentials:'same-origin'});
        if (res.ok && /text\/html/i.test(res.headers.get('Content-Type') || '')) {
          const doc=new DOMParser().parseFromString(await res.text(),'text/html');
          const players=doc.querySelectorAll('video');
          if (players.length===1) {
            const player=players[0];
            video.downloadUrl=assetAddress(player.getAttribute('src') || player.querySelector('source[src]')?.getAttribute('src'),res.url);
            video.supplied=[...(video.supplied || []), ...[...player.querySelectorAll('track[src]')].map(t=>assetAddress(t.getAttribute('src'),res.url)).filter(Boolean)];
          }
        }
      } catch { /* The regular provider viewer may still supply a track. */ }
    }
    if(video.viewer && !video.downloadUrl && !video.master){
      try{
        const observed=await chrome.runtime.sendMessage({type:'player-inventory',job,url:video.viewer});
        if(observed?.players?.length===1){
          const [player]=observed.players;video.downloadUrl=player.url;
          video.supplied=[...(video.supplied || []),...player.tracks];
        }
        if(observed?.reason)reasons.push(observed.reason);
      }catch{}
    }
    if(record.status==='excluded'){
      record.mediaUrl=video.master || video.downloadUrl || video.media?.currentSrc || '';
      results.push(record);continue;
    }
    let copy;
    try{copy=await readTextTracks(video.media);}catch(e){reasons.push(e.message);}
    if(!copy && video.master){
      try{copy=await readHlsCaptions(video.master);}catch(e){reasons.push(e.message);}
    }
    if(!copy && ['YouTube','Loom'].includes(video.provider)){
      try {
        copy=await captureViewer(job,video);
      }catch(e){reasons.push(e.message);}
    }
    for(const url of video.supplied || []){
      if(copy)break;
      try{
        const raw=await fetchCaptionText(url);
        if(/\.txt$/i.test(new URL(url).pathname)){
          if(/^\s*</.test(raw) || !/[\p{L}\p{N}]/u.test(raw))throw new Error('The linked transcript is not plain text.');
          copy={transcript:raw.trim(),method:'Linked transcript',cueCount:0};
        }else copy=readCaptionFile(raw,'Linked caption file');
      }catch(e){reasons.push(e.message);}
    }
    const viewerMedia=copy?.viewerMedia;
    if(copy?.captions){
      try{copy=readCaptionFile(copy.captions,copy.method,copy.language);}catch(e){reasons.push(e.message);copy=null;}
    }
    if(copy?.captions || copy?.transcript?.trim())Object.assign(record,copy,{status:'captured'});
    else record.reason=(reasons.at(-1) || 'No readable caption or transcript source was supplied.')
      .replace(/https?:\/\/[^\s]+/gi,'the provider URL');
    delete record.viewerMedia;
    record.mediaUrl=viewerMedia || video.master || video.downloadUrl || video.media?.currentSrc || '';
    results.push(record);
  }
  return results;
}

async function captureViewer(job,video) {
  function message(payload) {
    let timer;
    return Promise.race([
      chrome.runtime.sendMessage({job,...payload}),
      new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('The provider viewer did not respond.')),8000);})
    ]).finally(()=>clearTimeout(timer));
  }
  const start=await message({type:'viewer-start',provider:video.provider,videoId:video.id});
  if(!start?.ok || !start.token)throw new Error(start?.error || 'The provider viewer could not open.');
  const end=Date.now()+58000;
  try {
    while(Date.now()<end){
      await new Promise(resolve=>setTimeout(resolve,600));
      const result=await message({type:'viewer-status',token:start.token});
      if(!result?.ok || result.error)throw new Error(result?.error || 'The provider viewer closed.');
      if(result.copy)return result.copy;
    }
    throw new Error('The provider transcript did not become available in time.');
  } finally {
    message({type:'viewer-cancel',token:start.token}).catch(()=>{});
  }
}
