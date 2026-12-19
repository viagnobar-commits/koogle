// SPDX-License-Identifier: MPL-2.0
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {runAI,status} from '../ide/router.mjs';
import {compareVersions,checkUpdate,downloadUpdate} from '../ide/update.mjs';
const env={OPENAI_API_KEY:'fake-openai-local',OPENAI_MODEL:'test-openai',GEMINI_API_KEY:'fake-gemini-local',GEMINI_MODEL:'test-gemini'};
const success=()=>new Response(JSON.stringify({choices:[{message:{content:'OK'},finish_reason:'stop'}]}));
test('independent providers, compare, fixed endpoint, Bearer auth',async()=>{
 const calls=[];
 const results=await runAI({provider:'both',task:'review',code:'const x=1;'},env,async(url,options)=>{calls.push({url,options});return success();});
 assert.equal(results.length,2);assert.ok(results.every(r=>r.ok));
 assert.equal(calls[0].url,'https://api.openai.com/v1/chat/completions');
 assert.equal(calls[1].url,'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions');
 assert.equal(calls[0].options.headers.Authorization,'Bearer '+env.OPENAI_API_KEY);
 assert.equal(JSON.parse(calls[1].options.body).model,'test-gemini');
});
test('no configured key, partial failure, sanitization and invalid input',async()=>{
 const no=await runAI({provider:'openai',task:'test'},{},()=>assert.fail('no network'));
 assert.equal(no[0].ok,false);
 const results=await runAI({provider:'both',task:'test'},env,async url=>url.includes('openai.com')?new Response('secret',{status:401}):success());
 assert.equal(results[0].ok,false);assert.equal(results[1].ok,true);
 const response=await runAI({provider:'openai',task:'test'},env,async()=>new Response(JSON.stringify({choices:[{message:{content:env.GEMINI_API_KEY}}]})));
 assert.equal(response[0].text,'[REDACTED]');
 await assert.rejects(runAI({provider:'openai',task:'review',code:env.OPENAI_API_KEY},env),/API 키/);
 await assert.rejects(runAI({provider:'__proto__',task:'test'},env),/잘못된/);
 assert.ok(!JSON.stringify(status(env)).includes(env.OPENAI_API_KEY));
});
test('release checks: missing, newer, older, invalid version',async()=>{
 assert.equal(compareVersions('v22.10.0','22.9.0'),1);
 assert.equal(compareVersions('22.0.0','22.1.0'),-1);
 assert.throws(()=>compareVersions('v23.0.0-beta','22.0.0'));
 assert.equal((await checkUpdate('22.1.0',async()=>new Response(null,{status:404}))).state,'no-release');
});
const bytes=Buffer.from('mock zip bytes');
const asset={name:'KOOGLE-source.zip',browser_download_url:'https://github.com/viagnobar-commits/koogle/releases/download/v22.2.0/KOOGLE-source.zip',digest:'sha256:'+createHash('sha256').update(bytes).digest('hex'),size:bytes.length};
const release=(a=asset)=>new Response(JSON.stringify({tag_name:'v22.2.0',draft:false,prerelease:false,assets:[a]}));
test('update checksum, tampering, URL rejection and no downgrade',async()=>{
 const f=async url=>url.includes('api.github.com')?release():new Response(bytes);
 assert.deepEqual((await downloadUpdate('22.1.0',f)).bytes,bytes);
 assert.equal((await checkUpdate('22.3.0',f)).available,false);
 await assert.rejects(downloadUpdate('22.1.0',async url=>url.includes('api.github.com')?release():new Response(Buffer.from('bad zip bytes!'))),/Checksum|size/);
 assert.equal((await checkUpdate('22.1.0',async()=>release({...asset,browser_download_url:'https://example.com/file'}))).asset,null);
 await assert.rejects(downloadUpdate('22.1.0',async url=>url.includes('api.github.com')?release():new Response(null,{status:302,headers:{location:'http://127.0.0.1/secret'}})),/Unexpected/);
});
test('loopback IDE: assets, CSP, origin guard, no credentials in status',async()=>{
 const port=17328,origin='http://127.0.0.1:'+port;
 const child=spawn(process.execPath,['ide/server.mjs'],{env:{...process.env,...env,KOOGLE_IDE_PORT:String(port)},stdio:['ignore','pipe','pipe']});
 try{
  await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('IDE startup timeout')),5000);child.stdout.on('data',c=>{if(String(c).includes(origin)){clearTimeout(timer);resolve();}});child.once('exit',()=>{clearTimeout(timer);reject(Error('IDE exited'));});});
  const home=await fetch(origin+'/');assert.equal(home.status,200);assert.match(home.headers.get('content-security-policy'),/frame-ancestors 'none'/);assert.match(await home.text(),/KOOGLE/);
  for(const name of ['/app.js','/style.css'])assert.equal((await fetch(origin+name)).status,200);
  assert.equal((await fetch(origin+'/.env')).status,404);
  const s=await (await fetch(origin+'/api/status')).text();assert.ok(!s.includes(env.OPENAI_API_KEY));assert.ok(!s.includes(env.GEMINI_API_KEY));
  assert.equal((await fetch(origin+'/api/ai',{method:'POST',headers:{Origin:'https://evil.example','Content-Type':'application/json'},body:'{}'})).status,403);
  assert.equal((await fetch(origin+'/api/ai',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify({provider:'wrong',task:'test'})})).status,400);
 }finally{if(child.exitCode===null){child.kill();await once(child,'exit');}}
});
