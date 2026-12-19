// SPDX-License-Identifier: MPL-2.0
import http from 'node:http';
import fs from 'node:fs/promises';
import {runAI,status} from './router.mjs';
import {checkUpdate,downloadUpdate} from './update.mjs';
const version=JSON.parse(await fs.readFile(new URL('../package.json',import.meta.url),'utf8')).version;
const port=Number(process.env.KOOGLE_IDE_PORT||17322);
if(!Number.isSafeInteger(port)||port<1024||port>65535)throw Error('Invalid IDE port');
const host='127.0.0.1:'+port,origin='http://'+host;
const files={'/':['index.html','text/html;charset=utf-8'],'/app.js':['app.js','text/javascript;charset=utf-8'],'/style.css':['style.css','text/css;charset=utf-8']};
let busy=false;
const json=(res,n,obj)=>{res.writeHead(n,{'Content-Type':'application/json;charset=utf-8'});res.end(JSON.stringify(obj));};
async function read(req){
 const chunks=[];let n=0;
 for await(const c of req){n+=c.length;if(n>256*1024)throw Object.assign(Error('입력 크기 초과'),{status:413});chunks.push(c);}
 try{return JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{throw Object.assign(Error('JSON 형식 오류'),{status:400});}
}
const server=http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');
 res.setHeader('X-Content-Type-Options','nosniff');res.setHeader('X-Frame-Options','DENY');res.setHeader('Referrer-Policy','no-referrer');
 res.setHeader('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");
 try{
  if(req.headers.host!==host||!req.url?.startsWith('/')||req.url.startsWith('//')||req.headers['sec-fetch-site']==='cross-site')return json(res,403,{error:'로컬 접속만 허용'});
  const u=new URL(req.url,origin); if(u.origin!==origin)return json(res,403,{error:'잘못된 주소'});
  if(req.method==='GET'&&Object.hasOwn(files,u.pathname)){
   const [file,type]=files[u.pathname];res.writeHead(200,{'Content-Type':type});return res.end(await fs.readFile(new URL('./public/'+file,import.meta.url)));
  }
  if(req.method==='GET'&&u.pathname==='/api/status')return json(res,200,{version,...status(process.env)});
  if(req.method==='GET'&&u.pathname==='/api/update')return json(res,200,await checkUpdate(version));
  if(req.method==='POST'&&req.headers.origin!==origin)return json(res,403,{error:'동일 출처만 허용'});
  if(req.method==='POST'&&['/api/ai','/api/update/download'].includes(u.pathname)){
   if(busy)return json(res,429,{error:'기존 작업 완료 후 다시 시도하세요.'});
   busy=true;
   try{
    if(u.pathname==='/api/ai'){
     if(!req.headers['content-type']?.startsWith('application/json'))return json(res,415,{error:'JSON만 지원'});
     return json(res,200,{results:await runAI(await read(req))});
    }
    const {bytes,version:tag}=await downloadUpdate(version);
    res.writeHead(200,{'Content-Type':'application/zip','Content-Disposition':'attachment; filename="KOOGLE-'+tag+'-source.zip"','Content-Length':bytes.length});return res.end(bytes);
   }finally{busy=false;}
  }
  return json(res,404,{error:'경로 없음'});
 }catch(e){if(!res.headersSent)json(res,e.status||502,{error:e.status?e.message:'요청 처리 실패. 연결과 설정을 확인하세요.'});else res.end();}
});
server.listen(port,'127.0.0.1',()=>console.log('KOOGLE IDE '+origin));
