// Helpers shared by the classroom and the selected provider's normal viewer.
function videoProvider(value) {
  let u;
  try { u = new URL(value, location.href); } catch { return null; }
  if (u.protocol !== 'https:' || u.username || u.password || u.port) return null;
  let id;
  if (/^(?:www\.|m\.)?youtube\.com$/.test(u.hostname) || /^(?:www\.)?youtube-nocookie\.com$/.test(u.hostname)) {
    id = u.pathname === '/watch' ? u.searchParams.get('v') : u.pathname.match(/^\/(?:embed|shorts|live)\/([^/]+)/)?.[1];
  } else if (u.hostname === 'youtu.be') id = u.pathname.slice(1);
  if (/^[\w-]{11}$/.test(id || '')) return {provider:'YouTube', id, source:'https://www.youtube.com/watch?v='+id};
  if (/^(?:www\.)?(?:loom|useloom)\.com$/.test(u.hostname)) {
    id = u.pathname.match(/^\/(?:share|embed)\/([a-z0-9-]+)\/?$/i)?.[1];
    if (id) return {provider:'Loom', id, source:'https://www.loom.com/share/'+id};
  }
  if (/^(?:player\.|www\.)?vimeo\.com$/.test(u.hostname)) {
    id = u.pathname.match(/^\/(?:video\/)?(\d+)/)?.[1];
    if (id) return {provider:'Vimeo', id, source:'https://vimeo.com/'+id};
  }
  return null;
}

function parseTime(value) {
  if (!/^(?:\d+:)?[0-5]?\d:[0-5]\d(?:[.,]\d{1,3})?$/.test(value)) return NaN;
  return value.replace(',', '.').split(':').reduce((seconds, part) => seconds * 60 + Number(part), 0);
}

function cueTime(seconds) {
  const ms = Math.round(seconds * 1000);
  const pad = (value, width) => String(value).padStart(width,'0');
  return pad(Math.floor(ms/3600000),2)+':'+pad(Math.floor(ms/60000)%60,2)+':'+
    pad(Math.floor(ms/1000)%60,2)+'.'+pad(ms%1000,3);
}

function cueText(value) {
  // Decode caption entities without inserting provider markup into the document.
  const text = document.createElement('textarea');
  text.innerHTML = String(value).replace(/<[^>]*>/g,'');
  return text.value.replace(/\s+/g,' ').trim();
}

function makeTrack(cues, method, language='') {
  const clean = [], seen = new Set();
  for (const cue of cues) {
    const text = String(cue.text || '').trim();
    if (!text) continue;
    if (!Number.isFinite(cue.start) || !Number.isFinite(cue.end) || cue.start < 0 || cue.end <= cue.start) {
      throw new Error('The caption source contains invalid cue timings.');
    }
    const key = JSON.stringify([cue.start,cue.end,text]);
    if (!seen.has(key)) clean.push({...cue,text});
    seen.add(key);
  }
  if (!clean.length) throw new Error('The caption source contained no timed words.');
  clean.sort((a,b)=>a.start-b.start);
  const captions = 'WEBVTT\n\n'+clean.map(cue=>cueTime(cue.start)+' --> '+cueTime(cue.end)+'\n'+
    cue.text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')).join('\n\n')+'\n';
  return {captions,method,language,cueCount:clean.length};
}

function readCaptionFile(raw, method, language) {
  const text = raw.replace(/^\uFEFF/,'').trim();
  if (/^(?:<!doctype\s+html|<html|<head|<body)/i.test(text)) throw new Error('The caption URL returned a webpage.');
  if (text.startsWith('{')) {
    const data = JSON.parse(text);
    if (!Array.isArray(data.events)) throw new Error('Unrecognised caption JSON.');
    const cues = data.events.filter(e=>Array.isArray(e.segs)).map(e=>({
      start:e.tStartMs/1000, end:(e.tStartMs+e.dDurationMs)/1000,
      text:e.segs.map(s=>s.utf8 || '').join('').trim()
    }));
    return makeTrack(cues,method,language);
  }
  const cues=[];
  for(const block of text.replace(/\r\n?/g,'\n').split(/\n[ \t]*\n/)) {
    const rows=block.split('\n');
    if (/^(NOTE|STYLE|REGION)(\s|$)/.test(rows[0])) continue;
    const index=rows.findIndex(line=>line.includes('-->'));
    if(index<0) continue;
    const match=rows[index].trim().match(/^(\S+)\s+-->\s+(\S+)/);
    if(!match) throw new Error('Malformed caption timing.');
    cues.push({start:parseTime(match[1]),end:parseTime(match[2]),text:cueText(rows.slice(index+1).join(' '))});
  }
  const verified=makeTrack(cues,method,language);
  // Keep the downloaded VTT unchanged when it is a single self-contained source.
  if (/^WEBVTT(?:[ \t].*)?(?:\r?\n|$)/.test(text) && !/\nWEBVTT/.test(text)) verified.captions=raw;
  return verified;
}

async function fetchCaptionText(url) {
  const u = new URL(url, location.href);
  if (u.protocol !== 'https:' || u.username || u.password) throw new Error('Unsupported caption URL.');
  const r = await fetch(u.href,{signal:AbortSignal.timeout(12000)});
  if (!r.ok) throw new Error('Caption request returned HTTP '+r.status+'.');
  if (/text\/html/i.test(r.headers.get('Content-Type') || '')) throw new Error('The caption URL returned a webpage.');
  const text=await r.text();
  if(!text.trim())throw new Error('The caption response was empty.');
  return text;
}

async function readTextTracks(media) {
  if(!media)return null;
  const ordered = tracks => Array.from(tracks).filter(t=>['captions','subtitles'].includes(t.kind))
    .sort((a,b)=>Number(/^en/i.test(b.srclang || b.language))-Number(/^en/i.test(a.srclang || a.language)));
  for(const node of ordered(media.querySelectorAll('track[src]'))) {
    try { return readCaptionFile(await fetchCaptionText(node.src),'HTML caption track',node.srclang); } catch {}
  }
  for(const track of ordered(media.textTracks || [])) {
    // In-band streaming textTracks can contain only the current playback buffer.
    // For a declared source the browser can load the complete track even when
    // a separate JavaScript fetch is unavailable.
    const node=Array.from(media.querySelectorAll('track')).find(el=>el.track===track);
    if(!node)continue;
    const previous=track.mode;
    try{
      if(previous==='disabled')track.mode='hidden';
      const until=Date.now()+1800;
      while(node.readyState<2 && Date.now()<until)await new Promise(r=>setTimeout(r,150));
      if(node.readyState!==2)continue;
      const cues=Array.from(track.cues || [], c=>({start:c.startTime,end:c.endTime,text:cueText(c.text || '')}));
      if(cues.length)return makeTrack(cues,'Loaded browser caption track',track.language);
    } finally {if(previous==='disabled')track.mode=previous;}
  }
  return null;
}
