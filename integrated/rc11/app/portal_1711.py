# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
# -*- coding: utf-8 -*-
# Copyright (c) 2026 SIECO
# SPDX-License-Identifier: MPL-2.0
"""KOOGLE WWW v1.7.11 — 모듈 1 (통합검색·문서·근거 중심 논리연산).
원본 v1.6.4의 검색 제공자, 문서 번호, 로컬 HTTP 실행 방식을 계승합니다.
Python 3.10+ 표준 라이브러리만으로 실행. requests, Kiwi는 선택 사항입니다.
v1.7.11: 로컬 단일 계정 인증, 별도 auth.sqlite3 저장소, 아이디/비밀번호/복구 코드 단방향 해시.
최초 1회: py KOOGLE_Module1_v1_7_11.txt --setup-auth
실행: py KOOGLE_Module1_v1_7_11.txt
분실: py KOOGLE_Module1_v1_7_11.txt --recover-auth
계정/복구 코드 변경: py KOOGLE_Module1_v1_7_11.txt --change-auth
계정 정보는 Windows %LOCALAPPDATA%/KOOGLE/security (Linux 사용자 데이터 경로)에 분리.
복구 코드 원문은 설정/복구 성공 시 콘솔에 한 번만 표시하고 저장하지 않음.
사용자가 직접 보관해야 하며 아이디/암호/복구 코드 모두 없으면 복구할 수 없음.
로컬 HTTP 전용 개인용 모듈로, 인터넷 공개/직원 다중 계정용 서버가 아님.
소스 유출만으로 계정 원문이 노출되지 않지만, OS 계정/저장소 탈취·악성코드는 별도 위협임.
v1.7.10: 웹 검색 응답/저장 기록/로컬 문서 표시 분리, 실제 본문 확보 시각 보존.
제공자 결과 없음·중복·자동 접근 제한을 구분하고, 직접 주소 수집 실패 시 원문 열기 제공.
이전 검색 결과는 실패 시 명시적으로 유지; 자동 생성한 문서 번호나 본문 없이 사용자가 입력한 링크만 제공.
v1.7.9: 자연어 중심의 통합 분석 입력, 선택적 논리연산 보조조건 및 충돌 조정.
v1.7.8: 체크 문서·논리식·자연어 요청의 피연산자 범위를 동기화합니다.
v1.7.7: 논리식 뒤의 자연어 질문 분리 및 질문 중심 문맥 분석·비교 추론 추가.
v1.7.6: 왼쪽 통합결과와 오른쪽 출처 기반 논리 분석을 같은 높이의 두 작업 창으로 통합.
분석 조건/분석 결과를 오른쪽 창의 탭으로 전환하며, 결과 길이에 따라 창 크기를 변경하지 않습니다.
각 창의 내부 가로·세로 스크롤, 페이지 이동 및 분석 실행 버튼의 독립 배치를 지원합니다.
v1.7.5의 체크박스와 논리식 자동 동기화(기본 AND), 웹 링크별 번호 삽입 메뉴 삭제를 유지합니다.
설명과 요약 합계 최대 5,000자, 자연어 요청 입력도 최대 5,000자.
종료 버튼·Ctrl+C 종료 처리 및 종료 요청 후 15초 보호 제한. 서버 소켓을 닫고 활성 요청을 정리합니다.
v1.7.4의 상단 검색 창, 왼쪽 통합결과와 오른쪽 자연어 분석, 양방향 스크롤, 단문 질문 유지.
자료가 부족하면 …로 표기합니다. 원문/출처는 보존하고 실행 프로세스만 종료합니다.
v1.7.3의 숫자 문서 번호, Brave Core 참고 및 URL 보호, 논리연산을 유지합니다.
출처와 내부 근거는 보존하되 화면/저장 보고서에 근거 문서나 기사 전문을 나열하지 않습니다.
v1.7.2의 검색·논리연산·근거 보고서·자동 회귀 테스트를 계승합니다.
[Brave Core 참고 / 독립 Python 구현]
  https://github.com/brave/brave-core/blob/master/README.md
  https://github.com/brave/brave-core/blob/master/components/query_filter/browser/utils.cc
  https://github.com/brave/brave-browser/wiki/Query-String-Filter
  https://brave.com/privacy-updates/5-grab-bag/
  https://github.com/brave/brave-core/blob/master/LICENSE
  확인일: 2026-12-21. Brave의 C++ 코드를 복사하거나 Chromium을 포함하지 않습니다.
  알려진 추적 매개변수만 제거하고 원래 쿼리 순서·인코딩과 서명/구독해지 주소를 보존.
  Brave Shields 전체 구현/광고 차단/브라우저 엔진이 아닙니다.
  메뉴의 Brave 참고는 원본 문서 링크와 GitHub 파일 SHA 변경 확인을 제공합니다.
  GitHub Contents API: https://docs.github.com/en/rest/repos/contents
  최초 조회가 기준이고 같은 실행 중 다시 조회할 때 비교합니다. 원격 코드는 자동 적용하지 않습니다.
requests 선택형 수집기, EAND(XNOR), 근거 기반 자연어 보고서, GitHub 업데이트 확인 유지.
기존 GitHub v22 worker/index.js의 논리 신호·EAND 정의를 참조해 Python 모듈로 재구성했습니다.

[Windows 사용법]
  py KOOGLE_Module1_v1_7_11.txt
  py KOOGLE_Module1_v1_7_11.txt --no-browser --port 8792
  브라우저: http://127.0.0.1:8791/ (포트 옵션 변경 시 해당 포트)
  sources 폴더에 TXT/MD/HTML/CSV/JSON을 넣어 인터넷 없이 시험할 수 있습니다.
  샘플로 시험할 때: py KOOGLE_Module1_v1_7_11.txt --demo (가상 예제 문서 2개 생성)
  YaCy를 별도 실행한 후 화면의 'YaCy 연결 확인'을 누르세요.
  기본 YaCy 주소: http://127.0.0.1:8090/yacysearch.json
  다른 로컬 포트: --yacy-url http://127.0.0.1:8091/yacysearch.json
  requests 선택 설치: py -m pip install requests
  requests 사용: py KOOGLE_Module1_v1_7_11.txt --fetch-mode requests
  표준 수집기 사용: py KOOGLE_Module1_v1_7_11.txt --fetch-mode stdlib
  기본값 auto: requests가 설치되어 있으면 requests, 없으면 표준 수집기 사용.
  Kiwi 선택 설치: py -m pip install kiwipiepy
  자동 시험: py KOOGLE_Module1_v1_7_11.txt --self-test (임시 저장소 사용, 사용자 DB 보호)

[제약]
  - 원본 koogle_m1.sqlite3을 변경하지 않으며 별도 koogle_m1_v170.sqlite3을 사용합니다.
  - v1.7.0과 같은 DB 파일을 사용합니다(이전 파일과 호환). 두 버전을 같은 포트에서 동시에 실행하지 마세요.
  - 외부 사이트가 거부하거나 JavaScript 동적 본문이면 발췌 또는 원문 링크만 제공합니다.
  - 기본 NLP는 질문·문맥·근거에 따른 제한적 규칙형 추론이며 생성형 AI나 사실 검증 엔진이 아닙니다.
  - AND/OR 단독 원문 조합에서는 질문 관련 문맥을 별도 분석하며, 저장되는 어휘 집합은 변하지 않습니다.
  - 예: 75 AND 76 배상금액은 얼마나 될까? / (1 OR 2) AND 3 향후 영향은?
  - AND/OR/EOR(XOR)/EAND(XNOR)/이항 NOT(차집합). AND NOT 형식도 지원.
  - EAND와 단항 NOT의 전체집합은 한 논리식에 포함된 피연산자 어휘의 합집합입니다.
  - GitHub 업데이트 확인은 공개 저장소 main의 Python 소스 비교만 수행합니다. 자동 다운로드·실행은 하지 않습니다.
  - 최대 3 피연산자. R 번호는 계산 시점의 근거와 어휘를 보존합니다.
  - YaCy 설치 프로그램은 포함/실행하지 않습니다. 로컬 JSON API만 연결합니다.
  - 검색 제공자 상태는 호출 결과에 따라 표시하며 외부 포털 링크에 문서 번호를 부여하지 않습니다.
  - 127.0.0.1 전용 개인용 서버입니다. 공용 네트워크에 직접 노출하지 마세요.
  - requests/urllib3 참고: https://requests.readthedocs.io/en/stable/api/ 및 https://urllib3.readthedocs.io/en/stable/advanced-usage.html
  - YaCy API 참고: https://wiki.yacy.net/index.php/Dev:APIyacysearch

"""
from __future__ import annotations

import argparse
import base64
import hashlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import importlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import ssl
import threading
import time
import unicodedata
from urllib.parse import unquote_plus, parse_qsl, quote, quote_plus, urlencode, urldefrag, urljoin, urlsplit, urlunsplit
import webbrowser
import xml.etree.ElementTree as ET

VERSION = "1.7.11"
HOST, PORT = "127.0.0.1", 8791
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "koogle_m1_v170.sqlite3"
LOCAL_REPO_DIR = BASE_DIR / "sources"
LOCAL_YACY_URL = os.getenv("KOOGLE_YACY_URL", "http://127.0.0.1:8090/yacysearch.json")
LOCAL_SEARXNG_URL = os.getenv("KOOGLE_SEARXNG_URL", "")
BROWSER_UA = "KOOGLE/1.7.11 (local personal search; text retrieval)"
FETCH_MODE = "auto"  # auto / requests / stdlib
GITHUB_REPO = "viagnobar-commits/koogle"
GITHUB_PATH = "python/module1/koogle.py"
GITHUB_BRANCH = "main"
MAX_BODY = 60_000
MAX_DOWNLOAD = 1_500_000
MAX_DOCS = 1500
MAX_RESULTS = 200
MAX_OPERANDS = 3
READING_LIMITS = {"brief":1000,"normal":2500,"detailed":5000}
MAX_PROMPT_CHARS = 5000
MAX_REQUEST_BYTES = 65536
SHUTDOWN_TIMEOUT = 15.0
PER_PAGE = 12
# Brave의 URL 추적 방지 설계 참고. KOOGLE의 작은 보수적 규칙만 독립 구현.
TRACKING_PARAMS = frozenset({"utm_source","utm_medium","utm_campaign","utm_term","utm_content",
    "utm_id","fbclid","gclid","mc_cid","mc_eid","msclkid","dclid","ttclid"})
# 서명, 인증, 구독 해지 등의 기능에 영향을 주지 않도록 의심되는 링크는 전체 보존.
SENSITIVE_QUERY_NAMES = frozenset({"sig","signature","token","access_token","auth","authorization",
    "key","expires","expiry","policy","credential","code","state","oauth_token","samlrequest",
    "samlresponse","relaystate","x-goog-signature","x-amz-signature"})
BRAVE_SOURCE = "https://github.com/brave/brave-core/blob/master/components/query_filter/browser/utils.cc"
BRAVE_GUIDE = "https://github.com/brave/brave-browser/wiki/Query-String-Filter"
BRAVE_CONTENTS_API = "https://api.github.com/repos/brave/brave-core/contents/components/query_filter/browser/utils.cc?ref=master"
_BRAVE_REF_SHA = ""
_BRAVE_REF_LOCK = threading.Lock()
STOPWORDS = set("""the and for with this that from are was were have has will about into more than also been
있다 있는 하는 한다 했다 대한 대해 관련 통해 위한 위해 따른 이번 지난 오늘 현재 기자 뉴스 것으로 것이다
그리고 하지만 그러나 또한 때문 에서 으로 까지 부터 에게 같은 경우 정도 공통점 차이점 비교 요약 설명 중심 알려줘 정리 핵심 가상 시험용 자료 실제 상세 간결 간단 짧게
문서 결과 분석 내용을 내용 무엇 어떤 어떻게 해줘 해주세요 알려주세요 정리해줘 요약해줘
한국어 페이지 클릭 메뉴 로그인 회원가입 광고 저작권 무단 전재 배포 검색 본문 보기 바로가기""".split())
LOG = logging.getLogger("koogle")


class UserError(ValueError):
    """사용자가 수정할 수 있는 입력·조건 오류."""


class FetchError(UserError):
    """외부 문서 수집 실패."""


# KOOGLE 로컬 개인 계정 인증. 아이디/암호/복구 코드의 원문은 보관하지 않는다.
# OWASP Password Storage / Session Management / Forgot Password 권고를 참고:
# https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
# https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
# https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html
AUTH_ITERATIONS = 600_000
AUTH_IDLE = 30 * 60
AUTH_LIFETIME = 12 * 60 * 60
AUTH_ATTEMPTS = 5
AUTH_LOCK_SECONDS = 60
AUTH_ERROR = "아이디 또는 비밀번호가 올바르지 않습니다."


class AuthError(UserError):
    pass


class AuthDenied(AuthError):
    pass


class AuthLocked(AuthError):
    pass


def default_auth_dir():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "KOOGLE" / "security"
    xdg = os.getenv("XDG_DATA_HOME")
    return (Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".local" / "share") / "koogle" / "security"


def auth_user(value):
    return unicodedata.normalize("NFC", value.strip())


def validate_new_auth(user, password):
    user = auth_user(user)
    if not 3 <= len(user) <= 128 or any(unicodedata.category(c).startswith("C") for c in user):
        raise AuthError("아이디는 3~128자이며 제어문자는 사용할 수 없습니다.")
    if not 15 <= len(password) <= 256 or any(unicodedata.category(c).startswith("C") for c in password):
        raise AuthError("비밀번호는 15~256자이며 제어문자는 사용할 수 없습니다.")
    if user.casefold() == password.casefold():
        raise AuthError("아이디와 비밀번호를 다르게 설정하세요.")
    return user, password


def auth_hash(value, salt):
    return hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, AUTH_ITERATIONS, dklen=32)


def auth_record(user, password):
    user, password = validate_new_auth(user, password)
    code = secrets.token_urlsafe(32)
    salts = [secrets.token_bytes(32) for _ in range(3)]
    # 원문은 여기에서만 검증값 생성에 사용, DB에는 salt + 검증값만 준다.
    return (salts[0], auth_hash(user, salts[0]), salts[1], auth_hash(password, salts[1]),
            salts[2], auth_hash(code, salts[2]), secrets.token_hex(32)), code


class AuthStore:
    """SQLite 트랜잭션으로 계정 검증·실패 횟수·복구 코드 회전을 원자적으로 처리."""
    def __init__(self, directory):
        self.directory = Path(directory).expanduser().absolute()
        self.path = self.directory / "auth.sqlite3"

    def _secure_path(self, create=False):
        if self.directory.is_symlink() or self.path.is_symlink():
            raise AuthError("계정 저장소는 심볼릭 링크를 사용할 수 없습니다.")
        if create:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.directory.is_dir():
            raise AuthError("계정을 먼저 생성하세요 (--setup-auth).")
        if os.name != "nt":
            if self.directory.stat().st_uid != os.getuid():
                raise AuthError("계정 저장소 소유자가 현재 사용자와 다릅니다.")
            # 전용 디렉터리만 보호한다. 상위 작업 폴더 권한은 변경하지 않는다.
            if self.directory.stat().st_mode & 0o077:
                raise AuthError("계정 전용 폴더 권한이 너무 넓습니다. 개인 전용 폴더를 사용하세요.")
        if self.path.exists():
            if not self.path.is_file():
                raise AuthError("계정 저장소 파일 형식이 올바르지 않습니다.")
            if os.name != "nt" and (self.path.stat().st_uid != os.getuid() or self.path.stat().st_mode & 0o077):
                raise AuthError("계정 파일 소유자 또는 접근 권한을 확인하세요.")

    @contextmanager
    def _db(self, write=False):
        self._secure_path()
        # mode=rw: 저장소가 삭제/손상되어도 새 계정을 자동 생성하지 않는다.
        try:
            c = sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True, timeout=10)
            c.row_factory = sqlite3.Row
            try:
                if write:
                    c.execute("BEGIN IMMEDIATE")
                yield c
                c.commit()
            except BaseException:
                c.rollback()
                raise
            finally:
                c.close()
        except sqlite3.Error as exc:
            raise AuthError("계정 저장소를 읽을 수 없습니다. 원본을 보존하고 백업을 점검하세요.") from exc

    def _account(self, c):
        row = c.execute("SELECT * FROM account WHERE id=1").fetchone()
        if row is None or row["version"] != 1 or row["iterations"] != AUTH_ITERATIONS:
            raise AuthError("계정 저장소 버전 또는 구성이 올바르지 않습니다.")
        if any(not isinstance(row[k], bytes) or len(row[k]) != 32 for k in ("us","uh","ps","ph","rs","rh")):
            raise AuthError("계정 검증 정보가 손상되었습니다.")
        return row

    def initialize(self, user, password):
        self._secure_path(create=True)
        if self.path.exists():
            raise AuthError("이미 계정 저장소가 있습니다. 덮어쓰지 않습니다.")
        record, code = auth_record(user, password)
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        except FileExistsError:
            raise AuthError("기존 계정 저장소를 덮어쓰지 않습니다.") from None
        with self._db(write=True) as c:
            c.execute("""CREATE TABLE account(
              id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, iterations INTEGER NOT NULL,
              us BLOB NOT NULL, uh BLOB NOT NULL, ps BLOB NOT NULL, ph BLOB NOT NULL,
              rs BLOB NOT NULL, rh BLOB NOT NULL, generation TEXT NOT NULL,
              login_fail INTEGER NOT NULL, login_until REAL NOT NULL,
              recovery_fail INTEGER NOT NULL, recovery_until REAL NOT NULL)""")
            c.execute("INSERT INTO account VALUES(1,1,?,?,?,?,?,?,?,?,0,0,0,0)", (AUTH_ITERATIONS,*record))
        return code

    def generation(self):
        with self._db() as c:
            return self._account(c)["generation"]

    def _verify(self, row, user, password, code, method):
        if method == "recovery":
            return secrets.compare_digest(auth_hash(code,row["rs"]),row["rh"])
        # 아이디가 틀려도 비밀번호 해시 연산까지 수행한다.
        u = secrets.compare_digest(auth_hash(auth_user(user),row["us"]),row["uh"])
        p = secrets.compare_digest(auth_hash(password,row["ps"]),row["ph"])
        return u and p

    def verify(self, user="", password="", *, code="", method="login", replacement=None):
        if method not in ("login","recovery"):
            raise AuthError("인증 방법 오류")
        if not all(isinstance(x,str) for x in (user,password,code)) or len(user)>128 or len(password)>256 or len(code)>128:
            raise AuthDenied(AUTH_ERROR)
        if replacement is not None:
            validate_new_auth(*replacement)
        prefix = "recovery" if method=="recovery" else "login"
        # 실패 상태도 반드시 commit한 뒤 오류를 반환한다.
        failure = None
        result = None
        with self._db(write=True) as c:
            row=self._account(c)
            now=time.time()
            until=row[prefix+"_until"]
            if until>now:
                failure=AuthLocked("반복 실패로 잠시 제한되었습니다. 60초 후 다시 시도하세요.")
            elif not self._verify(row,user,password,code,method):
                count=(0 if until else row[prefix+"_fail"])+1
                blocked=now+AUTH_LOCK_SECONDS if count>=AUTH_ATTEMPTS else 0
                c.execute(f"UPDATE account SET {prefix}_fail=?, {prefix}_until=? WHERE id=1",(count,blocked))
                failure=AuthLocked("반복 실패로 잠시 제한되었습니다. 60초 후 다시 시도하세요.") if blocked else AuthDenied("복구 코드가 올바르지 않습니다." if method=="recovery" else AUTH_ERROR)
            elif replacement is not None:
                record,new_code=auth_record(*replacement)
                c.execute("""UPDATE account SET us=?,uh=?,ps=?,ph=?,rs=?,rh=?,generation=?,
                             login_fail=0,login_until=0,recovery_fail=0,recovery_until=0 WHERE id=1""",record)
                result=new_code
            elif method=="recovery":
                # 복구는 새 계정 설정과 함께 수행할 때만 허용. 확인만 하는 API는 없다.
                failure=AuthError("새 계정 정보와 함께 복구해야 합니다.")
            else:
                c.execute("UPDATE account SET login_fail=0,login_until=0 WHERE id=1")
                result=row["generation"]
        if failure:
            raise failure
        return result


class AuthSessions:
    """서버 메모리에만 세션 검증값을 유지. 계정 회전/재시작/로그아웃 즉시 무효화."""
    def __init__(self, store):
        self.store=store
        self.lock=threading.RLock()
        self.active={}

    @staticmethod
    def key(token):
        return hashlib.sha256(token.encode("ascii")).digest()

    def login(self,user,password):
        with self.lock:
            generation=self.store.verify(user,password)
            token=secrets.token_urlsafe(32)
            csrf=secrets.token_urlsafe(32)
            now=time.monotonic()
            # 현재 버전은 단일 사용자. 새로운 로그인은 이전 세션을 종료한다.
            self.active={self.key(token):(generation,csrf,now,now)}
            return token,csrf

    def check(self, token):
        if not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
            return None
        with self.lock:
            key=self.key(token)
            row=self.active.get(key)
            if not row:
                return None
            generation,csrf,issued,last=row
            now=time.monotonic()
            try:
                same=secrets.compare_digest(generation,self.store.generation())
            except AuthError:
                same=False
            if not same or now-issued>=AUTH_LIFETIME or now-last>=AUTH_IDLE:
                self.active.pop(key,None)
                return None
            self.active[key]=(generation,csrf,issued,now)
            return csrf

    def logout(self,token):
        with self.lock:
            if isinstance(token,str) and re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
                self.active.pop(self.key(token),None)


def account_console(store, action):
    import getpass
    import sys
    import warnings
    if not sys.stdin.isatty():
        raise AuthError("계정 설정 및 복구는 직접 연결된 터미널에서만 가능합니다.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            if action=="setup" and store.path.exists():
                raise AuthError("계정이 이미 있습니다. 변경 또는 복구 기능을 사용하세요.")
            if action!="setup":
                store.generation()
            user=password=code=""
            if action=="recover":
                code=getpass.getpass("복구 코드: ").strip()
            elif action=="change":
                user=getpass.getpass("현재 아이디: ")
                password=getpass.getpass("현재 비밀번호: ")
            new_user=getpass.getpass("새 아이디 (3~128자): ")
            new_password=getpass.getpass("새 비밀번호 (15자 이상): ")
            repeated=getpass.getpass("새 비밀번호 확인: ")
            if new_password!=repeated:
                raise AuthError("새 비밀번호 확인이 일치하지 않습니다.")
            validate_new_auth(new_user,new_password)
            if action=="setup":
                recovery=store.initialize(new_user,new_password)
            else:
                recovery=store.verify(user,password,code=code,method="recovery" if action=="recover" else "login",
                                      replacement=(new_user,new_password))
        except (EOFError,getpass.GetPassWarning):
            raise AuthError("보안 입력을 사용할 수 없습니다. 직접 터미널에서 다시 실행하세요.") from None
    print("계정 설정 완료. 아래 복구 코드는 지금 한 번만 표시됩니다.",flush=True)
    print("복구 코드: "+recovery,flush=True)
    print("오프라인 또는 신뢰할 수 있는 비밀번호 관리 도구에 별도 보관하세요. 기존 코드는 폐기됩니다.",flush=True)
    return 0


LOGIN_PAGE = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>KOOGLE · 로그인</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#eff4eb;color:#19321c;font:16px system-ui,"Malgun Gothic",sans-serif}
main{width:min(100%,415px);background:white;border:1px solid #d4e1ce;border-radius:18px;padding:32px;box-shadow:0 10px 36px #284b2214}
h1{margin:0;color:#35651c;letter-spacing:1px;font-size:32px}h2{font-size:21px;margin:20px 0 6px}
p{font-size:14px;color:#536451;line-height:1.6}label{display:block;margin:18px 0 6px;font-size:14px;font-weight:650}
input,button{display:block;width:100%;font:inherit;border:1px solid #a5b6a1;border-radius:8px;padding:12px}
button{margin:22px 0 12px;background:#35651c;color:white;border:0;cursor:pointer;font-weight:700}
button:disabled{opacity:.55;cursor:wait}#message{color:#a00019;min-height:22px}details{margin-top:20px;font-size:14px}summary{cursor:pointer;color:#35651c;font-weight:600}code{overflow-wrap:anywhere}footer{margin-top:20px;border-top:1px solid #d4e1ce;padding-top:14px;font-size:12px;color:#536451}
</style></head><body><main><h1>KOOGLE</h1><h2>쿠글 보안 로그인</h2><p>로컬 계정으로 통합검색 및 분석에 접속합니다.</p>
<form id="login" autocomplete="on"><label for="user">아이디</label><input id="user" type="text" autocomplete="username" required maxlength="128" autofocus>
<label for="password">비밀번호</label><input id="password" type="password" autocomplete="current-password" required maxlength="256">
<button id="submit" type="submit">로그인</button><p id="message" role="status" aria-live="polite"></p></form>
<details><summary>아이디 또는 비밀번호를 분실했나요?</summary><p>실행 중인 쿠글을 Ctrl+C로 종료한 뒤 터미널에서 같은 소스를 <code>--recover-auth</code> 옵션으로 실행하세요. 보관한 복구 코드로 새 아이디와 비밀번호를 설정합니다.</p><p>현재 계정 정보를 알고 있다면 <code>--change-auth</code>로 변경하거나 복구 코드를 다시 발급할 수 있습니다.</p></details>
<footer>개인 PC 전용 · 계정과 복구 코드 원문은 소스에 저장되지 않습니다.</footer></main>
<script>
"use strict";const f=document.getElementById("login"),u=document.getElementById("user"),p=document.getElementById("password"),b=document.getElementById("submit"),m=document.getElementById("message");
f.addEventListener("submit",async e=>{e.preventDefault();b.disabled=true;m.textContent="";try{const body=JSON.stringify({user:u.value,password:p.value});p.value="";const r=await fetch("/api/auth/login",{method:"POST",headers:{"Content-Type":"application/json","X-Koogle-Login":"1"},body,credentials:"same-origin"});const d=await r.json();if(!r.ok)throw Error(d.error||"로그인 실패");u.value="";location.replace("/");}catch(e){p.value="";m.textContent=e.message||"연결하지 못했습니다.";}finally{b.disabled=false;}});
</script></body></html>"""


def clean_text(text: str, limit: int = MAX_BODY) -> str:
    # 줄바꿈은 문장 경계로 유지; 가로 공백만 정리.
    text = unicodedata.normalize("NFC", str(text or "")).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:limit]


def is_web_url(url: str) -> bool:
    try:
        p = urlsplit(url)
        return p.scheme in ("http", "https") and bool(p.hostname) and not (p.username or p.password)
    except ValueError:
        return False


def strip_tracking_url(url: str) -> str:
    """GET용 공개 웹 링크 정리. 값/순서/중복 키/빈 구간을 그대로 유지.
    알려진 추적 키만 제거하며 불명확한 인증·서명 링크는 그대로 보존한다.
    로컬 검색 API는 호출자가 제외한다. 쿠글은 전체 Brave Shields가 아니다.
    """
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.query:
        return url
    parts = p.query.split("&")
    names = [unquote_plus(part.partition("=")[0]).casefold() for part in parts]
    if (any(n in SENSITIVE_QUERY_NAMES or n.startswith(("x-amz-","x-goog-")) for n in names)
            or re.search(r"unsubscribe|emailwebview|opt[-_]?out",unquote_plus(p.path+"?"+p.query),re.I)
            or (p.hostname or "").lower() == "urldefense.com"):
        return url
    hostname = (p.hostname or "").lower()
    def is_tracker(name):
        if name in TRACKING_PARAMS or name == "mkt_tok":
            return True
        # 사이트 한정 규칙: 동일한 이름의 다른 사이트 기능은 보존.
        return name == "igshid" and (hostname == "instagram.com" or hostname.endswith(".instagram.com"))
    kept = [part for part,name in zip(parts,names) if not is_tracker(name)]
    if len(kept) == len(parts):
        return url
    return urlunsplit((p.scheme,p.netloc,p.path,"&".join(kept),p.fragment))


def normalize_url(url: str) -> str:
    raw = str(url).strip()
    if len(raw)>4000 or any(ord(ch)<32 or ord(ch)==127 or ch=="\\" for ch in raw):
        raise UserError("올바른 웹 주소를 입력하세요.")
    raw = urldefrag(raw).url
    if raw.startswith("local://sources/"):
        return raw
    if not is_web_url(raw):
        raise UserError("HTTP 또는 HTTPS 주소만 사용할 수 있습니다.")
    p = urlsplit(raw)
    try:
        _ = p.port
    except ValueError:
        raise UserError("웹 주소의 포트가 잘못되었습니다.") from None
    cleaned = urlsplit(strip_tracking_url(raw))
    return urlunsplit((cleaned.scheme.lower(), cleaned.netloc.lower(), cleaned.path or "/", cleaned.query, ""))


def public_ip(value: str) -> bool:
    try:
        a = ipaddress.ip_address(value.split("%")[0])
        if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped:
            a = a.ipv4_mapped
        return a.is_global and not a.is_multicast and not a.is_reserved
    except ValueError:
        return False


def _resolve_target(url: str, local_origin=None):
    if len(url) > 4000 or not is_web_url(url) or any(ch in url for ch in "\r\n\t\\"):
        raise FetchError("올바른 HTTP/HTTPS 주소를 입력하세요.")
    p = urlsplit(url)
    try:
        host = p.hostname.encode("idna").decode("ascii")
        port = p.port or (443 if p.scheme == "https" else 80)
    except (ValueError, UnicodeError):
        raise FetchError("주소 또는 포트 형식이 잘못되었습니다.") from None
    origin = (p.scheme, host.lower(), port)
    if local_origin is not None and origin != local_origin:
        raise FetchError("설정된 로컬 검색 엔진 밖으로 이동할 수 없습니다.")
    if local_origin is None and port not in (80, 443):
        raise FetchError("외부 웹 문서는 표준 HTTP/HTTPS 포트만 지원합니다.")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise FetchError("웹 주소를 찾을 수 없습니다 (DNS/네트워크).") from exc
    ips = list(dict.fromkeys(info[4][0] for info in infos))
    if not ips:
        raise FetchError("접속할 웹 주소를 확인하지 못했습니다.")
    if local_origin is None:
        if not all(public_ip(ip) for ip in ips):
            raise FetchError("사설망·로컬·특수 IP 접근이 차단되었습니다.")
    elif not all(ipaddress.ip_address(ip.split("%")[0]).is_loopback for ip in ips):
        raise FetchError("로컬 검색 엔진은 루프백 주소만 허용됩니다.")
    return p, host, port, ips


def _fetch_stdlib(url: str, timeout: float = 6.0, allow_local: bool = False):
    """리디렉션마다 DNS/IP 검증 후 확인한 IP에 직접 연결. TLS는 원래 호스트명으로 검증."""
    local_origin = None
    if allow_local:
        p = urlsplit(url)
        if not is_web_url(url):
            raise FetchError("로컬 검색 엔진 주소 설정 오류")
        local_origin = (p.scheme, p.hostname.encode("idna").decode("ascii").lower(), p.port or (443 if p.scheme == "https" else 80))
    deadline = time.monotonic() + timeout
    visited = set()
    for _ in range(5):
        url = urldefrag(url).url
        if url in visited:
            raise FetchError("웹 주소 이동이 반복되었습니다.")
        visited.add(url)
        p, host, port, ips = _resolve_target(url, local_origin)
        if local_origin is None:
            url = strip_tracking_url(url)
            p = urlsplit(url)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise FetchError("외부 사이트 응답 시간 초과")
        # HTTPConnection의 재해석을 피하기 위해 검증된 IP로 소켓 연결.
        conn = http.client.HTTPConnection(host, port, timeout=remaining)
        resp = None
        try:
            sock = None
            last = None
            for ip in ips[:4]:
                try:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError("timeout")
                    sock = socket.create_connection((ip, port), timeout=remaining)
                    if p.scheme == "https":
                        try:
                            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
                        except Exception:
                            sock.close()
                            raise
                    break
                except (OSError, ssl.SSLError) as exc:
                    last = exc
                    sock = None
            if sock is None:
                raise FetchError("외부 사이트에 연결할 수 없습니다.") from last
            conn.sock = sock
            sock.settimeout(max(.05, deadline - time.monotonic()))
            path = quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~")
            if p.query:
                path += "?" + quote(p.query, safe="%=&?/:;+,@!$'()*[]-._~")
            conn.request("GET", path, headers={"User-Agent": BROWSER_UA,
                "Accept": "text/html,application/xhtml+xml,application/xml,text/xml,application/json,text/plain;q=0.9,*/*;q=0.1",
                "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.7", "Accept-Encoding": "identity", "Connection":"close"})
            resp = conn.getresponse()
            if resp.status in (301, 302, 303, 307, 308):
                location = resp.getheader("Location")
                if not location:
                    raise FetchError("이동 주소가 없는 리디렉션입니다.")
                next_url = urljoin(url, location)
                if p.scheme == "https" and urlsplit(next_url).scheme == "http":
                    raise FetchError("HTTPS에서 HTTP로의 보안 수준 저하 이동을 차단했습니다.")
                url = next_url
                continue
            if resp.status != 200:
                raise FetchError(f"외부 사이트 HTTP {resp.status}")
            ctype = resp.getheader("Content-Type", "")
            if ctype and not any(v in ctype.lower() for v in ("text/", "xml", "json", "html")):
                raise FetchError("PDF·이미지·실행 파일 등 비텍스트 문서는 지원하지 않습니다.")
            if resp.getheader("Content-Encoding", "identity").lower() not in ("identity", ""):
                raise FetchError("지원하지 않는 응답 압축 형식입니다.")
            chunks, size = [], 0
            while size <= MAX_DOWNLOAD:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise FetchError("본문 수집 시간 초과")
                if conn.sock is not None:
                    conn.sock.settimeout(max(.05, remaining))
                chunk = resp.read1(min(65536, MAX_DOWNLOAD + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk); size += len(chunk)
            if size > MAX_DOWNLOAD:
                raise FetchError("문서 크기가 수집 한도를 초과했습니다.")
            return _decode_download(b"".join(chunks), ctype), url
        except FetchError:
            raise
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise FetchError("외부 사이트 연결 또는 응답 처리에 실패했습니다.") from exc
        finally:
            if resp is not None:
                resp.close()
            conn.close()
    raise FetchError("웹 주소 이동 횟수가 너무 많습니다.")


# 선택형 requests 수집기. 단순 requests.get(url)은 자동 리디렉션 및 DNS 재해석이
# 발생할 수 있어 기존 로컬 네트워크 접근 제한과 검증된 IP 연결을 유지합니다.
def _load_requests():
    try:
        return importlib.import_module("requests")
    except ImportError:
        return None


def active_fetch_mode():
    """패키지 미설치 시에만 auto가 기존 엔진을 선택. 네트워크 실패를 숨기지 않음."""
    if FETCH_MODE == "stdlib":
        return "stdlib"
    if FETCH_MODE not in ("auto", "requests"):
        raise FetchError("수집 엔진 설정은 auto, requests, stdlib 중 하나여야 합니다.")
    if _load_requests() is not None:
        return "requests"
    if FETCH_MODE == "requests":
        raise FetchError("requests가 설치되지 않았습니다. py -m pip install requests 또는 --fetch-mode stdlib를 사용하세요.")
    return "stdlib"


def _request_local_origin(url, allow_local):
    if not allow_local:
        return None
    if not is_web_url(url):
        raise FetchError("로컬 검색 엔진 주소 설정 오류")
    p = urlsplit(url)
    try:
        return (p.scheme, p.hostname.encode("idna").decode("ascii").lower(),
                p.port or (443 if p.scheme == "https" else 80))
    except (ValueError, UnicodeError) as exc:
        raise FetchError("로컬 검색 엔진 주소 형식 오류") from exc


def _decode_download(raw, content_type):
    # 기존 표준 수집기와 같은 HTTP charset → HTML meta → UTF-8/CP949 처리.
    m = re.search(r'charset\s*=\s*["\']?([\w-]+)', content_type, re.I)
    meta = re.search(rb'charset\s*=\s*["\']?([\w-]+)', raw[:4096], re.I)
    enc = m.group(1) if m else (meta.group(1).decode("ascii") if meta else "utf-8")
    for candidate in (enc, "utf-8-sig", "cp949"):
        try:
            return raw.decode(candidate)
        except (UnicodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _fetch_requests(url, timeout=6.0, allow_local=False, *, _test_ca=None):
    """requests 전송 어댑터로 IP 고정, TLS 원본 호스트/SNI 검증, 수동 리디렉션.
    _test_ca는 회귀 테스트에서 자체 인증서의 CA를 명시하는 경로이며 웹 UI/CLI에 노출하지 않습니다.
    SSL 검증 해제 옵션은 제공하지 않습니다.
    """
    requests = _load_requests()
    if requests is None:
        raise FetchError("requests가 설치되지 않았습니다.")
    verify = str(_test_ca) if _test_ca is not None else True
    local_origin = _request_local_origin(url, allow_local)
    deadline = time.monotonic() + timeout

    class PinnedAdapter(requests.adapters.HTTPAdapter):
        def __init__(self, tls_host):
            self.tls_host = tls_host
            super().__init__(pool_connections=1, pool_maxsize=1, max_retries=0)

        def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
            if self.tls_host is not None:
                # IP로 연결하더라도 HTTPS 인증서와 SNI는 실제 원본 호스트에 맞춤.
                pool_kwargs.update(assert_hostname=self.tls_host, server_hostname=self.tls_host)
            return super().init_poolmanager(connections, maxsize, block=block, **pool_kwargs)

    visited = set()
    for _ in range(5):
        url = urldefrag(url).url
        if url in visited:
            raise FetchError("웹 주소 이동이 반복되었습니다.")
        visited.add(url)
        p, host, port, ips = _resolve_target(url, local_origin)
        if local_origin is None:
            url = strip_tracking_url(url)
            p = urlsplit(url)
        default = 443 if p.scheme == "https" else 80
        host_header = f"[{host}]" if ":" in host else host
        if port != default:
            host_header += f":{port}"
        path = quote(p.path or "/", safe="/%:@!$&'()*+,;=-._~")
        query = quote(p.query, safe="%=&?/:;+,@!$'()*[]-._~")
        headers = {"User-Agent": BROWSER_UA,
                   "Accept": "text/html,application/xhtml+xml,application/xml,text/xml,application/json,text/plain;q=0.9,*/*;q=0.1",
                   "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.7",
                   "Accept-Encoding": "identity", "Connection": "close",
                   "Host": host_header}

        redirect = None
        last = None
        for ip in ips[:4]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise FetchError("외부 사이트 응답 시간 초과")
            literal = f"[{ip}]" if ":" in ip else ip
            pinned = urlunsplit((p.scheme, f"{literal}:{port}", path, query, ""))
            adapter = PinnedAdapter(host if p.scheme == "https" else None)
            response = None
            try:
                prepared = requests.Request("GET", pinned, headers=headers).prepare()
                # Session.get()의 자동 이동/환경 프록시/쿠키를 사용하지 않음.
                # 응답을 스트리밍하여 다운로드 용량을 제한.
                response = adapter.send(prepared, stream=True, timeout=(remaining, remaining),
                                        verify=verify, proxies={})
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        raise FetchError("이동 주소가 없는 리디렉션입니다.")
                    redirect = urljoin(url, location)
                    break
                if response.status_code != 200:
                    raise FetchError(f"외부 사이트 HTTP {response.status_code}")
                response.raise_for_status()
                ctype = response.headers.get("Content-Type", "")
                if ctype and not any(v in ctype.lower() for v in ("text/", "xml", "json", "html")):
                    raise FetchError("PDF·이미지·실행 파일 등 비텍스트 문서는 지원하지 않습니다.")
                if response.headers.get("Content-Encoding", "identity").lower() not in ("identity", ""):
                    raise FetchError("지원하지 않는 응답 압축 형식입니다.")
                length = response.headers.get("Content-Length", "")
                if length.isdigit() and int(length) > MAX_DOWNLOAD:
                    raise FetchError("문서 크기가 수집 한도를 초과했습니다.")
                chunks, size = [], 0
                for chunk in response.iter_content(chunk_size=16_384):
                    if time.monotonic() > deadline:
                        raise FetchError("본문 수집 시간 초과")
                    if not chunk:
                        continue
                    size += len(chunk)
                    if size > MAX_DOWNLOAD:
                        raise FetchError("문서 크기가 수집 한도를 초과했습니다.")
                    chunks.append(chunk)
                return _decode_download(b"".join(chunks), ctype), url
            except FetchError:
                raise
            except requests.exceptions.SSLError as exc:
                # 인증서 검증 실패를 다른 수집기 또는 HTTP 연결로 우회하지 않음.
                raise FetchError("HTTPS 인증서 검증 또는 보안 연결 실패") from exc
            except requests.exceptions.Timeout as exc:
                raise FetchError("외부 사이트 응답 시간 초과") from exc
            except requests.exceptions.ConnectionError as exc:
                if response is not None:
                    raise FetchError("본문 수집 중 연결이 끊어졌습니다.") from exc
                last = exc
            except (requests.exceptions.RequestException, OSError, ValueError) as exc:
                raise FetchError("외부 사이트 응답 처리 실패") from exc
            finally:
                if response is not None:
                    response.close()
                adapter.close()
        if redirect is not None:
            # 리디렉션 목적지는 다음 반복에서 다시 DNS/공개 IP 검사.
            if p.scheme == "https" and urlsplit(redirect).scheme == "http":
                raise FetchError("HTTPS에서 HTTP로의 보안 수준 저하 이동을 차단했습니다.")
            url = redirect
            continue
        raise FetchError("외부 사이트에 연결할 수 없습니다.") from last
    raise FetchError("웹 주소 이동 횟수가 너무 많습니다.")


def _fetch(url: str, timeout: float = 6.0, allow_local: bool = False):
    """모든 뉴스·YaCy·직접 주소 문서 수집이 같은 엔진 선택을 사용합니다."""
    if active_fetch_mode() == "requests":
        return _fetch_requests(url, timeout=timeout, allow_local=allow_local)
    return _fetch_stdlib(url, timeout=timeout, allow_local=allow_local)

def check_github_update():
    """GitHub main 공개 소스와 현재 파일 내용 비교. 원격 소스 실행/설치/덮어쓰기 없음."""
    repo_url = f"https://github.com/{GITHUB_REPO}"
    source_url = f"{repo_url}/blob/{GITHUB_BRANCH}/{GITHUB_PATH}"
    api = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{GITHUB_PATH}?ref={GITHUB_BRANCH}"
    try:
        raw, _ = _fetch(api, timeout=8)
        data = json.loads(raw)
        if data.get("type") != "file" or data.get("encoding") != "base64":
            raise FetchError("GitHub 응답에서 비교 가능한 소스를 확인하지 못했습니다.")
        remote = base64.b64decode("".join(data["content"].split()), validate=True)
        local = Path(__file__).read_bytes()
        same = hashlib.sha256(remote.replace(b"\r\n",b"\n")).digest() == hashlib.sha256(local.replace(b"\r\n",b"\n")).digest()
        return dict(state="same" if same else "different", repo=repo_url, source=source_url,
                    blob_sha=data.get("sha",""), message="GitHub main 소스와 현재 실행 파일이 같습니다." if same else
                    "GitHub main 소스와 현재 실행 파일이 다릅니다. 변경 내역을 검토한 후 수동으로 업데이트하세요.")
    except FetchError as exc:
        if "HTTP 404" in str(exc):
            return dict(state="missing", repo=repo_url, source=repo_url,
                        message="main에서 Python 모듈을 찾지 못했습니다. GitHub Pull requests에서 개편 브랜치를 확인하세요.")
        return dict(state="error",repo=repo_url,source=repo_url,message=f"GitHub 확인 실패: {exc}")
    except (OSError,ValueError,KeyError,TypeError):
        return dict(state="error",repo=repo_url,source=repo_url,message="GitHub 소스 비교 응답 또는 현재 파일을 읽을 수 없습니다.")


def check_brave_reference():
    """공개 파일의 Git blob SHA만 비교. 응답 코드/스크립트는 실행·저장하지 않는다."""
    global _BRAVE_REF_SHA
    with _BRAVE_REF_LOCK:
        try:
            raw,_ = _fetch(BRAVE_CONTENTS_API,timeout=8)
            data=json.loads(raw)
            if not isinstance(data,dict) or data.get("type")!="file":
                raise ValueError("not file")
            sha=data.get("sha","")
            if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha):
                raise ValueError("bad SHA")
            old=_BRAVE_REF_SHA
            _BRAVE_REF_SHA=sha
            state="baseline" if not old else ("same" if sha==old else "changed")
            messages={
                "baseline":"Brave 원본 파일의 첫 조회를 기준으로 기록했습니다. 이후 조회에서 변경 여부를 비교합니다.",
                "same":"이전 조회와 소스 파일 SHA가 같습니다.",
                "changed":"Brave 원본 파일이 이전 조회와 다릅니다. 원본과 변경 내역을 검토한 후 쿠글에 수동 반영하세요."
            }
            return dict(state=state,sha=sha,previous_sha=old,source=BRAVE_SOURCE,message=messages[state])
        except (UserError,ValueError,TypeError,OSError) as exc:
            detail=str(exc) if isinstance(exc,FetchError) else "GitHub 응답을 검증할 수 없습니다."
            return dict(state="error",source=BRAVE_SOURCE,message="Brave 원본 조회 실패: "+detail)


class TextExtractor(HTMLParser):
    """스크립트/광고 영역 제거, article/main 우선, 문단 경계 및 제목 유지."""
    SKIP = {"script","style","noscript","svg","nav","footer","header","aside","form","iframe","template","button"}
    BLOCK = {"p","div","article","main","section","li","h1","h2","h3","h4","br","tr","blockquote"}
    VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.title = []
        self.all_parts = []
        self.article_parts = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        hidden = (tag in self.SKIP or "hidden" in a or a.get("aria-hidden") == "true" or
                  a.get("role") in ("navigation","banner","complementary","contentinfo"))
        if tag not in self.VOID:
            self.stack.append((tag, hidden))
        if tag in self.BLOCK:
            self._add("\n")

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self._add("\n")
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def _add(self, data):
        if any(hidden for _,hidden in self.stack):
            return
        if any(t == "title" for t,_ in self.stack):
            self.title.append(data)
            return
        if any(t == "head" for t,_ in self.stack):
            return
        self.all_parts.append(data)
        if any(t in ("article","main") for t,_ in self.stack):
            self.article_parts.append(data)

    def handle_data(self, data):
        self._add(data)

    def extract(self, raw):
        self.feed(raw)
        title = clean_text(" ".join(self.title), 500)
        article = clean_text("".join(self.article_parts))
        whole = clean_text("".join(self.all_parts))
        return title, article if len(article) >= 40 else (whole or article)


def extract_page(raw):
    p = TextExtractor()
    if not re.search(r"<(?:!doctype|html|body|head|article|main|p|div|title)\b", raw, re.I):
        return "", clean_text(raw)
    return p.extract(raw)


def compact_search_summary(body, limit=230):
    """검색 결과만의 짧은 발췌. 원본 본문은 연산용으로 별도 유지."""
    text=re.sub(r"\s+"," ",clean_text(body)).strip()
    if not text: return ""
    if len(text)<=limit: return text
    # 가능한 경우 문장 끝에서 끊는다. 가용 분량과 생략을 명시한다.
    boundaries=[m.end() for m in re.finditer(r"[.!?。！？](?=\s|$)",text[:limit-1])]
    stop=next((n for n in reversed(boundaries) if n>=max(45,limit//2)),None)
    if stop is None:
        stop=text.rfind(" ",0,limit-1)
        if stop<limit//2: stop=limit-1
    return text[:stop].rstrip()+"…"


# 문서 저장 / 프로세스 일회성 번호. SQLite 내부 번호와 완전히 분리.
@dataclass(frozen=True)
class Document:
    id: str
    url: str
    title: str
    body: str
    kind: str
    quality: str
    updated: float

    def item(self):
        return {"koogle_id":self.id, "koogle_no":int(self.id), "url":self.url,
                "title":self.title, "summary":compact_search_summary(self.body), "source":"로컬 sources 폴더" if self.url.startswith("local://") else urlsplit(self.url).hostname or "웹 문서",
                "source_kind":self.kind,"quality":self.quality,"content_updated":self.updated}


class Session:
    def __init__(self):
        self.lock = threading.RLock()
        self.docs: dict[str, Document] = {}
        self.urls: dict[str, str] = {}
        self.results = {}
        self.doc_seq = 0
        self.result_seq = 0

    def register(self, url, title, body, kind, quality, updated=None):
        norm = normalize_url(url)
        with self.lock:
            kid = self.urls.get(norm)
            if not kid:
                if len(self.docs) >= MAX_DOCS:
                    raise UserError("현재 세션 문서 한도에 도달했습니다. 프로그램을 다시 시작하세요.")
                self.doc_seq += 1
                kid = str(self.doc_seq)
                self.urls[norm] = kid
            old = self.docs.get(kid)
            if old and old.quality == "full" and quality != "full":
                return old
            d = Document(kid, norm, clean_text(title,500) or norm, clean_text(body),kind,quality,time.time() if updated is None else float(updated))
            self.docs[kid] = d
            return d

    def lookup(self, key):
        with self.lock:
            key = canonical_id(key)
            data = self.docs if key.isdigit() else self.results
            if key not in data:
                raise UserError(f"{key}: 현재 실행 세션에서 찾을 수 없습니다. 검색 결과에서 번호를 다시 선택하세요.")
            return data[key]

    def save_result(self, value):
        with self.lock:
            if len(self.results) >= MAX_RESULTS:
                raise UserError("분석 결과 보관 한도에 도달했습니다. 프로그램을 다시 시작하세요.")
            self.result_seq += 1
            rid = f"R-{self.result_seq:04d}"
            self.results[rid] = value
            return rid


SESSION = Session()


@contextmanager
def database():
    c = sqlite3.connect(DB_PATH, timeout=10)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS documents(url TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, kind TEXT NOT NULL, quality TEXT NOT NULL, updated REAL NOT NULL)")
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def store_doc(url, title, body, kind, quality):
    url = normalize_url(url)
    title, body = clean_text(title,500) or url, clean_text(body)
    updated = time.time()
    with database() as c:
        old = c.execute("SELECT title,body,kind,quality,updated FROM documents WHERE url=?", (url,)).fetchone()
        if old and old[3] == "full" and quality != "full":
            title, body, kind, quality, updated = old
        else:
            c.execute("INSERT INTO documents VALUES(?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,body=excluded.body,kind=excluded.kind,quality=excluded.quality,updated=excluded.updated",
                      (url,title,body,kind,quality,updated))
    return SESSION.register(url,title,body,kind,quality,updated)


def local_documents(query=""):
    """sources 폴더 현재 파일만 검색. 삭제/변경된 로컬 파일의 오래된 캐시를 사용하지 않음."""
    LOCAL_REPO_DIR.mkdir(parents=True,exist_ok=True)
    root = LOCAL_REPO_DIR.resolve()
    terms = tokenize(query)
    found, warnings = [], []
    for p in sorted(LOCAL_REPO_DIR.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in {".txt",".md",".markdown",".html",".htm",".csv",".json"}:
            continue
        try:
            resolved = p.resolve()
            if not resolved.is_relative_to(root) or p.stat().st_size > 2_000_000:
                continue
            raw = p.read_bytes()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp949")
            title, body = extract_page(text) if p.suffix.lower() in {".html",".htm"} else ("",clean_text(text))
            title = title or p.stem
            tokens = set(tokenize(title+" "+body))
            hits = set(terms) & tokens
            if query and not hits and query.casefold() not in (title+" "+body).casefold():
                continue
            if not body:
                continue
            found.append((len(hits), "local://sources/"+quote(p.relative_to(LOCAL_REPO_DIR).as_posix(),safe="/"),title,body))
        except (OSError,UnicodeError) as exc:
            warnings.append(f"{p.name}: 읽기 실패")
    found.sort(key=lambda r:(-r[0],r[1]))
    return [SESSION.register(u,t,b,"local_repo","full").item() for _,u,t,b in found[:240]], warnings


def cached_documents(query="",limit=240):
    terms = set(tokenize(query))
    scored = []
    with database() as c:
        for u,t,b,k,quality,updated in c.execute("SELECT url,title,body,kind,quality,updated FROM documents ORDER BY updated DESC LIMIT 4000"):
            if k == "portal_link" or not is_web_url(u):
                continue
            hits = terms & set(tokenize(t+" "+b)) if terms else set()
            if query and not hits and query.casefold() not in (t+" "+b).casefold():
                continue
            scored.append((len(hits),updated,u,t,b,k,quality))
    scored.sort(key=lambda r:(-r[0],-r[1],r[2]))
    return [SESSION.register(u,t,b,k,quality,updated).item() for _,updated,u,t,b,k,quality in scored[:limit]]


# 검색 제공자: 원본 v1.6.4의 Google/Bing 뉴스, DDG, Wikipedia, YaCy, SearXNG.
def _strip_html(raw):
    p = TextExtractor()
    p.feed(raw or "")
    return clean_text("".join(p.all_parts), 1500)


def _rss(url,kind,limit):
    raw,_ = _fetch(url,5.5)
    root = ET.fromstring(raw)
    out = []
    for item in root.findall(".//item")[:limit]:
        title = clean_text(item.findtext("title",""),500)
        link = item.findtext("link","").strip()
        src = clean_text(item.findtext("source",""),100)
        date = clean_text(item.findtext("pubDate",""),150)
        description = _strip_html(item.findtext("description",""))
        if title and is_web_url(link):
            out.append(dict(url=link,title=title,summary=description,source_kind=kind,publisher=src,date=date))
    return out


def _fetch_google_news(q):
    return _rss("https://news.google.com/rss/search?"+urlencode({"q":q,"hl":"ko","gl":"KR","ceid":"KR:ko"}),"news_rss",18)


def _fetch_bing_news(q):
    return _rss("https://www.bing.com/news/search?"+urlencode({"q":q,"format":"rss","setlang":"ko"}),"bing_news",15)


class DuckDuckGoParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.active = None
        self.buf = []
        self.href = ""
        self.depth = 0
        self.root_tag = ""

    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        classes = set(a.get("class","").split())
        if self.active:
            if tag == self.root_tag:
                self.depth += 1
            return
        if tag == "a" and classes & {"result__a","result-link"}:
            self.active,self.buf,self.href,self.depth,self.root_tag = "title",[],a.get("href",""),1,tag
        elif classes & {"result__snippet","result-snippet"}:
            self.active,self.buf,self.depth,self.root_tag = "summary",[],1,tag

    def handle_data(self,data):
        if self.active:
            self.buf.append(data)

    def handle_endtag(self,tag):
        if not self.active or tag != self.root_tag:
            return
        self.depth -= 1
        if self.depth:
            return
        text = clean_text("".join(self.buf),1500)
        if self.active == "title":
            href = urljoin("https://duckduckgo.com/",self.href)
            href = dict(parse_qsl(urlsplit(href).query)).get("uddg",href)
            if is_web_url(href) and text:
                self.results.append(dict(url=href,title=text,summary="",source_kind="web_ddg"))
        elif self.results and text:
            self.results[-1]["summary"] = text
        self.active = None


def _fetch_duckduckgo_web(q):
    raw,_ = _fetch("https://html.duckduckgo.com/html/?"+urlencode({"q":q}),6)
    p = DuckDuckGoParser(); p.feed(raw)
    # 봇 확인 페이지를 정상적인 검색 0건으로 표시하지 않는다.
    if not p.results and re.search(r"anomaly-modal|id=.{0,2}challenge-form|class=.{0,2}captcha",raw,re.I):
        raise FetchError("웹 검색 제공자가 자동 접근 확인을 요구합니다. 외부 검색 링크에서 직접 확인하세요.")
    return p.results[:12]


def _fetch_wikipedia(q):
    url = "https://ko.wikipedia.org/w/api.php?"+urlencode({"action":"query","list":"search","format":"json","utf8":1,"srlimit":8,"srsearch":q})
    raw,_ = _fetch(url,5.5)
    return [dict(url="https://ko.wikipedia.org/wiki/"+quote(h["title"].replace(" ","_"),safe=""),title=h["title"],
                 summary=_strip_html(h.get("snippet","")),source_kind="wikipedia")
            for h in json.loads(raw).get("query",{}).get("search",[]) if h.get("title")]


def _engine_url(base, params):
    return base+("&" if "?" in base else "?")+urlencode(params)


def _fetch_yacy(q, scope="local"):
    if scope not in ("local","global"):
        raise UserError("YaCy 범위는 local/global만 지원합니다.")
    if not LOCAL_YACY_URL:
        raise UserError("YaCy 주소가 설정되지 않았습니다.")
    params={"query":q,"resource":scope,"verify":"false","maximumRecords":10,"contentdom":"text","startRecord":0}
    raw,_ = _fetch(_engine_url(LOCAL_YACY_URL,params),10 if scope=="global" else 5,True)
    parsed=json.loads(raw)
    channels=parsed.get("channels")
    if not isinstance(channels,list):
        raise FetchError("YaCy 검색 JSON 형식이 올바르지 않습니다. API 주소를 확인하세요.")
    out=[]
    for ch in channels:
        for h in ch.get("items",[]):
            link=h.get("link") or h.get("url") or ""
            if is_web_url(link):
                out.append(dict(url=link,title=_strip_html(h.get("title") or link),
                    summary=_strip_html(h.get("description") or h.get("snippet") or ""),
                    source_kind="yacy",date=str(h.get("pubDate") or "")))
    return out[:10]


def check_yacy():
    # 검색 API에 시험용 고정 검색어를 로컬 범위로만 전달; 관리자/크롤러 설정 변경 없음.
    try:
        rows=_fetch_yacy("yacy","local")
        return dict(connected=True,message=f"YaCy 검색 API 응답 확인 · 시험 검색 {len(rows)}건 (0건이어도 연결 성공)")
    except Exception as exc:
        detail=str(exc) if isinstance(exc,UserError) else "응답 형식을 확인할 수 없습니다."
        return dict(connected=False,message=f"YaCy 연결 실패: {detail} · YaCy가 실행 중인지 확인하세요.")


def _fetch_searxng(q):
    raw,_ = _fetch(_engine_url(LOCAL_SEARXNG_URL,{"q":q,"format":"json","language":"ko-KR"}),3,True)
    return [dict(url=h["url"],title=h.get("title") or h["url"],summary=_strip_html(h.get("content","")),source_kind="searxng")
            for h in json.loads(raw).get("results",[]) if is_web_url(h.get("url",""))][:12]


def portal_links(q):
    return [{"title":name,"url":base+quote_plus(q)} for name,base in (
        ("네이버","https://search.naver.com/search.naver?query="),("Google","https://www.google.com/search?q="),
        ("다음","https://search.daum.net/search?q="),("Yahoo","https://search.yahoo.com/search?p="))]


def unified_search(query,only_index=False, mode="all", yacy_scope="local"):
    if mode not in ("all","yacy","saved") or yacy_scope not in ("local","global"):
        raise UserError("검색 범위를 확인하세요.")
    q = clean_text(query,200)
    local, warnings = ([],[]) if mode=="yacy" else local_documents(q)
    cache = [] if mode=="yacy" else cached_documents(q)
    if mode=="yacy" and not q:
        raise UserError("YaCy 검색어를 입력하세요.")
    if only_index or mode=="saved" or not q:
        rows = [dict(row,retrieval="local" if row["source_kind"]=="local_repo" else "cache") for row in (local+cache)[:240]]
        return dict(rows=rows,providers=[],links=[],status=f"로컬 문서·저장 기록 {len(rows)}건",warnings=warnings,live_count=0)
    tasks = {"Google 뉴스":_fetch_google_news,"Bing 뉴스":_fetch_bing_news,"웹 검색":_fetch_duckduckgo_web,"위키백과":_fetch_wikipedia}
    if mode=="yacy":
        tasks={"YaCy":lambda q: _fetch_yacy(q,yacy_scope)}
        local,cache=[],[]
    else:
        if LOCAL_YACY_URL: tasks["YaCy"] = lambda q: _fetch_yacy(q,yacy_scope)
        if LOCAL_SEARXNG_URL: tasks["SearXNG"] = _fetch_searxng
    rows, seen, diagnostics = [],set(),[]
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futures = {name:pool.submit(fn,q) for name,fn in tasks.items()}
        # 고정 제공자 순서: 접속 결과 순서에 따라 문서 ID가 요동하지 않음.
        for name,f in futures.items():
            try:
                found = f.result()
                count = 0
                for h in found:
                    try:
                        url = normalize_url(h["url"])
                        if url in seen: continue
                        d = store_doc(url,h.get("title",""),h.get("summary",""),h.get("source_kind","web"),"snippet")
                        row = d.item()
                        row.update(publisher=h.get("publisher",""),date=h.get("date",""),retrieval="live")
                        rows.append(row); seen.add(url); count += 1
                    except (KeyError,ValueError):
                        continue
                diagnostics.append(dict(name=name,state="ok" if count else "empty",count=count,detail="" if count else ("다른 제공자의 결과와 중복 또는 유효한 주소 없음" if found else "검색 결과 없음")))
            except Exception as exc:
                detail = str(exc) if isinstance(exc, FetchError) else "응답 형식 또는 제공자 오류"
                diagnostics.append(dict(name=name,state="error",count=0,detail=detail))
                LOG.info("검색 제공자 %s 실패: %s",name,type(exc).__name__)
    live_count = len(rows)
    for row in local+cache:
        if row["url"] not in seen:
            rows.append(dict(row,retrieval="local" if row["source_kind"]=="local_repo" else "cache"))
            seen.add(row["url"])
    rows = rows[:240]
    status = f"웹 검색 응답 {live_count}건 · 로컬/저장 기록 {len(rows)-live_count}건"
    if live_count == 0:
        status += " · 실시간 웹 문서를 확보하지 못했습니다. 외부 검색 링크는 문서 번호 없이 별도로 제공합니다."
    return dict(rows=rows,providers=diagnostics,links=portal_links(q),status=status,warnings=warnings,live_count=live_count)


def collect_document(doc):
    """검색 결과의 원래 URL과 문서 번호 유지. 본문 수집 실패 시 발췌 상태를 유지."""
    if doc.quality == "full" or doc.kind == "local_repo":
        return doc, ""
    try:
        raw,final = _fetch(doc.url,7)
        title,body = extract_page(raw)
        # 짧은 제목·로그인 안내를 본문으로 오인하지 않도록 보수적으로 판단.
        if len(body) < max(80,len(doc.body)+20) or re.search(r"^(?:access denied|verify you are human|captcha|just a moment)",body,re.I):
            raise FetchError("분석할 만한 본문을 확인하지 못했습니다.")
        return store_doc(doc.url,title or doc.title,body,doc.kind,"full"), ""
    except (UserError,ValueError) as exc:
        return doc, f"{doc.id}: {exc} 검색 발췌만 분석합니다."


def open_new_url(url):
    norm = normalize_url(url)
    if not is_web_url(norm):
        raise UserError("직접 주소 입력은 HTTP/HTTPS만 지원합니다.")
    raw,final = _fetch(norm,8)
    title,body = extract_page(raw)
    if not body:
        raise FetchError("읽을 수 있는 텍스트 본문이 없습니다. 원문 사이트에서 확인하세요.")
    return store_doc(norm,title or final,body,"opened_doc","full" if len(body)>=80 else "snippet")


# NLP: Kiwi 사용 가능 시 형태소 분석. 기본 엔진은 외부 AI 없이 결정적으로 동작.
_KIWI = None
_KIWI_CHECKED = False
_KIWI_LOCK = threading.Lock()


def get_kiwi():
    global _KIWI,_KIWI_CHECKED
    with _KIWI_LOCK:
        if not _KIWI_CHECKED:
            try:
                from kiwipiepy import Kiwi
                _KIWI = Kiwi(num_workers=1)
            except (ImportError,OSError,RuntimeError,ValueError):
                _KIWI = None
            _KIWI_CHECKED = True
        return _KIWI


def _base_word(w):
    if re.fullmatch("[가-힣]+",w):
        for suffix in ("되었습니다","되었다","했습니다","하였다","합니다","한다","했다","으로부터","에게서는","에서는","으로는","에서","으로","에게","부터","까지","이다","입니다","합니다","했습니다","들의","에도","에는","하고","이며","은","는","이","가","을","를","의","에","와","과","로","도","만"):
            if w.endswith(suffix) and len(w)-len(suffix)>=2:
                return w[:-len(suffix)]
    return w


def tokenize(text):
    text = unicodedata.normalize("NFKC",str(text or "")).casefold()
    # 제목과 문서 ID 등 분석 명령의 부수 표현은 초점어에서 제거.
    text = re.sub(r"\b[kr]\s*-?\s*\d+"," ",text)
    kiwi = get_kiwi()
    if kiwi:
        with _KIWI_LOCK:
            raw = [t.form.casefold() for t in kiwi.tokenize(text) if t.tag.startswith(("NN","VV","VA","XR","SL","SN"))]
    else:
        raw = [_base_word(w) for w in re.findall(r"[가-힣a-z0-9]+(?:\.[0-9]+)?",text) if len(w)>=2 or w.isdigit()]
    return [t for t in raw if t not in STOPWORDS and (len(t)>=2 or t.isdigit())]


def split_sentences(text):
    # 소수점/숫자, URL의 점을 보존; 한국어 문장 종결 및 개행을 경계로 처리.
    cleaned = clean_text(text)
    parts = re.split(r"\n+|(?<=[!?。！？])\s*|(?<=\.)\s+|\s+\|\s+",cleaned)
    return [p.strip() if len(p.strip())<=1200 else p.strip()[:1200]+"…" for p in parts if len(p.strip())>=3][:350]


# Strict lexer and recursive-descent parser.
TOKEN = re.compile(r"\s*(?:(?P<id>(?:[KR]\s*-?\s*)?[0-9]{1,9}(?![0-9]))|(?P<op>EAND|XNOR|EOR|XOR|AND|NOT|OR)\b|(?P<paren>[()]))",re.I)
ID_IN_PROMPT = re.compile(r"(?<![A-Za-z0-9.])[KR]\s*-?\s*[0-9]{1,9}(?![0-9])",re.I)
NUMBER_MARKED = re.compile(r"(?<![A-Za-z0-9.])([0-9]{1,9})(?![0-9])(?=\s*번(?!째))")
NUMBER_PREFIXED = re.compile(r"(?:문서|자료|링크)\s*([0-9]{1,9})(?![0-9.])(?=\s*(?:번|과|와|의|을|를|은|는|에서|,|요약|정리|공통|비교|차이|분석|설명|누가|누구|언제|어디|무엇|뭐|왜|어떻게|얼마|몇|[?？]|$))")
NUMBER_LIST = re.compile(r"^\s*(?:(?:문서|자료|링크)\s*)?([0-9]{1,9}(?:\s*번)?(?:\s*(?:,|과|와|및)\s*(?:문서\s*)?[0-9]{1,9}(?:\s*번)?)*)(?![0-9.])(?=\s*(?:의|을|를|은|는|에서|요약|정리|공통|비교|차이|분석|설명|통합|제외|빼고|알려|핵심|내용|읽어|누가|누구|언제|어디|무엇|뭐|왜|어떻게|얼마|몇|[?？]|$))")


def canonical_id(s):
    m = re.fullmatch(r"\s*([KR]?)\s*(?:-\s*)?([0-9]{1,9})\s*",s,re.I)
    if not m or (not m[1] and "-" in s) or int(m[2])<1:
        raise UserError("문서 번호는 1, 2, 3처럼 양의 정수, 이전 결과는 R-0001 형식으로 입력하세요.")
    return f"R-{int(m[2]):04d}" if m[1].upper()=="R" else str(int(m[2]))


def prompt_refs(prompt):
    """일반 수치/날짜와 문서 번호를 구분: 번호 표지 또는 문두 문서 목록."""
    refs = [(canonical_id(m.group()),m.start(),m.end()) for m in ID_IN_PROMPT.finditer(prompt)]
    def add(value,start,end):
        if not any(start<r[2] and end>r[1] for r in refs):
            refs.append((canonical_id(value),start,end))
    for pat in (NUMBER_MARKED,NUMBER_PREFIXED):
        for m in pat.finditer(prompt):
            add(m[1],m.start(1),m.end(1))
    leading=NUMBER_LIST.match(prompt)
    if leading:
        for m in re.finditer(r"[0-9]+",leading[1]):
            add(m.group(),leading.start(1)+m.start(),leading.start(1)+m.end())
    return sorted(refs,key=lambda r:r[1])


def prompt_without_refs(prompt):
    prompt=normalize_expr(prompt)
    try: refs=prompt_refs(prompt)
    except UserError: return prompt
    for _,a,b in reversed(refs):
        # normalize_expr is also called on the input so positions remain consistent.
        prompt = prompt[:a]+" "+prompt[b:]
    return prompt


def normalize_expr(s):
    return unicodedata.normalize("NFKC",s).translate(str.maketrans("–—−","---")).strip()


def lex(expr):
    expr = normalize_expr(expr)
    if not expr or len(expr)>300:
        raise UserError("논리식을 입력하세요 (최대 300자).")
    pos,tokens = 0,[]
    while pos<len(expr):
        m = TOKEN.match(expr,pos)
        if not m:
            raise UserError(f"논리식 {pos+1}번째 위치: 인식하지 못하는 표현 '{expr[pos:pos+15]}'. 문서 숫자/R 번호, AND, OR, EOR, EAND, NOT 및 괄호를 사용하세요.")
        if m.group("id"):
            tokens.append(canonical_id(m.group("id")))
        else:
            op = (m.group("op") or m.group("paren")).upper()
            tokens.append({"XOR":"EOR","XNOR":"EAND"}.get(op,op))
        pos=m.end()
    return tokens


def parse_expr(expr):
    tokens = lex(expr)
    operands = [t for t in tokens if (t.isdigit() or t.startswith("R-"))]
    if len(operands)>MAX_OPERANDS:
        raise UserError(f"논리식 하나에는 피연산자를 최대 {MAX_OPERANDS}개까지만 입력할 수 있습니다. R 번호로 결과를 재사용하세요.")
    i=0
    def primary(depth=0):
        nonlocal i
        if depth>20: raise UserError("괄호가 너무 깊습니다.")
        if i>=len(tokens): raise UserError("연산자 뒤에 문서 또는 결과 번호가 필요합니다.")
        t=tokens[i]; i+=1
        if t=="(":
            out=expression(0,depth+1)
            if i>=len(tokens) or tokens[i]!=")": raise UserError("닫는 괄호 ')'가 필요합니다.")
            i+=1
            return out
        if t=="NOT":
            if len(set(operands))<2: raise UserError("단항 NOT은 비교할 전체집합이 필요합니다. A AND NOT B 또는 A NOT B로 입력하세요.")
            return ("UNOT",primary(depth+1))
        if (t.isdigit() or t.startswith("R-")): return t
        raise UserError(f"'{t}' 위치에 문서 번호 또는 여는 괄호가 필요합니다.")
    precedence={"OR":1,"EOR":2,"EAND":2,"AND":3,"NOT":4}
    def expression(min_prec=0,depth=0):
        nonlocal i
        node=primary(depth)
        while i<len(tokens) and tokens[i] in precedence and precedence[tokens[i]]>=min_prec:
            op=tokens[i]; i+=1
            right=expression(precedence[op]+1,depth)
            node=(op,node,right)
        return node
    tree=expression()
    if i!=len(tokens):
        raise UserError(f"'{tokens[i]}' 앞에 연산자가 없거나 괄호 짝이 맞지 않습니다.")
    return tree," ".join(tokens),operands


# 단문 의문사 분류. 사실 확인이나 인과 추론을 생성하지 않고 확인 가능한 원문만 선별.
QUESTION_KINDS=(
    ("who",r"누가|누구|어떤\s*사람|주체는|담당자는","주체",r"밝혔|발표|말했|설명|주장|보도|정부|기업|위원회|장관|대통령|기관|대표|연구진|관계자"),
    ("when",r"언제|시기는|날짜는|몇\s*월|몇\s*일","시점",r"[0-9]{2,4}년|[0-9]{1,2}월|[0-9]{1,2}일|[0-9]{1,2}시|올해|내년|지난해|지난달|이번달|오늘|어제|내일|분기|상반기|하반기"),
    ("where",r"어디|어느\s*(?:지역|나라|장소|국가)|장소는","장소",r"[가-힣]{2,}(?:시|군|구|도|국)에서|[가-힣]{2,}(?:지역|공항|항구|센터|현장)|장소|지역|국가|도시|서울|한국|미국"),
    ("why",r"왜|이유|원인|배경|까닭","이유·배경",r"때문|원인|이유|배경|영향으로|덕분|위하여|하기 위해|하려고|따라서|결과로"),
    ("how",r"어떻게|방법|방식|경위|절차","방법·경위",r"방법|방식|절차|통해|활용|사용|실시|적용|단계|진행|방안"),
    ("amount",r"얼마|몇\s*(?:명|건|개|원|퍼센트|%|배)?|수치|금액|가격|비율|액수|규모|수량|비용","수치",r"[0-9]+(?:[.,][0-9]+)*\s*(?:%|퍼센트|퍼센트포인트|원|달러|유로|엔|위안|조|억|만|천|명|건|개|배|톤|킬로|kg|km|MW|GW|GB|TB|도|℃|시간|분|초|대|가구|세대|곳|㎡|m²)"),
    ("effect",r"영향|결과는|어떤\s*변화|파급|효과|부작용","영향·결과",r"영향|때문|따라서|결과|늘|줄|증가|감소|개선|악화|변화|효과|기여|초래"),
    ("outlook",r"전망|향후|앞으로|예상|가능성|될까|될지|추론|예측","전망·조건",r"전망|예상|가능성|예정|계획|추정|조건|경우|보인|것으로|될 수|수 있다"),
    ("verify",r"사실이야|사실인가|맞아|맞나|진짜|사실인지|확인됐|정말","사실 확인",None),
    ("what",r"무엇|뭐|어떤\s*내용|핵심은|내용은|결론|판단|관계|의미|해석","핵심 내용",None),
)

def question_profile(prompt):
    q=prompt_without_refs(prompt)
    for kind,pattern,label,cue in QUESTION_KINDS:
        if re.search(pattern,q,re.I):
            return kind,label,cue
    if re.search(r"[?？]\s*$",q):
        return "short","핵심 내용",None
    return "", "", None



# 입력 계층: 논리식과 자연어 질문을 서로 다른 구조로 유지한다.
def split_formula_question(text, allow_single=False):
    raw=normalize_expr(text)
    if not raw: return None
    pos=0
    while pos<len(raw):
        m=TOKEN.match(raw,pos)
        if not m: break
        pos=m.end()
    if not pos: return None
    prefix=raw[:pos].strip()
    tail=raw[pos:]
    if tail:
        # 숫자에 임의 문자열이 붙은 경우나 잘못된 연산을 질문으로 오인하지 않는다.
        if not re.match(r"[\s:：?？]",tail): return None
        tail=tail.lstrip(" \t\n:：").strip()
        if not re.search(r"[가-힣A-Za-z]",tail): return None
        if not (re.search(r"[가-힣]",tail) or re.search(r"[?？]$",tail)): return None
    try: _,canonical,ids=parse_expr(prefix)
    except UserError: return None
    if not allow_single and len(ids)<2: return None
    return canonical,tail


def prepare_logic_request(expr,prompt,selected):
    expr=normalize_expr(expr)
    prompt=clean_text(prompt,MAX_PROMPT_CHARS)
    interpretation="직접 지정"
    mixed=split_formula_question(expr,True) if expr else None
    tail=""
    if mixed:
        expr,tail=mixed
    from_question=split_formula_question(prompt)
    if from_question:
        other,prompt=from_question
        if expr and parse_expr(expr)[1]!=other:
            raise UserError("논리식 창과 자연어 요청의 논리식이 서로 다릅니다. 하나로 통일해 주세요.")
        expr=other
        interpretation="논리식과 자연어 요청 분리"
    if tail:
        prompt=clean_text(tail+("\n"+prompt if prompt and prompt!=tail else ""),MAX_PROMPT_CHARS)
        interpretation="논리식과 자연어 요청 분리"
    chosen=list(dict.fromkeys(canonical_id(k) for k in selected))
    if not expr:
        expr,interpretation=parse_natural(prompt,chosen)
    _,canonical,operands=parse_expr(expr)
    scope=set(operands)
    refs={key for key,_,_ in prompt_refs(normalize_expr(prompt))}
    if chosen and set(chosen)!=scope:
        raise UserError("체크한 문서 번호와 입력한 논리식/자연어 요청의 문서 번호가 다릅니다. 같은 문서 번호로 맞추거나 체크를 해제해 주세요.")
    if refs and refs!=scope:
        raise UserError("논리식과 자연어 요청의 문서 번호가 다릅니다. 자연어 요청에는 질문만 입력하거나 동일한 문서 번호를 지정하세요.")
    return canonical,prompt,interpretation


def parse_natural(prompt, selected=()):
    prompt=normalize_expr(prompt)
    if not prompt: raise UserError("자연어 요청 또는 논리식을 입력하세요.")
    refs=prompt_refs(prompt)
    ids=list(dict.fromkeys(kid for kid,_,_ in refs))
    if not ids:
        ids=list(dict.fromkeys(canonical_id(k) for k in selected))
    if not ids:
        raise UserError("분석할 문서를 먼저 선택하거나 자연어 요청에 1번 같은 번호를 명시하세요. 최근 문서를 임의로 고르지 않습니다.")
    if len(ids)>MAX_OPERANDS:
        raise UserError("한 번에 최대 3개 문서/결과를 선택하세요.")
    qkind,qlabel,_=question_profile(prompt)
    if len(ids)==1:
        if not qkind and not re.search(r"요약|정리|설명|알려|핵심|내용|분석|읽어|추론|판단|결론|관계|해석",prompt):
            raise UserError("요약·정리·설명 등 요청 내용을 입력하세요.")
        if re.search(r"공통|차이|비교|제외",prompt):
            raise UserError("비교·공통점·제외 분석에는 문서 또는 결과를 두 개 이상 선택하세요.")
        return ids[0],f"단문 질문: {qlabel}" if qkind else "선택 문서 요약"
    if re.search(r"제외|빼고|차집합|\bNOT\b",prompt,re.I):
        if len(ids)!=2:
            raise UserError("제외는 두 문서를 사용하세요. 예: 1 NOT 2")
        # 한국어 앞 문서를 제외할지 순서 해석: 명시적으로 각 번호 바로 뒤 제외 조건.
        excluded=[]
        for kid,_,end in refs:
            if re.match(r"\s*(?:번\s*)?(?:은|는|을|를|의\s*내용을)\s*(?:제외|빼고)",prompt[end:]):
                excluded.append(kid)
        if len(set(excluded))==1 and excluded[0] in ids:
            other=next(k for k in ids if k!=excluded[0])
            return f"{other} NOT {excluded[0]}","명시된 제외 대상의 어휘 제거"
        raise UserError("제외 대상이 모호합니다. '1번에서 2번을 제외' 또는 직접 A NOT B 형식으로 입력하세요.")
    if re.search(r"포함\s*여부|동일\s*여부|일치\s*여부|\bEAND\b|\bXNOR\b",prompt,re.I):
        return " EAND ".join(ids),"포함 여부 일치 비교 (EAND/XNOR)"
    common=bool(re.search(r"공통|교집합|겹치|\bAND\b",prompt,re.I))
    diff=bool(re.search(r"차이|고유|서로\s*다른|배타|\bEOR\b|\bXOR\b",prompt,re.I))
    union=bool(re.search(r"통합|합쳐|모두|전체|함께|합집합|종합|\bOR\b",prompt,re.I))
    if common and diff or "비교" in prompt and not (common or diff):
        return " OR ".join(ids),"공통점·차이점 비교 (재사용 결과는 합집합)"
    if union and (common or diff):
        raise UserError("통합과 별도 비교 조건이 함께 요청되었습니다. 공통점과 차이점 비교 또는 통합 요약 중 하나를 선택하세요.")
    if diff:
        op,label="EOR","고유 어휘 비교"
    elif common: op,label="AND","공통 어휘"
    elif union or qkind or re.search(r"요약|정리|설명|알려|분석|추론|판단|결론|관계|해석",prompt): op,label="OR",f"단문 질문: {qlabel}" if qkind else "선택 문서 통합"
    else: raise UserError("명령 의도가 불명확합니다. 공통점, 차이점, 통합 요약 또는 제외를 명시하세요.")
    return f" {op} ".join(ids),label


# v1.7.9: 자연어 우선 분석 계획. 기존 expr/prompt API는 호환성을 유지한다.
ASSIST_OPERATORS=frozenset({"AUTO","AND","OR","EOR","EAND","NOT"})
_FORMULA_START=re.compile(r"^\s*(?:\(+\s*(?:\(|NOT\b|(?:[KR]\s*-?\s*)?\d)|NOT\b|(?:[KR]\s*-?\s*)?\d{1,9}\s*(?:AND|OR|EAND|EOR|NOT|XOR|XNOR)\b)",re.I)
_BAD_FORMULA_TAIL=re.compile(r"^(?:AND|OR|EAND|EOR|NOT|XOR|XNOR)\b|^[()+*/=]",re.I)


def split_unified_request(text):
    raw=normalize_expr(text)
    if not raw: return None
    try:
        _,expr,_=parse_expr(raw)
        return expr,""
    except UserError:
        pass
    if not _FORMULA_START.match(raw):
        # Single marked R or K ID can be followed by a question. Bare
        # leading numbers in prose can be dates, quantities etc.
        return split_formula_question(raw,True) if ID_IN_PROMPT.match(raw) else None
    for m in reversed(list(re.finditer(r"[\s:：]+",raw[:301]))):
        prefix=raw[:m.start()].strip()
        tail=raw[m.end():].strip()
        if not prefix or not tail or _BAD_FORMULA_TAIL.match(tail): continue
        if not re.search(r"[가-힣A-Za-z]",tail): continue
        if re.match(r"^\d+\s+(?:\d+|AND\b|OR\b|NOT\b)",tail,re.I): continue
        try:
            _,expr,ids=parse_expr(prefix)
        except UserError:
            continue
        if len(ids)<2: continue
        return expr,tail
    # An incomplete/invalid expression is never silently replaced by an OR.
    parse_expr(raw)
    return None


def _natural_operator_intent(prompt):
    q=prompt_without_refs(prompt)
    if re.search(r"제외|빼고|차집합|\bNOT\b",q,re.I): return "NOT","명시적 제외"
    if re.search(r"포함\s*여부|동일\s*여부|일치\s*여부|\bEAND\b|\bXNOR\b",q,re.I): return "EAND","포함 여부 일치 비교"
    common=bool(re.search(r"공통|교집합|겹치|\bAND\b",q,re.I))
    different=bool(re.search(r"차이|고유|서로\s*다른|배타|\bEOR\b|\bXOR\b",q,re.I))
    if common and different or "비교" in q and not (common or different):
        return "OR","공통점·차이점 비교"
    if different: return "EOR","차이점 비교"
    if common: return "AND","공통점 비교"
    if re.search(r"통합|합쳐|모두|전체|함께|합집합|종합|\bOR\b",q,re.I): return "OR","통합 분석"
    return "","질문 중심 분석"


def plan_unified_request(request_text,selected=(),assist="AUTO"):
    raw=clean_text(request_text,MAX_PROMPT_CHARS)
    chosen=list(dict.fromkeys(canonical_id(x) for x in selected))
    assist=assist.strip().upper()
    if assist not in ASSIST_OPERATORS:
        raise UserError("지원하지 않는 보조 논리연산자입니다.")
    explicit=split_unified_request(raw)
    if explicit:
        expr,prompt=explicit
        tree,expr,ids=parse_expr(expr)
        if chosen and set(chosen)!=set(ids):
            raise UserError("선택한 웹 문서와 입력한 논리식의 번호가 다릅니다. 체크 또는 입력 내용을 맞춰 주세요.")
        sources={key for key,_,_ in prompt_refs(normalize_expr(prompt))}
        if sources and sources!=set(ids):
            raise UserError("논리식과 질문에서 지정한 웹 문서 번호가 다릅니다.")
        op=tree[0] if not isinstance(tree,str) else ""
        intended,label=_natural_operator_intent(prompt)
        notices=[]
        if assist!="AUTO" and op!=assist:
            notices.append(f"직접 작성한 논리식 {expr}을 유지하며 별도 보조 연산자 {assist}는 적용하지 않았습니다.")
        if intended and intended!=op:
            notices.append("자연어 질문과 직접 작성한 논리식의 조건이 다릅니다. 직접 지정한 논리식은 보존하며 질문 답변은 그 조건에 맞는 근거에서만 작성합니다. 전체 비교가 필요하면 논리식을 수정하세요.")
        return dict(expr=expr,prompt=prompt,selected=ids,interpretation="자연어 질문 + 직접 지정 논리식" if prompt else "직접 지정 논리식",notices=notices,assist=assist)
    refs=list(dict.fromkeys(key for key,_,_ in prompt_refs(normalize_expr(raw))))
    if chosen and refs and set(chosen)!=set(refs):
        raise UserError("체크된 문서와 질문에 명시한 문서 번호가 다릅니다. 질문에 지정한 문서 번호로 체크를 맞추거나 질문만 입력하세요.")
    ids=refs or chosen
    if not ids: raise UserError("통합검색에서 웹 문서를 먼저 체크하거나 질문에 문서 번호를 명시하세요.")
    if len(ids)>MAX_OPERANDS: raise UserError("한 번에 최대 3개 문서/결과를 선택하세요.")
    natural,label=_natural_operator_intent(raw)
    notices=[]
    if len(ids)==1:
        if natural in ("AND","EOR","EAND","NOT") or "비교" in raw:
            raise UserError("비교나 제외를 하려면 문서를 두 개 이상 선택하세요.")
        if assist!="AUTO":
            notices.append("문서가 하나이므로 보조 논리연산자 없이 질문을 분석합니다.")
        return dict(expr=ids[0],prompt=raw,selected=ids,interpretation="자연어 중심 단일 문서 분석",notices=notices,assist=assist)
    if natural=="NOT":
        # Only an explicit, directionally unambiguous exclusion is accepted.
        expr,_=parse_natural(raw,ids)
        if assist not in ("AUTO","NOT"):
            notices.append(f"질문의 제외 조건을 우선하여 보조 {assist} 대신 NOT을 적용했습니다.")
    else:
        if assist=="NOT" and natural and natural!="NOT":
            raise UserError("자연어 요청과 보조 NOT 제외 조건이 충돌합니다. 제외를 유지할지, 자동 분석으로 바꿀지 선택하세요.")
        op=natural or (assist if assist!="AUTO" else "OR")
        if op=="NOT" and len(ids)!=2: raise UserError("보조 NOT은 두 자료만 선택하세요. 첫 번째에서 두 번째를 제외합니다.")
        expr=f" {op} ".join(ids)
        if natural and assist not in ("AUTO",natural):
            notices.append(f"자연어의 {label} 의도를 우선하여 보조 {assist} 대신 {natural}을 적용했습니다.")
    interpretation=f"자연어 중심 · {label}"
    if not natural and assist!="AUTO": interpretation+=f" · 보조 {assist}"
    if not raw: interpretation="선택 문서 요약"+(f" · 보조 {assist}" if assist!="AUTO" else " · 자동 OR")
    return dict(expr=expr,prompt=raw,selected=ids,interpretation=interpretation,notices=notices,assist=assist)


def evaluate_unified_request(request_text,selected=(),assist="AUTO",detail="normal"):
    plan=plan_unified_request(request_text,selected,assist)
    result=evaluate_logic_nlp(plan["expr"],plan["prompt"],plan["selected"],detail,
                              request_interpretation=plan["interpretation"],planning_notices=plan["notices"])
    result["analysis_plan"]={"mode":"natural_first","assist":plan["assist"],
                             "expr":plan["expr"],"notices":plan["notices"]}
    return result


@dataclass(frozen=True)
class Evidence:
    doc: Document
    text: str
    terms: frozenset


@dataclass
class AnalysisValue:
    # 어휘마다 긍정 근거 문서 집합을 보존하여 NOT 제외 문서 등이 근거로 돌아오지 않음.
    terms: dict[str, set[str]]
    docs: dict[str,Document]
    evidence: list[Evidence]
    warnings: list[str]


def make_value(doc,warning=""):
    body=doc.body
    # 자체 생성 --demo 안내 제목은 실제 기사 문장이 아님. 원문 보기에는 보존하고
    # 분석 입력에서만 정확히 일치하는 메타데이터 첫 줄을 제외합니다.
    if doc.kind=="local_repo" and doc.url.startswith("local://sources/KOOGLE_DEMO_"):
        body=re.sub(r"^\[가상 시험용 문서 [AB] — 실제 뉴스가 아닙니다\]\s*\n","",body,count=1)
    ev=[Evidence(doc,s,frozenset(tokenize(s))) for s in split_sentences(body)]
    terms=set().union(*(e.terms for e in ev)) if ev else set()  # 분석 가능한 문장에 있는 어휘만 사용
    return AnalysisValue({t:{doc.id} for t in terms},{doc.id:doc},ev,[warning] if warning else [])


def combine(op,a,b,universe=None):
    ak,bk=set(a.terms),set(b.terms)
    if op=="AND": keys=ak&bk
    elif op=="OR": keys=ak|bk
    elif op=="EOR": keys=ak^bk
    elif op=="EAND":
        if universe is None: raise ValueError("EAND needs an explicit universe")
        keys=set(universe.terms)-(ak^bk)
    elif op=="NOT": keys=ak-bk
    else: raise ValueError("unsupported operator")
    terms={}
    for key in keys:
        pos=set(a.terms.get(key,set())) | (set(b.terms.get(key,set())) if op!="NOT" else set())
        if op=="EAND" and not pos:
            # 양쪽에 없지만 활성 전체집합의 다른 피연산자에 있는 어휘.
            pos=set(universe.terms[key])
        terms[key]=pos
    ev=list(dict.fromkeys(a.evidence + (b.evidence if op!="NOT" else [])))
    docs={**a.docs,**b.docs}
    warnings=list(dict.fromkeys(a.warnings+b.warnings))
    if op=="EAND":
        ev=list(dict.fromkeys(ev+universe.evidence));docs.update(universe.docs)
        warnings=list(dict.fromkeys(warnings+universe.warnings))
    return AnalysisValue(terms,docs,ev,warnings)


def negate(a,universe):
    keys=set(universe.terms)-set(a.terms)
    return AnalysisValue({t:set(universe.terms[t]) for t in keys},dict(universe.docs),
                         list(universe.evidence),list(universe.warnings))


def expression_label(node):
    if isinstance(node,str): return node
    if node[0]=="UNOT": return "NOT "+expression_label(node[1])
    return "("+expression_label(node[1])+" "+node[0]+" "+expression_label(node[2])+")"


def evidence_signals(sentence):
    """v22 논리 신호 참고: 확정 사실이 아니라 원문 표현의 성격을 표시."""
    patterns={
        "부정·제한":r"않|없다|없었|없습니다|아니|금지|부인|반대|\bnot\b|\bnever\b|\bno\b",
        "조건부":r"경우|조건|한다면|된다면|하면|\bif\b|\bunless\b",
        "계획·전망":r"예정|계획|전망|가능성|예상|추진|\b(?:plan|plans|planned|may|could|will)\b",
        "발언·보도":r"밝혔|말했|발언|보도|주장|따르면|\bsaid\b|according to|reported"
    }
    flags=[name for name,pattern in patterns.items() if re.search(pattern,sentence,re.I)]
    numbers=re.findall(r"\d+(?:[.,]\d+)*\s*(?:%|퍼센트|원|달러|년|월|일|억|만|명|건|배)?",sentence)
    return flags,[n.strip() for n in numbers[:8]]


def operation_explanation(op,left,right,out,universe):
    common=set(left.terms)&set(right.terms) if right is not None else set()
    if op=="AND":
        desc=f"양쪽에 등장한 공통 어휘 {len(common)}개만 남겼습니다."
    elif op=="OR":
        desc=f"어느 한쪽 이상에 등장하는 어휘를 합쳤습니다. 중복 {len(common)}개는 한 번만 계산했습니다."
    elif op=="EOR":
        desc=f"왼쪽에만 있는 어휘 {len(set(left.terms)-set(right.terms))}개, 오른쪽에만 있는 어휘 {len(set(right.terms)-set(left.terms))}개를 남겼습니다."
    elif op=="EAND":
        absent=set(universe.terms)-(set(left.terms)|set(right.terms))
        desc=f"전체집합 기준으로 양쪽 모두에 있는 {len(common)}개와 양쪽 모두에 없는 {len(absent)}개를 합쳤습니다."
    elif op=="NOT":
        desc=f"왼쪽에서 오른쪽에도 등장하는 어휘 {len(common)}개를 제외했습니다."
    else:
        desc=f"활성 전체집합 {len(universe.terms)}개에서 지정 피연산자의 어휘를 제외했습니다."
    return desc


def compare_operands(values,frequency):
    if len(values)<2: return None
    sets={key:set(v.terms) for key,v in values.items()}
    common=set.intersection(*sets.values())
    def terms_rank(terms):
        return sorted(terms,key=lambda t:(-frequency[t],-len(t),t))[:12]
    unique=[]
    for key,terms in sets.items():
        other=set().union(*(ts for k,ts in sets.items() if k!=key))
        distinct=terms-other
        unique.append(dict(id=key,keywords=terms_rank(distinct),count=len(distinct)))
    return dict(common=terms_rank(common),common_count=len(common),exclusive=unique)


def pair_evidence(refs):
    """공통 내용 또는 상반된 표현의 후보를 근거 문장 두 개로 제시.
    의미 일치/사실 판단을 하지 않으며 같은 자료는 비교하지 않습니다."""
    opposites=[("증가","감소"),("상승","하락"),("확대","축소"),("개선","악화"),
               ("승인","거부"),("허용","금지"),("체결","결렬"),("찬성","반대"),
               ("increase","decrease"),("rise","fall"),("approve","reject")]
    pairs=[]
    for i,a in enumerate(refs):
        for b in refs[i+1:]:
            if a["id"]==b["id"]: continue
            sa,sb=set(tokenize(a["sentence"])),set(tokenize(b["sentence"]))
            overlap=sa&sb
            shared=sorted(overlap,key=lambda t:(-len(t),t))
            if len(overlap)<2 or len(overlap)/max(1,len(sa|sb))<.23: continue
            aa,bb=a["sentence"].casefold(),b["sentence"].casefold()
            direction=[f"{x} / {y}" for x,y in opposites if (x in aa and y in bb) or (y in aa and x in bb)]
            reasons=[]
            if direction: reasons.append("상반된 방향 표현: "+", ".join(direction[:3]))
            if a["numbers"] and b["numbers"] and set(a["numbers"])!=set(b["numbers"]):
                reasons.append("수치·시점 표현이 다름")
            if ("부정·제한" in a["signals"]) != ("부정·제한" in b["signals"]):
                reasons.append("부정·제한 표현이 한쪽에만 있음")
            if ("계획·전망" in a["signals"]) != ("계획·전망" in b["signals"]):
                reasons.append("계획·전망 표현이 한쪽에만 있음")
            pairs.append(dict(left=a["evidence_id"],right=b["evidence_id"],shared=shared[:5],
                kind="차이 확인 필요" if reasons else "공통 어휘 대조",
                explanation=("두 문장이 "+", ".join(shared[:4])+" 등의 표현을 함께 사용합니다. "+
                             ("; ".join(reasons)+". 동일한 대상을 설명하는지 원문 문맥을 확인해야 합니다." if reasons else
                              "문장의 의미나 주장까지 동일하다고 판단한 것은 아닙니다.")),
                score=len(overlap)+(4 if reasons else 0)))
    pairs.sort(key=lambda x:(-x["score"],x["left"],x["right"]))
    # 각 실제 문장 쌍이 중복 없이 최대 네 개.
    return [{k:v for k,v in x.items() if k!="score"} for x in pairs[:4]]


def synthesize_report(value, tree, keywords, refs, steps, comparison, pairs, focus):
    """연산 결과와 출처에만 근거한 한국어 보고서 구성."""
    paragraphs=[]
    if not refs:
        paragraphs.append("선택한 논리식에 해당하는 근거 문장을 찾지 못했습니다. 공통 주제나 결론을 단정할 수 없습니다.")
    elif isinstance(tree,str):
        paragraphs.append(f"{tree}에서 핵심으로 추출된 표현은 "+", ".join(keywords[:5])+"입니다. 다음 대표 내용은 해당 표현이 들어 있는 원문 문장으로 구성했습니다.")
    else:
        paragraphs.append(steps[-1]["description"] + (" 주요 표현은 "+", ".join(keywords[:5])+"입니다." if keywords else ""))
        if tree[0] in ("AND","EAND"):
            paragraphs.append("공통으로 나타난 표현이 서로 같은 의견을 뜻하지는 않습니다. 자료별 주장과 수치, 조건을 구분해 비교했습니다.")
        elif tree[0]=="EOR":
            paragraphs.append("자료별 고유 표현을 중심으로 차이를 정리했습니다. 표현이 다르다는 사실만으로 내용이 서로 충돌한다고 판단하지 않습니다.")
        elif tree[0] in ("NOT","UNOT"):
            paragraphs.append("제외된 어휘는 결과 집합에 넣지 않았습니다. 아래 인용은 남은 어휘가 들어 있는 원문 전체 문장이므로 제외 표현이 인용문 안에 함께 나타날 수 있습니다.")
    if refs and focus:
        hit=[t for t in keywords if t in focus]
        if hit: paragraphs.append("요청에서 강조한 "+", ".join(hit[:5])+" 관련 근거를 우선 정리했습니다.")
        else: paragraphs.append("요청의 초점 표현이 결과 어휘에서 직접 확인되지 않아 논리식에 일치하는 내용만 정리했습니다.")
    by_doc=[]
    for d in value.docs.values():
        rows=[r for r in refs if r["id"]==d.id]
        if not rows:
            by_doc.append(dict(id=d.id,title=d.title,quality=d.quality,role="결과 근거 없음",
                               text="이 자료에서 최종 연산 조건에 해당하는 대표 근거 문장을 선택하지 못했습니다.",references=[]))
            continue
        first=rows[0]
        sentence=first["sentence"]
        # 원문을 변경해 문장의 의미를 왜곡하지 않도록 출처 귀속 서술.
        text=f"‘{d.title}’에서는 “{sentence}”라는 내용을 제시합니다. [{first['evidence_id']}]"
        if len(rows)>1:
            second=rows[1]
            text+=f" 이어서 참고할 내용은 “{second['sentence']}”입니다. [{second['evidence_id']}]"
        flags=list(dict.fromkeys(flag for r in rows for flag in r["signals"]))
        if flags:
            text+=" "+", ".join(flags)+" 표현이 포함되어 있어 확정된 사실과 구분해 읽어야 합니다."
        if d.quality!="full": text+=" 검색 발췌에 근거한 내용이므로 전문의 맥락을 확인해야 합니다."
        by_doc.append(dict(id=d.id,title=d.title,quality=d.quality,role="근거 포함",text=text,
                           references=[r["evidence_id"] for r in rows[:2]]))
    # 핵심 요약과 자료별 서술을 나누어 반복을 줄임. 원문 문장 자체가 요약의 중심.
    highlights=[]
    for r in refs:
        if r["id"] not in {x["id"] for x in highlights}:
            highlights.append(dict(id=r["id"],evidence_id=r["evidence_id"],text=r["sentence"],signals=r["signals"]))
        if len(highlights)>=5: break
    takeaway=[]
    if pairs:
        diff=next((x for x in pairs if x["kind"]=="차이 확인 필요"),None)
        if diff:
            takeaway.append(f"두 근거 [{diff['left']}]·[{diff['right']}]는 {', '.join(diff['shared'][:3])} 등의 어휘를 공유하지만 표현 차이가 확인됩니다. 관련 수치·조건을 원문에서 확인해야 합니다.")
    if comparison and refs:
        if comparison["common_count"]>0:
            takeaway.append("피연산자 모두에 나타난 표현: "+", ".join(comparison["common"][:5])+".")
        else:
            takeaway.append("모든 피연산자에 공통으로 나타나는 어휘는 확인되지 않았습니다.")
    if refs and not takeaway:
        takeaway.append("제시한 근거 문장을 바탕으로 내용을 확인할 수 있습니다. 원문에서 진술의 조건이나 시점을 추가 확인하세요.")
    return dict(paragraphs=paragraphs,highlights=highlights,documents=by_doc,takeaways=takeaway)

def _reading_sentence(sentence):
    """보수적 평서형 전환: 주어, 수치, 부정, 예정/추정 의미는 변경하지 않는다."""
    text=re.sub(r"\s+"," ",sentence).strip()
    endings={"했습니다":"했다","하였습니다":"하였다","됐습니다":"됐다","되었습니다":"되었다",
             "합니다":"한다","입니다":"이다","있습니다":"있다","없습니다":"없다",
             "않습니다":"않는다","밝혔습니다":"밝혔다","말했습니다":"말했다",
             "예정입니다":"예정이다","계획입니다":"계획이다","됩니다":"된다"}
    for old,new in sorted(endings.items(),key=lambda p:-len(p[0])):
        if text.endswith(old+"."):
            text=text[:-len(old)-1]+new+"."
            break
        if text.endswith(old):
            text=text[:-len(old)]+new+"."
            break
    if text and text[-1] not in (".","!","?","。","！","？","…",chr(34),chr(39),"”","’"):
        text+="."
    return text


def _join_reading_sentences(sentences):
    """제목형 단문은 사실을 단정하지 않고 언급된 주제로 자연스럽게 연결."""
    result=[];fragments=[]
    fragment_end=re.compile(r"(?:증가|감소|확대|축소|지원|연구|투자|생산|계획|추진|강화|개선|악화|협의|논의|검토|예상|전망|발표|운영|확보|도입|구축|시행|진행|완료|중단|공개|개발|성장|하락|상승)$")
    def flush():
        if fragments:
            result.append(", ".join(fragments)+" 등이 언급된다.")
            fragments.clear()
    for sentence in sentences:
        stem=sentence.rstrip(".")
        if len(stem)<=65 and fragment_end.search(stem) and not re.search(r"[!?…]",sentence):
            fragments.append(stem)
        else:
            flush();result.append(sentence)
    flush()
    return " ".join(result)


def compose_reading_report(value,tree,evidence,keywords,pairs,comparison,focus,detail,question,interpretation=""):
    """설명과 요약 합계의 실제 유니코드 문자 수를 제어.
    본문은 질문에 맞는 원문 문장을 중복 없이 골라 출처별로 자연스럽게 연결한다.
    문장 중간 절단이나 임의로 만들어낸 내용으로 분량을 채우지 않는다.
    """
    budget=READING_LIMITS[detail]
    qkind,qlabel,cue=question
    def result(paragraphs,summary,ids,short):
        body_count=len("\n\n".join(paragraphs))
        return dict(paragraphs=paragraphs,summary=summary,char_count=body_count,
                    summary_char_count=len(summary),total_char_count=body_count+len(summary)+2,
                    max_chars=budget,short=short,source_ids=ids,question=qlabel)
    if not evidence:
        return result(["선택한 논리식에 맞는 내용을 찾지 못했습니다. 현재 자료만으로 질문에 답하거나 결론을 정리하기 어렵습니다.…"],
                      "조건에 맞는 문장이 없어 결과를 확정할 수 없습니다.",[],True)
    def topic_words(words,limit=5):
        return [w for w in words if 0<len(w)<=36][:limit]
    top=", ".join(topic_words(keywords,4))
    if isinstance(tree,str):
        opening=f"선택한 자료는 {top} 등의 내용을 다룬다." if top else "선택한 자료의 내용을 정리했다."
    else:
        lead={"AND":"여러 자료에 공통으로 등장하는 표현을 중심으로 살펴보면",
              "OR":"자료들을 종합해 살펴보면",
              "EOR":"자료별로 서로 다른 표현을 중심으로 보면",
              "EAND":"전체 문서의 어휘 포함 여부가 일치하는 표현을 비교하면",
              "NOT":"지정한 제외 조건을 반영하면","UNOT":"선택 범위에서 제외 조건을 반영하면"}[tree[0]]
        opening=lead+(f", 주요 내용은 {top} 등으로 모인다." if top else ", 일치하는 표현을 중심으로 내용을 정리할 수 있다.")
    matched_cues=[row for row in evidence if cue and re.search(cue,row[1].text,re.I)]
    if qkind=="verify":
        opening="자료들에 실린 주장과 표현을 정리한다. 해당 내용의 사실 여부는 이 분석만으로 검증할 수 없다."
    elif cue:
        if matched_cues: opening=f"질문에서 요구한 {qlabel} 관련 표현이 포함된 내용을 우선 살펴본다."
        else: opening=f"현재 자료에서는 질문에 해당하는 {qlabel} 표현을 뚜렷하게 확인하지 못했다. 확인 가능한 관련 내용만 정리한다."
    if focus and not (set(value.terms)&focus) and qkind in ("short","what"):
        opening="질문에서 강조한 표현을 직접 확인하지 못했다. 선택한 자료에서 확인되는 내용은 다음과 같다."
    # 질문 우선, 출처 균형 및 연산에 남은 근거만 이용.
    grouped={}
    for row in evidence:
        grouped.setdefault(row[1].doc.id,[]).append(row)
    for key,rows in grouped.items():
        if cue: grouped[key]=sorted(rows,key=lambda r:(not bool(re.search(cue,r[1].text,re.I)),-r[0]))
    caution=next((p for p in pairs if p["kind"]=="차이 확인 필요"),None)
    op="" if isinstance(tree,str) else tree[0]
    compare_all="공통점·차이점 비교" in interpretation
    summary_parts=[]
    if qkind=="verify":
        summary_parts.append("원문에서 확인되는 것은 자료의 진술이며, 그 진술이 실제 사실인지는 별도의 검증이 필요하다.")
    elif cue and not matched_cues:
        summary_parts.append(f"{qlabel}에 대한 명확한 답은 자료에서 확인하지 못했다.")
    elif cue and matched_cues:
        first=_reading_sentence(matched_cues[0][1].text)
        if len(first)<=200: summary_parts.append(f"{matched_cues[0][1].doc.id}번 자료의 관련 표현은 다음과 같다. {first}")
    if comparison and (op=="AND" or compare_all):
        common=topic_words([t for t in comparison["common"] if t in value.terms])
        summary_parts.append("자료에 공통으로 나타난 주제는 "+", ".join(common)+" 등이다." if common else "현재 연산 결과에서 공통 표현을 확인하지 못했다.")
    if comparison and (op=="EOR" or compare_all):
        for item in comparison["exclusive"]:
            terms=topic_words([t for t in item["keywords"] if t in value.terms],4)
            if terms:
                name=item["id"]+"번 자료" if item["id"].isdigit() else item["id"]+" 결과"
                summary_parts.append(f"{name}의 고유 표현으로는 "+", ".join(terms)+" 등이 나타난다.")
    if caution:
        summary_parts.append("일부 문장에서는 서로 다른 방향이나 수치·조건 표현이 함께 확인되어, 동일한 대상과 시점을 비교한 것인지 구분할 필요가 있다.")
    if not summary_parts:
        words=topic_words(keywords)
        summary_parts.append("핵심 내용은 "+", ".join(words)+" 등과 관련된다. 선택한 논리연산에 맞게 확인 가능한 내용을 정리했다." if words else "선택 자료에서 확인 가능한 내용만 정리했다.")
    if op in ("AND","EAND","EOR") or compare_all:
        summary_parts.append("표현의 공통점이나 차이가 곧 의견의 일치 또는 충돌을 뜻하지는 않는다.")
    # 최대 세 자료의 대표 내용을 짧게 덧붙인다. 동일 내용 및 질문 대표 문장 중복은 제외.
    if detail!="brief":
        used_summary=set()
        for key,rows in list(grouped.items())[:3]:
            for _,ev,_ in rows:
                sent=_reading_sentence(ev.text)
                if not (15<=len(sent)<=180) or sent in used_summary or any(sent in x for x in summary_parts): continue
                used_summary.add(sent);summary_parts.append(f"{key}번 자료에 따르면, "+_join_reading_sentences([sent]))
                break
    # 요약은 완결된 문장 단위로 선택해 상한을 확보하고, 나머지를 실제 서술 분량에 할당.
    summary_budget=min(1050,budget//4)
    kept=[]
    for part in summary_parts:
        if len(" ".join(kept+[part]))<=summary_budget: kept.append(part)
    summary=" ".join(kept) or "선택 자료에서 확인되는 내용을 정리했다."
    body_budget=budget-len(summary)-2
    order={id(ev):i for i,ev in enumerate(value.evidence)}
    selected={key:[] for key in grouped}
    rendered={}
    seen=set()
    offsets={key:0 for key in grouped}
    omitted=False
    def paragraph(key,entries):
        entries=sorted(entries,key=lambda item:order.get(id(item[0]),0))
        doc=entries[0][0].doc
        prefix=(f"{key}번 자료에 따르면, " if doc.quality=="full" else f"{key}번 자료의 검색 발췌를 보면, ")
        return prefix+_join_reading_sentences([text for _,text in entries])+f" [{key}]"
    # 각 원문에서 순환 방식으로 골라 특정 출처 편중을 방지.
    # 후보 추가 시 실제 문장 연결 후 문자 수를 계산한다. 고정 문장 수 제한 없음.
    current=len(opening)
    while current<body_budget-1:
        changed=False
        for key,rows in grouped.items():
            while offsets[key]<len(rows):
                _,ev,_=rows[offsets[key]];offsets[key]+=1
                text=_reading_sentence(ev.text)
                signature=re.sub(r"[\W_]+","",text.casefold())
                if not signature or signature in seen: continue
                trial=selected[key]+[(ev,text)]
                new=paragraph(key,trial)
                previous=rendered.get(key,"")
                delta=len(new)-len(previous)+(2 if not previous else 0)
                if current+delta>body_budget-1:
                    omitted=True;continue
                selected[key]=trial;rendered[key]=new;seen.add(signature);current+=delta;changed=True;break
        if not changed: break
    contributing=list(rendered)
    paragraphs=[opening]+[rendered[key] for key in contributing]
    if not contributing:
        summary="분량 또는 자료 제한으로 온전한 문장을 수록하지 못했다. 원문 출처를 확인할 수 있다."
    short=len("\n\n".join(paragraphs))<500
    if short or omitted: paragraphs[-1]=paragraphs[-1].rstrip()+"…"
    summary_ids=[m[1] for part in kept if (m:=re.match(r"^([0-9]+)번 자료",part)) and m[1] in value.docs]
    return result(paragraphs,summary,list(dict.fromkeys(contributing+summary_ids)),short)



# 주제에 독립적인 질문 분석. 여기서 표기된 추론은 자료의 진술에 대한
# 제한적 비교·정리이며 사실 판정이나 정확한 미래 예측을 뜻하지 않는다.
_QUERY_FILLER = re.compile(
    r"알려\s*(?:줘|주세요|달라)|설명\s*(?:해\s*(?:줘|주세요))?|정리\s*(?:해\s*(?:줘|주세요))?"
    r"|요약\s*(?:해\s*(?:줘|주세요))?|분석\s*(?:해\s*(?:줘|주세요))?|궁금(?:하네|해요|합니다|하다)?"
    r"|어떻게|얼마\s*(?:나)?|어느\s*정도|무엇|뭐|누구|누가|언제|어디|왜|몇"
    r"|될\s*까|될\s*지|일\s*까|인\s*가|일까요|인가요|인지|있을까|있나|되나요|맞나요"
    r"|공통점|차이점|비교해|비교|추론|종합|통합|살펴봐|논리\s*연산|문서\s*번호",
    re.I)
_QUERY_GENERIC=set("금액 액수 수치 숫자 가격 규모 수량 비용 비율 사실 진짜 정말 여부 시기 날짜 시간 장소 사람 주체 담당 방법 방식 경위 이유 원인 배경 결과 전망 예상 향후 미래 가능성 영향 효과 변화 내용 핵심 정도 관련 문제 상황 질문 답변 자료 문서 링크 선택 모두 서로 확인 부탁 어떻게 어떨까 얼마나 무엇 무엇인가 무엇이야 어떤 될까 되는지 할까 할지 해주세요 주세요 될지 궁금하다 일까 이다 있다 없다 번 공통 차이 결론 판단 관계 의미 토대 기반 해석 비교해줘 percent".split())
# 수치 질문에서 복합명사 'X금액', 'X가격' 등의 주제를 복원한다. 특정 분야 이름을 하드코딩하지 않는다.
_MEASURE_SUFFIX=re.compile(r"(?:금액|액수|가격|비율|규모|수량|비용|수치|총액)$")
_QUERY_WORD=re.compile(r"[가-힣A-Za-z][가-힣A-Za-z0-9-]*")
_MEASURE=re.compile(r"(?<![\d,.])(?:[₩$€¥]\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:million|billion|trillion))?|\d+(?:,\d{3})*(?:\.\d+)?\s*(?:(?:조|억|천만|백만|십만|만|천|백|십)\s*(?:\d+(?:,\d{3})*(?:\.\d+)?\s*(?:억|천만|백만|십만|만|천|백|십)?\s*){0,4})?(?:퍼센트포인트|퍼센트|%|원|달러|유로|위안|엔|명|건|개|배|톤|킬로그램|kg|km|MW|GW|GB|TB|도|℃|시간|분|초|대|가구|세대|곳|㎡|m²))",re.I)


def _question_topics(prompt):
    q=prompt_without_refs(prompt)
    q=_QUERY_FILLER.sub(" ",q)
    q=re.sub(r"(?<![가-힣])번(?:의|에서|은|는|을|를|과|와|이|가)?(?=\s|[?？]|$)"," ",q)
    result=[]
    # Preserve Korean compounds even if the optional morphology tokenizer splits them.
    for raw in _QUERY_WORD.findall(q):
        term=_base_word(raw.casefold())
        term=re.sub(r"(?:인가|인지|이야|일까|일지|할까|할지|하나|까요|나요|인가요|는가|은가)$","",term)
        term=_MEASURE_SUFFIX.sub("",term)
        if len(term)<2 or term in _QUERY_GENERIC or term in STOPWORDS or term in {"and","not","or","eor","eand","xor","xnor"}:
            continue
        if term not in result: result.append(term)
    return result[:16]


def _topic_hits(topics,text,terms):
    # Exact tokens or conservative compound inclusion. Spacing is normalized
    # within a Korean word, not across the whole passage.
    normalized=unicodedata.normalize("NFKC",text).casefold()
    raw={_base_word(w.casefold()) for w in _QUERY_WORD.findall(normalized)}
    vocab=raw|set(terms)
    return {t for t in topics if t in vocab or
            any(t in w or (len(w)>=2 and w in t and len(w)>=len(t)*.65)
                for w in vocab if len(w)>=2)}


def _direct_positive_tree(tree,objects):
    if isinstance(tree,str): return isinstance(objects.get(tree),Document)
    return tree[0] in ("AND","OR") and all(_direct_positive_tree(child,objects) for child in tree[1:])


def _question_intent(prompt,question):
    qkind,qlabel,cue=question
    # Keep ordinary common/difference/summary reports intact.
    if not qkind and not (re.search(r"판단|추론|관계|해석|전망|영향|원인|가능|의미",prompt) or _question_topics(prompt)): return False
    if qkind in ("short","what") and not _question_topics(prompt) and re.search(r"공통|차이|비교|요약|정리",prompt):
        return False
    return True


def compose_question_reasoning(value,tree,strict_evidence,objects,values,detail,question,prompt):
    """질문을 중심으로 근거 문장을 선택, 자료별 답변과 제한적인 교차 비교를 작성.
    직접 긍정식의 문맥은 별도로 검색하며, NOT/EOR/EAND/R 재사용은 기존
    연산 근거만 허용한다. 저장된 AnalysisValue/출처별 어휘 provenance는 불변.
    """
    budget=READING_LIMITS[detail]
    kind,label,cue=question
    topics=_question_topics(prompt)
    direct=_direct_positive_tree(tree,objects)
    # 문서별 원래 문장 순서. 다른 문서로 문맥을 연결하지 않는다.
    strict_keys={(r[1].doc.id,r[1].text) for r in strict_evidence}
    allowed=list(value.evidence) if direct else [
        ev for ev in value.evidence if (ev.doc.id,ev.text) in strict_keys]
    by_doc={}
    for ev in allowed: by_doc.setdefault(ev.doc.id,[]).append(ev)
    selected={}
    for key,rows in by_doc.items():
        ranks=[]
        anchor_hits=[_topic_hits(topics,ev.text,ev.terms) for ev in rows]
        for i,ev in enumerate(rows):
            hits=anchor_hits[i]
            numbers=_MEASURE.findall(ev.text)
            cue_hit=bool(cue and re.search(cue,ev.text,re.I))
            if kind=="amount":
                cue_hit=bool(numbers or (cue and re.search(cue,ev.text,re.I)))
            # 숫자·날짜·방법 등 의문사 신호만으로 주제 불일치 문장을 선택하지 않는다.
            # 인접 문장은 같은 자료 안에서 이전 문장이 직접 주제에 닿고 지금
            # 문장이 명시적으로 답의 유형을 포함하는 경우만 참고한다.
            previous=i>0 and bool(anchor_hits[i-1])
            linked=bool(direct and topics and not hits and previous and cue_hit and
                        re.search(r"^(?:이에|이로 인해|이 때문에|이러한|이는|이 경우|이 금액|그 금액|그 결과|그 이유|그 규모|그 수치|해당|구체적으로|즉|금액은|규모는|수치는|비율은|시기는|날짜는|이유는|방법은)",ev.text))
            if topics and not hits and not linked: continue
            if cue and not cue_hit and not hits: continue
            if not topics and cue and not cue_hit: continue
            if not topics and not cue and (ev.doc.id,ev.text) not in strict_keys: continue
            score=8*len(hits)+ (12 if cue_hit else 0)+(4 if linked else 0)
            if (ev.doc.id,ev.text) in strict_keys: score+=1
            if numbers and kind=="amount": score+=3
            ranks.append((score,i,ev,cue_hit,linked,hits))
        ranks.sort(key=lambda r:(-r[0],r[1]))
        if not ranks: continue
        # 질문 답변형 문장이 있으면 우선하고 단순 주제 언급은 배경으로 한정.
        if cue and any(r[3] for r in ranks):
            ranks=[r for r in ranks if r[3]]
        limit={"brief":1,"normal":2,"detailed":3}[detail]
        selected[key]=ranks[:limit]
    topic_label=", ".join(t if len(t)<=48 else t[:47]+"…" for t in topics[:5])
    question_label=label or "관련 내용"
    paragraphs=[]
    if topic_label:
        paragraphs.append(f"질문의 초점은 {topic_label}이다. 관련 자료에서 {question_label}에 대한 근거를 살펴보았다.")
    else:
        paragraphs.append(f"질문의 의도는 {question_label}에 관한 것이다. 이 관점에서 선택 자료를 살펴보았다.")
    if direct and not isinstance(tree,str) and tree[0]=="AND":
        paragraphs.append("AND는 공통 어휘를 계산한다. 아래 질문 답변은 별도로 자료별 관련 문맥을 비교한 것으로, 공통 집합 자체의 결과와는 구분한다." if value.terms else
                          "AND 공통 어휘는 확인되지 않았다. 다만 선택 원문에서 질문에 관련된 진술을 별도로 검토해 참고 가능한 내용을 정리했다.")
    elif not direct:
        paragraphs.append("지정된 논리연산의 남은 근거 범위 안에서만 질문을 검토했다.")
    summaries=[];contributing=[];answer_ids=[];numbers_by_doc={};flags_by_doc={};directions_by_doc={};used_context=False;omitted=False
    summary_budget=min(1050,budget//3)
    body_budget=budget-summary_budget-2
    for key,rows in selected.items():
        doc=rows[0][2].doc
        fragments=[];nums=[];flags=[];directions=set();strong=False
        for _,i,ev,cue_hit,linked,hits in sorted(rows,key=lambda r:r[1]):
            context=[]
            if linked:
                prev_sentence=_reading_sentence(by_doc[key][i-1].text)
                if prev_sentence not in fragments: context.append(prev_sentence)
            context.append(_reading_sentence(ev.text))
            # Do not hide conditions, negation, or attribution in a long sentence.
            sentence=" ".join(context)
            if sentence in fragments: continue
            trial=fragments+[sentence]
            prefix=f"{key}번 자료에 따르면, " if doc.quality=="full" else f"{key}번 자료의 검색 발췌에서는 "
            line=prefix+" ".join(trial)+f" [{key}]"
            if len("\n\n".join(paragraphs+[line]))>body_budget-1:
                omitted=True;continue
            fragments=trial
            strong=strong or bool(cue_hit or not cue)
            nums.extend(_MEASURE.findall(ev.text))
            flags.extend(evidence_signals(ev.text)[0])
            if re.search(r"증가|상승|확대|늘어|늘었|개선|성장",ev.text): directions.add("증가·확대 방향")
            if re.search(r"감소|하락|축소|줄어|줄었|악화|위축",ev.text): directions.add("감소·축소 방향")
            if re.search(r"청구|요구|신청|제안|목표|검토|추정|추산|주장|가능",ev.text): flags.append("요구·추정 표현")
            if (ev.doc.id,ev.text) not in strict_keys or linked:
                used_context=True
        if not fragments: continue
        line=prefix+" ".join(fragments)+f" [{key}]"
        paragraphs.append(line);contributing.append(key)
        if strong: answer_ids.append(key)
        if nums: numbers_by_doc[key]=list(dict.fromkeys(n.strip() for n in nums))[:5]
        if flags: flags_by_doc[key]=list(dict.fromkeys(flags))
        if directions: directions_by_doc[key]=directions
        first=fragments[0]
        # Only use complete original sentences, preserving legal/future/negated status.
        if len(first)<=210:
            summaries.append(f"{key}번 자료: {first}")
        elif nums and kind=="amount":
            summaries.append(f"{key}번 자료에 나온 수치 표현: {', '.join(numbers_by_doc[key])}. 정확한 대상과 조건은 위 문맥을 확인해야 한다.")
        else:
            summaries.append(f"{key}번 자료에 질문 관련 진술이 있으나 문맥을 함께 확인해야 한다.")
    if not contributing:
        paragraphs.append("선택한 자료에서 질문에 직접 관련된 근거를 확인하지 못했다. 현재 자료만으로 답변을 만들어 내거나 결론을 확정할 수 없다.")
        summary="질문에 맞는 근거를 확인하지 못했다. 본문을 확보하거나 관련 자료를 추가해 다시 분석해야 한다."
    else:
        conclusion=[]
        missing=[key for key in value.docs if key not in answer_ids]
        if cue and not answer_ids:
            conclusion.append(f"관련 주제는 언급되지만 요구한 {question_label}에 대한 명확한 답은 확인하지 못했다.")
        elif len(answer_ids)>=2:
            conclusion.append("두 개 이상 자료에 질문과 관련된 진술이 있다. 각각의 주장을 함께 검토할 수 있으나 같은 대상·시점·조건인지 확인하기 전에는 하나의 결론으로 단정할 수 없다.")
        elif len(answer_ids)==1 and len(value.docs)>1:
            conclusion.append(f"직접적인 답을 뒷받침하는 표현은 {answer_ids[0]}번 자료에서만 확인됐다. 나머지 자료로는 독립적인 확인이 어렵다.")
        if kind=="amount" and numbers_by_doc:
            if len(numbers_by_doc)>1:
                number_sets=[{re.sub(r"\s+","",n) for n in ns} for ns in numbers_by_doc.values()]
                same=set.intersection(*number_sets)
                conclusion.append("자료별 수치 표기가 일치하지 않는다. 같은 대상의 수치인지, 요구·예상·실적 등 조건도 같은지 확인해야 한다." if not same else "동일한 형태의 수치 표현이 일부 있으나 의미까지 같다고 확정할 수 없다.")
            conclusion.append("출처의 수치와 대상을 구분했으며 서로 다른 양을 임의로 합산하거나 평균하지 않았다.")
        if kind in ("effect","outlook","what","short") and len(directions_by_doc)>1:
            direction_sets=list(directions_by_doc.values())
            if all(len(ds)==1 for ds in direction_sets):
                if len(set.union(*direction_sets))>1:
                    conclusion.append("자료마다 관찰되거나 전망되는 변화의 방향이 다르게 표현된다. 따라서 질문에 대한 공통 방향을 단정하기 전에 대상과 조건을 비교할 필요가 있다.")
                else:
                    conclusion.append("선택된 문장에 공통 방향의 표현이 있다. 다만 같은 현상이나 확정된 추세를 뜻하는지는 추가 확인이 필요하다.")
        if kind=="why":
            conclusion.append("원문에 제시된 이유·배경을 정리한 것이며 새로운 인과관계를 입증한 것은 아니다.")
        elif kind in ("outlook","effect"):
            conclusion.append("계획, 가능성, 전망은 실제 발생한 결과와 구분한다. 자료 밖의 미래 결과는 확정할 수 없다.")
        elif kind=="verify":
            conclusion.append("자료에 기록된 주장만으로 실제 사실 여부를 검증할 수 없다.")
        if flags_by_doc:
            conclusion.append("조건·부정·계획·발언 또는 요구·추정 표현이 있는 자료는 이를 확정 사실과 구분해야 한다.")
        if missing and direct:
            conclusion.append("직접적인 답을 확인하지 못한 자료: "+", ".join(missing)+".")
        if not conclusion:
            conclusion.append("선택 자료에서 확인 가능한 범위의 답이며 원문 밖의 사실은 추가하지 않았다.")
        kept=[]
        # 답변을 요약의 앞에 두되, 한계 설명을 위한 길이를 확보.
        for part in summaries:
            if len(" ".join(kept+[part]))<=summary_budget-150: kept.append(part)
        for part in conclusion:
            if len(" ".join(kept+[part]))<=summary_budget: kept.append(part)
        summary=" ".join(kept) or "자료의 진술을 질문 중심으로 정리했으며 추가 확인이 필요하다."
    short=len("\n\n".join(paragraphs))<500
    if short or omitted: paragraphs[-1]=paragraphs[-1].rstrip()+"…"
    size=len("\n\n".join(paragraphs))
    return dict(paragraphs=paragraphs,summary=summary,char_count=size,
                summary_char_count=len(summary),total_char_count=size+len(summary)+2,
                max_chars=budget,short=short,source_ids=contributing,question=question_label,
                contextual=used_context,reasoning="question_context")


def evaluate_logic_nlp(expr="",prompt="",selected=(),detail="normal",request_interpretation="",planning_notices=()):
    if detail not in ("brief","normal","detailed"):
        raise UserError("보고서 분량을 선택하세요.")
    expr,prompt,interpretation=prepare_logic_request(expr,prompt,selected)
    if request_interpretation: interpretation=request_interpretation
    tree,canonical,operands=parse_expr(expr)
    objects={key:SESSION.lookup(key) for key in dict.fromkeys(operands)}
    values={}
    docs=[(key,obj) for key,obj in objects.items() if isinstance(obj,Document)]
    if docs:
        with ThreadPoolExecutor(max_workers=len(docs)) as pool:
            for (key,_),(d,warn) in zip(docs,pool.map(collect_document,[obj for _,obj in docs])):
                values[key]=make_value(d,warn)
    for key,obj in objects.items():
        if isinstance(obj,AnalysisValue): values[key]=obj
    iterator=iter(values.values())
    universe=next(iterator)
    for v in iterator: universe=combine("OR",universe,v)
    steps=[]
    def evaluate(node):
        if isinstance(node,str): return values[node]
        op=node[0];left=evaluate(node[1])
        if op=="UNOT":
            right=None;out=negate(left,universe)
        else:
            right=evaluate(node[2]);out=combine(op,left,right,universe)
        steps.append(dict(operation="NOT" if op=="UNOT" else op,
            expression=expression_label(node),count=len(out.terms),
            examples=sorted(out.terms,key=lambda x:(-len(x),x))[:8],
            description=operation_explanation(op,left,right,out,universe)))
        return out
    value=evaluate(tree)
    # 초점어에서는 명령용 어휘와 문서 번호를 제거.
    focus_text=prompt_without_refs(prompt)
    focus_text=re.sub(r"(?:^|\s)번(?:의|에서|은|는|을|를|과|와|이|가)?(?=\s|[?？]|$)"," ",focus_text)
    focus_text=re.sub(r"공통점|차이점|서로\s*다른|공통|차이|비교|합집합|교집합|차집합|통합|제외|빼고|누가|누구|언제|어디|무엇|어떻게|왜|얼마인가|얼마|핵심|요약|정리|설명|알려줘|해줘"," ",focus_text)
    focus=set(tokenize(focus_text)) - {"번은","번과","번의","번를","번에서","이는","은","는","을","를","과","와","및","연산","결과","직접","선택","요청","문서","자료","해줘","요약해줘","알려줘","중심으로","사실","진짜","정말"}
    question=question_profile(prompt)
    cue=question[2]
    frequency=Counter(t for ev in value.evidence for t in ev.terms if ev.doc.id in value.terms.get(t,set()))
    keywords=sorted(value.terms,key=lambda t:(-(3*(t in focus)+len(value.terms[t])+min(frequency[t],8)*.3),-len(t),t))[:24]
    rank={t:1+(len(keywords)-i)/len(keywords) for i,t in enumerate(keywords)} if keywords else {}
    evidence=[]
    for ev in value.evidence:
        matched={t for t in ev.terms if ev.doc.id in value.terms.get(t,set())}
        if not matched: continue
        score=(sum(rank.get(t,.25) for t in matched)+2*len(matched&focus))/max(1,len(ev.terms)**.5)
        if cue and re.search(cue,ev.text,re.I): score+=12
        evidence.append((score,ev,matched))
    evidence.sort(key=lambda x:(-x[0],x[1].doc.id,x[1].text))
    limit={"brief":3,"normal":7,"detailed":20}[detail]
    chosen=[];seen=set();used_docs=set();seen_content=set()
    # 먼저 자료별 대표 문장을 확보. 다음 문장은 내용이 완전히 같은 중복을 줄임.
    for row in evidence:
        _,ev,_=row
        if ev.doc.id not in used_docs and len(chosen)<limit:
            chosen.append(row);used_docs.add(ev.doc.id);seen.add((ev.doc.id,ev.text));seen_content.add(ev.text)
    for row in evidence:
        if len(chosen)>=limit: break
        _,ev,_=row
        if (ev.doc.id,ev.text) not in seen and ev.text not in seen_content:
            chosen.append(row);seen.add((ev.doc.id,ev.text));seen_content.add(ev.text)
    refs=[]
    for i,(_,ev,matched) in enumerate(chosen,1):
        flags,numbers=evidence_signals(ev.text)
        refs.append(dict(evidence_id=f"E{i:02d}",id=ev.doc.id,title=ev.doc.title,url=ev.doc.url,quality=ev.doc.quality,
                         sentence=ev.text,matched=sorted(matched)[:12],signals=flags,numbers=numbers))
    pairs=pair_evidence(refs)
    comparison=compare_operands(values,frequency)
    narrative=synthesize_report(value,tree,keywords,refs,steps,comparison,pairs,focus)
    if prompt and _question_intent(prompt,question):
        reading=compose_question_reasoning(value,tree,evidence,objects,values,detail,question,prompt)
    else:
        reading=compose_reading_report(value,tree,evidence,keywords,pairs,comparison,focus,detail,question,interpretation)
    result_id=SESSION.save_result(value)
    source_items=[dict(id=d.id,title=d.title,url=d.url,quality=d.quality,
                       source="로컬 sources 폴더" if d.url.startswith("local://") else urlsplit(d.url).hostname or "웹 문서",used=d.id in reading["source_ids"]) for d in value.docs.values()]
    snippet_ids=[d.id for d in value.docs.values() if d.quality!="full"]
    warnings=list(dict.fromkeys([*planning_notices,*value.warnings]))
    if snippet_ids:
        warnings.append("본문 미확보(검색 발췌만 사용): "+", ".join(snippet_ids))
    if reading.get("contextual"):
        warnings.append("자연어 질문 답변에는 원래 논리 집합 밖의 직접 선택 원문 문맥도 별도로 사용했습니다. 저장된 논리연산 결과에는 추가하지 않습니다.")
    if len(reading["source_ids"])<len({row[1].doc.id for row in evidence}):
        warnings.append("질문 관련성 또는 보고서 분량 제한으로 일부 참고 자료가 본문에 포함되지 않을 수 있습니다.")
    disclaimer="어휘 집합과 질문 관련 문맥에 기반한 제한적 규칙형 추론입니다. 자료에 없는 결론을 생성하거나 사실·인과관계를 검증하지 않습니다."
    lines=[f"쿠글 논리 분석 보고서 {result_id}",f"실행 논리식: {canonical}",f"요청 해석: {interpretation}",
           "", "■ 자연어 분석", *reading["paragraphs"], "", "■ 요약 정리", reading["summary"],
           "", "■ 출처"]
    lines += [f"[{r['id']}] {r['title']} · {r['source']} ({'본문 사용' if r['used'] else '비교 대상'} / {'본문' if r['quality']=='full' else '검색 발췌'}) — {r['url']}" for r in source_items]
    if warnings: lines+=["","■ 확인할 사항"]+warnings
    lines+=["",disclaimer]
    return dict(expr=canonical,interpretation=interpretation,result_id=result_id,keywords=keywords,
                keyword_count=len(value.terms),universe_count=len(universe.terms),evidence=refs,sources=source_items,
                warnings=warnings,comparison=comparison,steps=steps,narrative=narrative,pairs=pairs,reading=reading,
                disclaimer=disclaimer,detail=detail,engine="Kiwi 형태소 + 어휘 집합" if get_kiwi() else "기본 한국어 어휘 + 집합",
                report="\n".join(lines))


# 웹 화면: 단일 Python 파일에 HTML/CSS/JS 포함. 외부 CDN 불필요.
HTML_PAGE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>KOOGLE WWW v1.7.11</title>
<style>
:root{color-scheme:light;--ink:#172c22;--muted:#53685b;--green:#356b25;--deep:#244e1c;--soft:#eaf3e6;--line:#d7e3d9;--bg:#f2f6f1;--bad:#8b2525}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--bg);font-family:system-ui,"Malgun Gothic",sans-serif;line-height:1.55}button,input,select,textarea{font:inherit;color:inherit}button,a,input,select,textarea{outline-offset:3px}button{cursor:pointer;border:1px solid var(--line);background:white;border-radius:8px;padding:9px 13px;font-weight:650}button:hover{background:var(--soft)}button:disabled{cursor:wait;opacity:.6}.primary{background:var(--green);color:#fff;border-color:var(--green)}.primary:hover{background:var(--deep)}a{color:var(--deep);text-decoration:none}a:hover{text-decoration:underline}header{background:white;border-bottom:1px solid var(--line)}.shell{max-width:1150px;margin:auto;padding:0 22px}.top{display:flex;align-items:center;justify-content:space-between;min-height:68px;gap:14px}.brand{font-size:25px;font-weight:820;letter-spacing:-1.2px;color:var(--deep)}.brand small{font-size:12px;font-weight:650;letter-spacing:0;color:var(--muted);margin-left:10px}.nav{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.light{font-size:12px;color:var(--muted)}main{padding-top:22px;padding-bottom:35px}.panel{background:#fff;border:1px solid var(--line);border-radius:14px;padding:20px;box-shadow:0 3px 10px #193a2010;margin-bottom:14px}.row{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.searchrow{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px}input[type=text],textarea,select{border:1px solid #c9d8cd;border-radius:8px;background:white;padding:10px 12px;min-width:0}input[type=text],textarea{width:100%}textarea{resize:vertical;min-height:76px}select{max-width:100%}.searchrow input{font-size:17px;padding:12px}.filters{margin-top:12px}.grow{flex:1}.status{font-size:13px;padding:10px 0;color:var(--muted);white-space:pre-wrap}.error{color:var(--bad)!important}.providers{display:flex;gap:7px;flex-wrap:wrap}.tag,.kid{display:inline-block;border-radius:6px;padding:3px 7px;font-size:12px;background:var(--soft);color:var(--deep)}.kid{font-family:monospace;font-size:13px;font-weight:700}.tag.bad{background:#f9ebeb;color:var(--bad)}.tag.cache{background:#eef0ee;color:#4d5c50}.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(310px,38%);gap:14px;align-items:start}.side{position:sticky;top:12px}h1,h2,h3,p{margin-top:0}h1{font-size:20px;margin-bottom:12px}h2{font-size:17px;margin-bottom:12px}h3{font-size:15px;margin:15px 0 6px}.item{border-top:1px solid var(--line);padding:16px 0}.item:last-child{padding-bottom:0}.item h3{font-size:17px;line-height:1.4;margin:7px 0;overflow-wrap:anywhere}.item p{margin:6px 0;white-space:pre-wrap;overflow-wrap:anywhere}.url{font-size:12px;color:var(--muted);overflow-wrap:anywhere}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.actions button{padding:5px 9px;font-size:13px}.check{display:inline-flex;gap:6px;align-items:center;font-size:13px;font-weight:650}.selected{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0}.selected button{font-size:12px;padding:4px 7px}.label{font-size:13px;font-weight:650;margin-top:12px;display:block}.operators{margin:8px 0}.operators button{font-family:monospace;font-size:13px;padding:6px 10px}.operators button[aria-pressed=true]{background:var(--deep);color:#fff;border-color:var(--deep)}.controls{margin-top:8px}.pager{display:flex;gap:6px;flex-wrap:wrap;margin-top:16px}.pager button{padding:5px 10px}.pager .active{background:var(--green);color:white}.result{border-top:1px solid var(--line);padding-top:12px;margin-top:12px;overflow-wrap:anywhere}.report-window{border-color:#aac6a2;height:clamp(360px,65vh,640px);display:flex;flex-direction:column;min-width:0;overflow:hidden;gap:8px}.report-window[hidden]{display:none!important}.report-top{flex-shrink:0}.report-top .grow{min-width:0}.report-top #reportMeta{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}.report-tools{flex-shrink:0;display:flex;gap:7px;align-items:center;overflow-x:auto;white-space:nowrap;padding:2px 1px}.report-tools button{flex:none;font-size:13px;padding:6px 10px}.report-tools:empty{display:none}.report-tools+.status{padding:0;flex-shrink:0}.report-tools+.status:empty{display:none}.analysis-scroll{flex:1;min-height:0;min-width:0;overflow:scroll;overscroll-behavior:contain;scrollbar-color:#779d69 #edf3eb;scrollbar-width:auto;border:1px solid var(--line);border-radius:9px;background:#fff}.analysis-scroll:focus-visible{outline:2px solid var(--green);outline-offset:2px}.analysis-scroll::-webkit-scrollbar{width:13px;height:13px}.analysis-scroll::-webkit-scrollbar-track{background:#edf3eb}.analysis-scroll::-webkit-scrollbar-thumb{background:#779d69;border:2px solid #edf3eb;border-radius:8px}.analysis-scroll::-webkit-scrollbar-corner{background:#edf3eb} .analysis-scroll>.result{min-width:0;width:100%;padding:12px 15px;margin:0;border:0}.analysis-scroll.wide-view>.result{min-width:1350px}.report-top button{font-size:13px;padding:6px 10px}@media(max-width:520px){.report-window{height:clamp(340px,68vh,580px)}.report-top h2{font-size:16px!important}.report-top .grow{flex-basis:100%}}.report-top{padding-bottom:4px}.report-top h2{font-size:21px;margin:0 0 4px;color:var(--deep)}.report-lead{padding:16px 18px;margin:12px 0;background:var(--soft);border-radius:10px;font-size:16px;line-height:1.75}.report-lead p{margin:6px 0}.report-section{border-top:1px solid var(--line);padding-top:15px;margin-top:18px}.report-section h3{font-size:17px;margin:0 0 9px}.report-section p{margin:8px 0;line-height:1.75}.report-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:10px}.report-card{padding:13px;border:1px solid var(--line);border-radius:9px;background:#fff;min-width:0}.report-card p{font-size:14px}.report-card h4{font-size:14px;margin:6px 0}.report-list{padding-left:22px;margin:5px 0}.report-list li{margin:8px 0}.ref-button{font-size:12px;padding:3px 6px;margin-right:5px}.report-stat{font-size:14px;padding:8px 0}.signal{color:#815521;background:#fbf1dc;border-radius:4px;padding:2px 5px;font-size:12px}.evidence:target,.evidence:focus{outline:2px solid var(--green)}.report-sources a{overflow-wrap:anywhere}.evidence{border-left:3px solid #9cbe8c;padding:8px 10px;margin:8px 0;background:#f7faf6;border-radius:4px}.evidence p{margin:5px 0}.result pre{white-space:pre-wrap;font-family:inherit;font-size:13px}.external{display:flex;gap:12px;flex-wrap:wrap;font-size:13px;margin-top:10px}.empty{padding:25px 0;color:var(--muted)}dialog{max-width:min(850px,92vw);width:850px;border:1px solid var(--line);border-radius:12px;padding:20px;color:var(--ink);max-height:85vh}dialog::backdrop{background:#172c2266}#doc-body{white-space:pre-wrap;overflow-wrap:anywhere}details{font-size:13px;margin:10px 0}summary{cursor:pointer;color:var(--deep);font-weight:650}footer{font-size:12px;color:var(--muted)}@media(max-width:820px){.layout{grid-template-columns:1fr}.side{position:static}.shell{padding:0 12px}.panel{padding:15px}.brand small{display:block;margin-left:0}.top{min-height:70px}.searchrow{grid-template-columns:1fr}.searchrow button{width:100%}}

/* v1.7.9: 상단 통합검색은 변경하지 않고, 두 작업 창만 같은 높이로 고정. */
.layout{--workspace-height:clamp(490px,72vh,820px);display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:stretch;gap:14px;margin-bottom:14px}
.layout>.search-results-window,.layout>.right-workspace{height:var(--workspace-height);min-height:0;min-width:0;max-height:var(--workspace-height);position:relative;top:auto;margin:0;display:flex;flex-direction:column;overflow:hidden;gap:10px}
.workspace-heading{min-height:40px;flex-shrink:0;display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0;border-bottom:1px solid var(--line);padding-bottom:9px}
.workspace-heading h2{margin:0;font-size:18px;line-height:1.4;color:var(--deep);overflow-wrap:anywhere}
.workspace-heading .light{white-space:nowrap}
.workspace-tabs{display:grid;grid-template-columns:1fr 1fr;gap:5px;flex-shrink:0;background:#eef4ea;padding:4px;border-radius:9px}
.workspace-tabs button{font-size:13px;padding:7px 8px;min-width:0;border:1px solid transparent;background:transparent;color:var(--muted)}
.workspace-tabs button[aria-selected="true"]{background:white;color:var(--deep);border-color:#c4d6c0;box-shadow:0 1px 3px #193a2010}
.workspace-pane{flex:1 1 0;display:flex;flex-direction:column;min-height:0;min-width:0;overflow:hidden;gap:8px}
.workspace-pane[hidden]{display:none!important}
.logic-scroll{flex:1;min-height:0;min-width:0;overflow:scroll;overscroll-behavior:contain;scrollbar-color:#779d69 #edf3eb;scrollbar-width:auto;padding:9px;border:1px solid var(--line);border-radius:9px}
.logic-scroll:focus-visible{outline:2px solid var(--green);outline-offset:2px}
.logic-scroll::-webkit-scrollbar{width:13px;height:13px}
.logic-scroll::-webkit-scrollbar-track{background:#edf3eb}
.logic-scroll::-webkit-scrollbar-thumb{background:#779d69;border:2px solid #edf3eb;border-radius:8px}
.logic-scroll::-webkit-scrollbar-corner{background:#edf3eb}
.logic-footer{flex-shrink:0;display:flex;flex-direction:column;gap:6px}
.logic-footer .status{max-height:74px;overflow:auto;padding:0}
.logic-footer .status:empty{display:none}
.logic-footer button{width:100%;padding:9px}
.search-results-window .row{flex-shrink:0}

.search-results-window .row{flex-shrink:0}
.search-results-scroll{flex:1;min-height:0;min-width:0;overflow:scroll;overscroll-behavior:contain;scrollbar-color:#779d69 #edf3eb;scrollbar-width:auto;border:1px solid var(--line);border-radius:9px;background:white}
.search-results-scroll:focus-visible{outline:2px solid var(--green);outline-offset:2px}
.search-results-scroll::-webkit-scrollbar{width:13px;height:13px}
.search-results-scroll::-webkit-scrollbar-track{background:#edf3eb}
.search-results-scroll::-webkit-scrollbar-thumb{background:#779d69;border:2px solid #edf3eb;border-radius:8px}
.search-results-scroll::-webkit-scrollbar-corner{background:#edf3eb}
.result-table{border-collapse:separate;border-spacing:0;width:100%;min-width:590px;table-layout:fixed;font-size:14px}
.result-table th{position:sticky;top:0;z-index:1;text-align:left;background:#eaf3e6;color:var(--deep);padding:10px;border-bottom:1px solid var(--line)}
.result-table td{vertical-align:top;padding:10px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.result-table td:first-child,.result-table th:first-child{width:58px;text-align:center}
.result-table th:nth-child(2){width:43%}
.result-table tr:nth-child(even) td{background:#f7faf6}
.result-table tr:last-child td{border-bottom:0}
.result-table .source-label{margin-top:6px;font-size:12px;color:var(--muted)}
.result-table .link-title{font-size:14px;font-weight:700;line-height:1.45}
.result-table .summary-cell{font-size:13px;line-height:1.65;white-space:normal}
.result-table .row-select{display:flex;align-items:center;flex-direction:column;gap:7px}
.result-table .actions button{font-size:12px;padding:4px 7px}
.search-results-window .pager{margin:0;max-height:90px;overflow:auto;flex-shrink:0}
.right-workspace .report-window{height:auto;max-height:none;min-height:0;min-width:0;flex:1 1 0;display:flex;flex-direction:column;gap:8px;margin:0;padding:0;border:0;border-radius:0;box-shadow:none;background:none;overflow:hidden}
.right-workspace .report-window[hidden]{display:none!important}
.right-workspace .report-top{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:0;flex-shrink:0}
.right-workspace .report-top .grow{min-width:120px}
.right-workspace .report-top h2{font-size:16px;margin:0;line-height:1.4}
.right-workspace .report-top #reportMeta{font-size:12px;overflow-wrap:anywhere;white-space:normal;max-height:48px;overflow:auto}
.right-workspace .report-top button{padding:6px 10px;font-size:12px}
.right-workspace .report-tools{flex-wrap:nowrap;overflow-x:auto;flex-shrink:0;padding:0 0 3px}
.right-workspace .report-tools button{white-space:nowrap;flex-shrink:0}
.right-workspace .report-tools+.status{max-height:70px;overflow:auto;flex-shrink:0}
.right-workspace .analysis-scroll{flex:1 1 0;min-height:0;min-width:0;overflow:scroll}
.right-workspace .analysis-scroll>.result{padding:10px}
.right-workspace .reading-article p{line-height:1.8}
.reading-article{font-size:15px;line-height:1.85;color:var(--ink)}
.reading-article p{margin:0 0 12px;white-space:pre-wrap;overflow-wrap:anywhere}
.reading-summary{padding:12px;background:var(--soft);border-radius:8px;margin-top:12px}
.reading-summary p{margin:0;line-height:1.75;white-space:pre-wrap}
.reading-sources{margin-top:12px;border-top:1px solid var(--line);padding-top:8px;font-size:12px}
.reading-sources p{margin:6px 0;overflow-wrap:anywhere}
.report-top #reportMeta{white-space:normal}
@media(max-width:820px){.layout{--workspace-height:clamp(440px,72vh,700px);grid-template-columns:minmax(0,1fr)}.layout>.search-results-window,.layout>.right-workspace{position:relative;height:var(--workspace-height);max-height:var(--workspace-height)}}
@media(max-width:520px){.layout{--workspace-height:clamp(420px,76vh,650px)}.workspace-heading h2{font-size:16px}.workspace-tabs button{padding:6px}.right-workspace .report-top .grow{flex-basis:100%}}

</style></head><body>
<header><div class="shell top"><div class="brand">KOOGLE <small>WWW v1.7.11 · 모듈 1</small></div>
<div class="nav"><button id="homeBtn">홈</button><button id="helpBtn">도움말 (F1)</button><button id="githubBtn">GitHub 확인</button><button id="braveBtn">Brave 참고</button><button id="logoutBtn">로그아웃</button><button id="shutdownBtn" title="쿠글 서버와 실행 프로세스 종료">종료</button><span class="light" id="connection" role="status">서버 연결 확인 중</span></div></div></header>
<main class="shell">
<section class="panel"><h1>통합검색</h1>
<form id="searchForm"><div class="searchrow"><input id="q" type="text" maxlength="2000" aria-label="검색어 또는 웹 주소" placeholder="검색어 또는 웹 주소 (예: etnews.com)" autocomplete="off"><button class="primary" id="searchBtn">검색</button></div>
<div class="row filters"><select id="mode" aria-label="검색 엔진"><option value="all">통합 웹 + YaCy</option><option value="yacy">YaCy 전용</option><option value="saved">로컬 문서·저장 기록</option></select>
<select id="country" aria-label="국가"><option value="">국가 전체</option><option>한국</option><option>미국</option><option>일본</option><option>중국</option><option>중동</option></select>
<select id="field" aria-label="분야"><option value="">분야 전체</option><option>정치</option><option>외교</option><option>경제</option><option>사회</option><option>문화</option><option>IT</option></select>
<select id="scope" aria-label="YaCy 검색 범위"><option value="local">YaCy 로컬 색인</option><option value="global">YaCy P2P (검색어 전송)</option></select>
<button type="button" id="yacyBtn">YaCy 연결 확인</button><span class="light" id="yacyStatus" role="status"></span></div></form>
<div id="status" class="status" role="status"></div><div id="githubStatus" class="status" role="status" hidden></div><div id="providers" class="providers"></div><div id="external" class="external"></div></section>

<div class="layout">
<section class="panel search-results-window" id="searchResultsWindow" aria-labelledby="searchResultsTitle"><div class="workspace-heading"><h2 id="searchResultsTitle">통합결과</h2><span id="count" class="light"></span></div><div class="search-results-scroll" id="searchResultsScroll" tabindex="0" role="region" aria-label="통합결과 가로 세로 스크롤"><div id="results"></div></div><nav id="pager" class="pager" aria-label="결과 페이지"></nav></section>
<section class="panel right-workspace" id="analysisWorkspace" aria-labelledby="workspaceTitle">
<div class="workspace-heading"><h2 id="workspaceTitle">출처 기반 논리 분석</h2></div>
<div class="workspace-tabs" role="tablist" aria-label="논리분석 열람 방식"><button type="button" id="conditionsTab" role="tab" aria-controls="logicPanel" aria-selected="true" tabindex="0">분석 조건</button><button type="button" id="reportTab" role="tab" aria-controls="analysisWindow" aria-selected="false" tabindex="-1">분석 결과</button></div>
<section class="workspace-pane" id="logicPanel" role="tabpanel" aria-labelledby="conditionsTab">
<div id="logicScroll" class="logic-scroll" role="region" tabindex="0" aria-label="분석 조건 가로 세로 스크롤">
<p class="light">통합검색에서 문서 선택 · 최대 3개</p><div id="selected" class="selected"></div>
<label class="label" for="prompt">자연어 요청 · 통합 분석</label><div id="promptDocs" class="light" role="status" aria-live="polite">연결 문서: 선택 없음</div>
<textarea id="prompt" maxlength="5000" aria-describedby="promptDocs formulaHint" placeholder="예: 호르무즈 해협은 언제 안정될까? / 75 AND 76 향후 영향은?" style="min-height:140px"></textarea>
<div id="formulaHint" class="light" role="status">자동 분석 · 질문의 의도를 우선합니다.</div>
<details id="logicAssist"><summary>논리연산 보조 조건 (선택)</summary><div class="row operators"><button type="button" data-op="AUTO" aria-pressed="true">자동</button><button type="button" data-op="AND" aria-pressed="false">AND</button><button type="button" data-op="OR" aria-pressed="false">OR</button><button type="button" data-op="EOR" aria-pressed="false">EOR</button><button type="button" data-op="EAND" aria-pressed="false">EAND</button><button type="button" data-op="NOT" aria-pressed="false">NOT</button><button type="button" data-op="(">(</button><button type="button" data-op=")">)</button></div><p class="light">명확한 질문 의도가 보조 연산자보다 우선합니다. 직접 입력한 논리식은 유지하며 제외 조건 충돌은 확인을 요청합니다.</p></details>
<button type="button" id="clearBtn">초기화</button>
<div class="row controls"><label class="label" for="detail">보고서 분량</label><select id="detail" aria-label="보고서 분량"><option value="brief">간결 (최대 1,000자)</option><option value="normal">표준 (최대 2,500자)</option><option value="detailed" selected>상세 (최대 5,000자)</option></select></div>
<details><summary>연산자 안내</summary><p>AND: 공통 어휘 · OR: 합집합 · EOR/XOR: 한쪽에만 포함 · EAND/XNOR: 포함 여부 동일 · NOT: A에서 B 어휘 제외. 괄호 지원.<br>우선순위: NOT → AND → EOR/EAND → OR. EAND/단항 NOT의 범위는 현재 논리식에 포함된 모든 피연산자의 어휘입니다.</p><p>자연어 요청이 기본입니다. 문서를 체크하고 질문만 입력하거나 논리식과 질문을 한 줄에 작성하세요(예: 1 AND 2 향후 영향은?). 보조 연산자는 선택 사항입니다. 질문 관련 문맥을 비교·정리하지만 사실 검증이나 확정 예측은 하지 않습니다.</p></details>
</div>
<div class="logic-footer"><div id="logicStatus" class="status" role="status"></div><button class="primary" id="logicBtn">분석 실행</button></div>
</section>
<section class="workspace-pane report-window" id="analysisWindow" role="tabpanel" aria-labelledby="reportTab" hidden><div class="row report-top"><div class="grow"><h2 id="analysisTitle" tabindex="-1">자연어 분석 결과</h2><div id="reportMeta" class="light"></div></div><button id="wideReportBtn" aria-pressed="false">가로 확장</button><button id="editLogicBtn">조건 수정</button></div><div id="reportTools" class="report-tools"></div><div id="reportActionStatus" class="status" role="status"></div><div id="analysisScroll" class="analysis-scroll" role="region" aria-label="분석 결과 스크롤 영역" tabindex="0"><div id="analysis" class="result"><p class="empty">분석 실행 후 서술형 보고서와 요약 정리를 여기에 표시합니다.</p></div></div></section>
</section></div><footer>로컬 실행 · 문서 번호는 프로그램을 다시 시작하면 초기화됩니다.</footer></main>
<dialog id="braveDialog"><div class="row"><h2 class="grow">Brave Core 개발 참고</h2><button id="braveClose">닫기</button></div><p>추적용 URL 매개변수 필터 원리를 쿠글의 Python 수집기에 반영했습니다. 서명·인증·구독해지 링크는 보존하고, 외부 문서의 이동 주소도 검사합니다. Brave 전체 브라우저나 광고 차단 엔진은 포함하지 않습니다.</p><ul><li><a href="https://github.com/brave/brave-core/blob/master/README.md" target="_blank" rel="noopener noreferrer">Brave Core 개발 구조</a></li><li><a href="https://github.com/brave/brave-core/blob/master/components/query_filter/browser/utils.cc" target="_blank" rel="noopener noreferrer">URL 필터 원본 소스 / 변경 내역</a></li><li><a href="https://github.com/brave/brave-browser/wiki/Query-String-Filter" target="_blank" rel="noopener noreferrer">URL 필터 기술 문서</a></li><li><a href="https://github.com/brave/brave-core/blob/master/LICENSE" target="_blank" rel="noopener noreferrer">라이선스</a></li></ul><div class="row"><button id="braveCheck">원본 변경 확인</button><span class="light">최초 확인을 기준으로 같은 실행 중 다시 조회하여 비교합니다.</span></div><div id="braveStatus" class="status" role="status"></div><p class="light">원본 저장소는 링크를 열어 수동 검토합니다. 원격 코드를 자동 설치하거나 실행하지 않으며 사용자 소스를 변경하지 않습니다.</p></dialog>

<dialog id="help"><div class="row"><h2 class="grow">모듈 1 사용법</h2><button id="helpClose">닫기</button></div><ol><li>검색어를 입력하거나 주소를 직접 입력합니다. 실제 웹 본문은 사이트 정책/네트워크에 따라 수집되지 않을 수 있습니다. 주소 수집 실패 시 입력한 원문을 새 탭으로 열 수 있지만 분석 번호는 부여하지 않습니다. 결과의 출처 아래에서 웹 검색 응답/저장 기록/로컬 자료와 본문 확보 시각을 구분합니다. 웹 검색 응답이 있어도 저장된 원문이 최신이라는 뜻은 아닙니다.</li><li>YaCy는 별도로 설치하고 실행해야 합니다. 기본 주소는 http://127.0.0.1:8090입니다. 연결 확인 후 YaCy 전용 검색을 선택할 수 있습니다.</li><li>인터넷 없이 실행을 확인하려면 sources 폴더에 TXT 문서를 넣고 로컬 문서·저장 기록으로 검색합니다.</li><li>결과에서 최대 세 문서를 선택하고 “공통점을 알려줘”처럼 요청합니다. 직접 논리식을 입력했다면 그 식을 우선합니다. 왼쪽 통합결과에는 웹 링크, 짧은 요약과 출처만 표시하며 내부 가로·세로 스크롤로 열람합니다. 오른쪽 출처 기반 논리 분석은 왼쪽과 위·아래 높이가 같으며, 분석 조건/분석 결과 탭으로 전환합니다. 각 창 내부 스크롤로 열람하므로 분석 후에도 전체 높이는 바뀌지 않습니다. 오른쪽 결과에는 자연어 서술과 요약 정리, 출처만 표시합니다. “왜?”, “언제?”, “얼마?”처럼 짧은 질문도 문서를 선택한 상태에서 사용할 수 있습니다. 자료가 짧으면 …를 표시합니다. 문서 번호는 1, 2, 3…이고 체크 시 통합 요청에 문서 번호가 연결됩니다. 질문이 중심이며 보조 연산자는 선택 사항입니다. 직접 입력한 논리식은 유지하고, 질문과 보조 연산자가 충돌하면 의도에 따라 조정하거나 확인을 요청합니다. 설명 및 요약 합계 최대 5,000자입니다.</li><li>R 번호를 선택해 후속 연산을 실행합니다. 프로그램 종료 후에는 번호가 초기화됩니다.</li><li>상단 종료 버튼 또는 실행 창 Ctrl+C로 서버와 쿠글 프로세스를 종료합니다. 브라우저 탭을 닫는 것만으로는 서버가 종료되지 않습니다. 종료 요청 후 15초가 넘도록 프로세스가 남으면 현재 쿠글 프로세스만 종료합니다.</li></ol></dialog>
<script>
"use strict";
const $=id=>document.getElementById(id);
let session="",rows=[],page=1,selected=[],searchEpoch=0,logicEpoch=0;
let idleTimer;const scheduleLock=()=>{clearTimeout(idleTimer);idleTimer=setTimeout(()=>location.replace("/"),30*60*1000+1000);};
let assistOp="AUTO",stopping=false;
let workspaceView="conditions";
const workspaceScroll={conditions:[0,0],report:[0,0]};
const OPS=["AUTO","AND","OR","EOR","EAND","NOT"];
const PAGE=12;
function element(tag,txt,cls){const node=document.createElement(tag);if(txt!==undefined)node.textContent=txt;if(cls)node.className=cls;return node;}
function btn(label,fn,cls){const b=element("button",label,cls);b.type="button";b.addEventListener("click",fn);return b;}
function webLink(url,label){try{const u=new URL(url);if(!["http:","https:"].includes(u.protocol)||u.username||u.password)return element("span",label);}catch{return element("span",label);}const a=element("a",label);a.href=url;a.target="_blank";a.rel="noopener noreferrer";return a;}
function status(id,msg,error=false){const n=$(id);n.textContent=msg;n.classList.toggle("error",error);}
async function request(path,body){const c=new AbortController();const timer=setTimeout(()=>c.abort(),45000);try{const res=await fetch(path,body===undefined?{signal:c.signal}:{method:"POST",headers:{"Content-Type":"application/json","X-Koogle-Session":session},body:JSON.stringify(body),signal:c.signal});if(res.status===401){session="";document.body.replaceChildren();location.replace("/");throw Error("로그인이 만료되었습니다.");}scheduleLock();let data;try{data=await res.json();}catch{throw Error("서버 응답 형식을 읽을 수 없습니다.");}if(!res.ok)throw Error(data.error||"서버 오류 "+res.status);return data;}catch(e){if(e.name==="AbortError")throw Error("응답 시간 초과. 네트워크와 YaCy 실행 상태를 확인하세요.");throw e;}finally{clearTimeout(timer);}}
async function initialize(){try{const d=await request("/api/health");session=d.session;status("connection","연결됨 · "+d.engine+" · 수집 "+d.fetch_engine);await search(true);}catch(e){status("connection","연결 실패: "+e.message,true);}}
function urlInput(raw){
  if(/\s/.test(raw))return "";
  const explicit=/^https?:\/\//i.test(raw);
  if(!explicit&&!/^(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#][^\s]*)?$/i.test(raw))return "";
  try{const u=new URL(explicit?raw:"https://"+raw);if(!["http:","https:"].includes(u.protocol)||u.username||u.password||!u.hostname)return "";return u.href;}catch{return "";}
}
function resultOrigin(r){
  const origin=({live:"웹 검색 응답",local:"로컬 자료",cache:"저장 기록",direct:"직접 주소 수집"})[r.retrieval]||"문서";
  const quality=r.quality==="full"?(r.retrieval==="live"?"저장 원문 수집본":r.retrieval==="local"?"로컬 본문":"원문 수집본"):"검색 발췌만";
  let time="";
  if(r.retrieval!=="local"&&Number.isFinite(r.content_updated)){
    const date=new Date(r.content_updated*1000);
    if(!Number.isNaN(date.getTime()))time=" · 자료 확보 "+date.toLocaleString("ko-KR");
  }
  return origin+" · "+quality+time;
}
async function search(initial=false){if(stopping)return;const epoch=++searchEpoch;let raw=$("q").value.trim(),mode=initial?"saved":$("mode").value;const direct=!initial?urlInput(raw):"";if(direct){await addURLResult(direct,epoch);return;}
const q=initial?"":[$("country").value,$("field").value,raw].filter(Boolean).join(" ");$("searchBtn").disabled=true;status("status","검색 중… 제공자별 응답을 기다리는 중");$("providers").replaceChildren();$("external").replaceChildren();try{const d=await request("/api/search",{query:q,mode,scope:$("scope").value});if(epoch!==searchEpoch)return;rows=d.rows||[];page=1;resetSearchScroll();status("status",d.status+(d.warnings.length?"\n"+d.warnings.join("\n"):""));for(const p of d.providers){const tag=element("span",p.name+" · "+(p.state==="ok"?p.count+"건":p.state==="empty"?"0건":"연결 실패"),"tag"+(p.state==="error"?" bad":""));tag.title=p.detail||"";$("providers").append(tag);if(p.state!=="ok"&&p.detail){const detail=element("span",p.name+": "+p.detail,"light");$("providers").append(detail);}}if(d.links.length){$("external").append(element("span","외부 검색 (번호 없음):"));for(const l of d.links)$("external").append(webLink(l.url,l.title));}render();}
catch(e){if(epoch!==searchEpoch)return;status("status","검색 실패: "+e.message+(rows.length?" · 이전 검색 결과 "+rows.length+"건을 유지합니다.":""),true);}finally{if(epoch===searchEpoch)$("searchBtn").disabled=false;}}
function formulaTokens(input){
  const inputText=input.normalize("NFKC").replace(/[–—−]/g,"-").trim(),out=[];
  const token=/\s*(?:(?:([KR])\s*-?\s*)?([0-9]{1,9})(?![0-9])|(EAND|XNOR|EOR|XOR|AND|NOT|OR)\b|([()]))/iy;
  let i=0;
  while(i<inputText.length){
    token.lastIndex=i;const m=token.exec(inputText);if(!m)return null;i=token.lastIndex;
    if(m[2]){const n=Number(m[2]);if(n<1)return null;out.push(m[1]?.toUpperCase()==="R"?"R-"+String(n).padStart(4,"0"):String(n));}
    else if(m[3]){let op=m[3].toUpperCase();out.push(op==="XOR"?"EOR":op==="XNOR"?"EAND":op);}
    else out.push(m[4]);
  }
  return out;
}
function isOperand(t){return typeof t==="string"&&/^(?:[1-9][0-9]*|R-[0-9]+)$/.test(t);}
function formulaIds(tokens){return tokens.filter(isOperand);}
function parseFormulaTree(tokens){
  if(!tokens||!tokens.length)return null;
  const priority={OR:1,EOR:2,EAND:2,AND:3,NOT:4};let i=0;
  function primary(depth){
    if(depth>20)throw Error("depth");const t=tokens[i++];
    if(isOperand(t))return t;
    if(t==="("){const n=expression(0,depth+1);if(tokens[i++]!==")")throw Error("paren");return n;}
    if(t==="NOT")return ["UNOT",primary(depth+1)];
    throw Error("token");
  }
  function expression(min,depth){
    let left=primary(depth);
    while(i<tokens.length&&priority[tokens[i]]>=min){const op=tokens[i++];left=[op,left,expression(priority[op]+1,depth+1)];}
    return left;
  }
  try{const t=expression(0,0);return i===tokens.length?t:null;}catch{return null;}
}
function removeFormulaOperand(node,id){
  if(typeof node==="string")return node===id?null:node;
  if(!node)return null;
  const left=removeFormulaOperand(node[1],id);
  if(node[0]==="UNOT")return left?["UNOT",left]:null;
  const right=removeFormulaOperand(node[2],id);
  if(!left||!right)return left||right;
  return [node[0],left,right];
}
function printFormula(node,root=true){
  if(!node)return "";if(typeof node==="string")return node;
  if(node[0]==="UNOT")return "NOT "+printFormula(node[1],false);
  const whole=printFormula(node[1],false)+" "+node[0]+" "+printFormula(node[2],false);
  return root?whole:"("+whole+")";
}
function unifiedInlineParts(input){
  const raw=input.normalize("NFKC").replace(/[–—−]/g,"-").trim();
  if(!raw)return null;
  const whole=formulaTokens(raw);
  if(whole&&parseFormulaTree(whole)&&formulaIds(whole).length<=3)
    return {expr:whole.join(" "),ids:[...new Set(formulaIds(whole))],question:""};
  const marked=/^[KR]\s*-?\s*\d{1,9}\s+/i.test(raw);
  if(!marked&&!/^\s*(?:\(+\s*(?:\(|NOT\b|(?:[KR]\s*-?\s*)?\d)|NOT\b|(?:[KR]\s*-?\s*)?\d{1,9}\s*(?:AND|OR|EAND|EOR|NOT|XOR|XNOR)\b)/i.test(raw))return null;
  for(let i=Math.min(raw.length-1,300);i>0;i--){
    if(!/[\s:：]/.test(raw[i]))continue;
    const tail=raw.slice(i).replace(/^[\s:：]+/,"").trim();
    if(!tail||/^(?:[()+*/=]|(?:EAND|XNOR|EOR|XOR|AND|NOT|OR)\b)/i.test(tail)||!/[가-힣A-Za-z]/.test(tail))continue;
    const tokens=formulaTokens(raw.slice(0,i));
    if(!tokens||!parseFormulaTree(tokens)||(!marked&&formulaIds(tokens).length<2)||formulaIds(tokens).length>3)continue;
    return {expr:tokens.join(" "),ids:[...new Set(formulaIds(tokens))],question:tail};
  }
  return null;
}
function syncPromptDocs(){
  status("promptDocs",selected.length?"연결 문서: "+selected.join(" · "):"연결 문서: 선택 없음");
}
function formulaHint(){
  const inline=unifiedInlineParts($("prompt").value);
  status("formulaHint",inline?"직접 지정식: "+inline.expr+" · 질문과 함께 분석":
    assistOp==="AUTO"?"자동 분석 · 질문의 의도를 우선합니다.":"보조 "+assistOp+" · 자연어 요청의 명확한 의도가 우선합니다.");
  syncPromptDocs();
  document.querySelectorAll("[data-op][aria-pressed]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.op===assistOp)));
}
function syncRequestSelection(commit=true){
  const inline=unifiedInlineParts($("prompt").value);
  if(inline&&(commit||inline.ids.length>1||inline.question))selected=inline.ids.slice();
  renderSelection();render();formulaHint();
}
function toggle(id,checked=undefined){
  const inline=unifiedInlineParts($("prompt").value);
  const has=selected.includes(id),want=checked===undefined?!has:checked;
  if(want===has)return;
  if(want&&selected.length>=3){status("logicStatus","최대 3개만 선택할 수 있습니다.",true);render();return;}
  if(want&&assistOp==="NOT"&&!inline&&selected.length>=2){status("logicStatus","NOT 보조 조건에는 두 문서만 선택하세요.",true);render();return;}
  let message="";
  if(inline){
    const tokens=formulaTokens(inline.expr),tree=parseFormulaTree(tokens);
    let replacement;
    if(want){
      if(formulaIds(tokens).length>=3){status("logicStatus","논리식의 피연산자는 최대 3개입니다.",true);render();return;}
      replacement="("+inline.expr+") AND "+id;
    }else{
      replacement=printFormula(removeFormulaOperand(tree,id));
    }
    const next=want?[...selected,id]:selected.filter(x=>x!==id);
    if(replacement&&formulaTokens(replacement)?.filter(isOperand).length<2&&/^NOT\b/.test(replacement)){
      replacement=next.join(" OR ");message="NOT 비교 대상이 없어 남은 문서만 연결합니다.";
    }
    selected=next;
    $("prompt").value=[replacement,inline.question].filter(Boolean).join(" ");
  }else{
    selected=want?[...selected,id]:selected.filter(x=>x!==id);
  }
  if(!selected.length)assistOp="AUTO";
  formulaHint();status("logicStatus",message);renderSelection();render();
  if(workspaceView==="report")showConditions(false);
}
function renderSelection(){const n=$("selected");n.replaceChildren();if(!selected.length)n.append(element("span","선택 없음","light"));for(const id of selected)n.append(btn(id+" ×",()=>toggle(id),"kid"));}
function resetSearchScroll(){$("searchResultsScroll").scrollTop=0;$("searchResultsScroll").scrollLeft=0;}
function render(){
  const body=$("results"),pane=$("searchResultsScroll"),top=pane.scrollTop,left=pane.scrollLeft;
  body.replaceChildren();$("count").textContent=rows.length+"건";
  if(!rows.length)body.append(element("p","검색 결과가 없습니다. 검색어 또는 검색 엔진을 확인하세요.","empty"));
  else{
    const table=element("table",undefined,"result-table");
    const thead=element("thead"),head=element("tr");
    for(const title of ["번호","웹 링크 · 출처","요약"]){const th=element("th",title);th.scope="col";head.append(th);}thead.append(head);table.append(thead);
    const tbody=element("tbody");
    for(const r of rows.slice((page-1)*PAGE,page*PAGE)){
      const tr=element("tr"),number=element("td"),link=element("td"),summary=element("td",r.summary||"요약 없음","summary-cell");
      const select=element("label",undefined,"row-select");
      const c=element("input");c.type="checkbox";c.checked=selected.includes(r.koogle_id);c.disabled=!c.checked&&selected.length>=3;c.setAttribute("aria-label",r.koogle_id+"번 분석 선택");c.addEventListener("change",()=>toggle(r.koogle_id,c.checked));select.append(element("span",r.koogle_id,"kid"),c);number.append(select);
      const title=element("div",undefined,"link-title");
      title.append(r.url.startsWith("local://")?element("span",r.title):webLink(r.url,r.title));
      const provenance=[r.publisher,r.source].filter((x,i,a)=>x&&a.indexOf(x)===i).join(" · ");
      link.append(title,element("div","출처: "+(provenance||"로컬 자료")+(r.date?" · "+r.date:""),"source-label"),element("div",r.url,"url"),element("div",resultOrigin(r),"source-label"));
      tr.append(number,link,summary);tbody.append(tr);
    }
    table.append(tbody);body.append(table);
  }
  const pager=$("pager");pager.replaceChildren();const count=Math.ceil(rows.length/PAGE);
  for(let i=1;i<=count;i++){const b=btn(String(i),()=>{page=i;resetSearchScroll();render();},i===page?"active":"");if(i===page)b.setAttribute("aria-current","page");pager.append(b);}
  pane.scrollTop=top;pane.scrollLeft=left;
}
async function addURLResult(url,epoch){
  $("searchBtn").disabled=true;status("status","웹 문서 등록 중…");$("providers").replaceChildren();$("external").replaceChildren();
  // 입력한 원문만 사용자가 원하는 경우 새 탭으로 연다. 수집 성공 전 문서 번호를 붙이지 않는다.
  $("external").append(webLink(url,"입력한 주소를 새 탭에서 열기"));
  try{const d=await request("/api/document",{url,row_only:true});if(epoch!==searchEpoch)return;
    const row={...d.row,retrieval:"direct"};rows=[row,...rows.filter(x=>x.koogle_id!==row.koogle_id)];page=1;resetSearchScroll();render();
    status("status",row.koogle_id+"번 문서 등록 완료"+(d.warning?" · "+d.warning:""));
  }catch(e){if(epoch===searchEpoch)status("status","본문 수집 실패: "+e.message+" · 미수집 주소는 분석 문서로 등록되지 않습니다."+(rows.length?" · 이전 결과 유지.":""),true);}
  finally{if(epoch===searchEpoch)$("searchBtn").disabled=false;}
}
function insertToken(t){
  if(isOperand(t)){if(!selected.includes(t))toggle(t,true);$("prompt").focus();return;}
  const field=$("prompt"),a=field.selectionStart??field.value.length,b=field.selectionEnd??a;
  field.setRangeText(t,a,b,"end");field.focus();syncRequestSelection();
}
function addOperator(op){
  if(OPS.includes(op)){
    if(op==="NOT"&&selected.length>2){status("logicStatus","NOT은 두 문서만 선택하세요.",true);return;}
    assistOp=op;formulaHint();
    status("logicStatus",unifiedInlineParts($("prompt").value)&&op!=="AUTO"?"입력한 직접 논리식은 보존됩니다. 보조 연산자는 자연어 요청에 사용됩니다.":"");
    return;
  }
  insertToken(op);
}
function setWorkspaceView(view,focus="none"){
  if(view!=="conditions"&&view!=="report")return;
  const previous=workspaceView;
  const scrollFor=v=>$(v==="conditions"?"logicScroll":"analysisScroll");
  if(previous!==view){
    const old=scrollFor(previous);
    workspaceScroll[previous]=[old.scrollTop,old.scrollLeft];
  }
  const isReport=view==="report";
  $("logicPanel").hidden=isReport;$("analysisWindow").hidden=!isReport;
  $("conditionsTab").setAttribute("aria-selected",String(!isReport));$("conditionsTab").tabIndex=isReport?-1:0;
  $("reportTab").setAttribute("aria-selected",String(isReport));$("reportTab").tabIndex=isReport?0:-1;
  workspaceView=view;
  if(previous!==view){
    const next=scrollFor(view),pos=workspaceScroll[view];next.scrollTop=pos[0];next.scrollLeft=pos[1];
  }
  if(focus==="tab")$(isReport?"reportTab":"conditionsTab").focus({preventScroll:true});
  if(focus==="content")$(isReport?"analysisTitle":"expr").focus({preventScroll:true});
}
function showConditions(focus=false){setWorkspaceView("conditions",focus?"content":"none");}
function showReport(focus=true){setWorkspaceView("report",focus?"content":"none");}
function resetReportPosition(){
  workspaceScroll.report=[0,0];
  $("analysisScroll").scrollTop=0;$("analysisScroll").scrollLeft=0;
}
function renderReport(d){
  const n=$("analysis");n.replaceChildren();$("reportTools").replaceChildren();status("reportActionStatus","");
  $("reportMeta").textContent=d.expr+" · "+d.result_id+" · 설명+요약 "+d.reading.total_char_count.toLocaleString("ko-KR")+" / "+d.reading.max_chars.toLocaleString("ko-KR")+"자 (설명+요약)"+(d.reading.short?" · 자료 부족":"");
  const tools=$("reportTools");
  tools.append(
    btn(d.result_id+"로 새 분석",()=>{selected=[d.result_id];assistOp="AUTO";$("prompt").value="";formulaHint();renderSelection();render();status("logicStatus","이전 결과만 선택했습니다. 다른 문서를 추가하거나 논리식을 입력하세요.");showConditions(true);}),
    btn("결과 번호 삽입",()=>{showConditions(false);insertToken(d.result_id);}),
    btn("보고서 복사",async()=>{try{await navigator.clipboard.writeText(d.report);status("reportActionStatus","보고서를 복사했습니다.");}catch{status("reportActionStatus","복사 권한이 없습니다. 보고서 TXT 저장을 이용하세요.",true);}}),
    btn("보고서 TXT 저장",()=>{const blob=new Blob(["\ufeff"+d.report],{type:"text/plain;charset=utf-8"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="KOOGLE_"+d.result_id+"_report.txt";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);})
  );
  tools.append(btn("맨 위",resetReportPosition));
  const reading=element("div",undefined,"reading-article");
  for(const paragraph of d.reading.paragraphs)reading.append(element("p",paragraph));
  n.append(reading);
  const summary=element("section",undefined,"reading-summary");
  summary.append(element("h3","요약 정리"),element("p",d.reading.summary));n.append(summary);
  const sources=element("section",undefined,"reading-sources");
  sources.append(element("h3","출처"));
  for(const r of d.sources){
    const line=element("p");
    line.append(element("strong","["+r.id+"] "),r.url.startsWith("local://")?element("span",r.title):webLink(r.url,r.title));
    line.append(document.createTextNode(" · "+r.source+" · "+(r.used?"설명·요약에 사용":"비교 대상")+" · "+(r.quality==="full"?"본문":"검색 발췌")),element("div",r.url,"url"));
    sources.append(line);
  }
  n.append(sources);
  if(d.warnings.length){for(const msg of d.warnings)n.append(element("p",msg,"light"));}
  n.append(element("p",d.disclaimer,"light"));
  resetReportPosition();
}
async function runLogic(){
  syncRequestSelection();
  const epoch=++logicEpoch,requestText=$("prompt").value.trim(),assist=assistOp,picked=selected.slice();
  if(stopping)return;
  if(!requestText&&!picked.length){showConditions(false);status("logicStatus","자연어 요청을 입력하거나 분석할 문서를 선택하세요.",true);return;}
  $("logicBtn").disabled=true;
  status("logicStatus","본문 확보 및 자연어 분석 중…");
  if(!$("reportTools").children.length){$("reportMeta").textContent="분석 진행 중";$("analysis").replaceChildren(element("p","자료에서 질문에 맞는 내용을 확인하고 있습니다…","empty"));resetReportPosition();}else{status("reportActionStatus","새 분석 진행 중 · 기존 보고서를 유지합니다.");}
  showReport(false);
  try{
    const d=await request("/api/logic",{request_text:requestText,assist,selected:picked,detail:$("detail").value});
    if(epoch!==logicEpoch)return;
    if(assistOp===assist&&$("prompt").value.trim()===requestText&&selected.join(",")===picked.join(",")){
      const tokens=formulaTokens(d.expr);if(tokens)selected=[...new Set(formulaIds(tokens))];renderSelection();render();formulaHint();
      status("formulaHint","적용된 분석식: "+d.expr+" · "+d.interpretation);
    }
    renderReport(d);
    status("logicStatus","분석 완료 · "+d.result_id);
    showReport();
  }catch(e){
    if(epoch===logicEpoch){status("logicStatus",e.message,true);if(!$("reportTools").children.length){$("reportMeta").textContent="분석 실패";$("analysis").replaceChildren(element("p",e.message,"error"));}else{status("reportActionStatus",e.message,true);}}
  }finally{if(epoch===logicEpoch)$("logicBtn").disabled=false;}
}
$("searchForm").addEventListener("submit",e=>{e.preventDefault();search();});$("logicBtn").addEventListener("click",runLogic);$("clearBtn").addEventListener("click",()=>{logicEpoch++;$("logicBtn").disabled=false;selected=[];assistOp="AUTO";$("prompt").value="";formulaHint();showConditions(false);$("analysis").replaceChildren(element("p","분석 실행 후 서술형 보고서와 요약 정리를 여기에 표시합니다.","empty"));$("reportTools").replaceChildren();$("reportMeta").textContent="";status("reportActionStatus","");resetReportPosition();workspaceScroll.conditions=[0,0];$("logicScroll").scrollTop=0;$("logicScroll").scrollLeft=0;status("logicStatus","");renderSelection();render();});
$("prompt").addEventListener("input",()=>syncRequestSelection(false));
$("prompt").addEventListener("change",()=>syncRequestSelection(true));
document.querySelectorAll("[data-op]").forEach(b=>b.addEventListener("click",()=>addOperator(b.dataset.op)));
$("conditionsTab").addEventListener("click",()=>setWorkspaceView("conditions","tab"));
$("reportTab").addEventListener("click",()=>setWorkspaceView("report","tab"));
for(const id of ["conditionsTab","reportTab"]){
  $(id).addEventListener("keydown",e=>{
    if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
    e.preventDefault();
    const view=e.key==="Home"?"conditions":e.key==="End"?"report":workspaceView==="conditions"?"report":"conditions";
    setWorkspaceView(view,"tab");
  });
}
$("wideReportBtn").addEventListener("click",()=>{const pane=$("analysisScroll");const wide=pane.classList.toggle("wide-view");$("wideReportBtn").textContent=wide?"기본 폭":"가로 확장";$("wideReportBtn").setAttribute("aria-pressed",String(wide));if(!wide)pane.scrollLeft=0;});
$("editLogicBtn").addEventListener("click",()=>showConditions(true));
$("githubBtn").addEventListener("click",async()=>{const box=$("githubStatus");box.hidden=false;$("githubBtn").disabled=true;status("githubStatus","공개 GitHub 저장소 소스 확인 중…");try{const d=await request("/api/github",{});status("githubStatus",d.message,d.state==="error");box.append(document.createTextNode(" "),webLink(d.repo,"저장소 열기"),document.createTextNode(" "),webLink(d.source,"소스·변경 확인"));}catch(e){status("githubStatus",e.message,true);}finally{$("githubBtn").disabled=false;}});
$("yacyBtn").addEventListener("click",async()=>{$("yacyBtn").disabled=true;status("yacyStatus","연결 확인 중…");try{const d=await request("/api/yacy",{});status("yacyStatus",d.message,!d.connected);}catch(e){status("yacyStatus",e.message,true);}finally{$("yacyBtn").disabled=false;}});
$("braveBtn").addEventListener("click",()=>$("braveDialog").showModal());$("braveClose").addEventListener("click",()=> $("braveDialog").close());
$("braveCheck").addEventListener("click",async()=>{const b=$("braveCheck");b.disabled=true;status("braveStatus","Brave Core 공개 파일 확인 중…");try{const d=await request("/api/brave",{});status("braveStatus",d.message+(d.sha?" · SHA: "+d.sha:""),d.state==="error");if(d.previous_sha&&d.state==="changed")$("braveStatus").append(document.createTextNode(" · 이전 SHA: "+d.previous_sha));}catch(e){status("braveStatus",e.message,true);}finally{b.disabled=false;}});
$("logoutBtn").addEventListener("click",async()=>{try{await request("/api/auth/logout",{});session="";document.body.replaceChildren();location.replace("/");}catch(e){if($("connection"))status("connection","로그아웃 실패: "+e.message,true);}});
$("shutdownBtn").addEventListener("click",async()=>{
  if(stopping||!window.confirm("쿠글 서버를 종료하시겠습니까? 저장된 문서는 삭제하지 않습니다."))return;
  stopping=true;$("shutdownBtn").disabled=true;
  status("connection","쿠글 종료 요청 중…");
  try{await request("/api/shutdown",{});
    ++logicEpoch;++searchEpoch;
    for(const button of document.querySelectorAll("button"))button.disabled=true;
    status("connection","종료 요청 완료 · 쿠글 프로세스를 정리합니다.");
    status("logicStatus","종료 요청 완료. 서버가 종료되면 이 탭을 닫아도 됩니다.");
  }catch(e){stopping=false;$("shutdownBtn").disabled=false;status("connection","종료 응답을 확인하지 못했습니다. 실행 창에서 Ctrl+C를 누르세요.",true);}
});
$("homeBtn").addEventListener("click",()=>{$("q").value="";$("country").value="";$("field").value="";$("mode").value="saved";search(true);});$("helpBtn").addEventListener("click",()=>$("help").showModal());$("helpClose").addEventListener("click",()=>$("help").close());window.addEventListener("keydown",e=>{if(e.key==="F1"){e.preventDefault();if(!$("help").open)$("help").showModal();}});window.addEventListener("pageshow",e=>{if(e.persisted)location.reload();});renderSelection();initialize();
</script></body></html>"""


# HTTP API: 루프백 전용, 세션 토큰·JSON 크기 제한·명확한 상태 코드.
class KoogleHandler(BaseHTTPRequestHandler):
    server_version = "KOOGLE/1.7.11"
    sys_version = ""
    def log_message(self,fmt,*args):
        # 요청 URL·헤더·본문·계정 원문을 로그에 기록하지 않는다.
        pass
    def log_request(self,code="-",size="-"):
        LOG.info("로컬 HTTP 요청 · 상태 %s",code)
    def reply(self,code,data,typ="application/json",cookie=None):
        if typ=="application/json":
            data=json.dumps(data,ensure_ascii=False)
        body=data.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",typ+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        if cookie is not None: self.send_header("Set-Cookie",cookie)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        try: self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError): pass
    def local_request(self):
        port=self.server.server_port
        if self.headers.get("Host") not in (f"localhost:{port}",f"127.0.0.1:{port}"):
            return False
        if self.headers.get("Sec-Fetch-Site") in ("cross-site","same-site"):
            return False
        origin=self.headers.get("Origin")
        return not origin or origin in (f"http://localhost:{port}",f"http://127.0.0.1:{port}")
    def session_cookie(self):
        from http.cookies import SimpleCookie, CookieError
        try:
            c=SimpleCookie();c.load(self.headers.get("Cookie",""))
            return c[self.server.cookie_name].value if self.server.cookie_name in c else ""
        except (ValueError,KeyError,CookieError):
            return ""
    def cookie_header(self,token,clear=False):
        # 루프백 HTTP 전용. 인터넷 서비스에는 HTTPS+Secure가 필수.
        return f"{self.server.cookie_name}={token}; Path=/; HttpOnly; SameSite=Strict"+("; Max-Age=0" if clear else "")
    def do_GET(self):
        if not self.local_request(): return self.reply(403,{"error":"로컬 접근만 허용됩니다."})
        path=urlsplit(self.path).path
        if self.server.stopping.is_set(): return self.reply(503,{"error":"쿠글 종료 중입니다."})
        csrf=self.server.auth.check(self.session_cookie())
        if path=="/": return self.reply(200,HTML_PAGE if csrf else LOGIN_PAGE,"text/html")
        if path=="/api/health":
            if not csrf: return self.reply(401,{"error":"로그인이 필요합니다."})
            return self.reply(200,{"version":VERSION,"session":csrf,"engine":"Kiwi" if get_kiwi() else "기본 NLP","fetch_engine":active_fetch_mode()})
        if path=="/favicon.ico":
            self.send_response(204);self.end_headers();return
        self.reply(404,{"error":"지원하지 않는 경로입니다."})
    def do_POST(self):
        if not self.local_request():
            return self.reply(403,{"error":"로컬 접근만 허용됩니다."})
        path=urlsplit(self.path).path
        if self.server.stopping.is_set(): return self.reply(503,{"error":"쿠글 종료 중입니다."})
        token=self.session_cookie()
        if path=="/api/auth/login":
            if self.headers.get("X-Koogle-Login")!="1":
                return self.reply(403,{"error":"로그인 요청이 올바르지 않습니다."})
        else:
            csrf=self.server.auth.check(token)
            if not csrf: return self.reply(401,{"error":"로그인이 필요합니다."})
            sent=self.headers.get("X-Koogle-Session","")
            if not sent.isascii() or not secrets.compare_digest(sent,csrf):
                return self.reply(409,{"error":"실행 세션이 변경되었습니다. 페이지를 새로고침하세요."})
        try:
            if self.headers.get_content_type()!="application/json": raise UserError("JSON 요청만 지원합니다.")
            try: length=int(self.headers.get("Content-Length","0"))
            except ValueError: raise UserError("요청 길이가 잘못되었습니다.") from None
            if length<=0 or length>MAX_REQUEST_BYTES: raise UserError("요청 데이터 크기 제한을 초과했거나 비어 있습니다.")
            self.connection.settimeout(10)
            try: data=json.loads(self.rfile.read(length))
            except (json.JSONDecodeError,UnicodeError): raise UserError("올바른 JSON 요청이 아닙니다.") from None
            if not isinstance(data,dict): raise UserError("JSON 객체가 필요합니다.")
            def field(name,limit,default=""):
                val=data.get(name,default)
                if not isinstance(val,str) or len(val)>limit:
                    raise UserError(f"{name} 입력 형식 또는 길이가 잘못되었습니다.")
                return val.strip()
            if path=="/api/auth/login":
                try:
                    user=data.get("user");password=data.get("password")
                    if not isinstance(user,str) or not isinstance(password,str):
                        raise AuthDenied(AUTH_ERROR)
                    new_token,_=self.server.auth.login(user,password)
                except AuthLocked as exc:
                    return self.reply(429,{"error":str(exc)})
                except AuthDenied:
                    return self.reply(401,{"error":AUTH_ERROR})
                except AuthError:
                    return self.reply(503,{"error":"계정 저장소를 사용할 수 없습니다."})
                return self.reply(200,{"state":"authenticated"},cookie=self.cookie_header(new_token))
            if path=="/api/auth/logout":
                self.server.auth.logout(token)
                return self.reply(200,{"state":"logged_out"},cookie=self.cookie_header("",clear=True))
            if path=="/api/shutdown":
                self.server.initiate_shutdown()
                return self.reply(200,{"state":"stopping","message":"쿠글 종료 요청을 받았습니다."})
            if self.server.stopping.is_set(): return self.reply(503,{"error":"쿠글 종료 중입니다."})
            if path=="/api/search":
                return self.reply(200,unified_search(field("query",200),mode=field("mode",10,"all"),yacy_scope=field("scope",10,"local")))
            if path=="/api/yacy": return self.reply(200,check_yacy())
            if path=="/api/github": return self.reply(200,check_github_update())
            if path=="/api/brave": return self.reply(200,check_brave_reference())
            if path=="/api/logic":
                sel=data.get("selected",[])
                if not isinstance(sel,list) or len(sel)>3 or any(not isinstance(x,str) or len(x)>20 for x in sel):
                    raise UserError("문서 선택은 최대 3개의 숫자 문서/R 결과 번호를 사용하세요.")
                if "request_text" in data:
                    if data.get("expr") or data.get("prompt"):
                        raise UserError("통합 요청과 기존 분리 입력은 동시에 보낼 수 없습니다.")
                    return self.reply(200,evaluate_unified_request(field("request_text",MAX_PROMPT_CHARS),sel,field("assist",10,"AUTO"),field("detail",10,"normal")))
                return self.reply(200,evaluate_logic_nlp(field("expr",300),field("prompt",MAX_PROMPT_CHARS),sel,field("detail",10,"normal")))
            if path=="/api/document":
                kid=field("id",20)
                if kid:
                    kid=canonical_id(kid)
                    if not kid.isdigit(): raise UserError("본문 열람은 숫자 문서 번호만 지원합니다.")
                    d,warn=collect_document(SESSION.lookup(kid))
                else:
                    d,warn=open_new_url(field("url",4000)),""
                response=dict(id=d.id,title=d.title,url=d.url,quality=d.quality,warning=warn,row=d.item())
                if data.get("row_only") is not True: response["body"]=d.body
                return self.reply(200,response)
            return self.reply(404,{"error":"지원하지 않는 경로입니다."})
        except UserError as exc:
            return self.reply(422 if not isinstance(exc,FetchError) else 502,{"error":str(exc)})
        except (TimeoutError,ConnectionError):
            return self.reply(408,{"error":"요청 시간이 초과되었습니다."})
        except Exception:
            LOG.exception("HTTP 요청 처리 실패")
            return self.reply(500,{"error":"서버 내부 오류입니다. 실행 창의 로그를 확인하세요."})


class KoogleServer(ThreadingHTTPServer):
    """종료 시 새 요청을 차단하고 서버 소켓 및 처리 중인 요청을 정리."""
    daemon_threads=True
    block_on_close=False
    def __init__(self,address,handler,auth_store,exit_guard=False):
        self.auth=AuthSessions(auth_store)
        self.stopping=threading.Event()
        self._drain=threading.Condition()
        self._active=0
        self._guard_enabled=exit_guard
        self._guard=None
        self._stop_lock=threading.Lock()
        super().__init__(address,handler)
        self.cookie_name=f"koogle_sid_{self.server_port}"
    def process_request(self,request,address):
        with self._drain: self._active+=1
        try: super().process_request(request,address)
        except BaseException:
            with self._drain:
                self._active-=1;self._drain.notify_all()
            raise
    def process_request_thread(self,request,address):
        try: super().process_request_thread(request,address)
        finally:
            with self._drain:
                self._active-=1;self._drain.notify_all()
    def _forced_exit(self):
        # 사용자가 종료 요청한 뒤에만 작동. 현재 쿠글 프로세스만 종료.
        os._exit(2)
    def mark_stopping(self):
        with self._stop_lock:
            if self.stopping.is_set(): return False
            self.stopping.set()
            if self._guard_enabled:
                self._guard=threading.Timer(SHUTDOWN_TIMEOUT,self._forced_exit)
                self._guard.daemon=True;self._guard.start()
            return True
    def initiate_shutdown(self):
        if self.mark_stopping():
            threading.Thread(target=self.shutdown,name="koogle-shutdown",daemon=True).start()
    def wait_for_requests(self,timeout=10.0):
        end=time.monotonic()+timeout
        with self._drain:
            while self._active:
                remaining=end-time.monotonic()
                if remaining<=0:return False
                self._drain.wait(remaining)
        return True


def make_server(port=PORT,exit_guard=False,*,auth_store):
    auth_store.generation()  # 계정 없음/손상 시 서버를 열지 않는다.
    return KoogleServer((HOST,port),KoogleHandler,auth_store,exit_guard=exit_guard)


def create_demo_sources():
    """명시적으로 요청한 경우에만 가상 시험 자료를 추가. 기존 파일 덮어쓰기 없음."""
    LOCAL_REPO_DIR.mkdir(parents=True,exist_ok=True)
    examples={
        "KOOGLE_DEMO_가상자료_A.txt":"[가상 시험용 문서 A — 실제 뉴스가 아닙니다]\n반도체 수출 증가. 자동차 생산 확대. 제조업 투자 지원.",
        "KOOGLE_DEMO_가상자료_B.txt":"[가상 시험용 문서 B — 실제 뉴스가 아닙니다]\n반도체 수출 감소. 배터리 투자 확대. 제조업 연구 지원."
    }
    for name,content in examples.items():
        try:
            with (LOCAL_REPO_DIR/name).open("x",encoding="utf-8") as f:
                f.write(content)
        except FileExistsError:
            pass


# ----------------------------------------------------------------------
# 내장 회귀 테스트: 이 함수는 --self-test에서만 호출됩니다.
# 일반 실행에서는 테스트용 모듈을 로드하지 않고 시험 서버를 시작하지 않습니다.
# ----------------------------------------------------------------------

def run_self_tests():
    """현재 실행 중인 단일 모듈을 임시 디렉터리에서 회귀 검증하고 종료합니다."""
    import sys
    import tempfile
    import shutil
    import subprocess
    import unittest
    from unittest.mock import patch
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    from urllib.parse import parse_qs

    k=sys.modules[__name__]
    print(f"KOOGLE WWW {VERSION} 내장 회귀 테스트 · 사용자 DB 변경 없음",flush=True)

    class FixtureYaCy(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            p=urlsplit(self.path)
            if p.path=="/large":
                body=b"x"*2048
                self.send_response(200);self.send_header("Content-Type","text/plain");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body);return
            if p.path=="/cp949":
                body="한국어 뉴스 본문".encode("cp949")
                self.send_response(200);self.send_header("Content-Type","text/plain; charset=cp949");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body);return
            if p.path=="/redirect_same":
                self.send_response(302);self.send_header("Location","/yacysearch.json?query=redirected");self.end_headers();return
            if p.path=="/redirect":
                self.send_response(302);self.send_header("Location","http://example.com");self.end_headers();return
            if p.path!="/yacysearch.json":
                self.send_error(404);return
            q=parse_qs(p.query)
            if q.get("query")==["empty"]:
                items=[]
            else:
                items=[{"link":"https://example.com/article","title":"반도체 산업",
                        "description":"반도체 수출이 증가했습니다. 투자가 확대되었습니다."}]
            body=json.dumps({"channels":[{"items":items}],"query":q,"host":self.headers.get("Host","")},ensure_ascii=False).encode()
            self.send_response(200);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)


    class ModuleTests(unittest.TestCase):
        def setUp(self):
            self.tmp=tempfile.TemporaryDirectory()
            self.addCleanup(self.tmp.cleanup)
            self.root=Path(self.tmp.name)
            self.setup=patch.multiple(k,DB_PATH=self.root/"test.sqlite3",LOCAL_REPO_DIR=self.root/"sources",SESSION=k.Session(),_KIWI=None,_KIWI_CHECKED=True)
            self.setup.start();self.addCleanup(self.setup.stop)
            self.a=k.SESSION.register("local://sources/a","A","반도체 수출 증가. 자동차 생산 확대.","local_repo","full")
            self.b=k.SESSION.register("local://sources/b","B","반도체 수출 감소. 배터리 투자 확대.","local_repo","full")
            self.c=k.SESSION.register("local://sources/c","C","의료 연구 지원.","local_repo","full")

        def evaluate(self,expr,prompt=""):
            return k.evaluate_logic_nlp(expr,prompt)
        def result(self,d):
            return k.SESSION.lookup(d["result_id"])
        def test_shared_operand_scope(self):
            for expr,prompt,selected,expected in [
                ("1 AND 2","왜?",["1","2"],"1 AND 2"),
                ("","왜?",["1","2"],"1 OR 2"),
                ("","1 AND 2 왜?",["1","2"],"1 AND 2"),
                ("1 AND 2","1번과 2번의 공통점",["1","2"],"1 AND 2"),
                ("","1 AND 2 왜?",[],"1 AND 2"),
                ("1 AND 2 왜?","",["1","2"],"1 AND 2"),
                ("1 OR 2","2026년 10% 전망은?",["1","2"],"1 OR 2")]:
                with self.subTest(expr=expr,prompt=prompt):
                    d=k.evaluate_logic_nlp(expr,prompt,selected)
                    self.assertEqual(d["expr"],expected)
                    self.assertEqual(set(x["id"] for x in d["sources"]),{"1","2"})
            for expr,prompt,selected in [
                ("1 AND 2","3번은 왜?",["1","2"]),
                ("","3번은 왜?",["1","2"]),
                ("","1 AND 3 왜?",["1","2"]),
                ("1 OR 3","왜?",["1","2"]),
                ("1 AND 2","1번은 왜?",["1","2"])]:
                with self.subTest(expr=expr,prompt=prompt),self.assertRaises(k.UserError):
                    k.evaluate_logic_nlp(expr,prompt,selected)

        def test_shared_operand_ui(self):
            for fragment in ['id="promptDocs"','aria-describedby="promptDocs formulaHint"',
                             'function syncPromptDocs()', 'selected.join(" · ")',
                             'id="logicAssist"', 'data-op="AUTO"',
                             '$("prompt").addEventListener("input",()=>syncRequestSelection(false))']:
                self.assertIn(fragment,k.HTML_PAGE)
            self.assertNotIn('id="expr"',k.HTML_PAGE)

        def test_natural_first_planner(self):
            cases=[
                ("왜?",["1","2"],"AUTO","1 OR 2"),
                ("왜?",["1","2"],"AND","1 AND 2"),
                ("공통점은?",["1","2"],"EOR","1 AND 2"),
                ("차이점은?",["1","2"],"AND","1 EOR 2"),
                ("1과 2의 공통점과 차이점을 종합 정리",[],"AND","1 OR 2"),
                ("1 AND 2 수출 전망은?",[],"OR","1 AND 2"),
                ("1 AND 2 2026년 수출 전망은?",[],"AUTO","1 AND 2"),
                ("1 OR 2",[],"AUTO","1 OR 2"),
                ("반도체",["1","2"],"AUTO","1 OR 2"),
                ("2번을 제외하고 1번을 요약해줘",[],"AND","1 NOT 2"),
                ("",["1","2"],"AUTO","1 OR 2"),
                ("왜?",["1","2"],"NOT","1 NOT 2")]
            for raw,ids,assist,expected in cases:
                with self.subTest(raw=raw,assist=assist):
                    result=k.evaluate_unified_request(raw,ids,assist)
                    self.assertEqual(result["expr"],expected)
                    self.assertEqual(result["analysis_plan"]["mode"],"natural_first")
                    self.assertLessEqual(result["reading"]["total_char_count"],2500)
            d=k.evaluate_unified_request("차이점은?",["1","2"],"AND")
            self.assertTrue(any("보조 AND 대신 EOR" in w for w in d["warnings"]))
            d=k.evaluate_unified_request("1 NOT 2 왜?",[],"OR")
            self.assertNotIn("2",d["reading"]["source_ids"])
            self.assertTrue(d["analysis_plan"]["notices"])
            d=k.evaluate_unified_request("2번을 제외하고 1번을 요약해줘",[],"OR")
            self.assertNotIn("2",d["reading"]["source_ids"])
            for raw,ids,assist in [("공통점은?",["1","2"],"NOT"),("1 AND 2 AND 왜?",[],"AUTO"),
                                   ("1 OR",["1","2"],"AUTO"),("3번 왜?",["1","2"],"AUTO"),
                                   ("1 AND 2 왜?",["1","3"],"AUTO"),("왜?",[],"AUTO")]:
                with self.subTest(raw=raw),self.assertRaises(k.UserError):
                    k.evaluate_unified_request(raw,ids,assist)

        def test_hybrid_formula_general_questions(self):
            a=k.SESSION.register("local://sources/infer-a","가상 자료 A","법원은 배상금액으로 3억 5천만 원을 지급하라고 판결했다. 광고 매출은 900억 원이다. 전력 수요는 내년 증가할 전망이다.","local_repo","full")
            b=k.SESSION.register("local://sources/infer-b","가상 자료 B","원고가 요구한 손해배상금은 5억 원이다. 상품 판매액은 800억 원이다. 전력 소비는 공급 절약 정책으로 감소할 전망이다.","local_repo","full")
            formula=f"{a.id} AND {b.id}"
            original=self.result(self.evaluate(formula))
            for expr,prompt in [(formula+" 배상금액은 얼마나될까?",""),("",formula+" 배상금액은 얼마나될까?"),(formula,"배상금액은 얼마나될까?")]:
                d=self.evaluate(expr,prompt)
                text=" ".join(d["reading"]["paragraphs"])+d["reading"]["summary"]
                self.assertEqual(d["expr"],formula)
                self.assertIn("3억 5천만 원",text);self.assertIn("5억 원",text)
                self.assertNotIn("900억 원",text);self.assertNotIn("800억 원",text)
                self.assertIn("판결",text);self.assertIn("요구",text)
                self.assertEqual(set(d["reading"]["source_ids"]),{a.id,b.id})
                self.assertEqual(self.result(d).terms,original.terms)
                self.assertLessEqual(d["reading"]["total_char_count"],2500)
            d=self.evaluate(formula+" 전력 전망은?")
            text=" ".join(d["reading"]["paragraphs"])+d["reading"]["summary"]
            self.assertIn("증가",text);self.assertIn("감소",text)
            self.assertIn("전망",text);self.assertIn("방향",text)
            self.assertNotIn("배상금액으로",text)
            d=self.evaluate(formula+" 우주 여행 비용은?")
            self.assertEqual(d["reading"]["source_ids"],[])
            self.assertIn("확인하지 못했다",d["reading"]["summary"])
            with self.assertRaises(k.UserError): self.evaluate(formula,"1 OR 2 왜?")
            self.assertIsNone(k.split_formula_question("1 AND 2+3",True))
            self.assertIsNone(k.split_formula_question("1 AND 2 AND 왜?",True))

        def test_question_inference_empty_intersection_and_scope(self):
            a=k.SESSION.register("local://sources/infer-c","가상 자료 C","태양광 설비 규모는 20MW이다.","local_repo","full")
            b=k.SESSION.register("local://sources/infer-d","가상 자료 D","태양광발전소는 40MW 용량을 확보했다.","local_repo","full")
            d=self.evaluate(f"{a.id} AND {b.id} 태양광 규모는?")
            text=" ".join(d["reading"]["paragraphs"])+d["reading"]["summary"]
            self.assertIn("20MW",text);self.assertIn("40MW",text)
            self.assertEqual(set(d["reading"]["source_ids"]),{a.id,b.id})
            self.assertEqual(d["keyword_count"],0)
            self.assertTrue(d["reading"]["contextual"])
            d=self.evaluate(f"{a.id} NOT {b.id} 태양광 규모는?")
            self.assertNotIn(b.id,d["reading"]["source_ids"])
            self.assertNotIn("40MW"," ".join(d["reading"]["paragraphs"]))
            d=self.evaluate(f"{a.id} AND {b.id}")
            reused=self.evaluate(d["result_id"],"태양광 규모는?")
            self.assertEqual(reused["reading"]["source_ids"],[])

        def test_numeric_document_ids(self):
            self.assertEqual([self.a.id,self.b.id,self.c.id],["1","2","3"])
            for i in range(4,14):
                doc=k.SESSION.register(f"local://sources/{i}",str(i),"본문","local_repo","full")
                self.assertEqual(doc.id,str(i));self.assertEqual(doc.item()["koogle_no"],i)
            self.assertEqual(k.SESSION.lookup("K-0001"),self.a)
            self.assertEqual(k.parse_expr("K-0001 AND K-0002")[1],"1 AND 2")
            self.assertEqual(k.parse_expr("003")[1],"3")
            with self.assertRaises(k.UserError): k.parse_expr("1.2")
        def test_numeric_natural_prompts(self):
            for p in ["1번과 2번의 공통점","문서 1과 2의 공통점","1과 2의 공통점"]:
                with self.subTest(p=p): self.assertEqual(k.parse_natural(p)[0],"1 AND 2")
            self.assertEqual(k.parse_natural("2026년 수출 10%를 중심으로 요약",["1"])[0],"1")
            self.assertEqual(k.parse_natural("1번에서 2번을 제외")[0],"1 NOT 2")
            self.assertEqual(k.parse_natural("2번을 제외하고 1번을 요약")[0],"1 NOT 2")
            self.assertNotIn("1",k.prompt_without_refs("1번과 2번의 공통점"))
        def test_privacy_query_filter(self):
            a="https://example.com/a?z=%2f&msclkid=abc&z=2&&unknown=hello+world&fbclid=x"
            self.assertEqual(k.normalize_url(a),"https://example.com/a?z=%2f&z=2&&unknown=hello+world")
            for q in ["?signature=abc&fbclid=x","?X-Amz-Credential=a&utm_source=x","?mkt_tok=abc&action=unsubscribe","?token=abc&gclid=x","?igshid=x"]:
                self.assertEqual(k.normalize_url("https://example.com/a"+q),"https://example.com/a"+q)
            self.assertEqual(k.normalize_url("https://www.instagram.com/a?igshid=x&id=7"),"https://www.instagram.com/a?id=7")
            self.assertEqual(k.normalize_url("https://example.com/a?mkt_tok=abc&x=2"),"https://example.com/a?x=2")
            self.assertEqual(k.normalize_url("https://example.com/a?x=2&%66bclid=x"),"https://example.com/a?x=2")
            self.assertEqual(k.strip_tracking_url("https://urldefense.com/a?fbclid=x"),"https://urldefense.com/a?fbclid=x")
        def test_brave_reference_read_only(self):
            a=json.dumps({"type":"file","sha":"a"*40,"content":"untrusted"})
            b=json.dumps({"type":"file","sha":"b"*40,"content":"untrusted"})
            prev=Path(k.__file__).read_bytes()
            with patch.multiple(k,_BRAVE_REF_SHA="",_fetch=lambda *a,**kw:("{}", "")):
                self.assertEqual(k.check_brave_reference()["state"],"error")
                with patch.object(k,"_fetch",side_effect=[(a,""),(a,""),(b,""),("{}", "")]) as mock:
                    self.assertEqual(k.check_brave_reference()["state"],"baseline")
                    self.assertEqual(k.check_brave_reference()["state"],"same")
                    self.assertEqual(k.check_brave_reference()["state"],"changed")
                    self.assertEqual(k.check_brave_reference()["state"],"error")
                    self.assertEqual(k._BRAVE_REF_SHA,"b"*40)
                    self.assertEqual(mock.call_args.args[0],k.BRAVE_CONTENTS_API)
            self.assertEqual(Path(k.__file__).read_bytes(),prev)
        def test_fixed_report_markup(self):
            page=k.HTML_PAGE
            for fragment in ('id="analysisScroll"','overflow:scroll','height:var(--workspace-height)','id="wideReportBtn"','id="reportTools"','id="prompt"','id="braveDialog"'):
                self.assertIn(fragment,page)
        def test_aligned_workspaces(self):
            page=k.HTML_PAGE
            for fragment in ['.layout>.search-results-window,.layout>.right-workspace{height:var(--workspace-height)',
                             'grid-template-columns:minmax(0,1fr) minmax(0,1fr)',
                             'id="analysisWorkspace"','id="logicScroll"','id="conditionsTab"','id="reportTab"',
                             'role="tabpanel" aria-labelledby="conditionsTab"',
                             'role="tabpanel" aria-labelledby="reportTab" hidden',
                             'workspaceScroll','setWorkspaceView("report"',
                             '.workspace-pane[hidden]{display:none!important}']:
                self.assertIn(fragment,page)
            for fragment in ['id="showAnalysisBtn"','id="hideAnalysisBtn"',
                             '$("analysisWindow").scrollIntoView','$("logicPanel").scrollIntoView']:
                self.assertNotIn(fragment,page)
        def test_short_questions(self):
            cases=[("1번은?",[],"1"),("1?",[],"1"),("1번은 왜?",[],"1"),("언제?",["1"],"1"),
                   ("1번과 2번의 차이는?",[],"1 EOR 2"),("공통점?",["1","2"],"1 AND 2"),
                   ("1과 2?",[],"1 OR 2"),("얼마인가?",["1"],"1"),("누가?",["1"],"1")]
            for prompt,ids,expr in cases:
                with self.subTest(prompt=prompt): self.assertEqual(k.parse_natural(prompt,ids)[0],expr)
            self.assertEqual(k.parse_natural("2026년 언제?",["1"])[0],"1")
            with self.assertRaises(k.UserError): k.parse_natural("언제?")
            d=k.evaluate_logic_nlp("","1번은 왜?")
            self.assertIn("확인하지 못했다",d["reading"]["summary"])
            common=k.evaluate_logic_nlp("","1번과 2번의 공통점은?")
            self.assertNotIn("강조한 표현을 직접 확인하지 못했다",common["reading"]["paragraphs"][0])
            self.assertIn("공통으로 나타난 주제",common["reading"]["summary"])
            different=k.evaluate_logic_nlp("","1번과 2번의 차이는?")
            self.assertIn("고유 표현",different["reading"]["summary"])
            self.assertIn("등이 언급된다",different["reading"]["paragraphs"][1])
        def test_reading_lengths_and_sources(self):
            brief=self.evaluate("1")
            self.assertTrue(brief["reading"]["short"])
            self.assertTrue(brief["reading"]["paragraphs"][-1].endswith("…"))
            self.assertNotIn("■ 근거 원문",brief["report"]);self.assertNotIn("■ 자료별 자연어 설명",brief["report"])
            sections=[f"제{i}차 연구 보고서 구간에서 반도체 장비 제조사는 {100+i}억 원의 예산을 확보할 계획입니다. 별도의 연구 과제 {i}번에 지정된 실험 일정과 설비 검토가 진행될 예정입니다." for i in range(25)]
            d=k.SESSION.register("local://sources/long","장문 자료"," ".join(sections),"local_repo","full")
            for detail,cap in [("brief",1000),("normal",2500),("detailed",5000)]:
                result=k.evaluate_logic_nlp(d.id,detail=detail)
                reading=result["reading"];size=len("\n\n".join(reading["paragraphs"]))
                self.assertEqual(size,reading["char_count"]);self.assertGreaterEqual(size,500);self.assertLessEqual(reading["total_char_count"],cap);self.assertEqual(reading["total_char_count"],size+len(reading["summary"])+2)
                self.assertIn(d.id,reading["source_ids"]);self.assertIn(d.url,result["report"])
            self.assertLessEqual(len(d.item()["summary"]),230);self.assertTrue(d.item()["summary"].endswith("…"))
        def test_long_5000_report(self):
            body=" ".join(f"제{i}차 설비 점검에서 연구팀은 반도체 제조 장치 {100+i}건의 성능을 확인했으며 {200+i}억 원의 추가 투자를 검토할 계획이라고 밝혔다." for i in range(145))
            d=k.SESSION.register("local://sources/long5000","상세 연구 자료",body,"local_repo","full")
            result=k.evaluate_logic_nlp(d.id,detail="detailed")
            reading=result["reading"]
            total=len("\n\n".join(reading["paragraphs"]))+len(reading["summary"])+2
            self.assertEqual(total,reading["total_char_count"])
            self.assertGreaterEqual(total,4500);self.assertLessEqual(total,5000)
            self.assertIn(d.url,result["report"])
        def test_checkbox_and_shutdown_markup(self):
            self.assertIn('c.addEventListener("change",()=>toggle(r.koogle_id,c.checked))',k.HTML_PAGE)
            self.assertNotIn('btn("번호 삽입"',k.HTML_PAGE)
            self.assertIn('id="shutdownBtn"',k.HTML_PAGE)
            self.assertIn('request_text:requestText,assist,selected:picked',k.HTML_PAGE)
            self.assertIn('maxlength="5000"',k.HTML_PAGE)
        def test_question_priority_and_operators(self):
            d=k.SESSION.register("local://sources/why","질문 자료","투자 확대는 신규 설비가 필요하기 때문이다. 내년 3월 장비를 설치할 계획이다. 예산은 27억 원이다.","local_repo","full")
            for q,word in [("왜?","때문"),("언제?","3월"),("얼마?","27억")]:
                result=k.evaluate_logic_nlp("",q,[d.id])
                self.assertIn(word,result["reading"]["summary"])
            result=k.evaluate_logic_nlp("1 NOT 2","왜?")
            self.assertNotIn("2",result["reading"]["source_ids"])
        def test_compact_results_ui(self):
            page=k.HTML_PAGE
            for item in ['id="searchResultsScroll"','min-width:590px','--workspace-height:clamp(490px,72vh,820px)','웹 링크 · 출처','요약 정리','row_only:true','d.reading.paragraphs']:
                self.assertIn(item,page)
            for item in ['id="docDialog"','function preview(','jumpEvidence(','section(n,"근거 문장")','d.evidence)']:
                self.assertNotIn(item,page)
        def test_and(self):
            d=self.evaluate("1 AND 2")
            self.assertIn("반도체",d["keywords"]);self.assertIn("수출",d["keywords"]);self.assertNotIn("자동차",d["keywords"])
            self.assertEqual({r["id"] for r in d["evidence"]},{"1","2"})
        def test_or_union(self):
            d=self.evaluate("1 OR 2")
            self.assertTrue({"자동차","배터리","반도체"}.issubset(self.result(d).terms))
        def test_eor(self):
            d=self.evaluate("1 XOR 2")
            self.assertNotIn("반도체",self.result(d).terms);self.assertIn("자동차",self.result(d).terms)
        def test_not(self):
            d=self.evaluate("1 NOT 2")
            self.assertNotIn("반도체",self.result(d).terms);self.assertIn("자동차",self.result(d).terms)
            self.assertTrue(all(r["id"]=="1" for r in d["evidence"]))
        def test_group_and_precedence(self):
            d=self.evaluate("(1 OR 2) NOT 2")
            e=self.evaluate("1 NOT 2")
            self.assertEqual(set(self.result(d).terms),set(self.result(e).terms))
            tree,_,_=k.parse_expr("1 OR 2 AND 3")
            self.assertEqual(tree,("OR","1",("AND","2","3")))
        def test_empty_and(self):
            d=self.evaluate("1 AND 3","자동차")
            self.assertEqual(d["keywords"],[]);self.assertEqual(d["evidence"],[])
        def test_invalid_grammar(self):
            for expr in ["1 AND","(1 OR 2","1)","1 2","1 + 2","NOT 1","1 AND OR 2","1 AND 1 OR 2 NOT 3","0","1 AND junk 2"]:
                with self.subTest(expr=expr),self.assertRaises(k.UserError): self.evaluate(expr)
            self.assertFalse(k.SESSION.results)
        def test_natural_and(self):
            d=self.evaluate("","1과 2의 공통점을 알려줘")
            self.assertEqual(d["expr"],"1 AND 2")
        def test_natural_selected(self):
            d=k.evaluate_logic_nlp("","두 문서를 통합해서 요약해줘",["1","2"])
            self.assertEqual(d["expr"],"1 OR 2")
        def test_natural_compare(self):
            d=self.evaluate("","1과 2의 공통점과 차이점을 비교해줘")
            self.assertIn("반도체",d["comparison"]["common"])
            self.assertIn("자동차",d["comparison"]["exclusive"][0]["keywords"])
            self.assertEqual(d["expr"],"1 OR 2")
        def test_natural_exclusion_direction(self):
            d=self.evaluate("","2번을 제외하고 1번을 요약해줘")
            self.assertEqual(d["expr"],"1 NOT 2")
        def test_natural_ambiguous(self):
            for p in ["공통점 알려줘","1과 2 공통점과 통합","1과 2 제외","1 차이점"]:
                with self.subTest(p=p),self.assertRaises(k.UserError): self.evaluate("",p)
        def test_result_reuse(self):
            r=self.evaluate("1 AND 2")
            result=self.evaluate(r["result_id"]+" OR 3")
            self.assertIn("의료",result["keywords"]);self.assertNotIn("자동차",self.result(result).terms)
        def test_stale_id_never_db_id(self):
            k.store_doc("https://example.com/old","old","테스트", "web","snippet")
            with patch.object(k,"SESSION",k.Session()):
                with self.assertRaises(k.UserError): self.evaluate("1")
        def test_id_stable(self):
            d=k.SESSION.register("https://example.com/a?utm_source=x","title","text","web","snippet")
            e=k.SESSION.register("https://example.com/a","title","본문","web","full")
            self.assertEqual(d.id,e.id);self.assertEqual(e.quality,"full")
            f=k.SESSION.register("https://example.com/a","title","낡은 발췌","web","snippet")
            self.assertEqual(f.body,"본문")
        def test_snapshot_unchanged(self):
            r=self.evaluate("1")
            k.SESSION.register(self.a.url,self.a.title,"다른 새 문서",self.a.kind,"full")
            self.assertIn("자동차",self.result(r).terms)
        def test_demo_metadata_not_evidence(self):
            k.create_demo_sources()
            rows=k.unified_search("",mode="saved")["rows"]
            ids=[r["koogle_id"] for r in rows]
            d=k.evaluate_logic_nlp(" AND ".join(ids))
            self.assertNotIn("아닙니다",d["keywords"])
            self.assertTrue(all("실제 뉴스가 아닙니다" not in r["sentence"] for r in d["evidence"]))
            self.assertIn("실제 뉴스가 아닙니다",k.SESSION.lookup(ids[0]).body)

        def test_demo_no_overwrite(self):
            k.create_demo_sources()
            files=list(k.LOCAL_REPO_DIR.glob("KOOGLE_DEMO_*"))
            self.assertEqual(len(files),2)
            files[0].write_text("사용자 수정 문서",encoding="utf-8")
            k.create_demo_sources()
            self.assertEqual(files[0].read_text(encoding="utf-8"),"사용자 수정 문서")
        def test_local_documents(self):
            k.LOCAL_REPO_DIR.mkdir()
            (k.LOCAL_REPO_DIR/"자료.txt").write_text("반도체 산업 관련 투자입니다.",encoding="utf-8")
            (k.LOCAL_REPO_DIR/"other.txt").write_text("의료 뉴스",encoding="utf-8")
            d=k.unified_search("반도체",mode="saved")
            self.assertEqual(len(d["rows"]),1);self.assertEqual(d["rows"][0]["quality"],"full")
            (k.LOCAL_REPO_DIR/"자료.txt").unlink()
            self.assertFalse(k.unified_search("반도체",mode="saved")["rows"])
        def test_html_and_sentences(self):
            t,b=k.extract_page("<html><head><title>문서</title></head><body><nav>광고</nav><article><p>반도체 수출은 10.2% 증가했습니다. 다음 문장이 있습니다.</p><p>이 문서에서는 숫자를 확인합니다.</p><script>evil()</script></article></body></html>")
            self.assertEqual(t,"문서");self.assertNotIn("evil",b);self.assertNotIn("광고",b);self.assertEqual(len(k.split_sentences(b)),3)
        def test_ddg_redirect_link(self):
            p=k.DuckDuckGoParser();p.feed('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">제목</a><a class="result__snippet">설명 <b>본문</b></a>')
            self.assertEqual(p.results[0]["url"],"https://example.com/a");self.assertEqual(p.results[0]["summary"],"설명 본문")
        def test_rss(self):
            raw='<rss><channel><item><title><![CDATA[한국 & 뉴스]]></title><link>https://example.com/a</link><description><![CDATA[<b>수출</b> 증가]]></description><source>매체</source></item></channel></rss>'
            with patch.object(k,"_fetch",return_value=(raw,"https://example.com")):
                r=k._fetch_google_news("반도체")[0]
            self.assertEqual(r["title"],"한국 & 뉴스");self.assertEqual(r["publisher"],"매체");self.assertEqual(r["summary"],"수출 증가")
        def test_failed_live_not_fake(self):
            with patch.multiple(k,_fetch_google_news=lambda q:[],_fetch_bing_news=lambda q:[],_fetch_duckduckgo_web=lambda q:[],_fetch_wikipedia=lambda q:[],LOCAL_YACY_URL="",LOCAL_SEARXNG_URL=""):
                d=k.unified_search("없는 검색어")
            self.assertEqual(d["rows"],[]);self.assertEqual(d["live_count"],0);self.assertEqual(len(d["links"]),4)
            self.assertTrue(all("koogle_id" not in p for p in d["links"]))
        def test_search_provenance_and_saved_timestamp(self):
            url="https://example.com/verified"
            with patch.object(k.time,"time",return_value=1000):
                first=k.store_doc(url,"반도체 원문","반도체 확인 본문","web","full")
            with patch.object(k.time,"time",return_value=2000):
                with patch.object(k,"SESSION",k.Session()):
                    item=k.cached_documents("반도체")[0]
                    self.assertEqual(item["content_updated"],1000)
                    again=k.store_doc(url,"반도체 발췌","새 발췌","news","snippet")
                    self.assertEqual(again.updated,1000)
                    self.assertEqual(again.body,first.body)
                    self.assertEqual(item["koogle_id"],again.id)

        def test_provider_diagnostics_and_fallback(self):
            item=dict(url="https://example.com/verified",title="반도체",summary="수출 전망",source_kind="web")
            def fail(q): raise k.FetchError("연결 제한")
            with patch.multiple(k,_fetch_google_news=lambda q:[item],_fetch_bing_news=lambda q:[item],_fetch_duckduckgo_web=fail,_fetch_wikipedia=lambda q:[],LOCAL_YACY_URL="",LOCAL_SEARXNG_URL=""):
                d=k.unified_search("반도체")
            self.assertEqual(d["live_count"],1)
            self.assertEqual(d["rows"][0]["retrieval"],"live")
            self.assertIn("content_updated",d["rows"][0])
            self.assertIn("중복",d["providers"][1]["detail"])
            self.assertEqual(d["providers"][2]["state"],"error")
            self.assertEqual(d["providers"][3]["detail"],"검색 결과 없음")
            saved=k.unified_search("반도체",mode="saved")
            self.assertEqual(saved["rows"][0]["retrieval"],"cache")
            self.assertEqual(saved["rows"][0]["koogle_id"],d["rows"][0]["koogle_id"])

        def test_ddg_challenge_not_empty(self):
            with patch.object(k,"_fetch",return_value=('<form id="challenge-form"></form>',"https://duckduckgo.com")):
                with self.assertRaisesRegex(k.FetchError,"자동 접근"):
                    k._fetch_duckduckgo_web("반도체")
            with patch.object(k,"_fetch",return_value=("<p>검색 결과 없음</p>","https://duckduckgo.com")):
                self.assertEqual(k._fetch_duckduckgo_web("반도체"),[])

        def test_direct_url_failure_never_registers(self):
            before=len(k.SESSION.docs)
            with patch.object(k,"_fetch",side_effect=k.FetchError("접근 제한")):
                with self.assertRaises(k.FetchError):
                    k.open_new_url("https://example.com/block")
            self.assertEqual(len(k.SESSION.docs),before)
            self.assertIn("입력한 주소를 새 탭에서 열기",k.HTML_PAGE)
            self.assertIn("미수집 주소는 분석 문서로 등록되지 않습니다.",k.HTML_PAGE)
            self.assertIn("이전 검색 결과",k.HTML_PAGE)
            self.assertIn("resultOrigin(r)",k.HTML_PAGE)

        def test_snippet_failure_is_visible(self):
            doc=k.SESSION.register("https://example.com/a","제목","반도체 수출 증가","web","snippet")
            with patch.object(k,"_fetch",side_effect=k.FetchError("시험 실패")):
                d=self.evaluate(doc.id)
            self.assertEqual(d["sources"][0]["quality"],"snippet");self.assertTrue(d["warnings"])
        def test_private_address_blocked(self):
            with self.assertRaises(k.FetchError): k._fetch("http://127.0.0.1/")
            with self.assertRaises(k.FetchError): k._fetch("file:///etc/passwd")
            self.assertFalse(k.public_ip("100.64.0.1"));self.assertFalse(k.public_ip("::ffff:127.0.0.1"))
        def test_local_yacy_fixture(self):
            server=ThreadingHTTPServer(("127.0.0.1",0),FixtureYaCy)
            self.addCleanup(server.server_close)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.shutdown)
            endpoint=f"http://127.0.0.1:{server.server_port}/yacysearch.json"
            with patch.object(k,"LOCAL_YACY_URL",endpoint):
                self.assertTrue(k.check_yacy()["connected"])
                d=k.unified_search("반도체",mode="yacy")
                self.assertEqual(d["live_count"],1);self.assertEqual(d["rows"][0]["source_kind"],"yacy")
                self.assertEqual(k._fetch_yacy("empty"),[])
                raw,_=k._fetch(endpoint+"?query=hello",allow_local=True)
                self.assertIn("channels",json.loads(raw))
                with self.assertRaises(k.FetchError): k._fetch(endpoint.replace("/yacysearch.json","/redirect"),allow_local=True)
        def test_xnor_two_operands(self):
            d=self.evaluate("1 EAND 2")
            e=self.evaluate("1 AND 2")
            self.assertEqual(set(self.result(d).terms),set(self.result(e).terms))
            self.assertEqual(d["steps"][0]["operation"],"EAND")
        def test_xnor_scope_third_operand(self):
            d=self.evaluate("(1 EAND 2) OR 3")
            self.assertIn("의료",self.result(d).terms)
            self.assertIn("3개",d["steps"][0]["description"])
            self.assertIn("양쪽 모두에 없는",d["steps"][0]["description"])
        def test_unary_not_compatibility(self):
            a=self.evaluate("1 AND NOT 2")
            b=self.evaluate("1 NOT 2")
            self.assertEqual(set(self.result(a).terms),set(self.result(b).terms))
            self.assertTrue(all(r["id"]=="1" for r in a["evidence"]))
        def test_narrative_cites_real_evidence(self):
            d=self.evaluate("1 AND 2")
            refs={x["evidence_id"]:x for x in d["evidence"]}
            self.assertTrue(d["narrative"]["paragraphs"])
            self.assertTrue(d["pairs"])
            self.assertTrue(any(x["kind"]=="차이 확인 필요" for x in d["pairs"]))
            for item in d["narrative"]["documents"]:
                for key in item["references"]:
                    self.assertEqual(refs[key]["id"],item["id"])
                    self.assertIn(refs[key]["sentence"],item["text"])
            self.assertIn("요약 정리",d["report"]);self.assertNotIn("■ 근거 원문",d["report"]);self.assertNotIn("E01",d["report"])
            self.assertIn("local://sources/a",d["report"])
        def test_empty_no_invented_summary(self):
            d=self.evaluate("1 AND 3")
            self.assertFalse(d["narrative"]["highlights"])
            self.assertIn("찾지 못했습니다",d["narrative"]["paragraphs"][0])
            self.assertTrue(all(not x["references"] for x in d["narrative"]["documents"]))
        def test_signals_and_report_size(self):
            doc=k.SESSION.register("local://sources/plans","계획 문서","정부는 투자가 늘지 않았다고 밝혔다. 내년에 10% 확대할 계획이다."+ " 추가 연구를 지원한다."*20,"local_repo","full")
            d=k.evaluate_logic_nlp(doc.id,detail="brief")
            self.assertLessEqual(len(d["evidence"]),3)
            flags={flag for e in d["evidence"] for flag in e["signals"]}
            self.assertIn("부정·제한",flags);self.assertIn("계획·전망",flags)
            self.assertTrue(any("10%" in e["numbers"] for e in d["evidence"]))
        def test_github_read_only(self):
            local=Path(k.__file__).read_bytes()
            raw=json.dumps(dict(type="file",encoding="base64",content=base64.b64encode(local).decode(),sha="test"))
            with patch.object(k,"_fetch",return_value=(raw,"https://api.github.com")) as mock:
                result=k.check_github_update()
                self.assertEqual(result["state"],"same")
                self.assertIn("python/module1/koogle.py", mock.call_args.args[0])
            raw=json.dumps(dict(type="file",encoding="base64",content=base64.b64encode(b"other").decode(),sha="test"))
            with patch.object(k,"_fetch",return_value=(raw,"https://api.github.com")):
                self.assertEqual(k.check_github_update()["state"],"different")
            self.assertEqual(Path(k.__file__).read_bytes(),local)
            with patch.object(k,"_fetch",side_effect=k.FetchError("외부 사이트 HTTP 404")):
                self.assertEqual(k.check_github_update()["state"],"missing")
        def test_fetch_mode_fallback(self):
            with patch.multiple(k,FETCH_MODE="auto",_load_requests=lambda:None):
                self.assertEqual(k.active_fetch_mode(),"stdlib")
                with patch.object(k,"_fetch_stdlib",return_value=("OK","https://example.com")) as f:
                    self.assertEqual(k._fetch("https://example.com")[0],"OK")
                    f.assert_called_once()
            with patch.multiple(k,FETCH_MODE="requests",_load_requests=lambda:None):
                with self.assertRaises(k.FetchError): k.active_fetch_mode()
        @unittest.skipUnless(k._load_requests() is not None,"requests 미설치")
        def test_requests_redirect_size_charset_and_origin(self):
            server=ThreadingHTTPServer(("127.0.0.1",0),FixtureYaCy)
            self.addCleanup(server.server_close)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.shutdown)
            endpoint=f"http://localhost:{server.server_port}"
            with patch.object(k,"FETCH_MODE","requests"):
                raw,final=k._fetch(endpoint+"/redirect_same",allow_local=True)
                self.assertEqual(json.loads(raw)["query"]["query"],["redirected"])
                self.assertEqual(json.loads(raw)["host"],f"localhost:{server.server_port}")
                self.assertEqual(k._fetch(endpoint+"/cp949",allow_local=True)[0],"한국어 뉴스 본문")
                with self.assertRaises(k.FetchError): k._fetch(endpoint+"/redirect",allow_local=True)
                with self.assertRaises(k.FetchError): k._fetch(endpoint+"/yacysearch.json")
                with patch.object(k,"MAX_DOWNLOAD",1024):
                    with self.assertRaisesRegex(k.FetchError,"크기"): k._fetch(endpoint+"/large",allow_local=True)
                with self.assertRaisesRegex(k.FetchError,"HTTP 404"): k._fetch(endpoint+"/missing",allow_local=True)
        @unittest.skipUnless(k._load_requests() is not None and shutil.which("openssl"),"requests 또는 openssl 미설치")
        def test_requests_tls_certificate_host_validation(self):
            cert=self.root/"cert.pem";key=self.root/"key.pem"
            subprocess.run([shutil.which("openssl"),"req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                            "-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost",
                            "-keyout",str(key),"-out",str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            server=ThreadingHTTPServer(("127.0.0.1",0),FixtureYaCy)
            server.handle_error=lambda *args: None  # 의도적인 인증서 불일치 시험의 서버 측 소켓 로그만 생략
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
            server.socket=context.wrap_socket(server.socket,server_side=True)
            self.addCleanup(server.server_close)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.shutdown)
            endpoint=f"https://localhost:{server.server_port}/yacysearch.json"
            raw,_=k._fetch_requests(endpoint,allow_local=True,_test_ca=cert)
            self.assertTrue(json.loads(raw)["channels"])
            with self.assertRaisesRegex(k.FetchError,"인증서"):
                k._fetch_requests(endpoint.replace("localhost","127.0.0.1"),allow_local=True,_test_ca=cert)
            with self.assertRaisesRegex(k.FetchError,"인증서"):
                k._fetch_requests(endpoint,allow_local=True)
        def new_auth(self):
            store=k.AuthStore(self.root/"security")
            u=secrets.token_urlsafe(20);p=secrets.token_urlsafe(32)
            recovery=store.initialize(u,p)
            return store,u,p,recovery

        def signed_in(self,base,store,user,password):
            def get(path,headers=None):
                with urlopen(Request(base+path,headers=headers or {}),timeout=5) as r:
                    return json.load(r)
            request=Request(base+"/api/auth/login",data=json.dumps({"user":user,"password":password}).encode(),
                            headers={"Content-Type":"application/json","X-Koogle-Login":"1"},method="POST")
            with urlopen(request,timeout=5) as r:
                self.assertEqual(json.load(r)["state"],"authenticated")
                cookie=r.headers["Set-Cookie"]
                self.assertIn("HttpOnly",cookie);self.assertIn("SameSite=Strict",cookie)
            cookie=cookie.split(";",1)[0]
            health=get("/api/health",{"Cookie":cookie})
            return cookie,health["session"]

        def test_shutdown_guard_single_arm(self):
            store,_,_,_=self.new_auth()
            server=k.make_server(0,exit_guard=True,auth_store=store);self.addCleanup(server.server_close)
            with patch.object(k.threading,"Timer") as timer:
                self.assertFalse(server.stopping.is_set())
                self.assertTrue(server.mark_stopping());self.assertFalse(server.mark_stopping())
                timer.assert_called_once_with(k.SHUTDOWN_TIMEOUT,server._forced_exit)
                timer.return_value.start.assert_called_once()
        def test_shutdown_endpoint(self):
            store,user,password,_=self.new_auth()
            server=k.make_server(0,auth_store=store);self.addCleanup(server.server_close)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            self.addCleanup(server.shutdown)
            base=f"http://127.0.0.1:{server.server_port}"
            cookie,csrf=self.signed_in(base,store,user,password)
            def post(token):
                req=Request(base+"/api/shutdown",data=b"{}",headers={"Content-Type":"application/json","X-Koogle-Session":token,"Cookie":cookie},method="POST")
                return urlopen(req,timeout=4)
            with self.assertRaises(HTTPError) as e: post("wrong")
            self.assertEqual(e.exception.code,409);self.assertFalse(server.stopping.is_set())
            with post(csrf) as response:self.assertEqual(json.load(response)["state"],"stopping")
            thread.join(4);self.assertFalse(thread.is_alive());self.assertTrue(server.stopping.is_set())
            self.assertTrue(server.wait_for_requests(timeout=3))
        def test_http_real_server(self):
            store,user,password,_=self.new_auth()
            server=k.make_server(0,auth_store=store);self.addCleanup(server.server_close)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start();self.addCleanup(server.shutdown)
            base=f"http://127.0.0.1:{server.server_port}"
            with urlopen(base+"/",timeout=5) as r: self.assertIn("쿠글 보안 로그인",r.read().decode())
            with self.assertRaises(HTTPError) as e: urlopen(base+"/api/health",timeout=5)
            self.assertEqual(e.exception.code,401)
            cookie,csrf=self.signed_in(base,store,user,password)
            def post(path,obj,token=csrf,extra=None):
                h={"Content-Type":"application/json","X-Koogle-Session":token,"Cookie":cookie}
                h.update(extra or {})
                req=Request(base+path,data=json.dumps(obj).encode(),headers=h,method="POST")
                with urlopen(req,timeout=5) as r: return r.status,json.load(r)
            with urlopen(Request(base+"/",headers={"Cookie":cookie}),timeout=5) as r: self.assertIn("KOOGLE WWW v1.7.11",r.read().decode())
            with urlopen(Request(base+"/api/health",headers={"Cookie":cookie}),timeout=5) as r: self.assertEqual(json.load(r)["session"],csrf)
            _,d=post("/api/logic",{"expr":"1 AND 2"});self.assertTrue(d["evidence"]);self.assertTrue(d["narrative"]["paragraphs"]);self.assertTrue(d["steps"])
            _,natural=post("/api/logic",{"request_text":"차이점은?","assist":"AND","selected":["1","2"]})
            self.assertEqual(natural["expr"],"1 EOR 2");self.assertTrue(natural["analysis_plan"]["notices"])
            _,natural=post("/api/logic",{"request_text":"1 AND 2 수출 전망은?","assist":"AUTO"})
            self.assertEqual(natural["expr"],"1 AND 2")
            with self.assertRaises(HTTPError) as conflict:
                post("/api/logic",{"request_text":"공통점은?","assist":"NOT","selected":["1","2"]})
            self.assertEqual(conflict.exception.code,422)
            _,shared=post("/api/logic",{"expr":"1 AND 2","prompt":"수출 전망은?","selected":["1","2"]})
            self.assertEqual(shared["expr"],"1 AND 2")
            self.assertEqual({item["id"] for item in shared["sources"]},{"1","2"})
            with self.assertRaises(HTTPError) as mismatch:
                post("/api/logic",{"expr":"1 AND 2","prompt":"3번은 왜?","selected":["1","2"]})
            self.assertEqual(mismatch.exception.code,422)
            _,mixed=post("/api/logic",{"expr":"1 AND 2 수출 전망은?"})
            self.assertEqual(mixed["expr"],"1 AND 2");self.assertEqual(mixed["reading"]["reasoning"],"question_context")
            _,mixed=post("/api/logic",{"prompt":"1 AND 2 수출은 어떻게 변했을까?"})
            self.assertEqual(mixed["expr"],"1 AND 2")
            _,d=post("/api/document",{"id":"1"});self.assertEqual(d["quality"],"full")
            _,d=post("/api/document",{"id":"1","row_only":True});self.assertNotIn("body",d);self.assertIn("summary",d["row"])
            _,d=post("/api/logic",{"expr":"1","prompt":"가"*5000,"detail":"detailed"});self.assertLessEqual(d["reading"]["total_char_count"],5000)
            for obj,token,extra,code in [
                ({"expr":"1 AND"} ,csrf,None,422),
                ({"expr":"1"},"old",None,409),
                ({"expr":"1"},csrf,{"Origin":"https://evil.example"},403)]:
                with self.assertRaises(HTTPError) as exc: post("/api/logic",obj,token,extra)
                self.assertEqual(exc.exception.code,code)
    
        def test_auth_no_plaintext_and_no_overwrite(self):
            store,user,password,recovery=self.new_auth()
            before=store.path.read_bytes()
            self.assertTrue(all(v.encode() not in before for v in (user,password,recovery)))
            with self.assertRaises(k.AuthError):store.initialize(user,password)
            self.assertEqual(before,store.path.read_bytes())
            self.assertTrue(store.verify(user,password))
            with self.assertRaises(k.AuthDenied):store.verify(user,password+"x")
            with self.assertRaises(k.AuthError):k.make_server(0,auth_store=k.AuthStore(self.root/"missing"))

        def test_auth_recovery_rotation_and_session_expiry(self):
            store,user,password,recovery=self.new_auth()
            sessions=k.AuthSessions(store)
            token,csrf=sessions.login(user,password)
            self.assertEqual(sessions.check(token),csrf)
            with patch.object(k.time,"monotonic",return_value=k.time.monotonic()+k.AUTH_IDLE+1):
                self.assertIsNone(sessions.check(token))
            token,_=sessions.login(user,password)
            replacement=(secrets.token_urlsafe(20),secrets.token_urlsafe(32))
            with self.assertRaises(k.AuthDenied):
                store.verify(code=secrets.token_urlsafe(32),method="recovery",replacement=replacement)
            self.assertIsNotNone(sessions.check(token))
            new_code=store.verify(code=recovery,method="recovery",replacement=replacement)
            self.assertNotEqual(new_code,recovery)
            self.assertIsNone(sessions.check(token))
            with self.assertRaises(k.AuthDenied):store.verify(user,password)
            with self.assertRaises(k.AuthDenied):store.verify(code=recovery,method="recovery",replacement=replacement)
            self.assertTrue(store.verify(*replacement))
            token,csrf=sessions.login(*replacement);sessions.logout(token)
            self.assertIsNone(sessions.check(token))

        def test_auth_change_and_absolute_lifetime(self):
            store,user,password,recovery=self.new_auth()
            session=k.AuthSessions(store)
            old_token,old_csrf=session.login(user,password)
            generation=session.active[session.key(old_token)][0]
            now=k.time.monotonic()
            session.active[session.key(old_token)]=(generation,old_csrf,now-k.AUTH_LIFETIME-1,now)
            self.assertIsNone(session.check(old_token))
            old_token,_=session.login(user,password)
            replacement=(secrets.token_urlsafe(20),secrets.token_urlsafe(32))
            new_code=store.verify(user,password,replacement=replacement)
            self.assertIsNone(session.check(old_token))
            self.assertNotEqual(new_code,recovery)
            self.assertTrue(store.verify(*replacement))
            with self.assertRaises(k.AuthDenied):
                store.verify(code=recovery,method="recovery",replacement=replacement)

        def test_auth_persistent_rate_limit(self):
            store,user,password,_=self.new_auth()
            for _ in range(k.AUTH_ATTEMPTS-1):
                with self.assertRaises(k.AuthDenied):store.verify(user,password+"x")
            with self.assertRaises(k.AuthLocked):store.verify(user,password+"x")
            with self.assertRaises(k.AuthLocked):k.AuthStore(store.directory).verify(user,password)
            with patch.object(k.time,"time",return_value=k.time.time()+k.AUTH_LOCK_SECONDS+1):
                self.assertTrue(store.verify(user,password))

        def test_all_private_routes_require_authentication_and_logout(self):
            store,user,password,_=self.new_auth()
            server=k.make_server(0,auth_store=store);self.addCleanup(server.server_close)
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start();self.addCleanup(server.shutdown)
            base=f"http://127.0.0.1:{server.server_port}"
            def post(path,headers=None,body=None):
                h={"Content-Type":"application/json"};h.update(headers or {})
                return urlopen(Request(base+path,data=json.dumps(body or {}).encode(),headers=h,method="POST"),timeout=5)
            for path in ("/api/search","/api/logic","/api/document","/api/github","/api/brave","/api/yacy","/api/shutdown","/api/auth/logout"):
                with self.assertRaises(HTTPError) as e: post(path)
                self.assertEqual(e.exception.code,401)
            with self.assertRaises(HTTPError) as e:post("/api/auth/login",body={"user":user,"password":password})
            self.assertEqual(e.exception.code,403)
            cookie,csrf=self.signed_in(base,store,user,password)
            with post("/api/auth/logout",{"Cookie":cookie,"X-Koogle-Session":csrf}) as res:
                self.assertIn("Max-Age=0",res.headers["Set-Cookie"])
            with self.assertRaises(HTTPError) as e:post("/api/search",{"Cookie":cookie,"X-Koogle-Session":csrf})
            self.assertEqual(e.exception.code,401)

    suite=unittest.defaultTestLoader.loadTestsFromTestCase(ModuleTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"검증 결과: {result.testsRun-len(result.failures)-len(result.errors)-len(result.skipped)}/{result.testsRun} 통과, "
          f"건너뜀 {len(result.skipped)}, 실패 {len(result.failures)+len(result.errors)}",flush=True)
    return 0 if result.wasSuccessful() else 1


def main():
    global BASE_DIR,DB_PATH,LOCAL_REPO_DIR,LOCAL_YACY_URL,FETCH_MODE
    parser=argparse.ArgumentParser(description="KOOGLE WWW 모듈 1")
    parser.add_argument("--port",type=int,default=PORT)
    parser.add_argument("--auth-dir",type=Path,default=default_auth_dir(),help="별도 계정 전용 폴더 (소스/자료 폴더 밖)")
    auth_actions=parser.add_mutually_exclusive_group()
    auth_actions.add_argument("--setup-auth",action="store_true",help="초기 계정 생성(기존 계정 덮어쓰기 금지)")
    auth_actions.add_argument("--recover-auth",action="store_true",help="복구 코드로 아이디와 비밀번호 재설정")
    auth_actions.add_argument("--change-auth",action="store_true",help="현재 계정 인증 후 계정 및 복구 코드 변경")
    parser.add_argument("--data-dir",type=Path,default=BASE_DIR,help="DB와 sources 폴더의 위치")
    parser.add_argument("--yacy-url",default=LOCAL_YACY_URL,help="로컬 YaCy 검색 JSON API 주소")
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--self-test",action="store_true",help="내장 테스트만 실행하고 종료 (사용자 DB를 수정하지 않음)")
    parser.add_argument("--version",action="version",version=f"KOOGLE WWW {VERSION}")
    parser.add_argument("--fetch-mode",choices=("auto","requests","stdlib"),default="auto",help="웹 문서 수집 엔진 선택")
    parser.add_argument("--demo",action="store_true",help="명시적으로 가상 테스트 문서 2개를 sources 폴더에 추가")
    args=parser.parse_args()
    if not 0<=args.port<=65535: parser.error("포트 범위 오류")
    FETCH_MODE=args.fetch_mode
    try:
        mode=active_fetch_mode()
    except FetchError as exc:
        print(f"KOOGLE 시작 실패: {exc}")
        return 1
    if args.self_test:
        return run_self_tests()
    try:
        auth_store=AuthStore(args.auth_dir)
        security_dir=auth_store.directory.resolve()
        # 사용자 소스 또는 검색 대상에 계정 DB를 포함하지 않는다.
        if security_dir.is_relative_to(Path(__file__).resolve().parent) or security_dir.is_relative_to((args.data_dir.resolve()/"sources")):
            raise AuthError("계정 폴더는 소스 및 검색 자료 폴더 밖의 개인 위치를 사용하세요.")
        if args.setup_auth or args.recover_auth or args.change_auth:
            return account_console(auth_store,"setup" if args.setup_auth else "recover" if args.recover_auth else "change")
        auth_store.generation()
    except (AuthError,OSError,KeyboardInterrupt) as exc:
        print("계정 설정/확인 실패: "+(str(exc) if isinstance(exc,AuthError) else "설정이 중단되었거나 저장소 접근 오류입니다."))
        print("최초 설치: --setup-auth / 계정 분실: --recover-auth / 현재 계정으로 변경: --change-auth")
        return 1
    BASE_DIR=args.data_dir.resolve();BASE_DIR.mkdir(parents=True,exist_ok=True)
    DB_PATH=BASE_DIR/"koogle_m1_v170.sqlite3";LOCAL_REPO_DIR=BASE_DIR/"sources";LOCAL_REPO_DIR.mkdir(exist_ok=True)
    LOCAL_YACY_URL=args.yacy_url.strip()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    try:
        with database(): pass
        if args.demo: create_demo_sources()
        server=make_server(args.port,exit_guard=True,auth_store=auth_store)
    except (OSError,sqlite3.Error,AuthError) as exc:
        print(f"KOOGLE 시작 실패: {exc}\n포트 충돌이면 --port 8792로 재실행하고 데이터 폴더 쓰기 권한을 확인하세요.")
        return 1
    address=f"http://{HOST}:{server.server_port}/"
    print(f"KOOGLE WWW {VERSION} · {address}\n웹 문서 수집 엔진: {mode}\n종료: 화면 종료 버튼 또는 Ctrl+C",flush=True)
    browser_timer=None
    if not args.no_browser:
        browser_timer=threading.Timer(.5,lambda:webbrowser.open(address))
        browser_timer.daemon=True;browser_timer.start()
    # SIGTERM은 서버 스레드에 정리 요청. Ctrl+C는 KeyboardInterrupt 경로로 동일하게 정리.
    previous_term=None
    if threading.current_thread() is threading.main_thread():
        previous_term=signal.signal(signal.SIGTERM,lambda *_:server.initiate_shutdown())
    try:
        server.serve_forever(poll_interval=.2)
    except KeyboardInterrupt:
        print("\nKOOGLE 종료 요청(Ctrl+C)",flush=True)
    finally:
        server.mark_stopping()
        if browser_timer: browser_timer.cancel()
        server.server_close()
        drained=server.wait_for_requests(timeout=10.0)
        if previous_term is not None: signal.signal(signal.SIGTERM,previous_term)
        print("쿠글 서버 소켓 종료 · "+("활성 요청 정리 완료" if drained else "활성 요청 종료 대기 중")+".",flush=True)
        # Python 프로세스가 끝나면 OS가 메모리/CPU/핸들을 회수한다.
        # 비정상 지연된 비데몬 스레드가 남아 있다면 15초 종료 보호 타이머가 현재 프로세스만 정리한다.
    return 0


if __name__=="__main__":
    raise SystemExit(main())
