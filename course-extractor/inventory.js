function courseAddress(value) {
  try {
    const url = new URL(value);
    if (url.protocol !== 'https:' || url.username || url.password || url.port ||
        !/(^|\.)skool\.com$/.test(url.hostname) || !/^\/[\w-]+\/classroom\/[\w-]+\/?$/.test(url.pathname)) return null;
    const clean = new URL(url.pathname.replace(/\/$/, ''), url.origin);
    const id = url.searchParams.get('md');
    if (id) clean.searchParams.set('md', id);
    return clean;
  } catch { return null; }
}
function courseKey(url) { return url.origin + url.pathname; }

function syllabus(doc, source) {
  const data = JSON.parse(doc.getElementById('__NEXT_DATA__')?.textContent || '{}').props?.pageProps;
  const tree = data?.course;
  const title = tree?.course?.metadata?.title || tree?.metadata?.title || doc.title.split(' - ').pop().split(' · ')[0];
  const lessons = [], seen = new Set();
  function visit(node, groups) {
    const item = node.course || node;
    if([node,item,item.metadata].some(accessBlocked))return;
    const label = item.metadata?.title || item.title;
    if (item.unitType === 'module' && item.id && !seen.has(item.id)) {
      seen.add(item.id);
      const url = new URL(courseKey(source));
      url.searchParams.set('md',item.id);
      lessons.push({id:item.id,title:label || item.id,url:url.href,groups});
    }
    const branch = item.unitType === 'set' ? [...groups,{id:item.id,title:label || 'Untitled module'}] : groups;
    for (const child of node.children || []) visit(child,branch);
  }
  for (const node of tree?.children || []) visit(node,[]);
  return {title,lessons};
}
function filePart(text) {
  return String(text || '').replace(/[<>:"/\\|?*\x00-\x1f]/g,' ').replace(/\s+/g,' ').trim().slice(0,100).replace(/^\.+|[. ]+$/g,'') || 'Untitled';
}

function classroomAddress(value) {
  try {
    const u=new URL(value);
    if (!courseAddress(new URL(u.pathname.replace(/\/$/,'')+'/course',u.origin).href) ||
        u.username || u.password || u.port) return null;
    return new URL(u.pathname.replace(/\/$/,''),u.origin);
  } catch {return null;}
}
function downloadAddress(value){return courseAddress(value)||classroomAddress(value);}
function sameClassroom(course,room){
  return course && room && course.origin===room.origin &&
    course.pathname.split('/').slice(0,3).join('/')===room.pathname;
}
function accessBlocked(record){
  return !!record && (record.locked===true || record.isLocked===true || record.hasAccess===false || record.canAccess===false);
}
function classroomInventory(doc,room){
  const props=JSON.parse(doc.getElementById('__NEXT_DATA__')?.textContent||'{}').props?.pageProps||{};
  const records=new Map();
  for(const entry of props.allCourses||[]){
    const c=entry.course||entry,slug=c.name||c.slug||c.id;
    if(!/^[\w-]+$/.test(slug||''))continue;
    const url=room.href+'/'+slug;
    records.set(url,{url,title:c.metadata?.title||c.title||slug,locked:[entry,c,c.metadata].some(accessBlocked),visible:false});
  }
  const anchors=[...doc.querySelectorAll('a[href]')];
  function examine(card,r,linked){
    const label=(card.innerText||card.textContent||'');
    const blocked=/\b(?:unlock (?:with|at|for|by)|course (?:is )?locked|buy access|purchase course)\b/i.test(label) ||
      !!card.querySelector('[aria-label="Locked" i],[data-locked="true"],[data-icon="lock"],svg.lucide-lock');
    r.locked ||= blocked;
    r.visible ||= linked || /\b\d{1,3}\s*%/.test(label);
  }
  for(const a of anchors){
    const u=courseAddress(a.href);
    if(!sameClassroom(u,room))continue;
    const url=courseKey(u),r=records.get(url)||{url,title:(a.innerText||'').trim().split('\n')[0]||u.pathname.split('/').pop(),locked:false,visible:false};
    examine(a,r,true);records.set(url,r);
  }
  // Skool also renders clickable divs. Match their titles to the catalogue before reading the individual card.
  const titles=new Map();
  for(const r of records.values())titles.set(r.title,r);
  for(const e of doc.querySelectorAll('h1,h2,h3,h4,h5,span,div,p')){
    if(e.childElementCount)continue;
    const r=titles.get(e.textContent.trim());if(!r)continue;
    let card=e;
    while(card.parentElement&&card.parentElement!==doc.body){
      const parent=card.parentElement;
      if([...titles.keys()].some(t=>t!==r.title&&(parent.innerText||'').split('\n').some(line=>line.trim()===t)))break;
      card=parent;
    }
    examine(card,r,false);
  }
  return [...records.values()];
}
function jobAllowsPage(job,page){
  const room=classroomAddress(job.source);
  if(!room)return page&&courseKey(page)===courseKey(new URL(job.source));
  return page&&(page.href===room.href || (sameClassroom(page,room)&&job.entries?.some(e=>courseKey(new URL(e.url))===courseKey(page))));
}
