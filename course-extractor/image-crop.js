// This function runs in the lesson tab. Coordinates describe fully visible artwork only.
function visibleLessonPictures(){
  const body=document.querySelector('.tiptap[contenteditable="false"],.ProseMirror[contenteditable="false"],[data-lesson-content]');
  return [...(body?.querySelectorAll('img') || [])].flatMap((img,index)=>{
    const r=img.getBoundingClientRect();
    if(!img.complete || img.naturalWidth<=1 || img.naturalHeight<=1 || r.width<2 || r.height<2 ||
      r.left<0 || r.top<0 || r.right>innerWidth || r.bottom>innerHeight || !img.checkVisibility?.({checkOpacity:true,checkVisibilityCSS:true}))return [];
    for(const x of [r.left+1,r.left+r.width/2,r.right-1]){
      for(const y of [r.top+1,r.top+r.height/2,r.bottom-1]){
        if(document.elementFromPoint(x,y)!==img)return [];
      }
    }
    return [{index,label:img.alt || img.title || 'Lesson image '+(index+1),src:img.currentSrc,
      x:r.x,y:r.y,w:r.width,h:r.height,vw:innerWidth,vh:innerHeight,url:location.href}];
  });
}

async function initImageScreenshots(tab){
  async function inspect(){
    const [result]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:visibleLessonPictures});
    return result.result;
  }
  const pictures=await inspect();
  if(!pictures.length)return;
  const select=document.getElementById('picture'),button=document.getElementById('snap');
  for(const pic of pictures)select.add(new Option(pic.label,String(pic.index)));
  document.getElementById('screenshots').hidden=false;
  button.onclick=async()=>{
    button.disabled=true;
    try{
      const original=pictures.find(pic=>pic.index===Number(select.value));
      async function confirm(){
        const [active]=await chrome.tabs.query({active:true,windowId:tab.windowId});
        const current=(await inspect()).find(pic=>pic.index===original.index);
        if(active?.id!==tab.id || JSON.stringify(current)!==JSON.stringify(original))
          throw Error('The lesson view changed. Reopen the extension with the image fully visible.');
      }
      await confirm();
      const data=await chrome.tabs.captureVisibleTab(tab.windowId,{format:'png'});
      await confirm();
      const frame=await createImageBitmap(await (await fetch(data)).blob());
      const sx=frame.width/original.vw,sy=frame.height/original.vh;
      const canvas=document.createElement('canvas');
      canvas.width=Math.max(1,Math.round(original.w*sx));canvas.height=Math.max(1,Math.round(original.h*sy));
      canvas.getContext('2d').drawImage(frame,original.x*sx,original.y*sy,original.w*sx,original.h*sy,0,0,canvas.width,canvas.height);
      frame.close();
      await chrome.downloads.download({url:canvas.toDataURL('image/png'),filename:'lesson-image-'+(original.index+1)+'.png',saveAs:false});
      document.getElementById('status').textContent='Screenshot sent to Downloads. You can add it to the matching missing item.';
    }catch(error){document.getElementById('status').textContent=error.message;}
    finally{button.disabled=false;}
  };
}
