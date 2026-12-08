async function packageHash(bytes) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))].map(b => b.toString(16).padStart(2, '0')).join('');
}

async function packagePath(root, parts) {
  let dir = root;
  for (const part of parts) dir = await dir.getDirectoryHandle(part, {create: true});
  return dir;
}

async function savePackage(root, lesson, sink) {
  const dir = await packagePath(root, [...lesson.directories, lesson.folder]);
  try {
    const prior = JSON.parse(await (await (await dir.getFileHandle('lesson.json')).getFile()).text());
    if (prior.url !== lesson.url) throw new Error('This folder belongs to another lesson. Choose a distinct lesson name.');
  } catch (error) {
    if (error.name !== 'NotFoundError') throw error;
  }
  const files = [], missing = [...lesson.missing];
  const encoder = new TextEncoder();
  const version = lesson.capturedAt.replace(/[:.]/g, '-');
  async function write(relative, data) {
    const bytes = typeof data === 'string' ? encoder.encode(data) : new Uint8Array(data);
    if (sink) {
      const sha256=await packageHash(bytes);
      try {await sink([...lesson.directories,lesson.folder,relative].join('/'),bytes);}
      catch(error){error.storageFailure=true;throw error;}
      files.push({path:relative,bytes:bytes.byteLength,sha256});
      return;
    }
    const parts = relative.split('/');
    const filename = parts.pop();
    const parent = await packagePath(dir, parts);
    const hash = await packageHash(bytes);
    let same = false;
    try {
      const old = await (await parent.getFileHandle(filename)).getFile();
      same = await packageHash(await old.arrayBuffer()) === hash;
      if (!same) {
        const backup = await packagePath(dir, ['.versions', version, ...parts]);
        const out = await (await backup.getFileHandle(filename, {create: true})).createWritable();
        await out.write(old); await out.close();
      }
    } catch (error) { if (error.name !== 'NotFoundError') throw error; }
    if (!same) {
      const out = await (await parent.getFileHandle(filename, {create: true})).createWritable();
      await out.write(bytes); await out.close();
    }
    files.push({path: relative, bytes: bytes.byteLength, sha256: hash});
  }
  const selection=lesson.selection || {};
  const assets=[];
  async function download(item, folder, index) {
    const target=item.url && new URL(item.url);
    const source=target?.protocol==='https:' ? target.origin+target.pathname : target?.protocol || '';
    const record={kind:folder,label:item.label || item.name || folder,source,status:'missing'};
    assets.push(record);
    if(item.reference){
      record.source=item.url;
      record.status='linked page';
      return;
    }
    try {
      const linkOnly=lesson.captureVideoFiles!==true;
      if(linkOnly && (videoAsset(item.url) || videoAsset(item.name || item.label || '') || (item.url && videoProvider(item.url)))){
        record.status='linked video';return;
      }
      const cached=await lesson.reuseAsset?.(record,index);
      if(cached){await write(cached.match.path,cached.bytes);Object.assign(record,cached.match);return record.path;}
      const response=await readAsset(item.url,linkOnly);
      if(response.linkedVideo){record.status='linked video';return;}
      const path=folder+'/'+assetFilename(item,response,index);
      record.type=response.type;
      if (!response.bytes.length) throw Error('Empty response');
      if (/^(text\/html|application\/xhtml\+xml)\b/i.test(response.type) && !/attachment/i.test(response.disposition)) {
        if(folder==='resources' && target?.protocol==='https:'){
          Object.assign(record,{status:'linked page',source:target.href});
          return;
        }
        throw Error('Expected media but received a web page');
      }
      if(folder==='videos'){
        if(new TextDecoder().decode(response.bytes.subarray(0,7))==='#EXTM3U'){
          record.path=await saveHls(item.url,folder+'/'+String(index+1).padStart(3,'0'),write);
          record.status='saved';return record.path;
        }
        if(/dash\+xml/i.test(response.type) || /<MPD[\s>]/.test(new TextDecoder().decode(response.bytes.subarray(0,512))))
          throw Error('DASH player exposed a manifest; offline renditions were not captured');
      }
      await write(path,response.bytes);
      Object.assign(record,{status:'saved',path,bytes:response.bytes.length});
      return path;
    } catch (error) {
      if(error.storageFailure)throw error;
      const img=item.element;
      if(folder==='images' && img?.isConnected){
        if(!item.url && !img.alt.trim() && !img.title.trim() && !img.naturalWidth &&
            !img.closest('picture') && !img.getAttribute('aria-label') &&
            !img.getAttribute('srcset') && !img.getAttribute('data-srcset') &&
            getComputedStyle(img).backgroundImage==='none' &&
            (!img.getBoundingClientRect().width || !img.getBoundingClientRect().height)){
          record.status='empty image element';
          return;
        }
        if(img.complete && img.naturalWidth>1 && img.naturalHeight>1){
          let png;
          try{
            const canvas=document.createElement('canvas');
            canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;
            canvas.getContext('2d').drawImage(img,0,0);
            png=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
          }catch{/* Cross-origin pixels may require a visible-tab screenshot. */}
          if(png?.size){
            const path=folder+'/'+String(index+1).padStart(3,'0')+' - rendered.png';
            await write(path,await png.arrayBuffer());
            Object.assign(record,{status:'saved',path,bytes:png.size,type:'image/png',method:'rendered image'});
            return path;
          }
        }
      }
      record.reason=error.message;
      if(target?.protocol==='https:')record.attemptedUrl=target.href;
      missing.push(record.label+' — '+error.message);
    }
  }
  const escape = s => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');
  const wrap = body => `<!doctype html><html><head><meta charset="utf-8"><title>${escape(lesson.title)}</title><style>body{max-width:850px;margin:40px auto;padding:0 24px;font:16px/1.6 system-ui}img{max-width:100%;height:auto}pre{white-space:pre-wrap}p:empty{min-height:1em}</style></head><body><h1>${escape(lesson.title)}</h1><article>${body}</article></body></html>`;
  const original=new DOMParser().parseFromString(lesson.rawHtml,'text/html');
  if(selection.images===false)for(const img of original.querySelectorAll('picture,img'))img.remove();
  const html=selection.images===false?original.body.innerHTML:lesson.rawHtml;
  if(selection.description!==false)await write('Description.source.html',wrap(html));
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const imageNodes = [...doc.querySelectorAll('img')];
  for (let i = 0; selection.images!==false && i < lesson.images.length; i++) {
    const item = lesson.images[i];
    const path = await download(item,'images',i);
    if (path) {
      imageNodes[i]?.setAttribute('src', path);
      imageNodes[i]?.removeAttribute('srcset');
    }
  }
  for (const node of doc.querySelectorAll('script,iframe')) node.remove();
  for (const node of doc.querySelectorAll('*')) for (const attr of [...node.attributes]) {
    if (attr.name.startsWith('on') || ['contenteditable', 'draggable', 'originalsrc'].includes(attr.name)) node.removeAttribute(attr.name);
  }
  const videoReport = [];
  const transcriptSections = [];
  for (const [index, video] of lesson.videos.entries()) {
    const {captions,transcript,mediaUrl,...record}=video;
    record.mediaStatus='link only';
    if(lesson.captureVideoFiles===true){
      try {
        if (!mediaUrl) throw Error('Player exposes no downloadable media source');
        if (/\.m3u8(?:[?#]|$)/i.test(mediaUrl)) {
          record.mediaPath=await saveHls(mediaUrl,'videos/'+String(index+1).padStart(3,'0'),write);
        } else {
          record.mediaPath=await download({label:video.label,url:mediaUrl},'videos',index);
        }
      } catch(error) { if(error.storageFailure)throw error; missing.push(record.provider+' video — '+error.message); record.mediaError=error.message; }
      record.mediaStatus=record.mediaPath?'saved':'missing';
    }
    if(selection.transcripts===false){videoReport.push(record);continue;}
    const captionFile = lesson.videos.length===1 ? 'Captions.source.vtt' : 'Captions.'+String(index+1).padStart(2,'0')+'.vtt';
    if (captions) {
      const rendered = timestampedTranscript(captions);
      if (!rendered.trim()) throw new Error('A verified caption track could not be written to Markdown.');
      await write(captionFile,captions);
      record.captionFile=captionFile;
      transcriptSections.push(rendered);
    } else if(transcript?.trim()) transcriptSections.push(transcript);
    else {
      record.status='missing';
      const reason=record.reason || 'No readable transcript was found.';
      missing.push('Video '+(index+1)+' ('+video.provider+'): '+reason);
      transcriptSections.push('Transcript unavailable. '+reason);
    }
    if(lesson.videos.length>1)transcriptSections[transcriptSections.length-1]=
      '### Video '+(index+1)+' · '+mdLabel(video.provider)+'\n\n'+transcriptSections.at(-1);
    videoReport.push(record);
  }
  for (const [index,item] of (selection.resources===false?[]:lesson.resources).entries()) {
    const path=await download(item,'resources',index);
    if(path && /transcript/i.test(item.label) && videoReport.length===1){
      videoReport[0].suppliedDocument=path;
      if(videoReport[0].status==='missing')missing.push('A supplied transcript document is included; its text and video match have not been verified.');
    }
  }
  const captured=videoReport.filter(video=>video.status==='captured').length;
  const coverage = selection.transcripts===false?'Transcripts excluded':videoReport.length ? captured+'/'+videoReport.length+' video transcripts' : 'No video detected';
  const sourceLinks = files.filter(f => f.path.startsWith('resources/') || f.path==='Description.source.html' || f.path.endsWith('.vtt'))
    .map(f => '- [' + mdLabel(f.path) + '](' + mdPath(f.path) + ')');
  for(const ref of assets.filter(a=>a.status==='linked page'))sourceLinks.push('- ['+mdLabel(ref.label)+'](<'+ref.source+'>)');
  for(const item of assets.filter(a=>a.status==='linked video'))sourceLinks.push('- ['+mdLabel(item.label)+'](<'+(item.source.startsWith('https://')?item.source:lesson.url)+'>)');
  for(const video of videoReport){
    if(video.mediaPath)sourceLinks.push('- [Offline '+mdLabel(video.provider)+' video]('+mdPath(video.mediaPath)+')');
    if(video.source && video.source!==lesson.url)sourceLinks.push('- ['+mdLabel(video.provider+' video')+'](<'+video.source+'>)');
  }
  const sections = ['# ' + lesson.title, lesson.course + (lesson.module ? ' · ' + lesson.module : ''), '[Source lesson](<' + lesson.url + '>)',
    ...(selection.description===false?[]:['## Instructor’s written description', descriptionMarkdown(doc.body, lesson.url) || lesson.description || 'No written description captured.']),
    ...(selection.transcripts===false?[]:['## Spoken transcript', transcriptSections.join('\n\n') || coverage + '.']), '## Resources and gaps',
    [...sourceLinks, ...missing.map(gap => '- ' + gap)].join('\n')];
  await write('lesson.md', sections.join('\n\n') + '\n');
  await write('inventory.json',JSON.stringify({lessonId:lesson.lessonId,description:Boolean(lesson.rawHtml),selection,links:selection.description===false?[]:lesson.links,assets,videos:videoReport,missing,files},null,2));
  const relative = file => [...lesson.directories, lesson.folder, file].join('/');
  const verification = files
    .map(f=>({path:relative(f.path),bytes:f.bytes,sha256:f.sha256}));
  return {unresolved:assets.filter(a=>a.reason).map(a=>({label:a.label,reason:a.reason,url:a.attemptedUrl})),coverage, videos:videoReport, artifacts:files.map(f=>relative(f.path)), verification,
    markdown:relative('lesson.md'),partial:Boolean(missing.length),missing,files:files.length};
}
