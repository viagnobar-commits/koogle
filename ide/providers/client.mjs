// SPDX-License-Identifier: MPL-2.0
export class ProviderError extends Error {
  constructor(message, status=502) { super(message); this.status=status; }
}
export async function chat({url,key,model,messages,limitField}, fetcher=fetch) {
  if (!key || !model) throw new ProviderError('API 키와 모델 ID를 로컬 .env에 설정하세요.', 400);
  let response;
  try {
    response=await fetcher(url, {method:'POST',redirect:'error',signal:AbortSignal.timeout(60_000),
      headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},
      body:JSON.stringify({model,messages,[limitField]:2048})});
  } catch { throw new ProviderError('API 연결 실패 또는 시간 초과'); }
  if (!response.ok) {
    const reason={401:'API 인증 실패',403:'API 접근 권한 없음',404:'모델 또는 API 경로 확인 필요',429:'호출 한도 또는 결제 상태 확인 필요'}[response.status] || '외부 API 요청 실패';
    throw new ProviderError(reason+' (HTTP '+response.status+')');
  }
  let result;
  try { result=await response.json(); } catch { throw new ProviderError('API 응답 형식 오류'); }
  const value=result.choices?.[0]?.message?.content;
  if(typeof value !== 'string' || !value.trim()) throw new ProviderError('텍스트 응답 없음');
  // Never return a locally configured credential even if the upstream echoes it.
  return {text:value.split(key).join('[REDACTED]'),model,finishReason:result.choices?.[0]?.finish_reason || null};
}
