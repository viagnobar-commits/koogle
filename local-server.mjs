// SPDX-License-Identifier: MPL-2.0
import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
import {Readable} from 'node:stream';
import worker from './worker/index.js';

import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
const execFileAsync=promisify(execFile);
async function handleMusicPythonBundle(req,res){
 const chunks=[];
 for await(const c of req) chunks.push(c);
 const body=JSON.parse(Buffer.concat(chunks).toString('utf8')||'{}');
 const pyScript=path.join(path.dirname(fileURLToPath(import.meta.url)),'쿠글_음악_생성기-최종통합본.py');
 try{await fs.access(pyScript)}catch{
  res.writeHead(404,{'Content-Type':'application/json;charset=utf-8'});
  res.end(JSON.stringify({error:'쿠글_음악_생성기-최종통합본.py 파일이 같은 폴더에 없습니다.'}));
  return;
 }
 const tmpDir=await fs.mkdtemp(path.join(os.tmpdir(),'koogle-py-music-'));
 const zipOut=path.join(tmpDir,'bundle.zip');
 try{
  const args=[pyScript,'--genre',String(body.genre||'k_ballad'),'--vocal',String(body.vocal||'female'),'--mood',String(body.mood||'auto'),'--duration',String(body.duration||'180'),'--story',String(body.story||'비 오는 저녁의 노래'),'--bundle-zip',zipOut];
  if(body.chord) args.push('--chord',String(body.chord));
  if(body.bpm) args.push('--bpm',String(body.bpm));
  if(body.classical) args.push('--classical');
  if(body.memo) args.push('--memo',String(body.memo));
  if(body.title) args.push('--title',String(body.title));
  const pyBin=process.platform==='win32'?'python':'python3';
  await execFileAsync(pyBin,args,{timeout:120000});
  const zipBytes=await fs.readFile(zipOut);
  res.writeHead(200,{'Content-Type':'application/zip','Content-Disposition':'attachment; filename="koogle_music_bundle.zip"','Content-Length':String(zipBytes.length),'Cache-Control':'no-store'});
  res.end(zipBytes);
 }catch(e){
  res.writeHead(500,{'Content-Type':'application/json;charset=utf-8'});
  res.end(JSON.stringify({error:'Python 음악 엔진 실행 실패: '+e.message}));
 }finally{
  await fs.rm(tmpDir,{recursive:true,force:true}).catch(()=>{});
 }
}


const dataDir=process.env.KOOGLE_DATA_DIR||path.join(process.env.LOCALAPPDATA||os.homedir(),'KOOGLE','files');
const uuidPattern=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const MAX_TOTAL=500*1024*1024;
const root=async()=>{await fs.mkdir(dataDir,{recursive:true,mode:0o700});return dataDir};
function itemId(key){const id=key.split('/').at(-1);if(!uuidPattern.test(id))throw Error('Invalid item ID');return id}
async function metadata(){const folder=await root();let a=[];for(const name of await fs.readdir(folder)){if(!name.endsWith('.json')||!uuidPattern.test(name.slice(0,-5)))continue;try{const m=JSON.parse(await fs.readFile(path.join(folder,name),'utf8'));if(m.id===name.slice(0,-5)&&Number.isSafeInteger(m.size))a.push(m)}catch{}}return a}
let writeQueue=Promise.resolve();
const bucket={
 async list({prefix,limit}){const all=(await metadata()).sort((a,b)=>b.date.localeCompare(a.date));return {objects:all.slice(0,limit).map(m=>({key:prefix+m.id,customMetadata:m.meta,size:m.size,uploaded:new Date(m.date)})),truncated:all.length>limit}},
 async put(key,bytes,options){const id=itemId(key),job=writeQueue.then(async()=>{const a=await metadata();if(a.length>=500||a.reduce((n,m)=>n+m.size,0)+bytes.length>MAX_TOTAL)throw Error('Local storage limit');const folder=await root(),base=path.join(folder,id);await fs.writeFile(base+'.bin',bytes,{flag:'wx',mode:0o600});try{await fs.writeFile(base+'.json',JSON.stringify({id,size:bytes.length,date:new Date().toISOString(),meta:options.customMetadata}),{flag:'wx',mode:0o600})}catch(e){await fs.unlink(base+'.bin').catch(()=>{});throw e}});writeQueue=job.catch(()=>{});return job},
 async get(key){const id=itemId(key),base=path.join(await root(),id);try{const m=JSON.parse(await fs.readFile(base+'.json','utf8'));const bytes=await fs.readFile(base+'.bin');return {body:bytes,size:bytes.length,customMetadata:m.meta}}catch(e){if(e.code==='ENOENT')return null;throw e}},
 async delete(key){const id=itemId(key),job=writeQueue.then(async()=>{const base=path.join(await root(),id);for(const ext of ['.json','.bin'])await fs.unlink(base+ext).catch(e=>{if(e.code!=='ENOENT')throw e})});writeQueue=job.catch(()=>{});return job}
};
const env={BUCKET:bucket};
function openBrowser(url){
 const program=process.platform==='win32'?'rundll32.exe':process.platform==='darwin'?'open':'xdg-open';
 const args=process.platform==='win32'?['url.dll,FileProtocolHandler',url]:[url];
 const child=spawn(program,args,{stdio:'ignore',windowsHide:true,detached:true});child.on('error',()=>console.log('Open your browser: '+url));child.unref();
}
const port=Number(process.env.KOOGLE_PORT||17321);
if(!Number.isSafeInteger(port)||port<1024||port>65535)throw Error('Invalid port');
const host='127.0.0.1:'+port,origin='http://'+host;
const server=http.createServer(async(req,res)=>{
 try{
  if(req.headers.host!==host||!req.url?.startsWith('/')||req.url.startsWith('//')){res.writeHead(403);res.end('Local access only');return}
  const url=new URL(req.url,origin);
  if(url.origin!==origin){res.writeHead(403);res.end('Local access only');return}
  const method=req.method||'GET',mutating=!['GET','HEAD'].includes(method);
  if((mutating&&req.headers.origin!==origin)||(req.headers['sec-fetch-site']==='cross-site'&&url.pathname.startsWith('/api/'))){res.writeHead(403);res.end('Same-origin request required');return}
  if(method==='POST'&&url.pathname==='/api/music/python-bundle'){await handleMusicPythonBundle(req,res);return}
  const headers=new Headers();for(const [k,v] of Object.entries(req.headers))if(v!==undefined)headers.set(k,Array.isArray(v)?v.join(', '):v);
  // Only the loopback server sets the local identity; caller headers cannot impersonate another identity.
  headers.set('oai-authenticated-user-id','koogle-local-user');
  const response=await worker.fetch(new Request(url,{method,headers,...(mutating?{body:req,duplex:'half'}:{})}),env);
  res.statusCode=response.status;for(const [k,v] of response.headers)res.setHeader(k,v);
  res.setHeader('X-Content-Type-Options','nosniff');res.setHeader('Referrer-Policy','no-referrer');res.setHeader('X-Frame-Options','DENY');
  if(response.body&&method!=='HEAD')Readable.fromWeb(response.body).pipe(res);else res.end();
 }catch(err){console.error(err.message);if(!res.headersSent)res.writeHead(500);res.end('KOOGLE local server error')}
});
server.on('error',e=>{console.error(e.code==='EADDRINUSE'?'KOOGLE port is already in use. Close the existing server first.':e.message);process.exitCode=1});
server.listen(port,'127.0.0.1',()=>{console.log('\nKOOGLE SIECO v22  '+origin+'\nKeep this window open. Press Ctrl+C to stop.\nLocal files: '+dataDir);if(!process.argv.includes('--no-browser'))openBrowser(origin)});
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,()=>server.close(()=>process.exit(0)));
