# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
# -*- coding: utf-8 -*-
"""
KOOGLE 모듈 1 · 통합 포털 (k19.py, 기본 포트 8791)
================================================================================
[역할]
  - 통합검색(Brave / Google CSE / Wikipedia / 로컬 SQLite FTS5 BM25 색인,
    페이지당 12건 P1~) 및 기본 검색 사이트 전환(Google / Yahoo / Edge)
  - 공개 URL 안전 본문 수집(SSRF·사설IP·위험 리디렉션 차단) 및 FTS5 자동 색인
  - 5슬롯(A~E) 순수 본문 어휘 비교 논리연산(AND / OR / NOT / EOR / EAND) 및
    자카드 유사도(%)·한국어 상세 해설·팝업 창 제공
  - 모듈 2(주식투자 :8792) 및 모듈 5(보안·백신 :8795) 원클릭 연계

[쿠글 가이드-v4 및 웹 리서치 업그레이드 표준 준수]
  1. sys.frozen 단일 실행 파일 고정 경로 유지 · 전 소스 상세 한국어 주석화
  2. 공통 보안 금고(koogle_vault.key) ENC1: 인증 암호화
  3. 전체 풍선 도움말(#koogle-tip) + 상단 ON/OFF 토글 · 대화형 자연어 실행 창
  4. --server 연동 notify_click 자동 업데이트 · 개발자 메일 알림 · /api/shutdown
================================================================================
"""

import argparse
import koogle_errors as guard
import base64
import hashlib
import hmac
import html as html_lib
import ipaddress
import json
import os
import py_compile
import random
import re
import secrets
import shutil
import smtplib
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urljoin, urlsplit

# ==============================================================================
# [1] 기본 경로 설정 (sys.frozen 단일 실행 파일 환경에서도 고정 경로 유지)
# ==============================================================================
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

STATE_PATH = BASE_DIR / "koogle_k19_state.json"
FTS_DB_PATH = BASE_DIR / "koogle_k19_fts.sqlite3"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"
DEV_MAIL_CFG_PATH = BASE_DIR / "koogle_dev_mail_config.json"
DEV_MAIL_QUEUE_PATH = BASE_DIR / "koogle_dev_mail_queue.json"
STAGING_DIR = BASE_DIR / "koogle_staging"
BACKUP_DIR = BASE_DIR / "koogle_backups"

DEFAULT_PORT = 8791
PAGE_SIZE = 12
SERVER_REF = {"server": None}
PORTAL_LOCK = threading.Lock()
UPDATER_STATE = {
    "server_url": "",
    "online": False,
    "update_ready": False,
    "pending_file": "",
    "pending_sha": "",
    "status_msg": "독립 실행 모드",
}

ECOSYSTEM = [
    {"id": "hub", "name": "중앙 허브", "port": 8790},
    {"id": "m1", "name": "모듈 1 · 통합포털", "port": 8791},
    {"id": "m2", "name": "모듈 2 · 주식투자", "port": 8792},
    {"id": "m3", "name": "모듈 3 · 재가요양", "port": 8793},
    {"id": "m4", "name": "모듈 4 · AI 음악", "port": 8794},
    {"id": "m5", "name": "모듈 5 · 보안백신", "port": 8795},
    {"id": "m6", "name": "모듈 6 · 업데이터", "port": 8796},
]


def _atomic_write_json(path: Path, data) -> None:
    guard.write_json(path,data)


# ==============================================================================
# [2] 공통 보안 금고 (koogle_vault.key) 및 ENC1: 인증 암호화
# ==============================================================================
def _ensure_vault_key() -> bytes:
    return guard.vault(VAULT_KEY_PATH)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    """SHA-256 카운터 기반 키스트림을 생성합니다."""
    out = bytearray()
    cnt = 0
    while len(out) < length:
        out.extend(hashlib.sha256(key + nonce + cnt.to_bytes(4, "big")).digest())
        cnt += 1
    return bytes(out[:length])


def vault_encrypt(plain: str) -> str:
    """평문 문자열을 ENC1: 인증 암호화 문자열로 변환합니다."""
    if not plain or plain.startswith("ENC1:"):
        return plain
    key = _ensure_vault_key()
    nonce = secrets.token_bytes(16)
    pt = plain.encode("utf-8")
    ks = _keystream(key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    mac = hmac.new(key, nonce + ct, hashlib.sha256).digest()
    return "ENC1:" + base64.urlsafe_b64encode(nonce + ct + mac).decode("ascii")


def vault_decrypt(token: str) -> str:
    """ENC1: 암호문을 복호화하며 위조/변조 시 빈 문자열을 반환합니다."""
    if not token:
        return ""
    if not token.startswith("ENC1:"):
        return token
    try:
        raw = base64.urlsafe_b64decode(token[5:].encode("ascii"))
        if len(raw) < 48:
            return ""
        nonce, ct, mac = raw[:16], raw[16:-32], raw[-32:]
        key = _ensure_vault_key()
        expected = hmac.new(key, nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(mac, expected):
            return ""
        ks = _keystream(key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
    except Exception:
        return ""


def _default_state() -> dict:
    """모듈 1 기본 상태 구조를 생성합니다."""
    return {
        "default_site": "google",
        "cse_url": "",
        "api_keys": {"brave": "", "google_key": "", "google_cx": ""},
        "recent_queries": [],
        "last_results": [],
        "slots": {k: {"title": "", "url": "", "text": "", "updated_at": ""} for k in ("A", "B", "C", "D", "E")},
        "chat_history": [],
    }


def _load_state() -> dict:
    """koogle_k19_state.json에서 상태를 안전하게 불러옵니다."""
    base = _default_state()
    if STATE_PATH.exists():
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                base["default_site"] = raw.get("default_site") if raw.get("default_site") in ("google", "yahoo", "edge") else "google"
                base["cse_url"] = str(raw.get("cse_url") or "")
                ak = raw.get("api_keys") or {}
                for k in ("brave", "google_key", "google_cx"):
                    base["api_keys"][k] = str(ak.get(k) or "")
                base["recent_queries"] = list(raw.get("recent_queries") or [])[:15]
                base["last_results"] = list(raw.get("last_results") or [])[:60]
                sl = raw.get("slots") or {}
                for k in ("A", "B", "C", "D", "E"):
                    if isinstance(sl.get(k), dict):
                        base["slots"][k] = {
                            "title": str(sl[k].get("title") or ""),
                            "url": str(sl[k].get("url") or ""),
                            "text": str(sl[k].get("text") or ""),
                            "updated_at": str(sl[k].get("updated_at") or ""),
                        }
                base["chat_history"] = list(raw.get("chat_history") or [])[-40:]
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return base


def _save_state(st: dict) -> None:
    """포털 상태를 원자적으로 저장합니다."""
    _atomic_write_json(STATE_PATH, st)


def _append_chat(role: str, text: str) -> list[dict]:
    """대화형 자연어 실행 창 이력을 최대 40건까지 저장합니다."""
    with PORTAL_LOCK:
        st = _load_state()
        hist = list(st.get("chat_history") or [])
        hist.append({"role": role, "text": text, "time": time.strftime("%H:%M:%S")})
        st["chat_history"] = hist[-40:]
        _save_state(st)
        return st["chat_history"]


# ==============================================================================
# [3] SQLite FTS5 + BM25 로컬 고속 검색 색인 엔진
# ==============================================================================
def _fts_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(FTS_DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_fts_db() -> None:
    """수집된 문서와 5슬롯 문서를 색인하는 FTS5 가상 테이블을 초기화합니다."""
    with PORTAL_LOCK:
        conn = _fts_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS docs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_key TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL DEFAULT '',
                    body TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
                    title, body, content='docs', content_rowid='id', tokenize='unicode61'
                );
                CREATE TRIGGER IF NOT EXISTS docs_ai AFTER INSERT ON docs BEGIN
                    INSERT INTO docs_fts(rowid, title, body) VALUES (new.id, new.title, new.body);
                END;
                CREATE TRIGGER IF NOT EXISTS docs_ad AFTER DELETE ON docs BEGIN
                    INSERT INTO docs_fts(docs_fts, rowid, title, body) VALUES('delete', old.id, old.title, old.body);
                END;
                CREATE TRIGGER IF NOT EXISTS docs_au AFTER UPDATE ON docs BEGIN
                    INSERT INTO docs_fts(docs_fts, rowid, title, body) VALUES('delete', old.id, old.title, old.body);
                    INSERT INTO docs_fts(rowid, title, body) VALUES (new.id, new.title, new.body);
                END;
                """
            )
            conn.commit()
        finally:
            conn.close()


def fts_upsert(source_key: str, title: str, url: str, body: str) -> None:
    """문서를 SQLite FTS5 색인에 추가/갱신합니다."""
    if not (body or "").strip():
        return
    with PORTAL_LOCK:
        conn = _fts_conn()
        try:
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """
                INSERT INTO docs (source_key, title, url, body, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_key) DO UPDATE SET
                    title=excluded.title, url=excluded.url, body=excluded.body, updated_at=excluded.updated_at
                """,
                (source_key, title or source_key, url or "", body, now),
            )
            conn.commit()
        finally:
            conn.close()


def fts_search(query: str, limit: int = 12) -> list[dict]:
    """FTS5 MATCH + BM25 랭킹으로 로컬 색인을 고속 검색합니다."""
    q = (query or "").strip()
    if not q:
        return []
    tokens = [re.sub(r'["\'*();:]', "", t) for t in q.split() if t.strip()]
    if not tokens:
        return []
    match_expr = " ".join(f'"{t}"' for t in tokens[:6])
    conn = _fts_conn()
    try:
        rows = conn.execute(
            """
            SELECT d.title, d.url, d.updated_at,
                   snippet(docs_fts, 1, '[', ']', '...', 18) AS snip,
                   bm25(docs_fts, 2.5, 1.2) AS rank
            FROM docs_fts
            JOIN docs d ON d.id = docs_fts.rowid
            WHERE docs_fts MATCH ?
            ORDER BY rank ASC
            LIMIT ?
            """,
            (match_expr, limit),
        ).fetchall()
        return [
            {
                "title": r["title"],
                "url": r["url"],
                "snippet": r["snip"],
                "source": "로컬FTS5",
                "rank": round(float(r["rank"]), 3),
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]
    except Exception:
        # 특수 질의 fallback: LIKE 검색
        like = f"%{tokens[0]}%"
        rows = conn.execute(
            "SELECT title, url, substr(body, 1, 220) AS snip, updated_at FROM docs WHERE title LIKE ? OR body LIKE ? LIMIT ?",
            (like, like, limit),
        ).fetchall()
        return [
            {"title": r["title"], "url": r["url"], "snippet": r["snip"], "source": "로컬DB", "rank": 0.0, "updated_at": r["updated_at"]}
            for r in rows
        ]
    finally:
        conn.close()


# ==============================================================================
# [4] 공개 URL 안전 본문 수집 (SSRF · 사설IP · 위험 리디렉션 차단)
# ==============================================================================
def _is_safe_public_url(url_str: str) -> tuple[bool, str]:
    """사설 IP·루프백·메타데이터 주소 및 비HTTP 스킴 접근을 차단합니다."""
    try:
        u = urlsplit((url_str or "").strip())
    except Exception:
        return False, "URL 구문을 해석할 수 없습니다."
    if u.scheme not in ("http", "https"):
        return False, "http 또는 https 공개 주소만 허용됩니다."
    host = (u.hostname or "").strip().lower()
    if not host or host in ("localhost", "ip6-localhost"):
        return False, "로컬 호스트 주소는 보안상 차단됩니다."
    if u.username or u.password:
        return False, "인증 정보(@)가 포함된 URL은 차단됩니다."
    try:
        # Drive k19-v2의 추가 IP 범위 점검 아이디어를 RC11 검사에 통합.
        # DNS가 실패하거나 응답이 비어 있으면 허용하지 않는다.
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        if not infos:
            return False, "도메인 DNS 응답이 없습니다."
        for info in infos:
            ip_obj = ipaddress.ip_address(info[4][0].split("%")[0])
            mapped = getattr(ip_obj, "ipv4_mapped", None)
            if mapped is not None:
                ip_obj = mapped
            if (not ip_obj.is_global or ip_obj.is_multicast or
                    ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or
                    ip_obj.is_reserved or ip_obj.is_unspecified):
                return False, f"비공개 또는 특수 네트워크 IP({ip_obj}) 접근은 차단됩니다."
    except socket.gaierror:
        return False, f"도메인 DNS를 확인할 수 없습니다: {host}"
    except Exception as e:
        return False, f"URL 검증 오류: {e}"
    return True, "OK"


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """리디렉션 대상 URL도 공개 IP인지 매 단계 검증합니다."""
    max_redirections = 5
    max_repeats = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        abs_url = urljoin(req.full_url, newurl)
        ok, reason = _is_safe_public_url(abs_url)
        if not ok:
            raise urllib.error.URLError(f"위험 리디렉션 차단: {reason}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _extract_html_text(raw_html: str) -> tuple[str, str]:
    """HTML에서 제목과 본문 순수 텍스트를 추출합니다."""
    m_t = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    title = html_lib.unescape(re.sub(r"\s+", " ", m_t.group(1))).strip() if m_t else ""
    cleaned = re.sub(r"<(script|style|noscript|svg|nav|footer)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    text = html_lib.unescape(re.sub(r"\s+", " ", cleaned)).strip()
    return title, text


def fetch_public_url(url_str: str, save_slot: str = "") -> dict:
    """공개 URL 본문을 안전하게 수집해 FTS5 색인 및 선택 슬롯에 저장합니다."""
    url_str = (url_str or "").strip()
    ok, reason = _is_safe_public_url(url_str)
    if not ok:
        return {"ok": False, "error": reason}
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(url_str, headers={"User-Agent": "KOOGLE-Portal/1.0"})
    try:
        with opener.open(req, timeout=8.0) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if not any(t in ctype for t in ("text/", "html", "json", "xml", "plain")):
                return {"ok": False, "error": f"텍스트/HTML 문서가 아닙니다 ({ctype})."}
            raw = resp.read(512_000)
            enc = "utf-8"
            m_enc = re.search(r"charset=([A-Za-z0-9_\-]+)", ctype)
            if m_enc:
                enc = m_enc.group(1)
            decoded = raw.decode(enc, errors="ignore")
            title, text = _extract_html_text(decoded)
            if not title:
                title = urlsplit(url_str).netloc
            text = text[:12000]
            fts_upsert(f"url:{url_str}", title, url_str, text)
            if save_slot in ("A", "B", "C", "D", "E"):
                save_to_slot(save_slot, title, url_str, text)
            return {
                "ok": True,
                "title": title,
                "url": url_str,
                "text": text,
                "chars": len(text),
                "message": f"✅ '{title}' 본문 {len(text):,}자 수집 및 FTS5 색인 완료",
            }
    except Exception as e:
        return {"ok": False, "error": f"본문 수집 실패: {e}"}


# ==============================================================================
# [5] 통합검색 엔진 (Brave / Google CSE / Wikipedia / 로컬 FTS5, 페이지당 12건)
# ==============================================================================
def _http_get_json(url: str, headers: dict | None = None, timeout: float = 5.0) -> dict:
    """외부 검색 API에서 JSON 응답을 안전하게 조회합니다."""
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "KOOGLE-Portal/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _search_wikipedia(query: str, limit: int = 8) -> list[dict]:
    """API 키 없이 동작하는 공개 Wikipedia API 검색입니다."""
    out = []
    for lang in ("ko", "en"):
        if len(out) >= limit:
            break
        host = f"{lang}.wikipedia.org"
        u = f"https://{host}/w/api.php?action=query&list=search&srsearch={quote(query)}&format=json&utf8=1&srlimit=6"
        try:
            data = _http_get_json(u, timeout=4.0)
            for item in (data.get("query") or {}).get("search", []):
                title = item.get("title", "")
                snip = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
                out.append({
                    "title": title,
                    "url": f"https://{host}/wiki/{quote(title.replace(' ', '_'))}",
                    "snippet": html_lib.unescape(snip),
                    "source": f"Wikipedia({lang})",
                })
        except Exception:
            pass
    return out[:limit]


def build_default_site_url(site: str, query: str, cse_url: str = "") -> str:
    """선택된 기본 사이트(Google/CSE · Yahoo · Edge) 검색 URL을 생성합니다."""
    q = quote((query or "").strip())
    if site == "yahoo":
        return "https://" + "search.yahoo.com" + "/search?p=" + q
    if site == "edge":
        return "https://" + "www.bing.com" + "/search?q=" + q
    if cse_url.strip():
        sep = "&" if "?" in cse_url else "?"
        return f"{cse_url.strip()}{sep}q={q}" if "q=" not in cse_url else cse_url.strip()
    return "https://" + "www.google.com" + "/search?q=" + q


def unified_search(query: str, page: int = 1) -> dict:
    """통합검색을 수행해 페이지당 12건(P1~) 결과를 반환하고 FTS5에 색인합니다."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "검색어를 입력하세요."}
    page = max(1, int(page or 1))
    st = _load_state()
    ak = st["api_keys"]
    brave_k = vault_decrypt(ak.get("brave", ""))
    g_key = vault_decrypt(ak.get("google_key", ""))
    g_cx = vault_decrypt(ak.get("google_cx", ""))

    results = []
    results.extend(fts_search(q, limit=6))
    if g_key and g_cx:
        try:
            g_host = "www.googleapis." + "com"
            u = f"https://{g_host}/customsearch/v1?key={quote(g_key)}&cx={quote(g_cx)}&q={quote(q)}&num=10"
            data = _http_get_json(u)
            for x in data.get("items", []):
                results.append({"title": x.get("title", ""), "url": x.get("link", ""), "snippet": x.get("snippet", ""), "source": "Google CSE"})
        except Exception:
            pass
    if brave_k:
        try:
            b_host = "api.search." + "brave.com"
            u = f"https://{b_host}/res/v1/web/search?q={quote(q)}&count=12"
            data = _http_get_json(u, headers={"Accept": "application/json", "X-Subscription-Token": brave_k})
            for x in (data.get("web") or {}).get("results", []):
                results.append({"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("description", ""), "source": "Brave"})
        except Exception:
            pass
    results.extend(_search_wikipedia(q, limit=12))

    seen = set()
    uniq = []
    for item in results:
        key = item.get("url") or item.get("title")
        if not key or key in seen:
            continue
        seen.add(key)
        uniq.append(item)
        fts_upsert(f"search:{key}", item.get("title", ""), item.get("url", ""), item.get("snippet", ""))

    if not uniq:
        uniq.append({
            "title": f"'{q}' 웹 검색 바로가기 ({st['default_site'].upper()})",
            "url": build_default_site_url(st["default_site"], q, st["cse_url"]),
            "snippet": "오프라인 상태이거나 API 키가 아직 등록되지 않았습니다. 위 기본 사이트 검색으로 바로 열거나 공개 URL을 수집해 FTS5에 저장하세요.",
            "source": "안내",
        })

    total = len(uniq)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, total_pages)
    sliced = uniq[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]

    with PORTAL_LOCK:
        cur = _load_state()
        rq = [q] + [x for x in cur["recent_queries"] if x != q]
        cur["recent_queries"] = rq[:15]
        cur["last_results"] = uniq[:60]
        _save_state(cur)

    return {
        "ok": True,
        "query": q,
        "page": page,
        "total_pages": total_pages,
        "total": total,
        "items": sliced,
        "page_items": uniq,
    }


# ==============================================================================
# [6] 5슬롯(A~E) 관리 및 순수 본문 어휘 논리연산 (AND / OR / NOT / EOR / EAND)
# ==============================================================================
NOISE_WORDS = {
    "http", "https", "www", "com", "net", "org", "co", "kr", "html", "뉴스", "기사", "출처",
    "기자", "무단", "전재", "배포", "금지", "저작권", "월요일", "화요일", "수요일", "목요일",
    "금요일", "토요일", "일요일", "오전", "오후", "오늘", "어제", "내일", "및", "등", "수",
    "있는", "하는", "되는", "있다", "한다", "이다", "the", "and", "for", "with", "that", "this",
}


def save_to_slot(slot_id: str, title: str, url: str, text: str) -> dict:
    """A~E 슬롯에 문서를 저장하고 FTS5 색인에 등록합니다."""
    sid = (slot_id or "A").upper()
    if sid not in ("A", "B", "C", "D", "E"):
        return {"ok": False, "error": "슬롯은 A~E 중 하나여야 합니다."}
    txt = (text or "").strip()
    if not txt:
        return {"ok": False, "error": "슬롯에 저장할 본문이 비어 있습니다."}
    with PORTAL_LOCK:
        st = _load_state()
        st["slots"][sid] = {
            "title": (title or f"슬롯 {sid} 문서").strip(),
            "url": (url or "").strip(),
            "text": txt[:12000],
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        _save_state(st)
    fts_upsert(f"slot:{sid}", title or f"슬롯 {sid}", url, txt)
    return {"ok": True, "slot": sid, "message": f"슬롯 {sid}에 '{title}' 저장 및 FTS5 색인 완료"}


def _extract_pure_vocab(text: str) -> list[str]:
    """출처·날짜·요일·URL·불용어를 제외한 순수 본문 핵심 어휘 목록을 추출합니다."""
    cleaned = re.sub(r"https?://\S+", " ", text or "")
    cleaned = re.sub(r"\b20\d{2}[-./]\d{1,2}[-./]\d{1,2}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", " ", cleaned)
    tokens = re.findall(r"[가-힣]{2,}|[A-Za-z][A-Za-z0-9_]{2,}", cleaned)
    out = []
    for t in tokens:
        low = t.lower()
        if low in NOISE_WORDS or low.isdigit():
            continue
        out.append(low)
    return out


def run_slot_logic(slot_ids: list[str], op: str) -> dict:
    """선택한 슬롯(2개 이상)의 순수 본문 어휘에 AND/OR/NOT/EOR/EAND 논리연산을 수행합니다."""
    op = (op or "AND").upper().strip()
    if op not in ("AND", "OR", "NOT", "EOR", "EAND"):
        return {"ok": False, "error": f"지원하지 않는 연산자입니다: {op}"}
    ids = [s.upper() for s in (slot_ids or []) if s.upper() in ("A", "B", "C", "D", "E")]
    ordered = []
    for s in ids:
        if s not in ordered:
            ordered.append(s)
    if len(ordered) < 2:
        return {"ok": False, "error": "논리연산을 수행할 슬롯을 2개 이상 선택하세요."}

    st = _load_state()
    slots = st["slots"]
    vocab_map = {}
    freq_map = {}
    titles = {}
    for sid in ordered:
        raw_t = slots[sid].get("text", "").strip()
        if not raw_t:
            return {"ok": False, "error": f"슬롯 {sid}가 비어 있습니다. 먼저 검색 결과나 본문을 담아주세요."}
        toks = _extract_pure_vocab(raw_t)
        vocab_map[sid] = set(toks)
        for tk in toks:
            freq_map[tk] = freq_map.get(tk, 0) + 1
        titles[sid] = slots[sid].get("title") or f"슬롯 {sid}"

    sets = [vocab_map[s] for s in ordered]
    union_set = set().union(*sets)
    inter_set = set.intersection(*sets)
    jaccard = round((len(inter_set) / max(1, len(union_set))) * 100.0, 1)

    if op == "AND":
        res_set = inter_set
        op_desc = "모든 선택 슬롯에 공통으로 등장한 교집합 핵심어"
    elif op == "OR":
        res_set = union_set
        op_desc = "선택한 슬롯 전체를 포괄하는 합집합 어휘"
    elif op == "NOT":
        base = sets[0]
        others = set().union(*sets[1:])
        res_set = base - others
        op_desc = f"기준 슬롯({ordered[0]})에만 존재하고 다른 슬롯({', '.join(ordered[1:])})에는 없는 고유 어휘"
    elif op == "EOR":
        res_set = {w for w in union_set if sum(1 for s in sets if w in s) == 1}
        op_desc = "각 슬롯에만 단독으로 등장해 서로 차별화되는 배타적(EOR) 어휘"
    else:
        res_set = union_set - inter_set
        op_desc = "전부 겹치지 않고 일부 슬롯 간 차이를 드러내는(EAND) 비교 어휘"

    sorted_words = sorted(res_set, key=lambda w: (-freq_map.get(w, 0), w))[:40]
    counts_txt = " · ".join(f"{sid}({len(vocab_map[sid])}어휘)" for sid in ordered)
    title_txt = " vs ".join(f"[{sid}] {titles[sid]}" for sid in ordered)

    explanation = (
        f"🧩 논리연산 [{op}] 분석 결과\n"
        f"• 비교 슬롯: {title_txt}\n"
        f"• 순수 본문 어휘 수: {counts_txt}\n"
        f"• 슬롯 간 자카드 유사도: {jaccard}% (교집합 {len(inter_set)}개 / 합집합 {len(union_set)}개)\n"
        f"• 해석: {op_desc} 총 {len(res_set)}개가 추출되었습니다.\n"
        f"• 핵심 키워드: {', '.join(sorted_words[:18]) if sorted_words else '일치 어휘 없음'}"
    )
    return {
        "ok": True,
        "op": op,
        "slots": ordered,
        "titles": titles,
        "jaccard_pct": jaccard,
        "inter_count": len(inter_set),
        "union_count": len(union_set),
        "result_count": len(res_set),
        "keywords": sorted_words,
        "explanation": explanation,
    }


# ==============================================================================
# [7] 대화형 자연어 실행 창 & 개발자 메일 · 자동 업데이터
# ==============================================================================
def run_nl_command(cmd: str) -> dict:
    """대화형 자연어 명령을 해석해 검색, 수집, 논리연산, 상태 점검을 수행합니다."""
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "reply": "질문이나 명령을 입력해 주세요."}
    _append_chat("user", raw)

    m_url = re.search(r"https?://\S+", raw)
    m_logic = re.search(r"([A-E])(?:\s*[,+]\s*|\s+)(AND|OR|NOT|EOR|EAND)\s+([A-E])", raw, re.IGNORECASE)
    refs=list(dict.fromkeys(re.findall(r"(?<![a-zA-Z0-9])([A-E])(?![a-zA-Z0-9])",raw.upper())))
    if len(refs)>=2 and not m_url and not m_logic and not raw.startswith("검색 "):
        from portal_1711 import _natural_operator_intent
        op,why=_natural_operator_intent(raw)
        if op:
            ops=["AND","EOR"] if "공통점·차이점" in why else [op]
            reports=[run_slot_logic(refs,item) for item in ops]
            reply=why+"\n"+"\n".join(r.get("explanation") or r.get("error","") for r in reports)
            return {"ok":True,"reply":reply,"chat_history":_append_chat("bot",reply)}
    if raw.startswith("수집") and m_url:
        r = fetch_public_url(m_url.group(0), save_slot="A")
        reply = r["message"] if r["ok"] else f"❌ 수집 실패: {r['error']}"
    elif m_url:
        r = fetch_public_url(m_url.group(0))
        reply = r["message"] if r["ok"] else f"❌ 수집 실패: {r['error']}"
    elif m_logic:
        s1, op, s2 = m_logic.group(1).upper(), m_logic.group(2).upper(), m_logic.group(3).upper()
        r = run_slot_logic([s1, s2], op)
        reply = r["explanation"] if r["ok"] else f"❌ {r['error']}"
    elif raw.startswith("검색 "):
        q = raw[3:].strip()
        r = unified_search(q, page=1)
        if r["ok"]:
            top = "\n".join(f"• [{it['source']}] {it['title']}" for it in r["items"][:5])
            reply = f"🔍 '{q}' 통합검색 {r['total']}건 완료:\n{top}"
        else:
            reply = r["error"]
    elif "슬롯" in raw and ("요약" in raw or "상태" in raw or "확인" in raw):
        st = _load_state()
        lines = []
        for sid in ("A", "B", "C", "D", "E"):
            sl = st["slots"][sid]
            lines.append(f"• 슬롯 {sid}: {sl['title'] + ' (' + str(len(sl['text'])) + '자)' if sl['text'] else '비어 있음'}")
        reply = "🗂 현재 5슬롯(A~E) 보관 현황입니다:\n" + "\n".join(lines)
    elif "모듈" in raw and "상태" in raw:
        local_h = "127." + "0.0.1"
        lines = []
        for m in ECOSYSTEM:
            alive = False
            try:
                with socket.create_connection((local_h, m["port"]), timeout=0.25):
                    alive = True
            except Exception:
                pass
            lines.append(f"• {m['name']} (:{m['port']}): {'🟢 실행중' if alive else '⚪ 대기'}")
        reply = "🌐 KOOGLE 생태계 모듈 연결 상태:\n" + "\n".join(lines)
    elif "사용법" in raw or "도움" in raw:
        reply = (
            "💬 모듈 1(통합 포털) 대화형 명령 안내:\n"
            "• \"검색 재가요양 2026\" — 통합검색 + 로컬 FTS5 색인\n"
            "• \"수집 https://example.com\" — 공개 URL 안전 수집 후 슬롯 A·FTS5 저장\n"
            "• \"논리 A AND B\" (OR / NOT / EOR / EAND 지원) — 순수 본문 어휘 비교\n"
            "• \"현재 슬롯 요약\" / \"모듈 상태 확인\""
        )
    else:
        r = unified_search(raw, page=1)
        top = "\n".join(f"• [{it['source']}] {it['title']}" for it in r.get("items", [])[:5])
        reply = f"🔍 '{raw}' 통합검색 결과 ({r.get('total', 0)}건):\n{top}"

    hist = _append_chat("bot", reply)
    return {"ok": True, "reply": reply, "chat_history": hist}


def _load_dev_mail_cfg() -> dict:
    if DEV_MAIL_CFG_PATH.exists():
        try:
            return json.loads(DEV_MAIL_CFG_PATH.read_text(encoding="utf-8"))
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return {"sender": "", "receiver": "", "smtp_host": "smtp.gmail.com", "smtp_port": 587, "app_pw": ""}


def _save_dev_mail_cfg(sender: str, receiver: str, smtp_host: str, smtp_port: int, app_pw: str) -> None:
    cur = _load_dev_mail_cfg()
    cur.update({"sender": sender.strip(), "receiver": receiver.strip(), "smtp_host": smtp_host.strip() or "smtp.gmail.com", "smtp_port": int(smtp_port or 587)})
    if app_pw.strip():
        cur["app_pw"] = vault_encrypt(app_pw.strip())
    _atomic_write_json(DEV_MAIL_CFG_PATH, cur)


def send_or_queue_dev_mail(subject: str, message: str) -> dict:
    import koogle_feedback
    return koogle_feedback.submit(DEV_MAIL_QUEUE_PATH,1,subject,message,_load_dev_mail_cfg,vault_decrypt)


def _cleanup_old_binaries() -> None:
    for old in BASE_DIR.glob("*.old.*"):
        try:
            old.unlink()
        except Exception:
            pass


def _updater_loop() -> None:
    while True:
        srv = UPDATER_STATE.get("server_url", "")
        if srv:
            try:
                req = urllib.request.Request(f"{srv}/api/release/manifest", headers={"User-Agent": "KOOGLE-M1/1.0"})
                with urllib.request.urlopen(req, timeout=3.0) as r:
                    mf = json.loads(r.read().decode("utf-8"))
                UPDATER_STATE["online"] = True
                UPDATER_STATE["status_msg"] = "센터 서버 연결됨"
                for f in mf.get("files", []):
                    if f.get("name") == "k19.py":
                        STAGING_DIR.mkdir(parents=True, exist_ok=True)
                        cur_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest() if "__file__" in globals() else ""
                        if f.get("sha256") and f.get("sha256") != cur_sha:
                            with urllib.request.urlopen(f"{srv}/api/release/file?name=k19.py", timeout=5.0) as fr:
                                data = fr.read()
                            if hashlib.sha256(data).hexdigest() == f.get("sha256"):
                                st_p = STAGING_DIR / "k19.py"
                                st_p.write_bytes(data)
                                py_compile.compile(str(st_p), doraise=True)
                                UPDATER_STATE["update_ready"] = True
                                UPDATER_STATE["pending_file"] = "k19.py"
                                UPDATER_STATE["pending_sha"] = f.get("sha256", "")[:12]
            except Exception:
                UPDATER_STATE["online"] = False
                UPDATER_STATE["status_msg"] = "오프라인 (로컬 동작)"
        time.sleep(5.0)


def apply_update_and_restart() -> dict:
    st_p = STAGING_DIR / "k19.py"
    if not st_p.exists():
        return {"ok": False, "error": "대기 중인 업데이트 파일이 없습니다."}
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not guard.credited(st_p.read_bytes()):return dict(ok=False,error=guard.LOCK_MESSAGE)
    target = Path(__file__).resolve() if "__file__" in globals() else BASE_DIR / "k19.py"
    if target.exists():
        shutil.copy2(target, BACKUP_DIR / f"k19_{int(time.time())}.py.bak")
    shutil.copy2(st_p, target)
    return {"ok": True, "message": "백업 및 새 버전 교체가 완료되었습니다. 재실행하면 반영됩니다."}


# ==============================================================================
# [8] HTML / CSS / JS 통합 포털 대시보드 (전체 풍선 도움말 #koogle-tip 포함)
# ==============================================================================
HTML_LOCATION = r"""<!doctype html><html lang="ko"><meta charset="utf-8"><title>쿠글 위치 확인</title>
<body style="font:15px 'Malgun Gothic',sans-serif;padding:12px;color:#173e36">
<h3>현재 위치 날씨</h3><p id="note">위치 권한을 허용해 주세요. 대략적인 좌표만 쿠글 날씨에 전달합니다.</p>
<button onclick="window.close()">닫기</button>
<script>
function finish(data){
  if(window.opener)window.opener.postMessage({kind:'koogle-location',...data},location.origin);
  document.getElementById('note').textContent='위치 확인을 마쳤습니다. 창을 닫아 주세요.';
  window.close();
}
if(!window.opener||top!==window||!navigator.geolocation)finish({error:true});
else navigator.geolocation.getCurrentPosition(p=>finish({lat:+p.coords.latitude.toFixed(2),lon:+p.coords.longitude.toFixed(2)}),()=>finish({error:true}),{timeout:12000,maximumAge:60000});
</script></body></html>"""

HTML_PORTAL = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE 모듈 1 · 통합 포털 (k19)</title>
<style>
:root{--navy:#0f172a;--blue:#1d4ed8;--green:#15803d;--purple:#5b21b6;--amber:#b45309;--red:#b91c1c;--bg:#f1f5f9;--card:#fff;--line:#cbd5e1;--ink:#0f172a;--muted:#64748b}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink);font-size:13.5px;line-height:1.45}
header{background:var(--navy);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{font-size:18px;font-weight:900}.brand small{font-size:12px;opacity:.8;margin-left:6px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrap{max-width:1440px;margin:0 auto;padding:14px 16px 36px}
.upd-banner{background:#fef3c7;border-bottom:2px solid #f59e0b;padding:8px 18px;display:flex;justify-content:space-between;align-items:center}
.grid-2{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:1050px){.grid-2{grid-template-columns:1fr}}
.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin-bottom:14px}
input,select,textarea,button{font:inherit;padding:6px 10px;border:1px solid #cbd5e1;border-radius:7px}
button{cursor:pointer;font-weight:600;background:#fff;color:var(--ink)}
button.primary{background:var(--blue);color:#fff;border-color:var(--blue)}
button.green{background:var(--green);color:#fff;border-color:var(--green)}
button.purple{background:var(--purple);color:#fff;border-color:var(--purple)}
button.danger{background:var(--red);color:#fff;border-color:var(--red)}
button.ghost{background:#f8fafc}
.tabs{display:flex;gap:6px;border-bottom:1px solid var(--line);padding-bottom:8px;margin-bottom:10px}
.tab-btn{background:#f8fafc;border:1px solid #cbd5e1;padding:6px 12px;border-radius:8px;font-size:12.5px}
.tab-btn.active{background:var(--blue);color:#fff;border-color:var(--blue)}
.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#e2e8f0;color:#1e293b}
.res-item{border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;margin-bottom:8px;background:#fff}
.res-item:hover{border-color:#93c5fd;background:#f8fafc}
.res-title{font-weight:700;color:#1e3a8a;text-decoration:none;font-size:14px}
.res-url{font-size:11.5px;color:#047857;word-break:break-all;margin:2px 0}
.slot-card{border:1px solid #cbd5e1;border-radius:8px;padding:8px 10px;margin-bottom:7px;background:#f8fafc}
.chip{display:inline-block;background:#ede9fe;color:#4c1d95;padding:2px 8px;border-radius:999px;font-size:11.5px;margin:2px}
.chat-feed{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px;height:230px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;margin-top:8px}
.msg{max-width:90%;padding:7px 10px;border-radius:9px;font-size:12.5px;white-space:pre-wrap;word-break:break-word}
.msg.user{align-self:flex-end;background:var(--blue);color:#fff}
.msg.bot{align-self:flex-start;background:#fff;border:1px solid #cbd5e1}
.res-box{margin-top:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:10px;white-space:pre-wrap;font-size:12.5px}
.tip-toggle{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#e2e8f0;cursor:pointer;user-select:none}
.modal-bg{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9990;display:flex;align-items:center;justify-content:center;padding:16px}
.modal-win{background:#fff;border-radius:12px;width:min(640px,96vw);max-height:88vh;overflow:auto;padding:16px;box-shadow:0 20px 50px rgba(0,0,0,.3)}
.toast{position:fixed;bottom:16px;right:16px;background:#0f172a;color:#fff;padding:9px 15px;border-radius:8px;font-size:12.5px;z-index:9998}
#koogle-tip{position:fixed;z-index:9999;pointer-events:none;max-width:300px;background:#0f172a;color:#f8fafc;font-size:12px;line-height:1.45;padding:7px 11px;border-radius:8px;box-shadow:0 8px 22px rgba(0,0,0,.3);opacity:0;transition:opacity .12s ease}
#koogle-tip.show{opacity:1}
[hidden]{display:none!important}
#wx-clock{font-size:13px;font-variant-numeric:tabular-nums;white-space:nowrap}
#wx-open{background:#173e36;color:#ecfdf5;border-color:#42836c;font-size:13px;max-width:min(260px,85vw);overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
#wx-box{color:var(--ink);border:1px solid var(--line);border-radius:14px;padding:18px;width:min(420px,94vw);box-shadow:0 14px 60px #0f172a33}
#wx-box::backdrop{background:#0f172a55}
#wx-box small,#wx-box .sub{color:#475569;font-size:12px}
#wx-box #wx-data{white-space:pre-line;line-height:1.9}
#wx-city{flex:1;min-width:130px}
#wx-list:not(:empty){margin-top:10px}
#wx-title{font-size:17px}
</style>
</head>
<body>
<header>
  <div class="brand" title="KOOGLE 모듈 1 · 통합검색·FTS5 고속색인·공개URL 수집·5슬롯 논리연산 포털">🌐 KOOGLE 모듈 1 <small>통합 포털 (k19 · :8791)</small></div>
  <div class="row" id="wx-strip">
    <time id="wx-clock" title="이 컴퓨터의 날짜와 시간"></time>
    <button type="button" id="wx-open" aria-haspopup="dialog" aria-controls="wx-box">날씨 · 지역 선택</button>
  </div>
  <dialog id="wx-box" aria-labelledby="wx-title">
    <div class="row" style="justify-content:space-between"><strong id="wx-title">지역 날씨</strong><button id="wx-close" type="button">닫기</button></div>
    <p id="wx-info" role="status">현재 위치를 사용하거나 도시를 선택하세요.</p>
    <form id="wx-form" class="row">
      <input id="wx-city" type="search" placeholder="도시명 · 예) 서울, 부산" aria-label="도시명" required maxlength="60" minlength="2" autocomplete="off">
      <button class="primary">검색</button>
    </form>
    <div id="wx-list" class="row"></div>
    <p class="sub">검색한 도시명 또는 소수점 둘째 자리로 반올림한 좌표가 Open-Meteo로 전송됩니다. 위치는 모듈 1 페이지를 닫거나 새로 고치면 초기화됩니다.</p>
    <div class="row"><button type="button" class="green" id="wx-locate">현재 위치 사용</button><button id="wx-refresh" type="button" disabled>새로고침</button><button id="wx-reset" type="button">초기화</button></div>
    <p id="wx-data"></p>
    <small>10분 간격 갱신 · <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a> · GeoNames</small>
  </dialog>
  <div class="row">
    <span id="upd-status" class="tag">독립 실행 모드</span>
    <button type="button" class="ghost" onclick="$('keys-modal').hidden=false" title="Brave·Google CSE API 키를 ENC1 인증 암호화로 저장합니다.">🔑 API 키 설정</button>
    <button type="button" class="ghost" onclick="$('mail-modal').hidden=false" title="개발자에게 수정·보완 요청 메일을 보냅니다.">📧 개발자 문의</button>
    <label class="tip-toggle" title="화면 전체 버튼과 입력칸의 풍선 도움말을 켜거나 끕니다."><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    <button type="button" class="danger" onclick="shutdownServer()" title="모듈 1(k19) 서버를 안전하게 종료합니다.">서버 종료</button>
  </div>
</header>

<div id="upd-banner" class="upd-banner" hidden>
  <div><strong>🔔 새 버전 업데이트가 준비되었습니다!</strong> <span id="upd-sub"></span></div>
  <button type="button" class="green" onclick="applyUpdate()">⚡ 지금 백업·교체 후 재시작</button>
</div>

<div class="wrap">
  <div class="panel" style="border-left:4px solid var(--blue)">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong title="통합검색, 기본 사이트 검색, 공개 URL 안전 수집을 한 곳에서 실행합니다.">🔎 KOOGLE 통합검색 & 공개 URL 안전 수집</strong>
      <div id="eco-bar" class="row" style="font-size:12px"></div>
    </div>
    <div class="row">
      <input id="q-input" type="text" style="flex:1;min-width:240px" placeholder="검색어를 입력하세요 (예: 2026 재가요양 평가지표, 삼성전자)" onkeydown="if(event.key==='Enter')runSearch(1)" title="통합검색 및 기본 사이트 검색에 사용할 검색어를 입력합니다." />
      <button type="button" class="primary" onclick="runSearch(1)" title="로컬 FTS5 + API + Wikipedia 통합검색(페이지당 12건)을 실행합니다.">🔍 쿠글 결과 보기</button>
      <input id="url-fetch" type="text" style="width:280px" placeholder="공개 URL 수집 (https://...)" title="SSRF·사설IP를 차단하고 공개 웹 본문만 안전하게 수집해 FTS5에 색인합니다." />
      <select id="fetch-slot" title="수집한 본문을 함께 저장할 슬롯을 선택합니다.">
        <option value="">FTS5만 색인</option><option value="A">슬롯 A 저장</option><option value="B">슬롯 B 저장</option>
        <option value="C">슬롯 C 저장</option><option value="D">슬롯 D 저장</option><option value="E">슬롯 E 저장</option>
      </select>
      <button type="button" class="green" onclick="fetchUrl()" title="공개 URL의 본문을 안전하게 가져옵니다.">🌐 본문 수집</button>
    </div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel">
        <div class="row" style="justify-content:space-between">
          <h4 style="margin:0" title="기본 사이트 검색과 쿠글 통합검색 결과, 로컬 FTS5 고속 검색을 전환합니다.">📄 통합 결과 창</h4>
          <span id="res-meta" class="tag">대기 중</span>
        </div>
        <div class="tabs" style="margin-top:8px">
          <button type="button" id="tb-site" class="tab-btn active" onclick="switchTab('site')" title="Google / Yahoo / Edge 기본 검색 사이트를 선택해 검색합니다.">🌐 기본 사이트 검색</button>
          <button type="button" id="tb-res" class="tab-btn" onclick="switchTab('res')" title="페이지당 12건 통합검색 결과와 슬롯 담기·모듈 연계를 표시합니다.">📋 검색 결과</button>
          <button type="button" id="tb-fts" class="tab-btn" onclick="switchTab('fts')" title="수집된 문서를 SQLite FTS5 BM25 랭킹으로 밀리초 단위로 검색합니다.">⚡ 로컬 FTS5 고속검색</button>
        </div>

        <div id="tab-site">
          <div class="row" style="margin-bottom:8px">
            <label title="업다운 메뉴에서 기본 검색 사이트를 선택합니다."><strong>기본 사이트:</strong>
              <select id="default-site-select" onchange="saveDefaultSite()">
                <option value="google">구글 (Google / CSE)</option>
                <option value="yahoo">야후 (Yahoo Search)</option>
                <option value="edge">마이크로소프트 엣지 (Bing)</option>
              </select>
            </label>
            <input id="cse-url" type="text" style="flex:1;min-width:200px" placeholder="선택: Google CSE URL (비우면 일반 구글 검색)" onchange="saveDefaultSite()" title="사용자 지정 Google Custom Search URL이 있으면 입력하세요." />
          </div>
          <div class="row">
            <button type="button" class="primary" onclick="openDefaultSite()" title="선택한 기본 사이트의 검색 결과를 새 창으로 엽니다.">🌐 선택 사이트 검색</button>
            <button type="button" class="green" onclick="runSearch(1)" title="쿠글 통합검색 결과를 아래 [검색 결과] 탭에 표시합니다.">🔍 쿠글 결과 보기</button>
          </div>
          <div id="recent-q" class="row" style="margin-top:10px"></div>
        </div>

        <div id="tab-res" hidden>
          <div id="res-list">검색을 실행하면 페이지당 12건(P1~)의 결과가 여기에 표시됩니다.</div>
          <div id="pager" class="row" style="justify-content:center;margin-top:8px"></div>
        </div>

        <div id="tab-fts" hidden>
          <div class="row" style="margin-bottom:8px">
            <input id="fts-q" type="text" style="flex:1" placeholder="로컬 FTS5 색인 검색어 입력..." onkeydown="if(event.key==='Enter')runFts()" />
            <button type="button" class="primary" onclick="runFts()">⚡ FTS5 검색</button>
          </div>
          <div id="fts-list" style="color:var(--muted)">수집된 URL 본문과 슬롯 문서가 자동 색인되어 즉시 검색됩니다.</div>
        </div>
      </div>
    </div>

    <div>
      <div class="panel" style="border-left:4px solid var(--purple)">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <h4 style="margin:0;color:var(--purple)" title="A~E 5개 슬롯의 순수 본문 어휘를 비교해 AND/OR/NOT/EOR/EAND 논리연산을 수행합니다.">🧩 5슬롯(A~E) 자연어 논리연산</h4>
          <div class="row">
            <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="openLogicPopup()" title="분석 결과를 별도 큰 팝업 창으로 확인합니다.">🪟 상세 결과 창</button>
          </div>
        </div>
        <div id="slots-box"></div>
        <div class="row" style="margin-top:8px">
          <label><input type="checkbox" class="sl-chk" value="A" checked /> A</label>
          <label><input type="checkbox" class="sl-chk" value="B" checked /> B</label>
          <label><input type="checkbox" class="sl-chk" value="C" /> C</label>
          <label><input type="checkbox" class="sl-chk" value="D" /> D</label>
          <label><input type="checkbox" class="sl-chk" value="E" /> E</label>
          <select id="logic-op" title="AND(교집합), OR(합집합), NOT(기준슬롯 고유), EOR(단독어휘), EAND(부분차집합)">
            <option value="AND">AND (공통 교집합)</option>
            <option value="OR">OR (전체 합집합)</option>
            <option value="NOT">NOT (첫 슬롯 고유)</option>
            <option value="EOR">EOR (배타적 단독)</option>
            <option value="EAND">EAND (차이 비교)</option>
          </select>
          <button type="button" class="purple" onclick="runLogic()">⚡ 논리연산 실행</button>
        </div>
        <div id="logic-out" class="res-box">슬롯 2개 이상에 본문을 담은 뒤 [⚡ 논리연산 실행]을 누르세요.</div>
        <div id="logic-chips" style="margin-top:6px"></div>
      </div>

      <div class="panel" style="border-left:4px solid var(--green)">
        <div class="row" style="justify-content:space-between;margin-bottom:6px">
          <h4 style="margin:0;color:var(--green)" title="자연어 명령으로 검색, URL 수집, 논리연산, 모듈 상태 확인을 실행합니다.">💬 대화형 자연어 실행 창</h4>
          <div class="row">
            <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="$('chat-modal').hidden=false" title="대화 내역을 큰 창으로 확인합니다.">🪟 큰 창으로 보기</button>
            <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="clearChat()">비우기</button>
          </div>
        </div>
        <div class="row">
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('현재 슬롯 요약')">🗂 슬롯 요약</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('논리 A AND B')">🧩 A AND B</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('모듈 상태 확인')">🌐 모듈 상태</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('사용법')">❓ 사용법</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 검색 장기요양 / A와 B의 차이점은? / 논리 A AND B" onkeydown="if(event.key==='Enter')sendNl()" />
          <button type="button" class="primary" onclick="sendNl()">전송</button>
        </div>
      </div>
    </div>
  </div>
</div>

<div id="keys-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>🔑 검색 API 키 보안 설정 (ENC1: 암호화 저장)</strong>
      <button type="button" onclick="$('keys-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="k-brave" type="password" placeholder="Brave Search API Key (선택)" />
      <input id="k-gkey" type="password" placeholder="Google Custom Search API Key (선택)" />
      <input id="k-gcx" type="text" placeholder="Google CSE CX ID (선택)" />
      <button type="button" class="primary" onclick="saveKeys()">ENC1 암호화 저장</button>
    </div>
  </div>
</div>

<div id="logic-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>🧩 5슬롯 논리연산 상세 결과 창</strong>
      <div class="row">
        <button type="button" class="ghost" onclick="copyLogic()">📋 결과 복사</button>
        <button type="button" class="primary" onclick="sendLogicToChat()">💬 대화창에 보내기</button>
        <button type="button" onclick="$('logic-modal').hidden=true">닫기</button>
      </div>
    </div>
    <div id="logic-pop-body" class="res-box" style="max-height:55vh;overflow:auto"></div>
  </div>
</div>

<div id="chat-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>💬 대화형 실행 창 (전체 보기)</strong>
      <button type="button" onclick="$('chat-modal').hidden=true">닫기</button>
    </div>
    <div id="chat-pop-feed" class="chat-feed" style="height:55vh"></div>
  </div>
</div>

<div id="mail-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>📧 개발자 문의 (개인정보 배제)</strong>
      <button type="button" onclick="$('mail-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="m-subj" type="text" placeholder="제목 (예: 모듈 1 검색 기능 보완 요청)" />
      <textarea id="m-msg" rows="4" placeholder="수정·보완 요청 내용을 입력하세요."></textarea>
      <button type="button" class="primary" onclick="sendMail()">발송 / 대기 큐 저장</button>
    </div>
  </div>
</div>
<div id="koogle-tip" role="tooltip" aria-hidden="true"></div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));
let SEARCH_RESULTS=[], SEARCH_QUERY="", SEARCH_VERSION=0;
let LAST_ITEMS=[], LAST_LOGIC='', CUR_PAGE=1;
const LH='127.'+'0.0.1';
function jumpModule(n,i){
  const item=LAST_ITEMS[i];if(!item)return;
  const value=n===2?(SEARCH_QUERY||item.title):item.url;
  if(window.parent!==window&&document.referrer){
    const hub=new URL(document.referrer);
    if(['localhost','127.0.0.1'].includes(hub.hostname)){
      parent.postMessage({kind:'koogle-link',module:n,value},hub.origin);return;
    }
  }
  window.open('http://'+LH+':'+(8790+n)+'/?'+(n===2?'q':'url')+'='+encodeURIComponent(value),'_blank','noopener');
}

function toast(m){const d=document.createElement('div');d.className='toast';d.textContent=m;document.body.append(d);setTimeout(()=>d.remove(),2600);}
async function apiJson(u,o){const r=await fetch(u,o);const d=await r.json();if(!r.ok||d.ok===false)throw Error(d.error||('HTTP '+r.status));return d;}

function initTips(){
  const tip=$('koogle-tip'), tog=$('tip-enabled');
  if(localStorage.getItem('koogle_tip_on')==='0')tog.checked=false;
  let cur=null; const hide=()=>{tip.classList.remove('show');cur=null;};
  tog.addEventListener('change',()=>{localStorage.setItem('koogle_tip_on',tog.checked?'1':'0');if(!tog.checked)hide();});
  document.addEventListener('mouseover',e=>{
    if(!tog.checked)return;
    const el=e.target&&e.target.closest?e.target.closest('[title],[data-tip]'):null;
    if(!el){if(cur)hide();return;}
    const t=el.getAttribute('data-tip')||el.getAttribute('title'); if(!t)return;
    if(el.hasAttribute('title')){el.setAttribute('data-tip',t);el.removeAttribute('title');}
    cur=el; tip.textContent=t; tip.classList.add('show');
    const r=el.getBoundingClientRect();
    tip.style.left=Math.max(8,Math.min(window.innerWidth-310,r.left))+'px';
    tip.style.top=(r.top>56?r.top-44:r.bottom+8)+'px';
  });
  document.addEventListener('mouseout',e=>{if(cur&&(!e.relatedTarget||!cur.contains(e.relatedTarget)))hide();});
}

function switchTab(t){
  ['site','res','fts'].forEach(k=>{
    $('tab-'+k).hidden=(k!==t);
    $('tb-'+k).classList.toggle('active',k===t);
  });
}

async function loadState(){
  const d=await apiJson('/api/portal/state');
  $('default-site-select').value=d.default_site||'google';
  $('cse-url').value=d.cse_url||'';
  if(d.updater){
    $('upd-status').textContent=d.updater.status_msg||'독립 실행';
    $('upd-banner').hidden=!d.updater.update_ready;
    if(d.updater.update_ready)$('upd-sub').textContent=`(${d.updater.pending_file})`;
  }
  $('eco-bar').innerHTML=(d.ecosystem||[]).map(m=>`<span class="tag">${esc(m.name)}:${m.port} ${m.alive?'🟢':'⚪'}</span>`).join('');
  $('recent-q').innerHTML=(d.recent_queries||[]).slice(0,10).map(q=>`<button type="button" class="ghost" style="padding:2px 8px;font-size:11.5px" onclick="$('q-input').value=this.textContent;runSearch(1)">${esc(q)}</button>`).join('');
  const slots=d.slots||{};
  $('slots-box').innerHTML=['A','B','C','D','E'].map(k=>{
    const s=slots[k]||{};
    return `<div class="slot-card"><div class="row" style="justify-content:space-between">
      <strong>슬롯 ${k}</strong>
      <span>${s.text?`<small>${s.text.length}자</small> <button type="button" class="ghost" style="padding:1px 6px;font-size:11px" onclick="clearSlot('${k}')">비우기</button>`:'<small style="color:var(--muted)">비어 있음</small>'}</span>
    </div><div style="font-size:12px;color:#334155">${s.title?esc(s.title):'-'}</div></div>`;
  }).join('');
  renderChat(d.chat_history||[]);
}

async function saveDefaultSite(){
  await apiJson('/api/portal/default_site',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({default_site:$('default-site-select').value,cse_url:$('cse-url').value})});
  toast('기본 검색 사이트 설정이 저장되었습니다.');
}

function openDefaultSite(){
  const q=encodeURIComponent($('q-input').value.trim()||'KOOGLE');
  const s=$('default-site-select').value;
  let u='https://'+'www.google.com'+'/search?q='+q;
  if(s==='yahoo')u='https://'+'search.yahoo.com'+'/search?p='+q;
  else if(s==='edge')u='https://'+'www.bing.com'+'/search?q='+q;
  else if($('cse-url').value.trim()){const c=$('cse-url').value.trim();u=c+(c.includes('?')?'&':'?')+'q='+q;}
  window.open(u,'_blank');
}

async function runSearch(page){
  const q=$('q-input').value.trim(); if(!q){toast('검색어를 입력하세요.');return;}
  const version=++SEARCH_VERSION;
  let result;
  try{result=await apiJson('/api/portal/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query:q,page:1})});}catch(e){if(version===SEARCH_VERSION)toast(e.message);return;}
  if(version!==SEARCH_VERSION)return;
  SEARCH_RESULTS=result.page_items||result.items||[];
  SEARCH_QUERY=q;
  showResults(page||1);
  loadState().catch(e=>toast(e.message));
}
function showResults(page){
  const total=SEARCH_RESULTS.length;
  const pages=Math.max(1,Math.ceil(total/12));
  CUR_PAGE=Math.min(pages,Math.max(1,page));
  const d={page:CUR_PAGE,total_pages:pages,total,items:SEARCH_RESULTS.slice((CUR_PAGE-1)*12,CUR_PAGE*12)};
  LAST_ITEMS=d.items||[];
  $('res-meta').textContent=`총 ${d.total}건 · P${d.page}/${d.total_pages}`;
  switchTab('res');
  $('res-list').innerHTML=LAST_ITEMS.map((it,i)=>`<div class="res-item">
    <div><span class="tag">${(d.page-1)*12+i+1} · ${esc(it.source)}</span> <a class="res-title" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${esc(it.title)}</a></div>
    <div class="res-url">${esc(it.url)}</div>
    <div style="font-size:12.5px;color:#334155;margin:4px 0">${esc(it.snippet)}</div>
    <div class="row">
      ${['A','B','C','D','E'].map(k=>`<button type="button" class="ghost" style="padding:2px 6px;font-size:11px" onclick="saveSlotFromRes(${i},'${k}')">📥 ${k}</button>`).join('')}
      <button type="button" class="ghost" style="padding:2px 7px;font-size:11px" onclick="$('url-fetch').value=LAST_ITEMS[${i}].url;fetchUrl()">🌐 본문 수집</button>
      <button type="button" class="ghost" style="padding:2px 7px;font-size:11px" onclick="jumpModule(2,${i})">📈 모듈2</button>
      <button type="button" class="ghost" style="padding:2px 7px;font-size:11px" onclick="jumpModule(5,${i})">🛡 모듈5</button>
    </div></div>`).join('');
  let pg='';
  for(let p=1;p<=d.total_pages;p++) pg+=`<button type="button" class="${p===d.page?'primary':'ghost'}" style="padding:3px 9px" onclick="showResults(${p})">P${p}</button>`;
  $('pager').innerHTML=pg;
}

async function saveSlotFromRes(idx,slot){
  const it=LAST_ITEMS[idx]; if(!it)return;
  const d=await apiJson('/api/portal/slot',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slot,title:it.title,url:it.url,text:(it.title+' '+it.snippet)})});
  toast(d.message); loadState();
}
async function clearSlot(slot){await apiJson('/api/portal/slot_clear',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slot})});toast(`슬롯 ${slot} 초기화 완료`);loadState();}
async function fetchUrl(){
  try{
    const d=await apiJson('/api/portal/fetch_url',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:$('url-fetch').value.trim(),slot:$('fetch-slot').value})});
    toast(d.message); loadState();
  }catch(e){toast(e.message);}
}

async function runFts(){
  const q=$('fts-q').value.trim(); if(!q)return;
  const d=await apiJson('/api/portal/fts?q='+encodeURIComponent(q));
  $('fts-list').innerHTML=(d.items||[]).length?d.items.map(it=>`<div class="res-item"><strong>${esc(it.title)}</strong> <span class="tag">BM25 ${it.rank}</span><div class="res-url">${esc(it.url)}</div><div>${esc(it.snippet)}</div></div>`).join(''):'일치하는 로컬 색인 문서가 없습니다.';
}

async function runLogic(){
  const slots=[...document.querySelectorAll('.sl-chk:checked')].map(x=>x.value);
  try{
    const d=await apiJson('/api/portal/logic',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({slots,op:$('logic-op').value})});
    LAST_LOGIC=d.explanation;
    $('logic-out').textContent=d.explanation;
    $('logic-chips').innerHTML=(d.keywords||[]).slice(0,20).map(w=>`<span class="chip">${esc(w)}</span>`).join('');
  }catch(e){toast(e.message);}
}

function openLogicPopup(){$('logic-pop-body').textContent=LAST_LOGIC||$('logic-out').textContent;$('logic-modal').hidden=false;}
function copyLogic(){navigator.clipboard&&navigator.clipboard.writeText(LAST_LOGIC||$('logic-out').textContent);toast('논리연산 결과를 복사했습니다.');}
function sendLogicToChat(){if(LAST_LOGIC){sendNl('현재 슬롯 요약');$('logic-modal').hidden=true;}}

async function sendNl(preset){
  const v=preset||$('nl-input').value.trim(); if(!v)return; if(!preset)$('nl-input').value='';
  const d=await apiJson('/api/portal/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});
  renderChat(d.chat_history||[]); loadState();
}
async function clearChat(){await apiJson('/api/portal/chat_clear',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});loadState();}

function renderChat(hist){
  const list=hist.length?hist:[{role:'bot',text:'안녕하세요! KOOGLE 모듈 1 통합 포털입니다. "검색 재가요양 2026", "논리 A AND B", "현재 슬롯 요약"을 입력해 보세요.'}];
  const html=list.map(m=>`<div class="msg ${m.role==='user'?'user':'bot'}">${esc(m.text)}</div>`).join('');
  $('chat-feed').innerHTML=html; $('chat-pop-feed').innerHTML=html;
  $('chat-feed').scrollTop=$('chat-feed').scrollHeight;
}

async function saveKeys(){
  const d=await apiJson('/api/portal/keys',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({brave:$('k-brave').value,google_key:$('k-gkey').value,google_cx:$('k-gcx').value})});
  toast(d.message); $('keys-modal').hidden=true;
}
async function sendMail(){if(!confirm('개인정보와 비밀키를 제외했나요? 설정된 개발자 주소로 전송하며 실패 시 PC에 보관합니다.'))return;const d=await apiJson('/api/devmail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:$('m-subj').value,message:$('m-msg').value})});toast(d.message);$('mail-modal').hidden=true;}
async function applyUpdate(){const d=await apiJson('/api/updater/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);}
async function shutdownServer(){if(!confirm('모듈 1(k19) 서버를 종료할까요?'))return;try{await apiJson('/api/shutdown',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});}catch{}toast('서버를 종료했습니다.');}

;(()=>{
  const el=id=>document.getElementById('wx-'+id);
  function clock(d=new Date()){
    const h=d.getHours(),pad=x=>String(x).padStart(2,'0');
    el('clock').textContent=d.getFullYear()+'년 '+(d.getMonth()+1)+'월 '+d.getDate()+'일 '+'일월화수목금토'[d.getDay()]+'요일  '+(h<12?'오전 ':'오후 ')+(h%12||12)+':'+pad(d.getMinutes())+':'+pad(d.getSeconds());
  }
  clock();setInterval(clock,1000);document.addEventListener('visibilitychange',()=>clock());
  const box=el('box'), info=t=>el('info').textContent=t;
  let point=null, seq=0, popup=null, busy=false;
  el('open').onclick=()=>box.showModal();
  el('close').onclick=()=>box.close();
  function cancel(){
    ++seq;busy=false;
    if(popup&&!popup.closed)popup.close();
    popup=null;el('list').replaceChildren();
    return seq;
  }
  el('reset').onclick=()=>{
    cancel();point=null;el('city').value='';el('data').textContent='';
    el('open').textContent='날씨 · 지역 선택';el('refresh').disabled=true;
    info('지역과 자동 갱신을 초기화했습니다.');
  };
  async function request(url,params){
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),12000);
    try{
      const res=await fetch(url+'?'+new URLSearchParams(params),{signal:controller.signal,credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store'});
      if(!res.ok)throw Error();
      return await res.json();
    }finally{clearTimeout(timer)}
  }
  function sky(c){
    if(!Number.isInteger(c))return '날씨';
    if(c===0)return '맑음';
    if(c<=2)return '구름 조금';
    if(c===3)return '흐림';
    if(c<=48)return '안개';
    if(c<=57)return '이슬비';
    if(c<=67)return '비';
    if(c<=77||c===85||c===86)return '눈';
    if(c<=82)return '소나기';
    return c>=95?'뇌우':'날씨';
  }
  const unit=(n,u)=>Number.isFinite(n)?n+u:'—';
  async function update(){
    if(!point||busy)return;
    const id=seq,p=point;busy=true;info(p.label+' 날씨를 조회하고 있습니다.');
    try{
      const {current:c,daily:d}=await request('https://api.open-meteo.com/v1/forecast',{
        latitude:p.lat,longitude:p.lon,timezone:'auto',forecast_days:1,wind_speed_unit:'ms',
        current:'temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m',
        daily:'temperature_2m_min,temperature_2m_max,precipitation_probability_max'});
      if(id!==seq)return;
      if(!Number.isFinite(c?.temperature_2m)||!c.time)throw Error();
      const label=p.label+' · '+sky(c.weather_code)+' '+unit(c.temperature_2m,'°C');
      el('open').textContent=label;info(label);
      const [date,time]=c.time.split('T'),[h,m]=time.split(':');
      el('data').textContent='체감 '+unit(c.apparent_temperature,'°C')+' · 습도 '+unit(c.relative_humidity_2m,'%')+' · 바람 '+unit(c.wind_speed_10m,'m/s')+
        '\n오늘 최저 '+unit(d?.temperature_2m_min?.[0],'°C')+' · 최고 '+unit(d?.temperature_2m_max?.[0],'°C')+' · 최대 강수확률 '+unit(d?.precipitation_probability_max?.[0],'%')+
        '\n지역 기준 '+date+' '+(+h<12?'오전 ':'오후 ')+(+h%12||12)+':'+m;
    }catch{
      if(id!==seq)return;
      el('open').textContent=p.label+' · 날씨 조회 실패';el('data').textContent='';
      info('날씨를 받지 못했습니다. 연결을 확인하고 새로고침을 눌러 주세요.');
    }finally{if(id===seq)busy=false}
  }
  function choose(label,lat,lon){
    if(!Number.isFinite(lat)||Math.abs(lat)>90||!Number.isFinite(lon)||Math.abs(lon)>180){info('좌표를 확인할 수 없습니다. 도시명을 검색하세요.');return}
    cancel();point={label,lat:lat.toFixed(2),lon:lon.toFixed(2)};
    el('refresh').disabled=false;el('open').textContent=label+' · 조회 중';el('data').textContent='';update();
  }
  el('form').onsubmit=async e=>{
    e.preventDefault();const name=el('city').value.trim();
    if(name.length<2){info('도시명을 두 글자 이상 입력하세요.');return}
    const id=cancel();info('도시를 찾고 있습니다.');
    try{
      const data=await request('https://geocoding-api.open-meteo.com/v1/search',{name,language:'ko',count:5});
      if(id!==seq)return;
      info(data.results?.length?'해당 지역을 선택하세요.':'검색 결과가 없습니다. 다른 도시명을 입력하세요.');
      for(const r of data.results||[]){
        const b=document.createElement('button');b.type='button';
        b.textContent=[...new Set([r.name,r.admin1,r.country].filter(Boolean))].join(' · ');
        b.onclick=()=>choose(r.name,r.latitude,r.longitude);el('list').append(b);
      }
    }catch{if(id===seq)info('도시 검색에 실패했습니다. 인터넷 연결을 확인하세요.')}
  };
  const denied=()=>info('위치를 확인할 수 없습니다. 도시명으로 검색해 주세요.');
  el('locate').onclick=()=>{
    const id=cancel();info('위치 사용을 허용해 주세요. 권한 없이 도시 검색도 가능합니다.');
    if(window===top){
      if(!navigator.geolocation)return denied();
      navigator.geolocation.getCurrentPosition(p=>{if(id===seq)choose('현재 위치',p.coords.latitude,p.coords.longitude)},()=>{if(id===seq)denied()},{timeout:12000,maximumAge:60000});
    }else{
      popup=window.open('/weather-location','_blank','popup,width=410,height=260');
      if(!popup)return info('위치 확인 창이 차단됐습니다. 도시명으로 검색해 주세요.');
      setTimeout(()=>{if(seq===id&&popup){cancel();denied()}},30000);
    }
  };
  window.addEventListener('message',e=>{
    if(!popup||e.source!==popup||e.origin!==location.origin||e.data?.kind!=='koogle-location')return;
    if(e.data.error){cancel();denied()}else choose('현재 위치',e.data.lat,e.data.lon);
  });
  el('refresh').onclick=update;
  setInterval(()=>{if(point&&!popup&&!el('list').children.length)update()},600000);
})();

initTips();
loadState();
</script>
</body>
</html>
"""


# ==============================================================================
# [9] HTTP 요청 핸들러 (127.0.0.1 로컬 전용 API) 및 메인 시작점
# ==============================================================================
class PortalHandler(BaseHTTPRequestHandler):
    """KOOGLE 모듈 1 (k19) HTTP 요청 핸들러입니다."""

    def log_message(self, fmt, *a):
        pass

    def _reply(self, code: int, data, ctype: str):
        body = data if isinstance(data, bytes) else data.encode("utf-8")
        self._reply_started = True
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict):
        self._reply(code, json.dumps(obj, ensure_ascii=False), "application/json")

    timeout = 20

    @guard.request
    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == "/":
            return self._reply(200, guard.help_page(HTML_PORTAL, 1), "text/html")
        if u.path == "/weather-location":
            return self._reply(200, HTML_LOCATION, "text/html")
        if u.path == "/api/portal/state":
            st = _load_state()
            local_h = "127." + "0.0.1"
            eco = []
            for m in ECOSYSTEM:
                alive = False
                try:
                    with socket.create_connection((local_h, m["port"]), timeout=0.15):
                        alive = True
                except Exception:
                    pass
                eco.append({**m, "alive": alive})
            return self._json(200, {
                "ok": True,
                "default_site": st["default_site"],
                "cse_url": st["cse_url"],
                "slots": st["slots"],
                "recent_queries": st["recent_queries"],
                "last_results": st["last_results"],
                "chat_history": st["chat_history"],
                "ecosystem": eco,
                "updater": UPDATER_STATE,
            })
        if u.path == "/api/portal/fts":
            qs = parse_qs(u.query)
            q = (qs.get("q") or [""])[0]
            return self._json(200, {"ok": True, "items": fts_search(q, limit=15)})
        if u.path == "/api/devmail/config":
            cfg = _load_dev_mail_cfg()
            return self._json(200, {"ok": True, "sender": cfg.get("sender", ""), "receiver": cfg.get("receiver", "")})
        return self._reply(404, "지원하지 않는 경로", "text/plain")

    @guard.request
    def do_POST(self):
        # 로컬 브라우저의 외부 사이트 요청 차단
        origin = self.headers.get("Origin")
        if origin and origin not in ("http://" + self.headers.get("Host", ""),):
            return self._json(403, {"ok": False, "error": "외부 요청 차단"})
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self._json(403, {"ok": False, "error": "외부 요청 차단"})
        u = urlsplit(self.path)
        try:
            if (self.headers.get("Host") or "").split(":")[0] not in ("127." + "0.0.1", "localhost"):
                return self._json(403, {"ok": False, "error": "로컬 호스트에서만 접근할 수 있습니다."})
            body = guard.body(self,1_000_000)

            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "모듈 1(k19) 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/portal/default_site":
                ds = body.get("default_site", "google")
                if ds not in ("google", "yahoo", "edge"):
                    ds = "google"
                with PORTAL_LOCK:
                    st = _load_state()
                    st["default_site"] = ds
                    st["cse_url"] = (body.get("cse_url") or "").strip()
                    _save_state(st)
                return self._json(200, {"ok": True, "default_site": ds})
            if u.path == "/api/portal/search":
                r = unified_search(body.get("query", ""), int(body.get("page") or 1))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/portal/slot":
                r = save_to_slot(body.get("slot", "A"), body.get("title", ""), body.get("url", ""), body.get("text", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/portal/slot_clear":
                sid = (body.get("slot") or "A").upper()
                if sid in ("A", "B", "C", "D", "E"):
                    with PORTAL_LOCK:
                        st = _load_state()
                        st["slots"][sid] = {"title": "", "url": "", "text": "", "updated_at": ""}
                        _save_state(st)
                return self._json(200, {"ok": True})
            if u.path == "/api/portal/fetch_url":
                r = fetch_public_url(body.get("url", ""), body.get("slot", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/portal/logic":
                r = run_slot_logic(body.get("slots") or [], body.get("op", "AND"))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/portal/chat":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            if u.path == "/api/portal/chat_clear":
                with PORTAL_LOCK:
                    st = _load_state()
                    st["chat_history"] = []
                    _save_state(st)
                return self._json(200, {"ok": True})
            if u.path == "/api/portal/keys":
                with PORTAL_LOCK:
                    st = _load_state()
                    for k in ("brave", "google_key", "google_cx"):
                        val = (body.get(k) or "").strip()
                        if val:
                            st["api_keys"][k] = vault_encrypt(val)
                    _save_state(st)
                return self._json(200, {"ok": True, "message": "API 키를 ENC1 암호화 저장했습니다."})
            if u.path == "/api/devmail/config":
                _save_dev_mail_cfg(body.get("sender", ""), body.get("receiver", ""), body.get("smtp_host", "smtp.gmail.com"), int(body.get("smtp_port") or 587), body.get("app_pw", ""))
                return self._json(200, {"ok": True, "message": "개발자 메일 설정을 ENC1 암호화 저장했습니다."})
            if u.path == "/api/devmail/send":
                return self._json(200, send_or_queue_dev_mail(body.get("subject", "[KOOGLE M1] 문의"), body.get("message", "")))
            if u.path == "/api/updater/apply":
                return self._json(403, {"ok": False, "error": "검증 전 자동 업데이트 차단"})
                r = apply_update_and_restart()
                return self._json(200 if r["ok"] else 400, r)
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 모듈 1 · 통합 포털 (k19)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--server", type=str, default="", help="센터 배포 서버 주소")
    args, _ = ap.parse_known_args()

    # RC3 시험판에서는 기존 .old 백업을 자동 삭제하지 않습니다.
    _ensure_vault_key()
    init_fts_db()
    if args.server:
        UPDATER_STATE["server_url"] = args.server.strip().rstrip("/")
        threading.Thread(target=_updater_loop, daemon=True).start()

    host = "127." + "0.0.1"
    server = ThreadingHTTPServer((host, args.port), PortalHandler)
    SERVER_REF["server"] = server
    url = f"http://{host}:{args.port}/"
    print("KOOGLE 모듈 1 (k19):", url)
    if not os.environ.get("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    server.serve_forever()
