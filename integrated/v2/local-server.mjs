// SPDX-License-Identifier: MPL-2.0
// KOOGLE v24 portal engine: authenticated Python gateway only.
// No independent externally accessible listener, no tray or startup registration.
import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import {Readable} from 'node:stream';
import {createCipheriv,createDecipheriv,randomBytes,timingSafeEqual} from 'node:crypto';
import worker from './worker/index.js';
import {createAiVault,createAiGateway} from './ai-server.mjs';
const secret=process.env.KOOGLE_INTERNAL_TOKEN||'';
const hexkey=process.env.KOOGLE_FILES_KEY||'';
const dataDir=process.env.KOOGLE_FILES_DIR;
const aiDir=process.env.KOOGLE_AI_DIR;
if(!/^[a-f0-9]{64}$/.test(secret)||!/^[a-f0-9]{64}$/.test(hexkey)||!dataDir||!aiDir)throw Error('KOOGLE authenticated launcher required');
const key=Buffer.from(hexkey,'hex');
delete process.env.KOOGLE_INTERNAL_TOKEN;
delete process.env.KOOGLE_FILES_KEY;
const uuidPattern=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const MAX_TOTAL=500*1024*1024;
const MAX_ITEM=25*1024*1024;
const root=async()=>{await fs.mkdir(dataDir,{recursive:true,mode:0o700});const st=await fs.lstat(dataDir);if(!st.isDirectory()||st.isSymbolicLink())throw Error('Invalid file store');return dataDir};
function itemId(key){const id=key.split('/').at(-1);if(!uuidPattern.test(id))throw Error('Invalid item ID');return id}
function seal(data,id){
 const nonce=randomBytes(12);const c=createCipheriv('aes-256-gcm',key,nonce);c.setAAD(Buffer.from('KOOGLE files v1:'+id));
 return Buffer.concat([Buffer.from('KF1'),nonce,c.update(data),c.final(),c.getAuthTag()]);
}
function open(data,id){
 if(data.length<31||data.subarray(0,3).toString()!=='KF1')throw Error('Invalid encrypted file');
 const d=createDecipheriv('aes-256-gcm',key,data.subarray(3,15));d.setAAD(Buffer.from('KOOGLE files v1:'+id));d.setAuthTag(data.subarray(-16));
 return Buffer.concat([d.update(data.subarray(15,-16)),d.final()]);
}
async function readSafe(file,limit){const s=await fs.lstat(file);if(!s.isFile()||s.isSymbolicLink()||s.size>limit)throw Error('Invalid encrypted file');return fs.readFile(file)}
async function metadata(){
 const folder=await root(),a=[];
 for(const name of await fs.readdir(folder)){
  if(!name.endsWith('.meta.kf')||!uuidPattern.test(name.slice(0,-8)))continue;
  const id=name.slice(0,-8);
  const m=JSON.parse(open(await readSafe(path.join(folder,name),65536),id+':meta').toString('utf8'));
  if(m.id!==id||!Number.isSafeInteger(m.size)||m.size<0||m.size>MAX_ITEM||typeof m.date!=='string')throw Error('Invalid metadata');
  a.push(m);
 }
 return a;
}
let writeQueue=Promise.resolve();
function enqueue(fn){const job=writeQueue.then(fn);writeQueue=job.catch(()=>{});return job}
const bucket={
 async list({prefix,limit}){await writeQueue;const all=(await metadata()).sort((a,b)=>b.date.localeCompare(a.date));return {objects:all.slice(0,limit).map(m=>({key:prefix+m.id,customMetadata:m.meta,size:m.size,uploaded:new Date(m.date)})),truncated:all.length>limit}},
 async put(k,bytes,options){const id=itemId(k);return enqueue(async()=>{const a=await metadata();if(bytes.length>MAX_ITEM||a.length>=500||a.reduce((n,m)=>n+m.size,0)+bytes.length>MAX_TOTAL)throw Error('Local storage limit');const base=path.join(await root(),id);
  const m=Buffer.from(JSON.stringify({id,size:bytes.length,date:new Date().toISOString(),meta:options.customMetadata}));
  await fs.writeFile(base+'.data.kf',seal(Buffer.from(bytes),id+':data'),{flag:'wx',mode:0o600});
  try{await fs.writeFile(base+'.meta.kf',seal(m,id+':meta'),{flag:'wx',mode:0o600})}catch(e){await fs.unlink(base+'.data.kf').catch(()=>{});throw e}
 })},
 async get(k){await writeQueue;const id=itemId(k),base=path.join(await root(),id);try{const m=JSON.parse(open(await readSafe(base+'.meta.kf',65536),id+':meta').toString('utf8'));const bytes=open(await readSafe(base+'.data.kf',MAX_ITEM+31),id+':data');if(m.id!==id||bytes.length!==m.size)throw Error('File integrity');return {body:bytes,size:bytes.length,customMetadata:m.meta}}catch(e){if(e.code==='ENOENT')return null;throw e}},
 async delete(k){const id=itemId(k);return enqueue(async()=>{const base=path.join(await root(),id);for(const ext of ['.meta.kf','.data.kf'])await fs.unlink(base+ext).catch(e=>{if(e.code!=='ENOENT')throw e})})}
};
const env={BUCKET:bucket,BRAVE_SEARCH_API_KEY:process.env.BRAVE_SEARCH_API_KEY};
const aiGateway=createAiGateway(createAiVault(aiDir));
function authorized(value){return typeof value==='string'&&value.length===secret.length&&/^[a-f0-9]{64}$/.test(value)&&timingSafeEqual(Buffer.from(value),Buffer.from(secret))}
let origin='';
const server=http.createServer(async(req,res)=>{
 try{
  if(!authorized(req.headers['x-koogle-internal'])||req.headers.host!==new URL(origin).host||!req.url?.startsWith('/')||req.url.startsWith('//')){res.writeHead(403);res.end('Gateway authentication required');return}
  const url=new URL(req.url,origin);if(url.origin!==origin){res.writeHead(403);res.end('Local access only');return}
  const method=req.method||'GET',mutating=!['GET','HEAD'].includes(method);
  const headers=new Headers();
  for(const [k,v] of Object.entries(req.headers))if(v!==undefined&&!['x-koogle-internal','cookie','authorization','connection','host'].includes(k))headers.set(k,Array.isArray(v)?v.join(', '):v);
  if(mutating)headers.set('origin',origin);
  headers.set('oai-authenticated-user-id','koogle-local-user');
  const request=new Request(url,{method,headers,...(mutating?{body:req,duplex:'half'}:{})});
  const response=url.pathname.startsWith('/api/ai/')?await aiGateway(request):await worker.fetch(request,env);
  res.statusCode=response.status;for(const [k,v] of response.headers)res.setHeader(k,v);
  if(response.body&&method!=='HEAD'){const stream=Readable.fromWeb(response.body);stream.on('error',()=>res.destroy());res.on('close',()=>stream.destroy());stream.pipe(res)}else res.end();
 }catch{if(!res.headersSent)res.writeHead(500);res.end('KOOGLE portal engine error')}
});
server.requestTimeout=20000;server.headersTimeout=10000;
server.on('error',()=>{process.exitCode=1;process.exit(1)});
server.listen(0,'127.0.0.1',()=>{origin='http://127.0.0.1:'+server.address().port;console.log('KOOGLE_PORTAL_READY '+server.address().port)});
function shutdown(){server.close();server.closeAllConnections();setTimeout(()=>process.exit(0),100).unref()}
for(const sig of ['SIGINT','SIGTERM'])process.on(sig,shutdown);
// 부모 Python 종료시 stdin EOF로 보조 엔진도 종료.
process.stdin.resume();process.stdin.on('end',shutdown);
