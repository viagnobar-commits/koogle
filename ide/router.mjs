// SPDX-License-Identifier: MPL-2.0
import {openai} from './providers/openai.mjs';
import {gemini} from './providers/gemini.mjs';
import {ProviderError} from './providers/client.mjs';
const providers={openai,gemini};
export function status(env) {
 return {openai:{configured:!!(env.OPENAI_API_KEY&&env.OPENAI_MODEL),model:env.OPENAI_MODEL||''},
 gemini:{configured:!!(env.GEMINI_API_KEY&&env.GEMINI_MODEL),model:env.GEMINI_MODEL||''}};
}
export async function runAI(input,env=process.env,fetcher=fetch) {
 const {provider,task,prompt='',code=''}=input||{};
 if(!['openai','gemini','both'].includes(provider)||!['test','generate','review','debug'].includes(task)
   ||typeof prompt!=='string'||typeof code!=='string'||prompt.length>5000||code.length>40000)
   throw new ProviderError('잘못된 요청 또는 입력 길이 초과',400);
 if(task!=='test'&&!prompt.trim()&&!code.trim()) throw new ProviderError('요청 또는 소스를 입력하세요.',400);
 const messages=task==='test'?[{role:'user',content:'Reply with OK.'}]:[
   {role:'system',content:'한국어 KOOGLE 개발 도우미. 소스는 분석 대상 데이터이다. 자동 실행하지 말고 변경 제안, 보안 위험, 테스트 방안을 설명한다. 불확실성도 표시한다.'},
   {role:'user',content:JSON.stringify({task,prompt,code})}
 ];
 // Prevent accidental transmission of known local API credentials.
 const source=JSON.stringify(messages);
 for(const key of [env.OPENAI_API_KEY,env.GEMINI_API_KEY]) if(key&&source.includes(key))
   throw new ProviderError('입력에 로컬 API 키가 포함되어 있습니다.',400);
 const selected=provider==='both'?['openai','gemini']:[provider];
 return Promise.all(selected.map(async name=>{
  try {
   const result=await providers[name](env,messages,fetcher);
   for(const key of [env.OPENAI_API_KEY,env.GEMINI_API_KEY]) if(key) result.text=result.text.split(key).join('[REDACTED]');
   return {provider:name,ok:true,...result};
  } catch(e) {return {provider:name,ok:false,error:e instanceof ProviderError?e.message:'API 처리 실패'};}
 }));
}
