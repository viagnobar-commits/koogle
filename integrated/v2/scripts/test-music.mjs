import assert from 'node:assert/strict';
import vm from 'node:vm';
import worker,{createMusicTrack,createMusicLyrics,createMusicMidi,createMusicWav,splitSpeechText} from '../worker/index.js';
const base={theme:'그리운 고향과 어머니',genre:'trot',mood:'애절한',mode:'auto',key:'C',bpm:110,seed:2026,seconds:210,range:'low'};
const track=createMusicTrack(base);
assert.deepEqual(createMusicTrack(base),track);
assert.notDeepEqual(createMusicTrack({...base,seed:2027}).events,track.events);
assert.ok(Math.abs(track.duration-210)<10);
assert.equal(track.totalBars,track.sections.reduce((n,s)=>n+s.bars,0));
assert.ok(track.events.every(e=>e.note>=0&&e.note<=127&&e.beat>=0&&e.beat+e.duration<=track.totalBars*4+1e-8&&Number.isFinite(e.note)));
assert.ok(track.events.some(e=>e.instrument==='accordion'));
for(const genre of ['trot','ballad','pop','dance','acoustic','jazz']){
 const song=createMusicTrack({...base,genre,seconds:30});
 assert.ok(song.events.length>25);assert.equal(song.sections.reduce((n,s)=>n+s.bars,0),song.totalBars);
 assert.ok(song.events.some(e=>e.channel===0));assert.ok(song.events.some(e=>e.channel===9));
}
assert.ok(createMusicLyrics(track).includes(base.theme));
const m=createMusicMidi(track);
assert.equal(Buffer.from(m.slice(0,4)).toString(),'MThd');assert.equal(Buffer.from(m.slice(14,18)).toString(),'MTrk');
assert.equal(new DataView(m.buffer).getUint32(18),m.length-22);
const short=createMusicTrack({...base,seconds:30});
const w=await createMusicWav(short,8000);
assert.equal(Buffer.from(w.slice(0,4)).toString(),'RIFF');assert.equal(Buffer.from(w.slice(8,12)).toString(),'WAVE');
const v=new DataView(w.buffer);assert.equal(v.getUint32(40,true),w.length-44);assert.equal(v.getUint32(24,true),8000);
assert.ok(w.subarray(44).some(x=>x!==0));assert.ok(w.length>100000);
const long='국내외 뉴스를 읽어 줍니다. '.repeat(35);const parts=splitSpeechText(long);assert.ok(parts.length>1);assert.ok(parts.every(x=>x.length<=210));assert.deepEqual(splitSpeechText('  '),[]);assert.ok(splitSpeechText('x'.repeat(800)).every(x=>x.length<=210));
for(const route of ['/','/ai','/music','/news/world','/news/domestic','/search-page']){
 const response=await worker.fetch(new Request('https://koogle.example'+route),{});assert.equal(response.status,200);const html=await response.text();for(const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g))new vm.Script(m[1]);
 assert.ok(html.includes('href="/music"'),route);
 if(route==='/ai'){assert.ok(html.includes('id="ai-provider"'));assert.ok(html.includes('id="ai-test"'));assert.ok(html.includes('id="ai-key" type="password"'));}
 if(route==='/music'){assert.ok(html.includes('id="mg-create"'));assert.ok(html.includes('id="mg-audio"'));}
 if(route.startsWith('/news/')||route==='/search-page'){assert.ok(html.includes('id="sp-read"'));assert.ok(html.includes('data-speech-target="lg-narrative"'));}
}
console.log('PASS music track (six genres), original variations, structure, lyrics, MIDI/WAV actual bytes, speech chunks, routes and scripts');
