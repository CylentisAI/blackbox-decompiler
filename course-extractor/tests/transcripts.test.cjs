const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

function helpers() {
  const location = new URL('https://www.skool.com/example/classroom/course?md=lesson');
  const context = vm.createContext({
    location, URL, AbortSignal,
    // cueText uses a detached textarea solely for HTML entity decoding.
    document: {createElement: () => ({
      set innerHTML(value) { this.value = value.replaceAll('&amp;', '&'); }
    })}
  });
  for (const file of ['captions.js', 'extract.js']) {
    vm.runInContext(readFileSync(join(__dirname, '..', file), 'utf8'), context);
  }
  return context;
}

const original = 'WEBVTT\n\nfirst\n00:00:01.100 --> 00:00:02.200\nA &amp; B.\n';
test('keep a validated original VTT including its cue identifiers', () => {
  const copy = helpers().readCaptionFile(original, 'HTML track', 'en');
  assert.equal(copy.captions, original);
  assert.equal(copy.cueCount, 1);
});
test('empty, HTML, negative-duration and markup-only tracks are gaps', () => {
  for (const text of ['', 'WEBVTT\n', '<html>Please sign in</html>',
    '00:03.000 --> 00:02.000\nwords', '00:01.000 --> 00:02.000\n<b></b>']) {
    assert.throws(() => helpers().readCaptionFile(text, 'HTML track'));
  }
});
test('multiple chapter and embed formats resolve to one YouTube video', () => {
  const {videoProvider} = helpers();
  const id = 'EhWlGingCl0';
  for (const link of ['https://youtu.be/'+id+'?t=2', 'https://www.youtube.com/shorts/'+id,
    'https://www.youtube-nocookie.com/embed/'+id, 'https://m.youtube.com/watch?v='+id+'&t=10']) {
    assert.equal(videoProvider(link).source, 'https://www.youtube.com/watch?v='+id);
  }
  assert.equal(videoProvider('https://www.youtube.com.example/watch?v='+id), null);
});
test('segmented captions require every advertised subtitle segment', async () => {
  const ctx = helpers();
  const master = 'https://stream.video.skool.com/a/master.m3u8';
  const content = new Map([
    [master, '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,LANGUAGE="en",URI="sub.m3u8"'],
    [new URL('sub.m3u8',master).href,'#EXTM3U\n#EXTINF:5,\none.vtt\n#EXTINF:5,\ntwo.vtt\n#EXT-X-ENDLIST'],
    [new URL('one.vtt',master).href,original]
  ]);
  ctx.fetchCaptionText = async url => {
    if (!content.has(url)) throw new Error('Missing segment.');
    return content.get(url);
  };
  await assert.rejects(ctx.readHlsCaptions(master), /Missing segment/);
  content.set(new URL('two.vtt',master).href, original+'\nsecond\n00:06.000 --> 00:07.000\nAnother cue.\n');
  const copy = await ctx.readHlsCaptions(master);
  assert.equal(copy.cueCount, 2);
  assert.equal((copy.captions.match(/WEBVTT/g)||[]).length,1);
});
