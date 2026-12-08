const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
function helpers(){
  const context=vm.createContext({URL,TextDecoder, document:{baseURI:'https://www.skool.com/course/'},filePart:s=>s});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../assets.js'),'utf8'),context);
  return context;
}
test('discovers metadata attachments without a file extension or a PDF preview',()=>{
  const h=helpers();
  const items=h.lessonResources({resources:JSON.stringify([{title:'Kit',url:'../file?id=1'},{title:'Notes',metadata:{url:'/notes'}}])});
  assert.equal(items[0].url,'https://www.skool.com/file?id=1');
  assert.equal(items[1].url,'https://www.skool.com/notes');
  assert.equal(h.assetAddress(''), '');
});
test('server filename, opaque bytes and duplicate display names',()=>{
  const h=helpers(),response={disposition:"attachment; filename*=UTF-8''course%20kit.rar",finalUrl:'https://example.com/download'};
  assert.equal(h.assetFilename({label:'Files'},response,0),'001 - course kit.rar');
  assert.equal(h.assetFilename({label:'Files'},response,1),'002 - course kit.rar');
  assert.equal(h.assetFilename({name:'AGENTS.md'},{...response,disposition:''},0),'001 - AGENTS.md');
});
test('offline HLS retains the selected rendition, alternate audio and initialization file',async()=>{
  const h=helpers();const base='https://example.com/video/';
  const pieces={
    'master':'#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="main",URI="audio"\n#EXT-X-STREAM-INF:BANDWIDTH=50\nlow\n#EXT-X-STREAM-INF:BANDWIDTH=90,AUDIO="main"\nhigh',
    'audio':'#EXTM3U\n#EXTINF:1,\nsound.aac\n#EXT-X-ENDLIST','high':'#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:1,\nvideo.m4s\n#EXT-X-ENDLIST',
    'sound.aac':'audio bytes','init.mp4':'init bytes','video.m4s':'video bytes'};
  h.readAsset=async url=>{const data=pieces[url.slice(base.length)];assert.ok(data);return {bytes:new TextEncoder().encode(data),finalUrl:url};};
  const files=new Map();const entry=await h.saveHls(base+'master','videos/1',(p,b)=>files.set(p,b));
  assert.equal(files.size,6);assert.match(files.get(entry),/URI="\d+\.m3u8"/);assert.doesNotMatch(files.get(entry),/low|high|https:/);
  delete pieces['video.m4s'];await assert.rejects(h.saveHls(base+'master','videos/1',()=>{}));
});
