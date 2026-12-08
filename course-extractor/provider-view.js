(async()=>{
  const selected=videoProvider(location.href);
  if(!selected)return;
  let response=await chrome.runtime.sendMessage({type:'viewer-ready'});
  if(!response?.ok && location.hash.startsWith('#sk-transcript=')){
    await new Promise(resolve=>setTimeout(resolve,250));
    response=await chrome.runtime.sendMessage({type:'viewer-ready'});
  }
  if(!response?.ok || !response.token)return;
  const token=response.token;
  chrome.runtime.onMessage.addListener((m,sender,reply)=>{
    if(m.type==='viewer-identity' && m.token===token)reply(videoProvider(location.href));
  });
  if(document.readyState==='loading')await new Promise(resolve=>document.addEventListener('DOMContentLoaded',resolve,{once:true}));
  const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const isYoutube=selected.provider==='YouTube';
  const players=()=>Array.from(document.querySelectorAll('video')).sort((a,b)=>
    Number(!!b.querySelector('track[src]'))-Number(!!a.querySelector('track[src]')) || (b.duration || 0)-(a.duration || 0));
  const buttonText=b=>(b.getAttribute('aria-label') || b.innerText || b.title || '').trim();
  const controls=()=>Array.from(document.querySelectorAll('button,[role="button"],[role="tab"]'));

  function advertisedYouTubeTracks(){
    for(const script of document.scripts){
      const source=script.textContent;
      const match=source.match(/(?:var\s+)?ytInitialPlayerResponse\s*=\s*/);
      if(!match)continue;
      const start=match.index+match[0].length;
      let quote=false,escape=false,depth=0;
      for(let i=start;i<source.length;i++){
        const c=source[i];
        if(quote){if(escape)escape=false;else if(c==='\\')escape=true;else if(c==='"')quote=false;continue;}
        if(c==='"'){quote=true;continue;}
        if(c==='{')depth++;
        if(c==='}' && --depth===0){
          try{
            const player=JSON.parse(source.slice(start,i+1));
            if(player.videoDetails?.videoId!==selected.id || player.playabilityStatus?.status!=='OK')return [];
            return player.captions?.playerCaptionsTracklistRenderer?.captionTracks || [];
          }catch{return [];}
        }
      }
    }
    return [];
  }

  async function providerTrack(){
    for(const media of players()){
      const track=await readTextTracks(media);
      if(track)return track;
    }
    if(isYoutube){
      const tracks=advertisedYouTubeTracks().sort((a,b)=>Number(/^en/i.test(b.languageCode))-Number(/^en/i.test(a.languageCode)));
      // Prefer the selected language before going on to the provider transcript UI.
      for(const item of tracks.slice(0,2)){
        try{
          const url=new URL(item.baseUrl);
          if(!['www.youtube.com','youtube.com'].includes(url.hostname) || url.pathname!=='/api/timedtext' ||
             (url.searchParams.has('v') && url.searchParams.get('v')!==selected.id))continue;
          url.searchParams.set('fmt','vtt');
          const raw=await fetchCaptionText(url.href);
          return readCaptionFile(raw,'YouTube captions',item.languageCode);
        }catch{}
      }
    }
    return null;
  }

  function panel(){
    if(isYoutube)return [...document.querySelectorAll('ytd-engagement-panel-section-list-renderer[target-id*="transcript"],transcript-search-panel-view-model,ytd-transcript-search-panel-renderer')]
      .find(el=>el.getBoundingClientRect().height>0) || document.querySelector('transcript-segment-view-model,ytd-transcript-segment-renderer')?.closest('ytd-engagement-panel-section-list-renderer') || null;
    const row=document.querySelector('[data-testid^="transcript-row-"]');
    return row?.closest('[role="tabpanel"]') || row?.parentElement?.parentElement || null;
  }

  function panelSegments(container){
    const selector=isYoutube?'transcript-segment-view-model,ytd-transcript-segment-renderer':'[data-testid^="transcript-row-"]';
    const rows=Array.from(container.querySelectorAll(selector));
    return rows.map(row=>{
      const timestamp=isYoutube ? row.querySelector('.ytwTranscriptSegmentViewModelTimestamp,.segment-timestamp')?.textContent :
        row.textContent.match(/(?:^|\s)((?:\d+:)?\d{1,2}:\d{2})/)?.[1];
      const textNode=isYoutube?row.querySelector('.ytwTranscriptSegmentViewModelText,.segment-text,span.ytAttributedStringHost[role="text"]'):
        row.querySelector('[class*="phrase-list-item_transcript"]');
      const text=(textNode?.textContent || '').trim();
      const start=parseTime((timestamp || '').trim());
      return {text,start};
    });
  }

  async function openTranscript(){
    if(!isYoutube){
      const tab=document.querySelector('[data-testid="sidebar-tab-Transcript"]') ||
        controls().find(b=>/^transcript(?:\s|$)/i.test(buttonText(b)));
      tab?.click();
      return Boolean(tab);
    }
    const button=controls().find(b=>/^(?:(?:show|open|view) )?transcript$/i.test(buttonText(b)));
    if(button){button.click();return true;}
    document.querySelector('ytd-watch-metadata #description-inline-expander #expand, ytd-watch-metadata #expand')?.click();
    return false;
  }

  async function collect(){
    const end=Date.now()+28000;
    let triedFiles=false, opened=false, lastKey='', stable=0, gated=false;
    const attempted=new Set();
    while(Date.now()<end){
      const video=players()[0];
      if(video && !video.paused)video.pause();
      if(!triedFiles && (video || document.readyState==='complete')){
        triedFiles=true;
        const track=await providerTrack();
        if(track)return track;
      }
      // Loom may attach its caption resource after the player is hydrated.
      for(const player of players()){
        const declared=Array.from(player.querySelectorAll('track[src]'),t=>t.src+'#'+t.readyState).join('|');
        if(!declared || attempted.has(declared))continue;
        attempted.add(declared);
        const track=await readTextTracks(player);
        if(track)return track;
      }
      if(!opened)opened=await openTranscript();
      const container=panel();
      if(container){
        if(!isYoutube && (document.querySelector('[class*="signupGate"]') ||
            /(?:sign up|log in|sign in) to (?:view|see|read) (?:the |this )?transcript/i.test(document.body.innerText))) {
          gated=true;
          await sleep(450);
          continue;
        }
        const segments=panelSegments(container);
        const valid=segments.length && segments.every((s,i)=>s.text && Number.isFinite(s.start) && (!i || s.start>=segments[i-1].start));
        const key=valid?JSON.stringify(segments):'';
        stable=key && key===lastKey?stable+1:0;lastKey=key;
        if(stable>=2 && !container.querySelector('[aria-busy="true"]')){
          // Rendered transcripts give start markers, not trustworthy end times.
          // Preserve those markers in Markdown rather than inventing VTT durations.
          const last=segments.at(-1);
          if(Number.isFinite(video?.duration) && video.duration-last.start>Math.max(60,video.duration*.2)){
            throw new Error('The visible transcript ends well before the video. Full coverage could not be verified.');
          }
          return {transcript:segments.map(s=>'**'+cueTime(s.start)+'** '+s.text).join('\n\n'),
            method:selected.provider+' transcript panel',cueCount:segments.length};
        }
      }
      await sleep(450);
    }
    if(gated)throw new Error('Loom provided only a gated preview and no usable closed captions.');
    throw new Error('No complete caption track or readable transcript panel was available in this viewer.');
  }
  try{
    const copy=await collect();
    if(videoProvider(location.href)?.id!==selected.id)throw new Error('The provider video changed during capture.');
    const media=players().find(p=>p.currentSrc?.startsWith('https:'));
    if(media) copy.viewerMedia=media.currentSrc;
    await chrome.runtime.sendMessage({type:'viewer-done',token,copy});
  }catch(e){await chrome.runtime.sendMessage({type:'viewer-done',token,error:e.message}).catch(()=>{});}
})().catch(()=>{});
