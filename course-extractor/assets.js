// All addresses come from the selected lesson or from an advertised media playlist.
function assetAddress(value, base = document.baseURI) {
  if (typeof value !== 'string' || !value.trim()) return '';
  try {
    const u = new URL(value, base);
    return ['https:', 'blob:', 'data:'].includes(u.protocol) ? u.href : '';
  } catch { return ''; }
}

function selectedLessonData() {
  const props = JSON.parse(document.getElementById('__NEXT_DATA__')?.textContent || '{}').props?.pageProps || {};
  const id = new URL(location.href).searchParams.get('md');
  function visit(node) {
    if (!node) return;
    const item = node.course || node;
    if (item.id === id) return item;
    for (const child of node.children || []) {
      const hit = visit(child);
      if (hit) return hit;
    }
  }
  return {props, item: visit(props.course)};
}

function lessonResources(meta) {
  const found = [];
  function visit(value, label) {
    if (typeof value === 'string') {
      if (/^\s*[\[{]/.test(value)) {
        try { visit(JSON.parse(value), label); return; } catch {}
      }
      if (/^(https:\/\/|\/)/.test(value)) found.push({url: assetAddress(value), label});
      return;
    }
    if (Array.isArray(value)) { for (const item of value) visit(item, label); return; }
    if (!value || typeof value !== 'object') return;
    const name = [value.title,value.label,value.fileName,value.file_name,value.filename,value.name,label].find(v=>typeof v==='string' && v.trim()) || '';
    const address = value.downloadUrl || value.fileUrl || value.readUrl || value.url || value.href || value.link || value.src;
    const fileId=value.fileId || value.file_id;
    const filename=value.fileName || value.file_name || value.filename;
    if (value.metadata && !address) { visit({...value.metadata,title:name || value.metadata.title},name); return; }
    if (typeof address === 'string') found.push({label:name, name:typeof value.fileName==='string'?value.fileName:typeof value.filename==='string'?value.filename:'', url:assetAddress(address)});
    else if (value.file || value.attachment) visit(value.file || value.attachment, name);
    else if (name) found.push({label:name, name:filename, fileId, url:''});
  }
  for (const [key,value] of Object.entries(meta || {})) {
    if (/^(resources?|attachments?|files?|downloads?|links?)$/i.test(key)) visit(value, '');
  }
  return found;
}

function videoAsset(value,type='',disposition='') {
  const mime=type.split(';')[0].trim().toLowerCase();
  if(mime.startsWith('video/') || /mpegurl|dash\+xml/.test(mime) || /^data:video\//i.test(value))return true;
  const filename=disposition.match(/filename\*?\s*=\s*(?:UTF-8''|")?([^";]+)/i)?.[1] || '';
  return [value,filename].some(s=>/\.(?:mp4|m4v|mov|webm|avi|mkv|wmv|flv|mpeg|mpg|ogv|m3u8|mpd|m4s|mts|m2ts)(?:[?#]|$)/i.test(s || ''));
}

async function readAsset(url,linkOnly=false) {
  if (!url) throw Error('No download address exposed');
  const target = new URL(url);
  if (!['https:', 'data:', 'blob:'].includes(target.protocol)) throw Error('Unsupported URL scheme');
  try {
    const res = await fetch(url, {credentials:'same-origin', signal:AbortSignal.timeout(120000)});
    if (!res.ok) throw Error('HTTP '+res.status);
    if(linkOnly && videoAsset(res.url,res.headers.get('Content-Type') || '',res.headers.get('Content-Disposition') || '')){
      await res.body?.cancel();return {linkedVideo:true};
    }
    return {bytes:new Uint8Array(await res.arrayBuffer()), type:res.headers.get('Content-Type') || '',
      disposition:res.headers.get('Content-Disposition') || '', finalUrl:res.url || url};
  } catch (error) {
    if (target.protocol!=='https:') throw error;
    const r = await chrome.runtime.sendMessage({type:'lesson-asset',url,linkOnly,job:new URLSearchParams(location.hash.slice(1)).get('sk-download')});
    if (!r?.ok) throw Error(r?.message || error.message);
    if(r.linkedVideo)return r;
    return {bytes:Uint8Array.from(atob(r.base64), c=>c.charCodeAt(0)), type:r.type || '', disposition:r.disposition || '', finalUrl:r.finalUrl || url};
  }
}

function assetFilename(item, response, index) {
  const header = response.disposition || '';
  const encoded = header.match(/filename\*\s*=\s*UTF-8''([^;]+)/i)?.[1];
  let supplied = header.match(/filename\s*=\s*(?:"([^"]+)"|([^;]+))/i);
  supplied = supplied?.[1] || supplied?.[2]?.trim();
  function decoded(s) { try { return decodeURIComponent(s); } catch { return s; } }
  const u = new URL(response.finalUrl);
  const leaf = u.protocol === 'https:' ? decoded(u.pathname.split('/').pop()) : '';
  const candidates = [encoded && decoded(encoded), supplied, item.name, leaf, item.label].filter(Boolean);
  const name = candidates[0] && (encoded || supplied) ? candidates[0] :
    candidates.find(s=>/\.[^./\s]{1,15}$/.test(s)) || item.label || leaf || 'asset';
  const mime=response.type?.split(';')[0].toLowerCase();
  const suffix=({'image/jpeg':'jpg','image/png':'png','image/gif':'gif','image/webp':'webp','image/svg+xml':'svg','video/mp4':'mp4','video/webm':'webm','audio/mpeg':'mp3','text/vtt':'vtt'})[mime];
  const filename=name.split(/[\\/]/).pop();
  return String(index+1).padStart(3,'0')+' - '+filePart(filename)+(suffix && !filename.includes('.') && !supplied && !encoded ? '.'+suffix : '');
}

// Store an unencrypted on-demand HLS rendition with its referenced audio, maps
// and subtitle tracks. Relative references keep the package playable offline.
async function saveHls(master, dir, write) {
  const seen = new Map();
  async function local(url, playlist) {
    if (seen.has(url)) return seen.get(url);
    const id = String(seen.size+1).padStart(5,'0');
    const suffix = new URL(url).pathname.match(/\.([a-z\d]{1,8})$/i)?.[1] || 'bin';
    const path = id + '.' + (playlist ? 'm3u8' : suffix);
    seen.set(url,path);
    const response = await readAsset(url);
    if (!response.bytes.length) throw Error('Empty stream component');
    if (!playlist) { await write(dir+'/'+path,response.bytes); return path; }
    const text = new TextDecoder().decode(response.bytes);
    if (!text.trimStart().startsWith('#EXTM3U')) throw Error('Player did not supply an HLS playlist');
    if (/^#EXT-X-(?:SESSION-)?KEY:(?!METHOD=NONE(?:,|$))/m.test(text)) throw Error('Encrypted playback requires the provider player');
    const lines=text.trim().split(/\r?\n/);
    const variants=[];
    for (let i=0;i<lines.length;i++) if (lines[i].startsWith('#EXT-X-STREAM-INF:')) {
      variants.push({i, bandwidth:Number(lines[i].match(/\bBANDWIDTH=(\d+)/)?.[1] || 0)});
    }
    const chosen=variants.sort((a,b)=>b.bandwidth-a.bandwidth)[0];
    if (!chosen && !lines.includes('#EXT-X-ENDLIST')) throw Error('Live or incomplete playlist');
    const output=[];
    for (let i=0;i<lines.length;i++) {
      let line=lines[i].trim();
      if (!line || line.startsWith('#EXT-X-I-FRAME-STREAM-INF') || line.startsWith('#EXT-X-SESSION-DATA')) continue;
      if (line.startsWith('#EXT-X-STREAM-INF:') && i!==chosen?.i) { i++; continue; }
      if (line.startsWith('#EXT-X-MEDIA:')) {
        const group=line.match(/GROUP-ID="([^"]+)"/)?.[1], type=line.match(/TYPE=([^,]+)/)?.[1];
        if (!chosen || !lines[chosen.i].includes(type+'="'+group+'"')) continue;
      }
      const ref=line.match(/\bURI="([^"]+)"/);
      if (ref) {
        const dest=await local(new URL(ref[1],response.finalUrl).href,line.startsWith('#EXT-X-MEDIA:'));
        line=line.replace(ref[0],'URI="'+dest+'"');
      } else if (!line.startsWith('#')) line=await local(new URL(line,response.finalUrl).href,Boolean(chosen));
      output.push(line);
    }
    await write(dir+'/'+path,output.join('\n')+'\n');
    return path;
  }
  return dir+'/'+await local(master,true);
}
