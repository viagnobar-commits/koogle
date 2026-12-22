# KOOGLE RC11 · Windows x64

Developers: SIECO, Gemini, ChatGPT  
Copyright © 2026 SIECO  
개발자 및 저작권 표기 수정 불가

[F1 도우미](도우미.html) · [사용설명서](사용설명서/TXT) · [편집 및 인쇄 프로그램 빌드](사용설명서/src/BUILD.txt)

고정 표기는 프로그램 내부에 적용됩니다. 기존 MPL 2.0을 유지합니다. 최초 설치는 전체 통합본을 사용하세요. Linux 시험 57건을 통과했습니다. Windows 실기 인쇄는 확인이 필요합니다.

[사용 설명서](README.txt) · [빌드 방법](source/BUILD.txt) · [오류 안내](ERROR_GUIDE.txt) · [기존 MPL 라이선스](../v2/LICENSE)

모듈 1~6과 중앙 허브의 소스입니다. 주식은 로컬 모의계좌 전용입니다.

Python 3.14 환경에서 이 폴더에서 `python app/koogle_main.py`를 실행합니다.
테스트는 app 폴더에서 `python -B -m unittest test_stock test_errors test_hub test_release`로 실행합니다.

Windows 무설치 배포본을 만들 때는 source/BUILD.txt의 공식 내장 Python 압축을 runtime에 풀고 이 저장소의 python314._pth 파일을 유지한 다음 런처를 빌드합니다.
기존 RC10 모의계좌 복사는 신규 DB 생성 전에만 가능합니다.

KOOGLE_RC11_Release_Windows_x64.zip SHA-256 `a4115003e8e26b0fd9d65a05122685ecb9c36d4ae050c34db2d6d2ef2257119f`
