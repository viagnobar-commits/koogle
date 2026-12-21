import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {createAiVault,createAiGateway} from '../ai-server.mjs';
const dir=await fs.mkdtemp(path.join(os.tmpdir(),'koogle-ai-test-'));
const origin='http://127.0.0.1:17321',fakeKey='TEST-secret-key-1234',other='TEST-other-key-5678';
let calls=[];
const mock=async(url,opts)=>{
 calls.push([String(url),opts]);assert.equal(opts.redirect,'error');assert.ok(opts.signal);
 if(String(url).includes('/v1beta/models')){assert.equal(opts.headers['x-goog-api-key'],fakeKey);assert.equal(opts.headers.Authorization,undefined);return Response.json({models:[{name:'models/gemini-test',supportedGenerationMethods:['generateContent']},{name:'models/embedding',supportedGenerationMethods:['embedContent']}]})}
 assert.equal(opts.headers.Authorization,'Bearer '+(String(url).includes('googleapis')?fakeKey:other));
 if(String(url).endsWith('/models'))return Response.json({data:[{id:'gpt-test'}]});
 const d=JSON.parse(opts.body);if(d.model==='error')return Response.json({error:fakeKey},{status:429});
 return Response.json({choices:[{message:{content:'OK'}}]});
};
const vault=createAiVault(dir,{persistent:false}),api=createAiGateway(vault,mock);
async function call(action,provider='gemini',extra={},override={}){
 const r=await api(new Request(origin+'/api/ai/'+action,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json',...override},body:JSON.stringify({provider,...extra})}));
 return [r.status,await r.json()];
}
try{
 assert.equal((await call('status'))[1].configured,false);
 assert.equal((await call('save','gemini',{key:fakeKey},{Origin:'https://evil.example'}))[0],403);
 assert.equal((await call('save','fake',{key:fakeKey}))[0],400);
 assert.equal((await call('save','gemini',{key:'x'}))[0],400);
 assert.equal((await call('save','gemini',{key:fakeKey}))[1].configured,true);
 assert.equal((await call('status','openai'))[1].configured,false);
 await call('save','openai',{key:other});
 assert.deepEqual((await call('models'))[1].models,['gemini-test']);
 assert.deepEqual((await call('models','openai'))[1].models,['gpt-test']);
 assert.equal((await call('test','gemini',{model:'gemini-test'}))[1].text,'OK');
 assert.equal((await call('chat','openai',{model:'gpt-test',prompt:'안녕하세요'}))[1].text,'OK');
 assert.equal(calls.at(-1)[0],'https://api.openai.com/v1/chat/completions');
 assert.equal(JSON.parse(calls.at(-1)[1].body).messages[0].content,'안녕하세요');
 const err=await call('chat','gemini',{model:'error',prompt:'test'});assert.equal(err[0],502);assert.ok(err[1].error.includes('429'));assert.ok(!JSON.stringify(err).includes(fakeKey));
 assert.equal((await call('chat','gemini',{model:'https://evil.example?x',prompt:'test'}))[0],400);
 assert.equal((await call('chat','gemini',{model:'gemini-test',prompt:'x'.repeat(16001)}))[0],400);
 assert.equal((await call('remove'))[1].configured,false);
 assert.equal((await call('test','gemini',{model:'gemini-test'}))[0],400);
 assert.equal((await call('status','openai'))[1].configured,true);
 assert.deepEqual(await fs.readdir(dir),[]);
 // Simulate encrypted storage I/O without claiming to exercise Windows DPAPI on Linux.
 const crypt=async(v,protect)=>protect?'encrypted:'+Buffer.from(v).toString('base64'):Buffer.from(v.slice(10),'base64').toString();
 const persistent=createAiVault(dir,{persistent:true,crypt});await persistent.set('openai',other);
 assert.ok(!(await fs.readFile(path.join(dir,'openai.dpapi'),'utf8')).includes(other));
 assert.equal(await createAiVault(dir,{persistent:true,crypt}).get('openai'),other);
 await persistent.remove('openai');assert.equal(await persistent.get('openai'),'');
 console.log('PASS AI: provider isolation, model listing, chat/test, fixed HTTPS endpoints, same-origin, key redaction, limits, deletion, persistence adapter (mock DPAPI)');
}finally{await fs.rm(dir,{recursive:true,force:true})}
