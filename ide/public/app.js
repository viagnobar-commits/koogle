// SPDX-License-Identifier: MPL-2.0
const $=id=>document.getElementById(id);
async function request(url,options){const r=await fetch(url,options);const j=await r.json();if(!r.ok)throw Error(j.error||'요청 실패');return j;}
async function refresh(){try{const data=await request('/api/status');$('version').textContent='현재 버전 v'+data.version;for(const name of ['openai','gemini'])$(name).textContent=(name==='openai'?'OpenAI':'Gemini')+' · '+(data[name].configured?'설정됨 (연결 미검증) · '+data[name].model:'설정 필요');}catch(e){$('version').textContent=e.message;}}
function saveBlob(blob,name){const u=URL.createObjectURL(blob),a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
$('file').onchange=async()=>{const f=$('file').files[0];if(!f)return;if(f.size>1024*1024){$('progress').textContent='1MB 이하 텍스트 파일만 편집할 수 있습니다.';return;}$('code').value=await f.text();$('filename').value=f.name;};
$('save').onclick=()=>saveBlob(new Blob([$('code').value],{type:'text/plain;charset=utf-8'}),$('filename').value.replace(/[\\/:*?"<>|]/g,'_')||'draft.txt');
async function ai(task){if(!$('consent').checked){$('progress').textContent='먼저 전송 및 비용 확인란을 선택하세요.';return;}
 $('run').disabled=$('test').disabled=true;$('progress').textContent='API 응답 대기 중…';$('results').replaceChildren();
 try{const {results}=await request('/api/ai',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:$('provider').value,task,prompt:task==='test'?'':$('prompt').value,code:task==='test'?'':$('code').value})});
 for(const r of results){const box=document.createElement('section');box.className='result';const h=document.createElement('h3');h.textContent=r.provider+(r.model?' · '+r.model:'');const pre=document.createElement('pre');pre.textContent=r.ok?r.text:r.error;if(!r.ok)pre.className='error';box.append(h,pre);if(r.finishReason==='length'){const p=document.createElement('p');p.textContent='출력이 길이 제한으로 잘렸을 수 있습니다.';box.append(p);} $('results').append(box);}
 $('progress').textContent='응답 확인: '+results.filter(r=>r.ok).length+'/'+results.length+' 성공';
 }catch(e){$('progress').textContent=e.message;}finally{$('run').disabled=$('test').disabled=false;}}
$('run').onclick=()=>ai($('task').value);$('test').onclick=()=>ai('test');
$('update').onclick=async()=>{$('update').disabled=true;$('download').hidden=true;$('updateStatus').textContent='확인 중…';try{const r=await request('/api/update');$('updateStatus').textContent=r.state==='no-release'?'게시된 안정 버전 없음':r.available?'새 버전 '+r.latest+(r.asset?' · 체크섬 제공':' · 검증 가능한 ZIP 없음'):'현재 최신 버전';$('download').hidden=!r.asset;}catch(e){$('updateStatus').textContent=e.message;}finally{$('update').disabled=false;}};
$('download').onclick=async()=>{$('download').disabled=true;$('updateStatus').textContent='다운로드 및 SHA-256 확인 중…';try{const r=await fetch('/api/update/download',{method:'POST'});if(!r.ok)throw Error((await r.json()).error||'다운로드 실패');const name=/filename="([^"]+)"/.exec(r.headers.get('Content-Disposition')||'')?.[1]||'KOOGLE-source.zip';saveBlob(await r.blob(),name);$('updateStatus').textContent='검증 완료. 기존 폴더와 별도로 압축을 해제하고 테스트하세요.';}catch(e){$('updateStatus').textContent=e.message;}finally{$('download').disabled=false;}};
refresh();

document.addEventListener('keydown',e=>{if(e.key==='F1'){e.preventDefault();$('help').focus();$('help').scrollIntoView({block:'nearest'});}});
