# KOOGLE WWW — Python 모듈 1 v1.7.1

Copyright (c) 2026 SIECO · [MPL-2.0](../../LICENSE)

이 모듈은 기존 메인 포털(v22 JavaScript/Node.js)을 대체하지 않는 독립적인 Python 검색·논리 분석 모듈입니다. 기존 `worker/index.js`의 문장 신호, 논리식 평가, 결과 재사용 및 EAND/XNOR의 정의를 참고해 Python v1.7.0을 개편했습니다. 참조 기준: `6c1595ba4f715d94b969b9467bcfcc23ffb123ca`.

## 실행 (Python 3.10 이상)
Windows PowerShell 또는 명령 프롬프트에서 이 폴더로 이동합니다.

```powershell
py koogle.py --demo
```

가상 시험 문서 2개가 sources 폴더에 생성됩니다. http://127.0.0.1:8791/ 에서 검색 문서를 선택하고 `K-0001 AND K-0002` 또는 “공통점과 차이점을 비교해줘”를 입력합니다.
실제 웹 수집은 인터넷 및 제공자 응답에 의존합니다. YaCy 사용 시 별도 설치 및 실행 후 연결 확인 버튼을 누르세요.

선택적으로 requests 수집기를 사용합니다.
```powershell
py -m pip install requests
py koogle.py --fetch-mode requests
```
기본 auto 모드는 requests가 없으면 표준 라이브러리로 실행합니다. 강제 stdlib 모드는 `--fetch-mode stdlib`입니다. 테스트에는 실제 공용 인터넷 연결/API 키가 필요 없습니다.

## 논리 의미
- AND: 공통 어휘
- OR: 어느 한쪽 이상 포함
- EOR/XOR: 한쪽에만 포함
- EAND/XNOR: 활성 전체집합에서 양쪽 모두에 있거나 양쪽 모두에 없는 어휘. 전체집합은 **실행식에 등장하는 K/R 피연산자 어휘의 합집합**입니다. 두 피연산자만 사용하면 EAND가 AND와 같을 수 있습니다.
- A NOT B: A에서 B에 포함되는 어휘 제거. A AND NOT B도 지원합니다. 단항 NOT의 범위는 현재 논리식의 활성 전체집합입니다. Python의 이항 NOT은 기존 Python 버전의 호환 기능입니다.
- 최대 3개 피연산자; R 번호는 이전 값과 근거를 보존하며 보고서 문장을 다시 토큰화하지 않습니다.

결과 창에는 종합 설명, 핵심 요약, 논리식 단계, 입력 비교, 원문 근거(E 번호), 조건·계획·부정·인용 및 수치 차이 후보, 원문 출처가 표시됩니다. 이는 규칙 기반 어휘·근거 분석이며 생성형 AI나 사실 검증 시스템이 아닙니다.

## 검증
```powershell
py -m unittest -v test_koogle
```
requests 설치 여부에 따른 회귀 테스트, 실제 로컬 HTTP 서버, YaCy JSON 시험 서버, TLS 호스트명 확인(선택: openssl), 3개 피연산자/EAND/결과 재사용 및 자연어 보고서 근거 검증을 제공합니다. 공용 외부 사이트 및 실제 YaCy 설치본과 Windows 브라우저 전체 동작은 해당 환경에서 추가로 확인해야 합니다.

## 업데이트 및 공동 개발
- `main`의 기존 v22 포털과 파일 경로를 보존합니다. Python 변경은 별도 브랜치와 Pull Request로 검토합니다.
- 개선 시 테스트를 먼저 실행하고 실제로 확인된 범위 및 제약을 PR에 기록합니다.
- 화면의 GitHub 확인 버튼은 공개 main의 Python 소스와 현재 실행 파일을 비교합니다. 별도 토큰은 필요하지 않으며 원격 코드 자동 다운로드, 실행, 덮어쓰기는 하지 않습니다. 소스가 아직 main에 병합되지 않았으면 Pull requests를 확인하세요.
- 저장소 URL: https://github.com/viagnobar-commits/koogle
- 소스 변경만 커밋하세요. sources, SQLite 파일, 키, 로그, 개인 문서 등 실행 중 생성되는 자료는 공개 저장소에 포함하지 않습니다.
