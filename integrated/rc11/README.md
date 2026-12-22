# KOOGLE RC11 · Windows x64

[사용 설명서](README.txt) · [빌드 방법](source/BUILD.txt) · [오류 안내](ERROR_GUIDE.txt) · [기존 MPL 라이선스](../v2/LICENSE)

모듈 1~6과 중앙 허브의 소스입니다. 주식은 로컬 모의계좌 전용입니다.

Python 3.14 환경에서 이 폴더에서 `python app/koogle_main.py`를 실행합니다.
테스트는 app 폴더에서 `python -B -m unittest test_stock test_errors test_hub`로 실행합니다.

Windows 무설치 배포본을 만들 때는 source/BUILD.txt의 공식 내장 Python 압축을 runtime에 풀고 이 저장소의 python314._pth 파일을 유지한 다음 런처를 빌드합니다.
기존 RC10 모의계좌 복사는 신규 DB 생성 전에만 가능합니다.

원본 KOOGLE_RC11_Windows_x64.zip SHA-256은 `0d6665e60141ae65fa1a947e0d50a2824c9d8476992b73bba83ec97e4cfe00cd`입니다.
