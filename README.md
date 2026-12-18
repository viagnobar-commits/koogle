# KOOGLE · SIECO v17

한국어 중심의 독립 정보 포털. 뉴스·검색·문장 논리 분석·증권 정보·업무 도구를 통합합니다.

**개발 기획 및 권리 표시: 문선형 (SIECO) · 2026**  
AI 지원 개발: ChatGPT. 저작권이 인정되는 독자적인 인간 창작 부분을 대상으로 권리를 표시하며, 모든 AI 출력의 저작권을 단정하지 않습니다.

## 주요 기능

- 국내·세계 뉴스: RSS 조회, 국가·지역·분야 및 인물 관련 검색, 기사 출처와 링크
- HTML/텍스트 가져오기: 문서 번호(01, 02)와 세부 문장 번호(01.001 등), 원문 보존
- 논리 분석: AND, OR, NOT, EOR/XOR, EAND/XNOR, NAND, NOR, 괄호·우선순위 처리, 근거 문장 서술
- 무료 방식 번역: 지원되는 Chrome 내장 번역 API(언어 팩 최초 다운로드 필요, OpenAI 유료 API 불필요)
- 근거 기반 질의응답: 문장·단어 기반 검색. 생성형 AI 또는 자동 사실검증 기능을 보장하지 않음
- 날씨, 증권 정보 및 모의투자, 외부 서비스 연결, 메모 등

## 로컬 실행 (Windows / macOS / Linux)

Node.js 22 이상에서 저장소를 내려받은 뒤 터미널에서 실행합니다. 외부 패키지 설치 없이 실행하며, 웹 뉴스·날씨·시세에는 인터넷 연결이 필요합니다.

```bash
git clone https://github.com/viagnobar-commits/koogle.git
cd koogle
npm test
npm start
```

Chrome에서 `http://127.0.0.1:3000`을 엽니다. 터미널을 닫거나 Ctrl+C를 입력하면 서버가 종료됩니다. 위 주소는 서버를 실행한 컴퓨터에서만 접근할 수 있습니다.

## 웹서버 배포 (선택)

이 프로젝트는 서버 코드가 있는 Web Worker 형식입니다. **GitHub Pages는 정적 호스팅이므로 전체 기능을 그대로 실행할 수 없습니다.** 별도 Cloudflare Workers 계정이 있다면 `wrangler.jsonc`를 사용해 배포할 수 있습니다. 정식 배포 전 데이터 제공사 조건과 Workers 요금·한도, 접근 설정을 확인하세요.

```bash
npx wrangler login
npx wrangler deploy
```

참고: [Cloudflare Workers 공식 설정 문서](https://developers.cloudflare.com/workers/wrangler/configuration/)

이 저장소에는 개인 사이트 식별자, 사용자 데이터, API 키, 인증 토큰 또는 R2 연결 정보가 포함되지 않습니다. 단독 실행판의 개인 계정 및 클라우드 파일 저장 기능은 외부 인증이 구성될 때까지 비활성화했습니다. 원래 ChatGPT Sites에서 실행되는 쿠글은 별개이며 변경하지 않았습니다.

## 주의 사항

- 실제 증권 주문 전송 또는 손실률 보장은 지원하지 않습니다.
- 가격에 지연이 있을 수 있으며 출처의 시각을 확인해야 합니다.
- RSS에 제목만 제공되면 본문은 추정하지 않습니다. 출처 기반 비교는 사실 또는 논리적 동등성의 확정이 아닙니다. 번역이 부정확할 수 있어 원문과 대조해야 합니다.
- 기기 내 번역 API가 없는 브라우저는 원문을 확인하거나 브라우저 자체 번역을 이용합니다.
- 외부 서비스의 이용 조건은 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)를 참고하세요.
- 개발 기록: [DEVELOPMENT_RECORD.md](DEVELOPMENT_RECORD.md)

## 권리 및 라이선스

이 저장소의 KOOGLE v17 소스는 기존 [Mozilla Public License 2.0](LICENSE) (MPL-2.0)으로 배포합니다. 저작권 표시는 [COPYRIGHT.md](COPYRIGHT.md)를 참고하세요. MPL 2.0에 따른 이용·수정·재배포 권리를 제한하지 않습니다. 프로젝트의 명칭과 상표에 관한 권리는 별도 검토 대상이며, GitHub 등재는 공식 저작권 또는 특허 등록을 의미하지 않습니다.
