// SPDX-License-Identifier: MPL-2.0
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
const port=17327,origin='http://127.0.0.1:'+port;
const dir=await fs.mkdtemp(path.join(os.tmpdir(),'koogle-local-test-'));
const entry=process.argv[2]||'local-server.mjs';
const child=spawn(process.execPath,[entry,'--no-browser'],{env:{...process.env,KOOGLE_PORT:String(port),KOOGLE_DATA_DIR:dir},stdio:['ignore','pipe','pipe']});
try{
 await new Promise((resolve,reject)=>{let timeout=setTimeout(()=>reject(Error('startup timeout')),5000);child.stdout.on('data',c=>{if(String(c).includes(origin)){clearTimeout(timeout);resolve()}});child.stderr.on('data',c=>process.stderr.write(c));child.on('exit',code=>{clearTimeout(timeout);reject(Error('child exit '+code))})});
 const get=async p=>fetch(origin+p);
 for(const p of ['/','/music','/news/domestic','/news/world','/markets','/files','/login']){const r=await get(p);assert.equal(r.status,200);const text=await r.text();assert.ok(text.includes('KOOGLE'),p);if(p==='/')assert.ok(text.includes('id="nav-master"'));if(p==='/login')assert.ok(text.includes('ChatGPT 계정과 API 키가 필요하지 않습니다'))}
 assert.equal(await new Promise((resolve,reject)=>http.get(origin+'/',{headers:{Host:'evil.example'}},r=>{r.resume();resolve(r.statusCode)}).on('error',reject)),403);
 assert.equal((await fetch(origin+'/api/transfers?name=test.txt',{method:'POST',body:'test',headers:{Origin:'https://evil.example'}})).status,403);
 const upload=await fetch(origin+'/api/transfers?name=test.txt',{method:'POST',body:'KOOGLE file test',headers:{Origin:origin}});
 assert.equal(upload.status,201);const {id}=await upload.json();
 let list=await (await get('/api/transfers')).json();assert.equal(list.files.length,1);assert.equal(list.files[0].name,'test.txt');
 assert.equal(await (await get('/api/transfers/download?id='+id)).text(),'KOOGLE file test');
 assert.equal((await fetch(origin+'/api/transfers?id='+id,{method:'DELETE',headers:{Origin:origin}})).status,200);
 list=await (await get('/api/transfers')).json();assert.equal(list.files.length,0);
 const demo=await (await get('/api/stock-history?symbol=005930.KS&mode=demo')).json();assert.equal(demo.ok,true);assert.equal(demo.mode,'demo');
 const results=await Promise.all([get('/api/special-news?scope=domestic&category=technology&publisher=zdnet.co.kr&days=7'),get('/api/special-news?scope=international&category=science')]);
 for (const r of results){const j=await r.json();console.log('Live RSS check:',j.ok,j.items.length,j.label,j.error||'');assert.ok(Array.isArray(j.items))}
 console.log('PASS localhost pages, origin guard, file save/download/delete, stock simulation, news API',entry);
}finally{child.kill();await new Promise(resolve=>child.once('exit',resolve));await fs.rm(dir,{recursive:true,force:true})}
