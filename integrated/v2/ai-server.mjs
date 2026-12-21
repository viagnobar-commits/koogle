// SPDX-License-Identifier: MPL-2.0
// Local-only AI gateway. Keys never enter browser storage or responses.
import fs from 'node:fs/promises';
import path from 'node:path';
import {spawn} from 'node:child_process';
const aiProviders=Object.freeze({
 openai:{base:'https://api.openai.com/v1/',models:'https://api.openai.com/v1/models'},
 gemini:{base:'https://generativelanguage.googleapis.com/v1beta/openai/',models:'https://generativelanguage.googleapis.com/v1beta/models'}
});
class AiError extends Error{constructor(status,message){super(message);this.status=status}}
function aiDpapi(value,protect){
 const script="$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Security; $s=[Console]::In.ReadToEnd(); "+
 (protect?"$b=[Text.Encoding]::UTF8.GetBytes($s); $r=[Security.Cryptography.ProtectedData]::Protect($b,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); [Console]::Write([Convert]::ToBase64String($r))":"$b=[Convert]::FromBase64String($s); $r=[Security.Cryptography.ProtectedData]::Unprotect($b,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser); [Console]::Write([Text.Encoding]::UTF8.GetString($r))");
 return new Promise((resolve,reject)=>{
  const exe=path.join(process.env.SystemRoot||'C:\\Windows','System32','WindowsPowerShell','v1.0','powershell.exe');
  const child=spawn(exe,['-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',Buffer.from(script,'utf16le').toString('base64')],{windowsHide:true,stdio:['pipe','pipe','ignore']});
  let out='',done=false;const settle=(err,val)=>{if(done)return;done=true;clearTimeout(timer);if(err)reject(new AiError(503,'Windows 보안 저장소 처리에 실패했습니다. 키는 평문으로 저장하지 않습니다.'));else resolve(val)};
  const timer=setTimeout(()=>{child.kill();settle(true)},12000);
  child.on('error',()=>settle(true));child.stdout.setEncoding('utf8');child.stdout.on('data',s=>{out+=s;if(out.length>32000){child.kill();settle(true)}});
  child.on('close',code=>settle(code!==0||!out,out));child.stdin.on('error',()=>settle(true));child.stdin.end(value,'utf8');
 });
}
export function createAiVault(dir,{persistent=process.platform==='win32',crypt=aiDpapi}={}){
 const memory=new Map();
 const file=p=>path.join(dir,p+'.dpapi');
 const valid=p=>{if(!Object.hasOwn(aiProviders,p))throw new AiError(400,'AI 공급자를 선택하세요.')};
 return {
  mode:persistent?'windows-dpapi':'session',
  async get(p){valid(p);if(!persistent)return memory.get(p)||'';let val;try{val=await fs.readFile(file(p),'utf8')}catch(e){if(e.code==='ENOENT')return '';throw new AiError(503,'보안 저장소를 읽을 수 없습니다.')}return crypt(val,false)},
  async set(p,key){valid(p);if(!persistent){memory.set(p,key);return}
   const enc=await crypt(key,true);await fs.mkdir(dir,{recursive:true,mode:0o700});
   const tmp=file(p)+'.'+crypto.randomUUID()+'.tmp';
   try{await fs.writeFile(tmp,enc,{flag:'wx',mode:0o600});await fs.rename(tmp,file(p))}finally{await fs.unlink(tmp).catch(()=>{})}
  },
  async remove(p){valid(p);if(!persistent){memory.delete(p);return}await fs.unlink(file(p)).catch(e=>{if(e.code!=='ENOENT')throw e})}
 };
}
export function createAiGateway(vault,transport=fetch){
 let busy=false;
 const json=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
 async function body(req){if(!req.headers.get('content-type')?.startsWith('application/json'))throw new AiError(415,'JSON 요청만 허용됩니다.');
  if(!req.body)throw new AiError(400,'요청이 비어 있습니다.');
  let n=0;const chunks=[];for await(const c of req.body){n+=c.byteLength;if(n>100000)throw new AiError(413,'요청이 너무 큽니다.');chunks.push(Buffer.from(c))}
  try{const v=JSON.parse(Buffer.concat(chunks).toString('utf8'));if(!v||typeof v!=='object'||Array.isArray(v))throw Error();return v}catch{throw new AiError(400,'잘못된 JSON 요청입니다.')}
 }
 async function call(url,key,opts={}){
  let r;try{r=await transport(url,{...opts,redirect:'error',signal:AbortSignal.timeout(45000),headers:opts.headers?.['x-goog-api-key']?opts.headers:{Authorization:'Bearer '+key,...opts.headers}})}catch{throw new AiError(502,'공급자에 연결하지 못했습니다. 인터넷, 방화벽 또는 공급자 상태를 확인하세요.')}
  if(!r.ok){await r.body?.cancel().catch(()=>{});const tips={400:'요청 또는 선택 모델이 지원되지 않습니다.',401:'API 키를 확인하세요.',403:'계정 권한 또는 사용 가능 지역을 확인하세요.',404:'모델 또는 API 경로를 확인하세요.',429:'사용량 한도 또는 요청 속도 제한을 확인하세요.'};throw new AiError(502,'공급자 HTTP '+r.status+': '+(tips[r.status]||'잠시 후 다시 시도하세요.'))}
  try{return await r.json()}catch{throw new AiError(502,'공급자가 올바른 JSON 응답을 보내지 않았습니다.')}
 }
 return async req=>{
  const url=new URL(req.url),action=url.pathname.slice('/api/ai/'.length);
  if(req.method!=='POST'||req.headers.get('origin')!==url.origin)return json({error:'같은 사이트의 POST 요청만 허용됩니다.'},403);
  if(busy)return json({error:'이전 AI 요청이 완료될 때까지 기다려 주세요.'},409);
  busy=true;
  try{
   const d=await body(req),p=d.provider;if(!Object.hasOwn(aiProviders,p))throw new AiError(400,'AI 공급자를 선택하세요.');
   if(action==='status')return json({ok:true,configured:!!await vault.get(p),storage:vault.mode});
   if(action==='save'){const key=typeof d.key==='string'?d.key.trim():'';if(!/^[\x21-\x7e]{8,512}$/.test(key))throw new AiError(400,'API 키 형식을 확인하세요.');await vault.set(p,key);return json({ok:true,configured:true,storage:vault.mode})}
   if(action==='remove'){await vault.remove(p);return json({ok:true,configured:false,storage:vault.mode})}
   if(!['models','test','chat'].includes(action))throw new AiError(404,'지원하지 않는 기능입니다.');
   const key=await vault.get(p);if(!key)throw new AiError(400,'먼저 API 키를 저장하세요.');
   const conf=aiProviders[p];
   if(action==='models'){
    let ids=[];
    if(p==='gemini'){
     let token='';for(let i=0;i<10;i++){const u=new URL(conf.models);u.searchParams.set('pageSize','100');if(token)u.searchParams.set('pageToken',token);
      const r=await call(u,key,{headers:{'x-goog-api-key':key}});
      ids.push(...(r.models||[]).filter(m=>m.supportedGenerationMethods?.includes('generateContent')).map(m=>m.name?.replace(/^models\//,'')));token=r.nextPageToken;if(!token)break}
    }else{const r=await call(conf.models,key);ids=(r.data||[]).map(m=>m.id)}
    return json({ok:true,models:[...new Set(ids.filter(x=>typeof x==='string'&&x.length<=150))].sort()});
   }
   const model=typeof d.model==='string'?d.model.trim():'';
   if(!/^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,149}$/.test(model))throw new AiError(400,'모델 ID를 선택하거나 입력하세요.');
   const prompt=action==='test'?'Reply only with OK.':typeof d.prompt==='string'?d.prompt.trim():'';
   if(!prompt||prompt.length>16000)throw new AiError(400,'질문은 1~16000자로 입력하세요.');
   const r=await call(conf.base+'chat/completions',key,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model,messages:[{role:'user',content:prompt}],...(p==='openai'?{max_completion_tokens:action==='test'?256:2048}:{max_tokens:action==='test'?256:2048})})});
   const result=r.choices?.[0]?.message?.content;
   if(typeof result!=='string'||!result.trim())throw new AiError(502,'텍스트 응답이 없습니다. 다른 채팅 모델을 선택하세요.');
   return json({ok:true,text:result.split(key).join('[키 숨김]'),model});
  }catch(e){return json({error:e instanceof AiError?e.message:'AI 요청을 처리하지 못했습니다. 키 또는 연결 설정을 확인하세요.'},e instanceof AiError?e.status:500)}finally{busy=false}
 };
}
