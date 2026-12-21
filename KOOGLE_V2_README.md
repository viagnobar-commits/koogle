# KOOGLE · SIECO v2.0.0 — 통합 포털 개발 브랜치
이 브랜치는 기존 KOOGLE 포털 및 Python 검색 모듈 소스를 보존하고, 새 통합판을 **integrated/v2/** 아래 추가합니다. 기존 main과 별도 검토용입니다.
- 실행: [integrated/v2/k.py](integrated/v2/k.py) (Python 3.10+, cryptography 및 전체 포털은 Node.js 22+)
- 설치 및 기능 안내: [integrated/v2/README.md](integrated/v2/README.md)
- 소스 분리: py integrated/v2/k.py --export-source KOOGLE_Source
- 자동 검증: py integrated/v2/k.py --self-test
- 개인정보 저장소, 비밀번호, 복구 코드, 암호화 키, API 키 및 개인 자료는 포함하지 않습니다.
- 현재 릴리즈 k.py의 GitHub 비교 메뉴는 이전 모듈용 개발 경로를 가리킵니다. 이 브랜치의 배포 파일은 위 경로에서 수동으로 확인하며 자동 적용되지 않습니다.
- RAM 상주, 트레이, 시스템 서비스, 자동 시작은 포함하지 않습니다.
