# -*- coding: utf-8 -*-
# Copyright (c) 2026 SIECO
# SPDX-License-Identifier: MPL-2.0
"""KOOGLE WWW v1.7.1 — 모듈 1 (통합검색·문서·근거 중심 논리연산).
원본 v1.6.4의 검색 제공자, 문서 번호, 로컬 HTTP 실행 방식을 계승합니다.
Python 3.10+ 표준 라이브러리만으로 실행. requests, Kiwi는 선택 사항입니다.
v1.7.1: requests 선택형 수집기, EAND(XNOR), 근거 기반 자연어 보고서, GitHub 업데이트 확인.
기존 GitHub v22 worker/index.js의 논리 신호·EAND 정의를 참조해 Python 모듈로 재구성했습니다.

[Windows 사용법]
  py KOOGLE_Module1_v1_7_1.py
  py KOOGLE_Module1_v1_7_1.py --no-browser --port 8792
  브라우저: http://127.0.0.1:8791/ (포트 옵션 변경 시 해당 포트)
  sources 폴더에 TXT/MD/HTML/CSV/JSON을 넣어 인터넷 없이 시험할 수 있습니다.
  샘플로 시험할 때: py KOOGLE_Module1_v1_7_1.py --demo (가상 예제 문서 2개 생성)
  YaCy를 별도 실행한 후 화면의 'YaCy 연결 확인'을 누르세요.
  기본 YaCy 주소: http://127.0.0.1:8090/yacysearch.json
  다른 로컬 포트: --yacy-url http://127.0.0.1:8091/yacysearch.json
  requests 선택 설치: py -m pip install requests
  requests 사용: py KOOGLE_Module1_v1_7_1.py --fetch-mode requests
  표준 수집기 사용: py KOOGLE_Module1_v1_7_1.py --fetch-mode stdlib
  기본값 auto: requests가 설치되어 있으면 requests, 없으면 표준 수집기 사용.
  Kiwi 선택 설치: py -m pip install kiwipiepy
  자동 시험: py -m unittest -v test_KOOGLE_Module1_v1_7_1

[제약]
  - 원본 koogle_m1.sqlite3을 변경하지 않으며 별도 koogle_m1_v170.sqlite3을 사용합니다.
  - v1.7.0과 같은 DB 파일을 사용합니다(이전 파일과 호환). 두 버전을 같은 포트에서 동시에 실행하지 마세요.
  - 외부 사이트가 거부하거나 JavaScript 동적 본문이면 발췌 또는 원문 링크만 제공합니다.
  - 기본 NLP는 어휘·근거 문장 기반이며 생성형 AI나 사실 검증 엔진이 아닙니다.
  - AND/OR/EOR(XOR)/EAND(XNOR)/이항 NOT(차집합). AND NOT 형식도 지원.
  - EAND와 단항 NOT의 전체집합은 한 논리식에 포함된 피연산자 어휘의 합집합입니다.
  - GitHub 업데이트 확인은 공개 저장소 main의 Python 소스 비교만 수행합니다. 자동 다운로드·실행은 하지 않습니다.
  - 최대 3 피연산자. R 번호는 계산 시점의 근거와 어휘를 보존합니다.
  - YaCy 설치 프로그램은 포함/실행하지 않습니다. 로컬 JSON API만 연결합니다.
  - 검색 제공자 상태는 호출 결과에 따라 표시하며 외부 포털 링크에 K 번호를 부여하지 않습니다.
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
import socket
import sqlite3
import ssl
import threading
import time
import unicodedata
from urllib.parse import parse_qsl, quote, quote_plus, urlencode, urldefrag, urljoin, urlsplit, urlunsplit
import webbrowser
import xml.etree.ElementTree as ET

VERSION = "1.7.1"
HOST, PORT = "127.0.0.1", 8791
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "koogle_m1_v170.sqlite3"
LOCAL_REPO_DIR = BASE_DIR / "sources"
LOCAL_YACY_URL = os.getenv("KOOGLE_YACY_URL", "http://127.0.0.1:8090/yacysearch.json")
LOCAL_SEARXNG_URL = os.getenv("KOOGLE_SEARXNG_URL", "")
SESSION_ID = secrets.token_urlsafe(24)
BROWSER_UA = "KOOGLE/1.7.1 (local personal search; text retrieval)"
FETCH_MODE = "auto"  # auto / requests / stdlib
GITHUB_REPO = "viagnobar-commits/koogle"
GITHUB_PATH = "python/module1/koogle.py"
GITHUB_BRANCH = "main"
MAX_BODY = 60_000
MAX_DOWNLOAD = 1_500_000
MAX_DOCS = 1500
MAX_RESULTS = 200
MAX_OPERANDS = 3
PER_PAGE = 12
TRACKING_PARAMS = {"utm_source","utm_medium","utm_campaign","utm_term","utm_content","fbclid","gclid","mc_cid","mc_eid"}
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


def normalize_url(url: str) -> str:
    raw = urldefrag(str(url).strip()).url
    if raw.startswith("local://sources/"):
        return raw
    if not is_web_url(raw):
        raise UserError("HTTP 또는 HTTPS 주소만 사용할 수 있습니다.")
    p = urlsplit(raw)
    try:
        _ = p.port
    except ValueError:
        raise UserError("웹 주소의 포트가 잘못되었습니다.") from None
    # 원본 서버에서 의미가 달라질 수 있는 쿼리 순서와 값 인코딩을 유지.
    kept = []
    for part in p.query.split("&"):
        if part and parse_qsl(part, keep_blank_values=True) and parse_qsl(part, keep_blank_values=True)[0][0].lower() in TRACKING_PARAMS:
            continue
        if part:
            kept.append(part)
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/", "&".join(kept), ""))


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
        return {"koogle_id":self.id, "koogle_no":int(self.id[2:]), "url":self.url,
                "title":self.title, "summary":self.body[:700], "source":urlsplit(self.url).hostname or "local",
                "source_kind":self.kind,"quality":self.quality}


class Session:
    def __init__(self):
        self.lock = threading.RLock()
        self.docs: dict[str, Document] = {}
        self.urls: dict[str, str] = {}
        self.results = {}
        self.doc_seq = 0
        self.result_seq = 0

    def register(self, url, title, body, kind, quality):
        norm = normalize_url(url)
        with self.lock:
            kid = self.urls.get(norm)
            if not kid:
                if len(self.docs) >= MAX_DOCS:
                    raise UserError("현재 세션 문서 한도에 도달했습니다. 프로그램을 다시 시작하세요.")
                self.doc_seq += 1
                kid = f"K-{self.doc_seq:04d}"
                self.urls[norm] = kid
            old = self.docs.get(kid)
            if old and old.quality == "full" and quality != "full":
                return old
            d = Document(kid, norm, clean_text(title,500) or norm, clean_text(body),kind,quality,time.time())
            self.docs[kid] = d
            return d

    def lookup(self, key):
        with self.lock:
            data = self.docs if key.startswith("K-") else self.results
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
    with database() as c:
        old = c.execute("SELECT title,body,kind,quality FROM documents WHERE url=?", (url,)).fetchone()
        if old and old[3] == "full" and quality != "full":
            title, body, kind, quality = old
        else:
            c.execute("INSERT INTO documents VALUES(?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET title=excluded.title,body=excluded.body,kind=excluded.kind,quality=excluded.quality,updated=excluded.updated",
                      (url,title,body,kind,quality,time.time()))
    return SESSION.register(url,title,body,kind,quality)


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
    return [SESSION.register(u,t,b,k,quality).item() for _,_,u,t,b,k,quality in scored[:limit]]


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
                diagnostics.append(dict(name=name,state="ok" if count else "empty",count=count,detail="" if count else "결과 없음 또는 중복"))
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
    status = f"웹 제공자 신규 응답 {live_count}건 · 로컬/저장 기록 {len(rows)-live_count}건"
    if live_count == 0:
        status += " · 실시간 웹 문서를 확보하지 못했습니다. 외부 검색 링크는 문서 번호 없이 별도로 제공합니다."
    return dict(rows=rows,providers=diagnostics,links=portal_links(q),status=status,warnings=warnings,live_count=live_count)


def collect_document(doc):
    """검색 결과의 원래 URL과 K 번호 유지. 본문 수집 실패 시 발췌 상태를 유지."""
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
TOKEN = re.compile(r"\s*(?:(?P<id>[KR]\s*-?\s*\d{1,9})|(?P<op>EAND|XNOR|EOR|XOR|AND|NOT|OR)\b|(?P<paren>[()]))",re.I)
ID_IN_PROMPT = re.compile(r"(?<![A-Za-z0-9])[KR]\s*-?\s*\d{1,9}(?!\d)",re.I)


def canonical_id(s):
    s = re.sub(r"[\s-]","",s).upper()
    if len(s)<2 or s[0] not in "KR" or not re.fullmatch(r"[0-9]{1,9}",s[1:]) or int(s[1:])<1:
        raise UserError("번호는 K-0001 또는 R-0001 형식이어야 합니다.")
    return f"{s[0]}-{int(s[1:]):04d}"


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
            raise UserError(f"논리식 {pos+1}번째 위치: 인식하지 못하는 표현 '{expr[pos:pos+15]}'. K/R 번호, AND, OR, EOR, EAND, NOT 및 괄호를 사용하세요.")
        if m.group("id"):
            tokens.append(canonical_id(m.group("id")))
        else:
            op = (m.group("op") or m.group("paren")).upper()
            tokens.append({"XOR":"EOR","XNOR":"EAND"}.get(op,op))
        pos=m.end()
    return tokens


def parse_expr(expr):
    tokens = lex(expr)
    operands = [t for t in tokens if t.startswith(("K-","R-"))]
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
        if t.startswith(("K-","R-")): return t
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


def parse_natural(prompt, selected=()):
    prompt=normalize_expr(prompt)
    if not prompt: raise UserError("자연어 요청 또는 논리식을 입력하세요.")
    ids=list(dict.fromkeys(canonical_id(m.group()) for m in ID_IN_PROMPT.finditer(prompt)))
    if not ids:
        ids=list(dict.fromkeys(canonical_id(k) for k in selected))
    if not ids:
        raise UserError("분석할 문서를 먼저 선택하거나 자연어 요청에 K-0001 같은 번호를 명시하세요. 최근 문서를 임의로 고르지 않습니다.")
    if len(ids)>MAX_OPERANDS:
        raise UserError("한 번에 최대 3개 문서/결과를 선택하세요.")
    if len(ids)==1:
        if not re.search(r"요약|정리|설명|알려|핵심|내용|분석|읽어",prompt):
            raise UserError("요약·정리·설명 등 요청 내용을 입력하세요.")
        if re.search(r"공통|차이|비교|제외",prompt):
            raise UserError("비교·공통점·제외 분석에는 문서 또는 결과를 두 개 이상 선택하세요.")
        return ids[0],"선택 문서 요약"
    if re.search(r"제외|빼고|차집합|\bNOT\b",prompt,re.I):
        if len(ids)!=2:
            raise UserError("제외는 두 문서를 사용하세요. 예: K-0001 NOT K-0002")
        # 한국어 앞 문서를 제외할지 순서 해석: 명시적으로 각 번호 바로 뒤 제외 조건.
        excluded=[]
        for m in ID_IN_PROMPT.finditer(prompt):
            if re.match(r"\s*(?:번\s*)?(?:은|는|을|를|의\s*내용을)\s*(?:제외|빼고)",prompt[m.end():]):
                excluded.append(canonical_id(m.group()))
        if len(set(excluded))==1 and excluded[0] in ids:
            other=next(k for k in ids if k!=excluded[0])
            return f"{other} NOT {excluded[0]}","명시된 제외 대상의 어휘 제거"
        raise UserError("제외 대상이 모호합니다. 'K-0001에서 K-0002를 제외' 또는 직접 A NOT B 형식으로 입력하세요.")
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
    elif union or re.search(r"요약|정리|설명|알려",prompt): op,label="OR","선택 문서 통합"
    else: raise UserError("명령 의도가 불명확합니다. 공통점, 차이점, 통합 요약 또는 제외를 명시하세요.")
    return f" {op} ".join(ids),label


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


def evaluate_logic_nlp(expr="",prompt="",selected=(),detail="normal"):
    expr=normalize_expr(expr)
    prompt=clean_text(prompt,500)
    if detail not in ("brief","normal","detailed"):
        raise UserError("보고서 분량을 선택하세요.")
    interpretation="직접 지정"
    if not expr: expr,interpretation=parse_natural(prompt,selected)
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
    focus=set(tokenize(prompt)) - {"공통","차이","연산","결과","직접","선택","요청","문서","자료","해줘","요약해줘","알려줘","중심으로"}
    frequency=Counter(t for ev in value.evidence for t in ev.terms if ev.doc.id in value.terms.get(t,set()))
    keywords=sorted(value.terms,key=lambda t:(-(3*(t in focus)+len(value.terms[t])+min(frequency[t],8)*.3),-len(t),t))[:24]
    rank={t:1+(len(keywords)-i)/len(keywords) for i,t in enumerate(keywords)} if keywords else {}
    evidence=[]
    for ev in value.evidence:
        matched={t for t in ev.terms if ev.doc.id in value.terms.get(t,set())}
        if not matched: continue
        score=(sum(rank.get(t,.25) for t in matched)+2*len(matched&focus))/max(1,len(ev.terms)**.5)
        evidence.append((score,ev,matched))
    evidence.sort(key=lambda x:(-x[0],x[1].doc.id,x[1].text))
    limit={"brief":3,"normal":7,"detailed":12}[detail]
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
    result_id=SESSION.save_result(value)
    source_items=[dict(id=d.id,title=d.title,url=d.url,quality=d.quality) for d in value.docs.values()]
    snippet_ids=[d.id for d in value.docs.values() if d.quality!="full"]
    warnings=list(dict.fromkeys(value.warnings))
    if snippet_ids:
        warnings.append("본문 미확보(검색 발췌만 사용): "+", ".join(snippet_ids))
    if len(used_docs)<len({row[1].doc.id for row in evidence}):
        warnings.append("보고서 분량 제한에 의해 일부 자료의 근거 문장이 표시되지 않았습니다. 상세 분량으로 다시 분석할 수 있습니다.")
    disclaimer="어휘의 포함 여부와 원문 근거에 기반한 규칙형 분석입니다. 동일 주장·사실·인과관계는 검증하지 않습니다."
    lines=[f"쿠글 논리 분석 보고서 {result_id}",f"실행 논리식: {canonical}",f"요청 해석: {interpretation}",
           f"활성 전체집합: {len(universe.terms)}개 어휘 / 결과: {len(value.terms)}개 어휘",
           "", "■ 종합 설명", *narrative["paragraphs"]]
    if steps:
        lines += ["","■ 논리연산 과정"]+[f"{t['expression']}: {t['description']} → {t['count']}개" for t in steps]
    if narrative["highlights"]:
        lines += ["","■ 핵심 요약"]+[f"[{r['id']} / {r['evidence_id']}] {r['text']}" for r in narrative["highlights"]]
    if comparison:
        lines += ["","■ 피연산자 비교 (최종 연산 결과와 별도)","공통 어휘: "+(", ".join(comparison["common"]) or "없음")]
        lines += [f"{r['id']} 고유 어휘: "+(", ".join(r["keywords"]) or "없음") for r in comparison["exclusive"]]
    lines += ["","■ 자료별 자연어 설명"]+[f"[{r['id']}] {r['text']}" for r in narrative["documents"]]
    if pairs: lines += ["","■ 대조할 근거"]+[f"[{r['left']}, {r['right']}] {r['explanation']}" for r in pairs]
    if narrative["takeaways"]: lines += ["","■ 요약 결론 및 확인사항"]+narrative["takeaways"]
    if refs:
        lines += ["","■ 근거 원문"]+[f"[{r['evidence_id']} / {r['id']}] {r['sentence']}"+(" | "+", ".join(r["signals"]) if r["signals"] else "") for r in refs]
    lines += ["","■ 원자료"]+[f"[{r['id']}] {r['title']} ({'본문 추출' if r['quality']=='full' else '검색 발췌'}) — {r['url']}" for r in source_items]
    if warnings: lines+=["","■ 확인할 사항"]+warnings
    lines+=["",disclaimer]
    return dict(expr=canonical,interpretation=interpretation,result_id=result_id,keywords=keywords,
                keyword_count=len(value.terms),universe_count=len(universe.terms),evidence=refs,sources=source_items,
                warnings=warnings,comparison=comparison,steps=steps,narrative=narrative,pairs=pairs,
                disclaimer=disclaimer,detail=detail,engine="Kiwi 형태소 + 어휘 집합" if get_kiwi() else "기본 한국어 어휘 + 집합",
                report="\n".join(lines))


# 웹 화면: 단일 Python 파일에 HTML/CSS/JS 포함. 외부 CDN 불필요.
HTML_PAGE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>KOOGLE WWW v1.7.1</title>
<style>
:root{color-scheme:light;--ink:#172c22;--muted:#53685b;--green:#356b25;--deep:#244e1c;--soft:#eaf3e6;--line:#d7e3d9;--bg:#f2f6f1;--bad:#8b2525}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--bg);font-family:system-ui,"Malgun Gothic",sans-serif;line-height:1.55}button,input,select,textarea{font:inherit;color:inherit}button,a,input,select,textarea{outline-offset:3px}button{cursor:pointer;border:1px solid var(--line);background:white;border-radius:8px;padding:9px 13px;font-weight:650}button:hover{background:var(--soft)}button:disabled{cursor:wait;opacity:.6}.primary{background:var(--green);color:#fff;border-color:var(--green)}.primary:hover{background:var(--deep)}a{color:var(--deep);text-decoration:none}a:hover{text-decoration:underline}header{background:white;border-bottom:1px solid var(--line)}.shell{max-width:1150px;margin:auto;padding:0 22px}.top{display:flex;align-items:center;justify-content:space-between;min-height:68px;gap:14px}.brand{font-size:25px;font-weight:820;letter-spacing:-1.2px;color:var(--deep)}.brand small{font-size:12px;font-weight:650;letter-spacing:0;color:var(--muted);margin-left:10px}.nav{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.light{font-size:12px;color:var(--muted)}main{padding-top:22px;padding-bottom:35px}.panel{background:#fff;border:1px solid var(--line);border-radius:14px;padding:20px;box-shadow:0 3px 10px #193a2010;margin-bottom:14px}.row{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.searchrow{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px}input[type=text],textarea,select{border:1px solid #c9d8cd;border-radius:8px;background:white;padding:10px 12px;min-width:0}input[type=text],textarea{width:100%}textarea{resize:vertical;min-height:76px}select{max-width:100%}.searchrow input{font-size:17px;padding:12px}.filters{margin-top:12px}.grow{flex:1}.status{font-size:13px;padding:10px 0;color:var(--muted);white-space:pre-wrap}.error{color:var(--bad)!important}.providers{display:flex;gap:7px;flex-wrap:wrap}.tag,.kid{display:inline-block;border-radius:6px;padding:3px 7px;font-size:12px;background:var(--soft);color:var(--deep)}.kid{font-family:monospace;font-size:13px;font-weight:700}.tag.bad{background:#f9ebeb;color:var(--bad)}.tag.cache{background:#eef0ee;color:#4d5c50}.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(310px,38%);gap:14px;align-items:start}.side{position:sticky;top:12px}h1,h2,h3,p{margin-top:0}h1{font-size:20px;margin-bottom:12px}h2{font-size:17px;margin-bottom:12px}h3{font-size:15px;margin:15px 0 6px}.item{border-top:1px solid var(--line);padding:16px 0}.item:last-child{padding-bottom:0}.item h3{font-size:17px;line-height:1.4;margin:7px 0;overflow-wrap:anywhere}.item p{margin:6px 0;white-space:pre-wrap;overflow-wrap:anywhere}.url{font-size:12px;color:var(--muted);overflow-wrap:anywhere}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.actions button{padding:5px 9px;font-size:13px}.check{display:inline-flex;gap:6px;align-items:center;font-size:13px;font-weight:650}.selected{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0}.selected button{font-size:12px;padding:4px 7px}.label{font-size:13px;font-weight:650;margin-top:12px;display:block}.operators{margin:8px 0}.operators button{font-family:monospace;font-size:13px;padding:6px 10px}.controls{margin-top:8px}.pager{display:flex;gap:6px;flex-wrap:wrap;margin-top:16px}.pager button{padding:5px 10px}.pager .active{background:var(--green);color:white}.result{border-top:1px solid var(--line);padding-top:12px;margin-top:12px;overflow-wrap:anywhere}.report-window{border-color:#aac6a2}.report-top{padding-bottom:4px}.report-top h2{font-size:21px;margin:0 0 4px;color:var(--deep)}.report-lead{padding:16px 18px;margin:12px 0;background:var(--soft);border-radius:10px;font-size:16px;line-height:1.75}.report-lead p{margin:6px 0}.report-section{border-top:1px solid var(--line);padding-top:15px;margin-top:18px}.report-section h3{font-size:17px;margin:0 0 9px}.report-section p{margin:8px 0;line-height:1.75}.report-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:10px}.report-card{padding:13px;border:1px solid var(--line);border-radius:9px;background:#fff;min-width:0}.report-card p{font-size:14px}.report-card h4{font-size:14px;margin:6px 0}.report-list{padding-left:22px;margin:5px 0}.report-list li{margin:8px 0}.ref-button{font-size:12px;padding:3px 6px;margin-right:5px}.report-stat{font-size:14px;padding:8px 0}.signal{color:#815521;background:#fbf1dc;border-radius:4px;padding:2px 5px;font-size:12px}.evidence:target,.evidence:focus{outline:2px solid var(--green)}.report-sources a{overflow-wrap:anywhere}.evidence{border-left:3px solid #9cbe8c;padding:8px 10px;margin:8px 0;background:#f7faf6;border-radius:4px}.evidence p{margin:5px 0}.result pre{white-space:pre-wrap;font-family:inherit;font-size:13px}.external{display:flex;gap:12px;flex-wrap:wrap;font-size:13px;margin-top:10px}.empty{padding:25px 0;color:var(--muted)}dialog{max-width:min(850px,92vw);width:850px;border:1px solid var(--line);border-radius:12px;padding:20px;color:var(--ink);max-height:85vh}dialog::backdrop{background:#172c2266}#doc-body{white-space:pre-wrap;overflow-wrap:anywhere}details{font-size:13px;margin:10px 0}summary{cursor:pointer;color:var(--deep);font-weight:650}footer{font-size:12px;color:var(--muted)}@media(max-width:820px){.layout{grid-template-columns:1fr}.side{position:static}.shell{padding:0 12px}.panel{padding:15px}.brand small{display:block;margin-left:0}.top{min-height:70px}.searchrow{grid-template-columns:1fr}.searchrow button{width:100%}}
</style></head><body>
<header><div class="shell top"><div class="brand">KOOGLE <small>WWW v1.7.1 · 모듈 1</small></div>
<div class="nav"><button id="homeBtn">홈</button><button id="helpBtn">도움말 (F1)</button><button id="githubBtn">GitHub 확인</button><span class="light" id="connection" role="status">서버 연결 확인 중</span></div></div></header>
<main class="shell">
<section class="panel"><h1>통합검색</h1>
<form id="searchForm"><div class="searchrow"><input id="q" type="text" maxlength="2000" aria-label="검색어 또는 웹 주소" placeholder="검색어 또는 웹 주소 (예: etnews.com)" autocomplete="off"><button class="primary" id="searchBtn">검색</button></div>
<div class="row filters"><select id="mode" aria-label="검색 엔진"><option value="all">통합 웹 + YaCy</option><option value="yacy">YaCy 전용</option><option value="saved">로컬 문서·저장 기록</option></select>
<select id="country" aria-label="국가"><option value="">국가 전체</option><option>한국</option><option>미국</option><option>일본</option><option>중국</option><option>중동</option></select>
<select id="field" aria-label="분야"><option value="">분야 전체</option><option>정치</option><option>외교</option><option>경제</option><option>사회</option><option>문화</option><option>IT</option></select>
<select id="scope" aria-label="YaCy 검색 범위"><option value="local">YaCy 로컬 색인</option><option value="global">YaCy P2P (검색어 전송)</option></select>
<button type="button" id="yacyBtn">YaCy 연결 확인</button><span class="light" id="yacyStatus" role="status"></span></div></form>
<div id="status" class="status" role="status"></div><div id="githubStatus" class="status" role="status" hidden></div><div id="providers" class="providers"></div><div id="external" class="external"></div></section>
<section class="panel report-window" id="analysisWindow" aria-labelledby="analysisTitle" hidden><div class="row report-top"><div class="grow"><h2 id="analysisTitle" tabindex="-1">논리연산 · 자연어 분석 결과</h2><div id="reportMeta" class="light"></div></div><button id="editLogicBtn">조건 수정</button><button id="hideAnalysisBtn">접기</button></div><div id="analysis" class="result"></div></section>
<div class="layout">
<section class="panel"><div class="row"><h2 class="grow" style="margin:0">검색 결과</h2><span id="count" class="light"></span></div><div id="results"></div><nav id="pager" class="pager" aria-label="결과 페이지"></nav></section>
<section class="panel side" id="logicPanel"><h2>출처 기반 논리 분석</h2><p class="light">최대 3개 K(문서) 또는 R(이전 결과) 번호 · 검색 결과에서 선택하세요.</p><div id="selected" class="selected"></div>
<label class="label" for="expr">논리식 (선택)</label><input id="expr" type="text" placeholder="K-0001 AND K-0002" maxlength="300">
<div class="row operators"><button data-op="AND">AND</button><button data-op="OR">OR</button><button data-op="EOR">EOR</button><button data-op="EAND">EAND</button><button data-op="NOT">NOT</button><button data-op="(">(</button><button data-op=")">)</button><button id="clearBtn">초기화</button></div>
<label class="label" for="prompt">자연어 요청</label><textarea id="prompt" maxlength="500" placeholder="선택한 문서의 공통점 또는 차이점을 알려줘"></textarea>
<div class="row controls"><label class="label" for="detail">보고서 분량</label><select id="detail" aria-label="보고서 분량"><option value="brief">간결</option><option value="normal" selected>표준</option><option value="detailed">상세</option></select></div><div class="row controls"><button class="primary grow" id="logicBtn">분석 실행</button><button id="showAnalysisBtn" hidden>결과 보기</button></div>
<details><summary>연산자 안내</summary><p>AND: 공통 어휘 · OR: 합집합 · EOR/XOR: 한쪽에만 포함 · EAND/XNOR: 포함 여부 동일 · NOT: A에서 B 어휘 제외. 괄호 지원.<br>우선순위: NOT → AND → EOR/EAND → OR. EAND/단항 NOT의 범위는 현재 논리식에 포함된 모든 피연산자의 어휘입니다.</p><p>어휘 기반 근거 추출은 문장 의미나 사실 검증과 다릅니다.</p></details>
<div id="logicStatus" class="status" role="status"></div>
</section></div><footer>로컬 실행 · 문서 번호는 프로그램을 다시 시작하면 초기화됩니다.</footer></main>
<dialog id="docDialog"><div class="row"><h2 id="docTitle" class="grow"></h2><button id="docClose">닫기</button></div><div id="docMeta" class="light"></div><div id="docActions" class="actions"></div><div id="doc-body"></div></dialog>
<dialog id="help"><div class="row"><h2 class="grow">모듈 1 사용법</h2><button id="helpClose">닫기</button></div><ol><li>검색어를 입력하거나 주소를 직접 입력합니다. 실제 웹 본문은 사이트 정책/네트워크에 따라 수집되지 않을 수 있습니다.</li><li>YaCy는 별도로 설치하고 실행해야 합니다. 기본 주소는 http://127.0.0.1:8090입니다. 연결 확인 후 YaCy 전용 검색을 선택할 수 있습니다.</li><li>인터넷 없이 실행을 확인하려면 sources 폴더에 TXT 문서를 넣고 로컬 문서·저장 기록으로 검색합니다.</li><li>결과에서 최대 세 문서를 선택하고 “공통점을 알려줘”처럼 요청합니다. 직접 논리식을 입력했다면 그 식을 우선합니다. 결과 창에는 자연어 설명, 연산 단계, 원문 근거와 출처가 나옵니다.</li><li>R 번호를 선택해 후속 연산을 실행합니다. 프로그램 종료 후에는 번호가 초기화됩니다.</li></ol></dialog>
<script>
"use strict";
const $=id=>document.getElementById(id);
let session="",rows=[],page=1,selected=[],searchEpoch=0,logicEpoch=0,previewEpoch=0;
const PAGE=12;
function element(tag,txt,cls){const node=document.createElement(tag);if(txt!==undefined)node.textContent=txt;if(cls)node.className=cls;return node;}
function btn(label,fn,cls){const b=element("button",label,cls);b.type="button";b.addEventListener("click",fn);return b;}
function webLink(url,label){try{const u=new URL(url);if(!["http:","https:"].includes(u.protocol)||u.username||u.password)return element("span",label);}catch{return element("span",label);}const a=element("a",label);a.href=url;a.target="_blank";a.rel="noopener noreferrer";return a;}
function status(id,msg,error=false){const n=$(id);n.textContent=msg;n.classList.toggle("error",error);}
async function request(path,body){const c=new AbortController();const timer=setTimeout(()=>c.abort(),45000);try{const res=await fetch(path,body===undefined?{signal:c.signal}:{method:"POST",headers:{"Content-Type":"application/json","X-Koogle-Session":session},body:JSON.stringify(body),signal:c.signal});let data;try{data=await res.json();}catch{throw Error("서버 응답 형식을 읽을 수 없습니다.");}if(!res.ok)throw Error(data.error||"서버 오류 "+res.status);return data;}catch(e){if(e.name==="AbortError")throw Error("응답 시간 초과. 네트워크와 YaCy 실행 상태를 확인하세요.");throw e;}finally{clearTimeout(timer);}}
async function initialize(){try{const d=await request("/api/health");session=d.session;status("connection","연결됨 · "+d.engine+" · 수집 "+d.fetch_engine);await search(true);}catch(e){status("connection","연결 실패: "+e.message,true);}}
function urlInput(raw){if(/^https?:\/\//i.test(raw))return raw;if(/^(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:\/[^\s]*)?$/i.test(raw))return "https://"+raw;return "";}
async function search(initial=false){const epoch=++searchEpoch;let raw=$("q").value.trim(),mode=initial?"saved":$("mode").value;const direct=!initial?urlInput(raw):"";if(direct){$("searchBtn").disabled=false;await preview({url:direct});return;}
const q=initial?"":[$("country").value,$("field").value,raw].filter(Boolean).join(" ");$("searchBtn").disabled=true;status("status","검색 중… 제공자별 응답을 기다리는 중");$("providers").replaceChildren();$("external").replaceChildren();try{const d=await request("/api/search",{query:q,mode,scope:$("scope").value});if(epoch!==searchEpoch)return;rows=d.rows||[];page=1;status("status",d.status+(d.warnings.length?"\n"+d.warnings.join("\n"):""));for(const p of d.providers){const tag=element("span",p.name+" · "+(p.state==="ok"?p.count+"건":p.state==="empty"?"0건":"연결 실패"),"tag"+(p.state==="error"?" bad":""));tag.title=p.detail||"";$("providers").append(tag);if(p.state==="error"&&p.detail){const detail=element("span",p.name+": "+p.detail,"light");$("providers").append(detail);}}if(d.links.length){$("external").append(element("span","외부 검색 (번호 없음):"));for(const l of d.links)$("external").append(webLink(l.url,l.title));}render();}
catch(e){if(epoch!==searchEpoch)return;rows=[];page=1;render();status("status",e.message,true);}finally{if(epoch===searchEpoch)$("searchBtn").disabled=false;}}
function toggle(id){if(selected.includes(id)){selected=selected.filter(k=>k!==id);}else if(selected.length>=3){status("logicStatus","최대 3개만 선택할 수 있습니다.",true);return;}else{selected.push(id);}status("logicStatus","");renderSelection();render();}
function renderSelection(){const n=$("selected");n.replaceChildren();if(!selected.length)n.append(element("span","선택 없음","light"));for(const id of selected)n.append(btn(id+" ×",()=>toggle(id),"kid"));}
function render(){const body=$("results");body.replaceChildren();$("count").textContent=rows.length+"건";if(!rows.length)body.append(element("p","검색 결과가 없습니다. 검색어를 바꾸거나 YaCy 연결 상태와 로컬 sources 폴더를 확인하세요.","empty"));
for(const r of rows.slice((page-1)*PAGE,page*PAGE)){const d=element("article",undefined,"item");const head=element("div",undefined,"row");head.append(element("span",r.koogle_id,"kid"),element("span",r.source_kind,"tag"),element("span",r.quality==="full"?"본문 추출":"검색 발췌","tag"+(r.quality==="full"?"":" cache")));if(r.retrieval==="cache")head.append(element("span","저장 기록","tag cache"));const h=element("h3");h.append(r.url.startsWith("local://")?btn(r.title,()=>preview(r)):webLink(r.url,r.title));const meta=element("div",[r.publisher,r.date,r.source,r.url].filter(Boolean).join(" · "),"url");
const actions=element("div",undefined,"actions");const choose=element("label",undefined,"check");const c=element("input");c.type="checkbox";c.checked=selected.includes(r.koogle_id);c.disabled=!c.checked&&selected.length>=3;c.setAttribute("aria-label",r.koogle_id+" 선택");c.addEventListener("change",()=>toggle(r.koogle_id));choose.append(c,element("span","분석 선택"));actions.append(choose,btn("본문 열람",()=>preview(r)),btn("번호 삽입",()=>insertToken(r.koogle_id)));
d.append(head,h,meta,element("p",r.summary||"검색 발췌가 없습니다."),actions);body.append(d);}
const pager=$("pager");pager.replaceChildren();const count=Math.ceil(rows.length/PAGE);for(let i=1;i<=count;i++){const b=btn(String(i),()=>{page=i;render();},""+(i===page?"active":""));if(i===page)b.setAttribute("aria-current","page");pager.append(b);}}
function insertToken(t){const e=$("expr");const before=e.value.trim();e.value=(before?before+" ":"")+t+" ";e.focus();}
function addOperator(op){if(["AND","OR","EOR","EAND","NOT"].includes(op)&&!$("expr").value.trim()&&selected.length>=2){if(op==="NOT"&&selected.length!==2){status("logicStatus","NOT은 두 번호를 선택하세요.",true);return;}$("expr").value=selected.join(" "+op+" ");return;}insertToken(op);}
async function preview(r){const epoch=++previewEpoch;const dialog=$("docDialog");$("docTitle").textContent=r.title||r.url;$("docMeta").textContent="본문 수집 중…";$("doc-body").textContent="";$("docActions").replaceChildren();if(r.url&&!r.url.startsWith("local://"))$("docActions").append(webLink(r.url,"원문 열기"));if(!dialog.open)dialog.showModal();try{const d=await request("/api/document",r.koogle_id?{id:r.koogle_id}:{url:r.url});if(epoch!==previewEpoch)return;$("docTitle").textContent=d.title;$("docMeta").textContent=d.id+" · "+(d.quality==="full"?"본문 추출":"검색 발췌")+(d.warning?" · "+d.warning:"");$("doc-body").textContent=d.body||"본문 없음";$("docActions").append(btn(d.id+" 분석 선택",()=>{if(!selected.includes(d.id))toggle(d.id);dialog.close();}),btn(d.id+" 식에 삽입",()=>{insertToken(d.id);dialog.close();}));if(!rows.some(x=>x.koogle_id===d.id)){rows=[d.row,...rows];page=1;}else{rows=rows.map(x=>x.koogle_id===d.id?{...x,...d.row}:x);}render();}catch(e){if(epoch!==previewEpoch)return;$("docMeta").textContent=e.message;$("doc-body").textContent="쿠글이 본문을 확보하지 못했습니다. 원문 열기를 이용해 주세요.";}}
function showReport(scroll=true){
  $("analysisWindow").hidden=false;$("showAnalysisBtn").hidden=false;
  if(scroll){$("analysisTitle").focus({preventScroll:true});$("analysisWindow").scrollIntoView({behavior:"smooth",block:"start"});}
}
function jumpEvidence(id){
  const e=document.getElementById("ev-"+id);
  if(e){e.focus({preventScroll:true});e.scrollIntoView({behavior:"smooth",block:"center"});}
}
function section(parent,title){
  const sec=element("section",undefined,"report-section");sec.append(element("h3",title));parent.append(sec);return sec;
}
function addList(parent,items){
  const list=element("ul",undefined,"report-list");
  for(const item of items)list.append(element("li",item));parent.append(list);
}
function renderReport(d){
  const n=$("analysis");n.replaceChildren();
  $("reportMeta").textContent=d.expr+" · "+d.result_id+" · "+d.engine+" · 총 "+d.universe_count+"개 중 "+d.keyword_count+"개 어휘";
  const tools=element("div",undefined,"row");
  tools.append(
    btn(d.result_id+"로 새 분석",()=>{selected=[d.result_id];$("expr").value="";$("prompt").value="";renderSelection();render();status("logicStatus","이전 결과만 선택했습니다. 다른 문서를 추가하거나 논리식을 입력하세요.");$("logicPanel").scrollIntoView({behavior:"smooth"});}),
    btn("결과 번호 삽입",()=>{insertToken(d.result_id);$("logicPanel").scrollIntoView({behavior:"smooth"});}),
    btn("보고서 복사",async()=>{try{await navigator.clipboard.writeText(d.report);status("reportActionStatus","보고서를 복사했습니다.");}catch{status("reportActionStatus","복사 권한이 없습니다. 보고서 TXT 저장을 이용하세요.",true);}}),
    btn("보고서 TXT 저장",()=>{const blob=new Blob(["\ufeff"+d.report],{type:"text/plain;charset=utf-8"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="KOOGLE_"+d.result_id+"_report.txt";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);})
  );
  n.append(tools);
  const actionStatus=element("div",undefined,"status");actionStatus.id="reportActionStatus";actionStatus.setAttribute("role","status");n.append(actionStatus);
  const lead=element("div",undefined,"report-lead");
  lead.append(element("h3","종합 설명"));
  for(const para of d.narrative.paragraphs)lead.append(element("p",para));
  n.append(lead);
  const hs=section(n,"핵심 요약");
  if(d.narrative.highlights.length){
    for(const r of d.narrative.highlights){
      const line=element("p");line.append(element("strong","["+r.id+"] "),document.createTextNode(r.text+" "),btn(r.evidence_id,()=>jumpEvidence(r.evidence_id),"ref-button"));
      hs.append(line);
    }
  }else hs.append(element("p","결과 어휘와 일치하는 근거 문장이 없습니다."));
  if(d.steps.length){
    const steps=section(n,"논리연산 과정");
    const ol=element("ol",undefined,"report-list");
    for(const t of d.steps){
      const li=element("li");li.append(element("span",t.expression,"kid"),element("p",t.description+" → "+t.count+"개 어휘"));
      if(t.examples.length)li.append(element("div","예: "+t.examples.join(" · "),"light"));ol.append(li);
    }
    steps.append(ol);
  }
  if(d.comparison){
    const c=section(n,"피연산자 비교 (최종 연산 결과와 별도)");
    c.append(element("p","모두에 나타난 어휘 "+d.comparison.common_count+"개: "+(d.comparison.common.join(" · ")||"없음")));
    const grid=element("div",undefined,"report-grid");
    for(const r of d.comparison.exclusive){const card=element("div",undefined,"report-card");card.append(element("span",r.id,"kid"),element("h4","이 피연산자에만 있는 어휘 "+r.count+"개"),element("p",r.keywords.join(" · ")||"없음"));grid.append(card);}
    c.append(grid);
  }
  const doc=section(n,"자료별 자연어 설명");
  for(const r of d.narrative.documents){
    const article=element("article",undefined,"report-card");
    article.append(element("span",r.id,"kid"),element("span",r.quality==="full"?"본문 추출":"검색 발췌","tag cache"),element("span",r.role,"light"),element("h4",r.title),element("p",r.text));
    const refs=element("div",undefined,"row");
    for(const id of r.references)refs.append(btn("근거 "+id,()=>jumpEvidence(id),"ref-button"));
    article.append(refs);doc.append(article);
  }
  if(d.pairs.length){
    const pair=section(n,"공통 표현 및 차이 확인");
    for(const r of d.pairs){
      const card=element("div",undefined,"report-card");
      card.append(element("strong",r.kind),element("p",r.explanation),btn(r.left,()=>jumpEvidence(r.left),"ref-button"),btn(r.right,()=>jumpEvidence(r.right),"ref-button"));
      pair.append(card);
    }
  }
  if(d.narrative.takeaways.length)addList(section(n,"요약 결론 및 확인사항"),d.narrative.takeaways);
  const evidence=section(n,"근거 문장");
  if(!d.evidence.length)evidence.append(element("p","조건에 일치하는 문장이 없습니다.","light"));
  for(const r of d.evidence){
    const box=element("article",undefined,"evidence");box.id="ev-"+r.evidence_id;box.tabIndex=-1;
    const head=element("div",undefined,"row");
    head.append(element("span",r.evidence_id+" · "+r.id,"kid"),element("span",r.quality==="full"?"본문":"발췌","tag cache"));
    for(const sig of r.signals)head.append(element("span",sig,"signal"));
    box.append(head,element("p",r.sentence),element("div","연산 일치: "+r.matched.join(" · "),"light"));
    if(r.numbers.length)box.append(element("div","수치·날짜 표현: "+r.numbers.join(" · "),"light"));
    box.append(r.url.startsWith("local://")?btn(r.title,()=>preview({koogle_id:r.id,title:r.title,url:r.url})):webLink(r.url,r.title));
    evidence.append(box);
  }
  const sources=section(n,"원문 출처");sources.classList.add("report-sources");
  for(const r of d.sources){
    const line=element("p",r.id+" · "+(r.quality==="full"?"본문":"발췌")+" · ");
    line.append(r.url.startsWith("local://")?btn(r.title,()=>preview({koogle_id:r.id,title:r.title,url:r.url})):webLink(r.url,r.title),element("div",r.url,"url"));
    sources.append(line);
  }
  if(d.warnings.length){const w=section(n,"수집 및 분석 제한");for(const msg of d.warnings)w.append(element("p",msg,"error"));}
  n.append(element("p",d.disclaimer,"light"));
}
async function runLogic(){
  const epoch=++logicEpoch;const expr=$("expr").value.trim(),prompt=$("prompt").value.trim();
  if(!expr&&!prompt){status("logicStatus","논리식 또는 자연어 요청을 입력하세요.",true);return;}
  $("logicBtn").disabled=true;
  status("logicStatus","본문 확보 및 근거 분석 중…");
  try{
    const d=await request("/api/logic",{expr,prompt,selected,detail:$("detail").value});
    if(epoch!==logicEpoch)return;
    renderReport(d);
    status("logicStatus","분석 완료 · "+d.result_id);
    showReport();
  }catch(e){
    if(epoch===logicEpoch)status("logicStatus",e.message,true);
  }finally{if(epoch===logicEpoch)$("logicBtn").disabled=false;}
}
$("searchForm").addEventListener("submit",e=>{e.preventDefault();search();});$("logicBtn").addEventListener("click",runLogic);$("clearBtn").addEventListener("click",()=>{logicEpoch++;$("logicBtn").disabled=false;selected=[];$("expr").value="";$("prompt").value="";$("analysisWindow").hidden=true;$("showAnalysisBtn").hidden=true;$("analysis").replaceChildren();status("logicStatus","");renderSelection();render();});
document.querySelectorAll("[data-op]").forEach(b=>b.addEventListener("click",()=>addOperator(b.dataset.op)));
$("showAnalysisBtn").addEventListener("click",()=>showReport());
$("hideAnalysisBtn").addEventListener("click",()=>{$("analysisWindow").hidden=true;$("logicPanel").scrollIntoView({behavior:"smooth"});});
$("editLogicBtn").addEventListener("click",()=>{$("logicPanel").scrollIntoView({behavior:"smooth"});$("expr").focus({preventScroll:true});});
$("githubBtn").addEventListener("click",async()=>{const box=$("githubStatus");box.hidden=false;$("githubBtn").disabled=true;status("githubStatus","공개 GitHub 저장소 소스 확인 중…");try{const d=await request("/api/github",{});status("githubStatus",d.message,d.state==="error");box.append(document.createTextNode(" "),webLink(d.repo,"저장소 열기"),document.createTextNode(" "),webLink(d.source,"소스·변경 확인"));}catch(e){status("githubStatus",e.message,true);}finally{$("githubBtn").disabled=false;}});
$("yacyBtn").addEventListener("click",async()=>{$("yacyBtn").disabled=true;status("yacyStatus","연결 확인 중…");try{const d=await request("/api/yacy",{});status("yacyStatus",d.message,!d.connected);}catch(e){status("yacyStatus",e.message,true);}finally{$("yacyBtn").disabled=false;}});
$("homeBtn").addEventListener("click",()=>{$("q").value="";$("country").value="";$("field").value="";$("mode").value="saved";search(true);});$("helpBtn").addEventListener("click",()=>$("help").showModal());$("helpClose").addEventListener("click",()=>$("help").close());$("docClose").addEventListener("click",()=>$("docDialog").close());window.addEventListener("keydown",e=>{if(e.key==="F1"){e.preventDefault();if(!$("help").open)$("help").showModal();}});renderSelection();initialize();
</script></body></html>"""


# HTTP API: 루프백 전용, 세션 토큰·JSON 크기 제한·명확한 상태 코드.
class KoogleHandler(BaseHTTPRequestHandler):
    server_version = "KOOGLE/1.7.1"
    sys_version = ""
    def log_message(self,fmt,*args):
        LOG.info("%s - %s",self.client_address[0],fmt%args)
    def reply(self,code,data,typ="application/json"):
        if typ=="application/json":
            data=json.dumps(data,ensure_ascii=False)
        body=data.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type",typ+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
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
    def do_GET(self):
        if not self.local_request(): return self.reply(403,{"error":"로컬 접근만 허용됩니다."})
        path=urlsplit(self.path).path
        if path=="/": return self.reply(200,HTML_PAGE,"text/html")
        if path=="/api/health": return self.reply(200,{"version":VERSION,"session":SESSION_ID,"engine":"Kiwi" if get_kiwi() else "기본 NLP","fetch_engine":active_fetch_mode()})
        if path=="/favicon.ico":
            self.send_response(204);self.end_headers();return
        self.reply(404,{"error":"지원하지 않는 경로입니다."})
    def do_POST(self):
        if not self.local_request():
            return self.reply(403,{"error":"로컬 접근만 허용됩니다."})
        if not secrets.compare_digest(self.headers.get("X-Koogle-Session",""),SESSION_ID):
            return self.reply(409,{"error":"실행 세션이 변경되었습니다. 페이지를 새로고침 후 문서 번호를 다시 선택하세요."})
        try:
            if self.headers.get_content_type()!="application/json": raise UserError("JSON 요청만 지원합니다.")
            try: length=int(self.headers.get("Content-Length","0"))
            except ValueError: raise UserError("요청 길이가 잘못되었습니다.") from None
            if length<=0 or length>16384: raise UserError("요청 데이터 크기 제한을 초과했거나 비어 있습니다.")
            self.connection.settimeout(10)
            try: data=json.loads(self.rfile.read(length))
            except (json.JSONDecodeError,UnicodeError): raise UserError("올바른 JSON 요청이 아닙니다.") from None
            if not isinstance(data,dict): raise UserError("JSON 객체가 필요합니다.")
            def field(name,limit,default=""):
                val=data.get(name,default)
                if not isinstance(val,str) or len(val)>limit:
                    raise UserError(f"{name} 입력 형식 또는 길이가 잘못되었습니다.")
                return val.strip()
            path=urlsplit(self.path).path
            if path=="/api/search":
                return self.reply(200,unified_search(field("query",200),mode=field("mode",10,"all"),yacy_scope=field("scope",10,"local")))
            if path=="/api/yacy": return self.reply(200,check_yacy())
            if path=="/api/github": return self.reply(200,check_github_update())
            if path=="/api/logic":
                sel=data.get("selected",[])
                if not isinstance(sel,list) or len(sel)>3 or any(not isinstance(x,str) or len(x)>20 for x in sel):
                    raise UserError("문서 선택은 최대 3개의 K/R 번호를 사용하세요.")
                return self.reply(200,evaluate_logic_nlp(field("expr",300),field("prompt",500),sel,field("detail",10,"normal")))
            if path=="/api/document":
                kid=field("id",20)
                if kid:
                    if not re.fullmatch(r"K-\d{4,9}",kid): raise UserError("본문 열람은 K 문서 번호만 지원합니다.")
                    d,warn=collect_document(SESSION.lookup(kid))
                else:
                    d,warn=open_new_url(field("url",4000)),""
                return self.reply(200,dict(id=d.id,title=d.title,url=d.url,body=d.body,quality=d.quality,warning=warn,row=d.item()))
            return self.reply(404,{"error":"지원하지 않는 경로입니다."})
        except UserError as exc:
            return self.reply(422 if not isinstance(exc,FetchError) else 502,{"error":str(exc)})
        except (TimeoutError,ConnectionError):
            return self.reply(408,{"error":"요청 시간이 초과되었습니다."})
        except Exception:
            LOG.exception("HTTP 요청 처리 실패")
            return self.reply(500,{"error":"서버 내부 오류입니다. 실행 창의 로그를 확인하세요."})


def make_server(port=PORT):
    return ThreadingHTTPServer((HOST,port),KoogleHandler)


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


def main():
    global BASE_DIR,DB_PATH,LOCAL_REPO_DIR,LOCAL_YACY_URL,FETCH_MODE
    parser=argparse.ArgumentParser(description="KOOGLE WWW 모듈 1")
    parser.add_argument("--port",type=int,default=PORT)
    parser.add_argument("--data-dir",type=Path,default=BASE_DIR,help="DB와 sources 폴더의 위치")
    parser.add_argument("--yacy-url",default=LOCAL_YACY_URL,help="로컬 YaCy 검색 JSON API 주소")
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--fetch-mode",choices=("auto","requests","stdlib"),default="auto",help="웹 문서 수집 엔진 선택")
    parser.add_argument("--demo",action="store_true",help="명시적으로 가상 테스트 문서 2개를 sources 폴더에 추가")
    args=parser.parse_args()
    if not 0<=args.port<=65535: parser.error("포트 범위 오류")
    BASE_DIR=args.data_dir.resolve();BASE_DIR.mkdir(parents=True,exist_ok=True)
    DB_PATH=BASE_DIR/"koogle_m1_v170.sqlite3";LOCAL_REPO_DIR=BASE_DIR/"sources";LOCAL_REPO_DIR.mkdir(exist_ok=True)
    LOCAL_YACY_URL=args.yacy_url.strip()
    FETCH_MODE=args.fetch_mode
    try:
        mode=active_fetch_mode()
    except FetchError as exc:
        print(f"KOOGLE 시작 실패: {exc}")
        return 1
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    try:
        with database(): pass
        if args.demo: create_demo_sources()
        server=make_server(args.port)
    except (OSError,sqlite3.Error) as exc:
        print(f"KOOGLE 시작 실패: {exc}\n포트 충돌이면 --port 8792로 재실행하고 데이터 폴더 쓰기 권한을 확인하세요.")
        return 1
    address=f"http://{HOST}:{server.server_port}/"
    print(f"KOOGLE WWW {VERSION} · {address}\n웹 문서 수집 엔진: {mode}\n종료: Ctrl+C",flush=True)
    if not args.no_browser: threading.Timer(.5,lambda:webbrowser.open(address)).start()
    try:
        with server: server.serve_forever()
    except KeyboardInterrupt: print("\nKOOGLE을 종료합니다.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
