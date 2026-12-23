# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
# -*- coding: utf-8 -*-
"""
KOOGLE 모듈 2 · 주식투자 및 100종목 퀀트 자동매매 시스템 (k3.py, 기본 포트 8792)
================================================================================
[역할]
  - 쿠글(KOOGLE) 생태계의 독립 주식투자·리스크 관리·100종목 추적 모듈입니다.
  - SQLite WAL 모드(koogle_k3_stock.sqlite3)로 100종목의 일일 결산·월간 추적·
    분기별/월간/일간 종목 갱신을 과부하 없이 초고속으로 처리합니다.

[핵심 투자·방어 원칙 (쿠글 가이드-v4 표준)]
  1. 원금 방어선: 매수 종목 투자금 기준 -3.5% 도달 시 위험 경고 + 즉시 전량 손절,
     계좌 전체 평가자산 -3.5% 도달 시 서킷브레이커 발동(신규 매수 자동 차단)
  2. 4단계 이익 극대화:
     - 1단계(+5% 돌파): 본절 보호선(+1.0%) 활성화
     - 2단계(+15% 도달): 보유 수량 30% 분할 익절
     - 3단계(+10% 이상): 고점 대비 -3.5% 하락 시 트레일링 스탑 확정 매도
     - 4단계(+50% 상한): 목표 상한 도달 시 전량 매도 전환
  3. 100종목 관리 & 갱신 주기(하이브리드 / 일간 / 월간 / 분기별):
     - 매일(장 마감 일일 결산) + 매월(성과 하위 교체) + 분기별(상위 100종목 리밸런싱)
     - 60초 자동조정은 보유 종목(최대 5종목)만 추적하여 API·CPU 과부하 원천 차단
  4. 공통 5대 기본사항:
     - 상세 한국어 주석 · #koogle-tip 전체 풍선 도움말 + ON/OFF 토글
     - koogle_vault.key(ENC1:) KIS API 키 암호화 · 대화형 자연어 실행 창 · /api/shutdown
  5. 주의: 어떤 알고리즘도 미래 수익을 100% 보장하지 않으며, 실제투자 주문은
     KIS API 키 등록 및 이중 잠금 해제 시에만 동작합니다. (기본값: 모의투자)
================================================================================
"""

import argparse
import koogle_errors as guard
import base64
import hashlib
import hmac
import json
import math
import os
import random
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

# ==============================================================================
# [1] 기본 경로 설정 (sys.frozen 단일 실행 파일 환경에서도 고정 경로 유지)
# ==============================================================================
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

DB_PATH = BASE_DIR / "koogle_k3_stock.sqlite3"
STATE_PATH = BASE_DIR / "koogle_k3_config.json"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"

DEFAULT_PORT = 8792
MAX_HOLDINGS = 5
STOP_LOSS_PCT = -3.5
CIRCUIT_BREAKER_PCT = -3.5
TAKE_PROFIT_BREAKEVEN = 5.0
TAKE_PROFIT_PARTIAL = 15.0
TRAILING_TRIGGER = 10.0
TRAILING_DROP = 3.5
TAKE_PROFIT_CAP = 50.0

SERVER_REF = {"server": None}
ENGINE_LOCK = threading.RLock()
AUTO_STATE = {
    "auto_minute_on": False,
    "auto_full_on": False,          # 완전자율 매매 (매수+매도+장마감 결산)
    "auto_web_watch_on": False,     # 실시간 인터넷 감시(시세·뉴스 DB 축적)
    "last_tick_at": "-",
    "last_web_watch_at": "-",
    "last_settlement_date": "-",
    "circuit_breaker": False,
    "daily_loss_halted": False,     # 일일 손실 한도(-2.0%) 도달 시 당일 매수 정지
    "rotation_mode": "hybrid",  # hybrid | daily | monthly | quarterly
}
DAILY_LOSS_LIMIT_PCT = -2.0
MAX_PER_SECTOR = 2
KIS_TOKEN_PATH = BASE_DIR / ".koogle_kis_token.json"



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
    """KIS API 앱키/시크릿/계좌번호를 ENC1: 인증 암호화 문자열로 저장합니다."""
    if not plain:
        return ""
    if plain.startswith("ENC1:"):
        return plain
    key = _ensure_vault_key()
    enc_k = hashlib.sha256(key + b"enc").digest()
    mac_k = hashlib.sha256(key + b"mac").digest()
    nonce = secrets.token_bytes(16)
    pt = plain.encode("utf-8")
    ct = bytes(a ^ b for a, b in zip(pt, _keystream(enc_k, nonce, len(pt))))
    tag = hmac.new(mac_k, nonce + ct, hashlib.sha256).digest()[:16]
    return "ENC1:" + base64.urlsafe_b64encode(nonce + tag + ct).decode("ascii")


def vault_decrypt(token: str) -> str:
    """ENC1: 암호화 문자열을 복호화해 평문을 반환합니다."""
    if not token:
        return ""
    if not token.startswith("ENC1:"):
        return token
    try:
        key = _ensure_vault_key()
        enc_k = hashlib.sha256(key + b"enc").digest()
        mac_k = hashlib.sha256(key + b"mac").digest()
        blob = base64.urlsafe_b64decode(token[5:].encode("ascii"))
        nonce, tag, ct = blob[:16], blob[16:32], blob[32:]
        if not hmac.compare_digest(tag, hmac.new(mac_k, nonce + ct, hashlib.sha256).digest()[:16]):
            return ""
        pt = bytes(a ^ b for a, b in zip(ct, _keystream(enc_k, nonce, len(ct))))
        return pt.decode("utf-8")
    except Exception:
        return ""


def _load_cfg() -> dict:
    """모듈 2 설정(KIS API 암호화 키, 모드, 초기 자본, 갱신 주기)을 불러옵니다."""
    base = {
        "mode": "sim",  # sim(모의투자) | real(실제투자 - 이중 잠금 필요)
        "real_unlock": False,
        "rotation_mode": "hybrid",  # hybrid | daily | monthly | quarterly
        "initial_cash": 100_000_000,
        "cash": 100_000_000,
        "kis_app_key": "",
        "kis_app_secret": "",
        "kis_account": "",
        "gemini_api_key": "",
        "chat_history": [],
    }
    if STATE_PATH.exists():
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                base.update(raw)
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    base["mode"] = "sim"
    base["real_unlock"] = False
    AUTO_STATE["rotation_mode"] = base.get("rotation_mode", "hybrid")
    return base


def _save_cfg(cfg: dict) -> None:
    """모듈 2 설정을 원자적으로 저장합니다."""
    # 거래 잔액은 보유량과 같은 SQLite 트랜잭션에서만 관리한다.
    _atomic_write_json(STATE_PATH, {k:v for k,v in cfg.items() if k != "cash"})


# ==============================================================================
# [3] SQLite WAL 데이터베이스 초기화 및 100종목(+후보군) 시딩
# ==============================================================================
def _db_conn() -> sqlite3.Connection:
    """과부하 없는 동시 읽기/쓰기를 위해 SQLite WAL 모드 연결을 생성합니다."""
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


_KR_BASES = [
    ("005930", "삼성전자", "반도체", 74800), ("000660", "SK하이닉스", "반도체", 198500),
    ("373220", "LG에너지솔루션", "2차전지", 392000), ("207940", "삼성바이오로직스", "바이오", 985000),
    ("005380", "현대차", "자동차", 241000), ("000270", "기아", "자동차", 104500),
    ("068270", "셀트리온", "바이오", 192000), ("035420", "NAVER", "인터넷", 196000),
    ("035720", "카카오", "인터넷", 43500), ("105560", "KB금융", "금융", 89400),
    ("055550", "신한지주", "금융", 54200), ("012330", "현대모비스", "자동차", 252000),
    ("028260", "삼성물산", "지주", 138000), ("066570", "LG전자", "가전", 98400),
    ("006400", "삼성SDI", "2차전지", 315000), ("051910", "LG화학", "화학", 308000),
    ("003670", "포스코퓨처엠", "2차전지", 198000), ("005490", "POSCO홀딩스", "철강", 342000),
    ("012450", "한화에어로스페이스", "방산", 386000), ("042660", "한화오션", "조선", 39800),
    ("329180", "HD현대중공업", "조선", 242000), ("009540", "HD한국조선해양", "조선", 198000),
    ("034020", "두산에너빌리티", "에너지", 22400), ("015760", "한국전력", "유틸리티", 23100),
    ("017670", "SK텔레콤", "통신", 56800), ("030200", "KT", "통신", 44200),
    ("032830", "삼성생명", "보험", 98700), ("086790", "하나금융지주", "금융", 63200),
    ("316140", "우리금융지주", "금융", 16800), ("000810", "삼성화재", "보험", 364000),
    ("010130", "고려아연", "비철금속", 945000), ("011200", "HMM", "해운", 18900),
    ("003490", "대한항공", "항공", 24300), ("259960", "크래프톤", "게임", 318000),
    ("036570", "엔씨소프트", "게임", 214000), ("251270", "넷마블", "게임", 58200),
    ("352820", "하이브", "엔터", 204000), ("041510", "에스엠", "엔터", 84600),
    ("096770", "SK이노베이션", "에너지", 118500), ("010950", "S-Oil", "정유", 62400),
    ("009150", "삼성전기", "전자부품", 136500), ("018260", "삼성에스디에스", "IT서비스", 148000),
    ("000100", "유한양행", "제약", 124500), ("128940", "한미약품", "제약", 312000),
    ("247540", "에코프로비엠", "2차전지", 156000), ("086520", "에코프로", "2차전지", 78400),
    ("196170", "알테오젠", "바이오", 342000), ("058470", "리노공업", "반도체", 212000),
    ("042700", "한미반도체", "반도체", 108500), ("000990", "DB하이텍", "반도체", 42300),
    ("004020", "현대제철", "철강", 26800), ("047810", "한국항공우주", "방산", 62400),
    ("079550", "LIG넥스원", "방산", 234000), ("267260", "HD현대일렉트릭", "전력기기", 358000),
    ("298040", "효성중공업", "전력기기", 412000), ("010120", "LS ELECTRIC", "전력기기", 178000),
    ("006260", "LS", "전선", 118000), ("001450", "현대해상", "보험", 29400),
    ("138040", "메리츠금융지주", "금융", 102500), ("024110", "기업은행", "금융", 15200),
]

_US_BASES = [
    ("NVDA", "NVIDIA", "AI반도체", 138000), ("AAPL", "Apple", "빅테크", 228000),
    ("MSFT", "Microsoft", "클라우드", 426000), ("GOOGL", "Alphabet", "AI·검색", 184000),
    ("AMZN", "Amazon", "이커머스", 212000), ("META", "Meta", "플랫폼", 592000),
    ("TSLA", "Tesla", "전기차·AI", 358000), ("AVGO", "Broadcom", "반도체", 182000),
    ("TSM", "TSMC", "파운드리", 196000), ("AMD", "AMD", "반도체", 142000),
    ("ASML", "ASML", "반도체장비", 698000), ("ORCL", "Oracle", "클라우드", 178000),
    ("NFLX", "Netflix", "미디어", 845000), ("LLY", "Eli Lilly", "비만치료제", 812000),
    ("JPM", "JPMorgan", "금융", 242000), ("V", "Visa", "결제", 312000),
    ("MA", "Mastercard", "결제", 524000), ("UNH", "UnitedHealth", "헬스케어", 584000),
    ("COST", "Costco", "유통", 942000), ("WMT", "Walmart", "유통", 92000),
    ("PLTR", "Palantir", "AI소프트웨어", 68000), ("CRM", "Salesforce", "SaaS", 334000),
    ("ADBE", "Adobe", "소프트웨어", 482000), ("INTC", "Intel", "반도체", 24000),
    ("QCOM", "Qualcomm", "모바일칩", 164000), ("MU", "Micron", "메모리", 104000),
    ("ARM", "Arm Holdings", "IP반도체", 148000), ("SMCI", "Supermicro", "AI서버", 42000),
    ("PANW", "Palo Alto", "사이버보안", 378000), ("CRWD", "CrowdStrike", "사이버보안", 356000),
    ("UBER", "Uber", "모빌리티", 74000), ("ABNB", "Airbnb", "여행", 136000),
    ("SHOP", "Shopify", "이커머스", 112000), ("SNOW", "Snowflake", "데이터", 168000),
    ("NOW", "ServiceNow", "SaaS", 986000), ("ISRG", "Intuitive Surgical", "의료로봇", 538000),
    ("GE", "GE Aerospace", "항공", 176000), ("CAT", "Caterpillar", "산업재", 386000),
    ("BA", "Boeing", "항공", 164000), ("XOM", "ExxonMobil", "에너지", 118000),
    ("CVX", "Chevron", "에너지", 156000), ("NEE", "NextEra Energy", "친환경", 78000),
    ("KO", "Coca-Cola", "필수소비", 64000), ("PEP", "PepsiCo", "필수소비", 162000),
    ("MCD", "McDonald's", "외식", 294000), ("SBUX", "Starbucks", "외식", 98000),
    ("DIS", "Disney", "엔터", 114000), ("SPOT", "Spotify", "음원", 468000),
    ("COIN", "Coinbase", "핀테크", 286000), ("SQ", "Block", "핀테크", 89000),
    ("PYPL", "PayPal", "결제", 86000), ("RBLX", "Roblox", "게임", 56000),
    ("MRVL", "Marvell", "AI반도체", 114000), ("KLAC", "KLA", "반도체장비", 674000),
    ("LRCX", "Lam Research", "반도체장비", 78000), ("AMAT", "Applied Materials", "반도체장비", 174000),
    ("TXN", "Texas Instruments", "아날로그칩", 198000), ("SO", "Southern Co", "전력", 88000),
    ("CEG", "Constellation Energy", "원전·전력", 254000), ("VST", "Vistra", "전력", 148000),
]


def init_db() -> None:
    """SQLite 테이블을 생성하고 100개 활성 종목 + 20개 예비 후보군을 초기화합니다."""
    with ENGINE_LOCK:
        conn = _db_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS universe_100 (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    market TEXT NOT NULL,
                    sector TEXT NOT NULL,
                    price REAL NOT NULL,
                    prev_price REAL NOT NULL,
                    ma20 REAL NOT NULL,
                    ma60 REAL NOT NULL,
                    volatility REAL NOT NULL,
                    momentum_score REAL NOT NULL,
                    monthly_win_rate REAL NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mode TEXT NOT NULL,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    avg_price REAL NOT NULL,
                    cur_price REAL NOT NULL,
                    peak_price REAL NOT NULL,
                    weight_pct REAL NOT NULL,
                    breakeven_armed INTEGER NOT NULL DEFAULT 0,
                    partial_sold INTEGER NOT NULL DEFAULT 0,
                    opened_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS position_chart (
                    position_id INTEGER NOT NULL,
                    bucket INTEGER NOT NULL,
                    observed INTEGER NOT NULL,
                    price REAL NOT NULL,
                    average REAL NOT NULL,
                    PRIMARY KEY(position_id,bucket)
                );
                CREATE TABLE IF NOT EXISTS daily_settlement (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trade_date TEXT NOT NULL,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    close_price REAL NOT NULL,
                    daily_ret_pct REAL NOT NULL,
                    score REAL NOT NULL,
                    UNIQUE(trade_date, code)
                );
                CREATE INDEX IF NOT EXISTS idx_ds_date_code ON daily_settlement(trade_date, code);
                CREATE TABLE IF NOT EXISTS monthly_summary (
                    ym TEXT PRIMARY KEY,
                    avg_ret_pct REAL NOT NULL,
                    win_rate REAL NOT NULL,
                    top_code TEXT NOT NULL,
                    top_name TEXT NOT NULL,
                    top_score REAL NOT NULL,
                    settled_days INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trade_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    action TEXT NOT NULL,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    price REAL NOT NULL,
                    pnl_pct REAL NOT NULL,
                    reason TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sim_wallet(mode TEXT PRIMARY KEY, cash REAL NOT NULL CHECK(cash>=0));
                CREATE INDEX IF NOT EXISTS ix_trade_day ON trade_logs(mode,created_at);
                CREATE INDEX IF NOT EXISTS ix_position ON positions(mode,code);
                CREATE TABLE IF NOT EXISTS rotation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    cycle_type TEXT NOT NULL,
                    dropped_codes TEXT NOT NULL,
                    added_codes TEXT NOT NULL,
                    note TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS web_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    captured_at TEXT NOT NULL,
                    code TEXT NOT NULL,
                    name TEXT NOT NULL,
                    source TEXT NOT NULL,
                    live_price REAL,
                    change_pct REAL,
                    headlines_json TEXT NOT NULL,
                    summary TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ws_code_time ON web_snapshots(code, captured_at);
                """
            )
            if "realized_won" not in {r[1] for r in conn.execute("PRAGMA table_info(trade_logs)")}:
                conn.execute("ALTER TABLE trade_logs ADD COLUMN realized_won REAL")
            conn.execute("INSERT OR IGNORE INTO sim_wallet VALUES ('sim',?)", (_load_cfg()["cash"],))
            cnt = conn.execute("SELECT COUNT(*) FROM universe_100").fetchone()[0]
            if cnt == 0:
                now = time.strftime("%Y-%m-%d %H:%M:%S")
                rng = random.Random(2026)
                rows = []
                # 국내 60종목 중 50개 활성 + 10개 후보, 해외 60종목 중 50개 활성 + 10개 후보 = 총 120종목(활성 100종목)
                for idx, (code, name, sec, base_p) in enumerate(_KR_BASES):
                    active = 1 if idx < 50 else 0
                    vol = round(rng.uniform(1.1, 4.8), 2)
                    mom = round(rng.uniform(42.0, 96.0), 1)
                    win = round(rng.uniform(48.0, 82.0), 1)
                    rows.append((code, name, "KR", sec, base_p, base_p, round(base_p * 0.97, 1), round(base_p * 0.93, 1), vol, mom, win, active, now))
                for idx, (code, name, sec, base_p) in enumerate(_US_BASES):
                    active = 1 if idx < 50 else 0
                    vol = round(rng.uniform(1.2, 5.2), 2)
                    mom = round(rng.uniform(45.0, 98.0), 1)
                    win = round(rng.uniform(50.0, 85.0), 1)
                    rows.append((code, name, "US", sec, base_p, base_p, round(base_p * 0.96, 1), round(base_p * 0.92, 1), vol, mom, win, active, now))
                conn.executemany(
                    "INSERT INTO universe_100 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    rows,
                )
            conn.commit()
        finally:
            conn.close()

# ==============================================================================
# [4] 변동성 기반 비중 계산 · 매수/매도 · -3.5% 손절 & 4단계 이익 극대화 엔진
# ==============================================================================
def calc_volatility_weight(volatility: float) -> float:
    """변동성(1~5%)이 낮을수록 비중을 높이고 높을수록 줄입니다 (8% ~ 20%)."""
    v = max(0.8, min(6.0, float(volatility or 2.5)))
    w = 24.0 - (v * 3.0)
    return round(max(8.0, min(20.0, w)), 1)


def _append_chat(role, text):
    with ENGINE_LOCK:
        return _store_chat(role,text)

def _store_chat(role: str, text: str) -> list[dict]:
    """대화형 자연어 실행 창 이력을 최대 40건까지 저장합니다."""
    cfg = _load_cfg()
    hist = list(cfg.get("chat_history") or [])
    hist.append({"role": role, "text": text, "time": time.strftime("%H:%M:%S")})
    cfg["chat_history"] = hist[-40:]
    _save_cfg(cfg)
    return cfg["chat_history"]


def _cash(conn):
    return float(conn.execute("SELECT cash FROM sim_wallet WHERE mode='sim'").fetchone()[0])


def _begin_trade(conn, cfg):
    if cfg["mode"] != "sim":
        raise ValueError("모의계좌 전용입니다.")
    conn.execute("BEGIN IMMEDIATE")
    cfg["cash"] = _cash(conn)


def _finish_trade(conn, cfg):
    conn.execute("UPDATE sim_wallet SET cash=? WHERE mode='sim'", (cfg["cash"],))
    conn.commit()


def _portfolio_metrics(conn: sqlite3.Connection, cfg: dict) -> dict:
    """현재 계좌 평가자산, 총 손익률(%), 당일 실현손익, 서킷브레이커 발동 여부를 계산합니다."""
    mode = cfg.get("mode", "sim")
    rows = conn.execute("SELECT * FROM positions WHERE mode=?", (mode,)).fetchall()
    cash = _cash(conn)
    init_cash = float(cfg.get("initial_cash", 100_000_000))
    stock_val = sum(r["qty"] * r["cur_price"] for r in rows)
    cost_val = sum(r["qty"] * r["avg_price"] for r in rows)
    total_asset = cash + stock_val
    total_pnl_pct = round(((total_asset - init_cash) / max(1.0, init_cash)) * 100, 2)
    cb = (total_asset-init_cash)*100 <= CIRCUIT_BREAKER_PCT * init_cash
    AUTO_STATE["circuit_breaker"] = cb

    today = time.strftime("%Y-%m-%d")
    # 이전 기록은 반올림된 수익률로 매입원금을 역산한다.
    today_realized_won = conn.execute("""
        SELECT COALESCE(SUM(COALESCE(realized_won,
            qty*price*pnl_pct/NULLIF(100.0+pnl_pct,0))),0)
        FROM trade_logs WHERE mode=? AND created_at>=? AND created_at<?
          AND action NOT IN ('매수','직접매수','직접추매')
    """, (mode,today,today+"~")).fetchone()[0]
    today_realized_pct = round((today_realized_won / max(1.0, init_cash)) * 100, 2)
    daily_halt = today_realized_won * 100 <= DAILY_LOSS_LIMIT_PCT * init_cash
    AUTO_STATE["daily_loss_halted"] = daily_halt

    return {
        "mode": mode,
        "cash": round(cash),
        "stock_val": round(stock_val),
        "cost_val": round(cost_val),
        "total_asset": round(total_asset),
        "total_pnl_pct": total_pnl_pct,
        "today_realized_pct": today_realized_pct,
        "today_realized_won": round(today_realized_won, 2),
        "circuit_breaker": cb,
        "daily_loss_halted": daily_halt,
        "holding_count": len(rows),
    }


def _find_stock(conn: sqlite3.Connection, code_or_name: str):
    q = (code_or_name or "").strip()
    if not q:
        return None
    return _unique_stock(conn,q,False)


def _unique_stock(conn,q,held):
    q = q.strip()
    if not q:
        return None
    base = "SELECT * FROM positions WHERE mode='sim' AND " if held else "SELECT * FROM universe_100 WHERE "
    for clause in ("code=? COLLATE NOCASE","name=? COLLATE NOCASE","instr(upper(name),upper(?))>0"):
        rows = conn.execute(base+clause+" LIMIT 2",(q,)).fetchall()
        if rows:
            return rows[0] if len(rows)==1 else None
    return None


def buy_stock(code_or_name: str, custom_weight: float | None = None, custom_qty: int | None = None, is_manual: bool = False) -> dict:
    """종목을 매수합니다. (자동: 5종목·업종분산·물타기금지 준수 / 사용자 직접 주문: 수량·비중 자유 지정)"""
    with ENGINE_LOCK:
        cfg = _load_cfg()
        if cfg.get("mode") == "real" and not (cfg.get("real_unlock") and vault_decrypt(cfg.get("kis_app_key", ""))):
            return {"ok": False, "error": "실제투자 모드는 KIS API 키 등록 및 이중 잠금 해제 후에만 주문할 수 있습니다."}
        conn = _db_conn()
        try:
            _begin_trade(conn, cfg)
            pm = _portfolio_metrics(conn, cfg)
            if pm["circuit_breaker"]:
                return {"ok": False, "error": f"계좌 서킷브레이커({CIRCUIT_BREAKER_PCT}%) 발동 중이어서 신규 매수가 차단되었습니다."}
            if not is_manual and pm["daily_loss_halted"]:
                return {"ok": False, "error": f"일일 손실 한도({DAILY_LOSS_LIMIT_PCT}%)에 도달해 오늘 자동 매수를 중지했습니다."}

            st = _find_stock(conn, code_or_name)
            if not st:
                return {"ok": False, "error": f"100종목 DB에서 '{code_or_name}' 종목을 찾지 못했습니다."}
            mode = cfg["mode"]
            existing = conn.execute("SELECT * FROM positions WHERE mode=? AND code=?", (mode, st["code"])).fetchone()
            if existing and not is_manual:
                return {"ok": False, "error": f"{st['name']}({st['code']})은 이미 보유 중입니다. (자동 물타기 금지 원칙)"}

            if not existing and pm["holding_count"] >= MAX_HOLDINGS:
                return {"ok": False, "error": f"최대 보유 한도({MAX_HOLDINGS}종목)에 도달했습니다."}

            if not existing and not is_manual and custom_qty is None:
                signal,reason=_entry(st,pm)
                if signal!="매수 검토" or not st["is_active"]:
                    return {"ok":False,"error":reason}
            if not existing and not is_manual:
                sec_cnt = conn.execute(
                    "SELECT COUNT(*) FROM positions p JOIN universe_100 u ON p.code=u.code WHERE p.mode=? AND u.sector=?",
                    (mode, st["sector"]),
                ).fetchone()[0]
                if sec_cnt >= MAX_PER_SECTOR:
                    return {"ok": False, "error": f"'{st['sector']}' 업종 집중 방지(최대 {MAX_PER_SECTOR}종목)로 매수를 건너뛰었습니다."}

            price = float(existing["cur_price"] if existing else st["price"])
            if not math.isfinite(price) or price <= 0:
                return {"ok":False,"error":"가격을 확인하세요."}
            if custom_weight is not None and not (0 < float(custom_weight) <= 100):
                return {"ok":False,"error":"비중을 확인하세요."}
            if custom_qty is not None and not re.fullmatch(r"[1-9][0-9]{0,11}",str(custom_qty)):
                return {"ok":False,"error":"수량은 양의 정수로 입력하세요."}
            if custom_qty is not None:
                qty = int(custom_qty)
                if qty * price > float(cfg["cash"]):
                    return {"ok": False, "error": f"가용 현금({float(cfg['cash']):,.0f}원)이 부족해 {qty}주를 매수할 수 없습니다."}
                weight = round((qty * price / max(1.0, float(cfg["initial_cash"]))) * 100.0, 1)
            else:
                weight = float(custom_weight) if custom_weight else calc_volatility_weight(st["volatility"])
                weight = max(1.0 if is_manual else 8.0, min(50.0 if is_manual else 20.0, weight))
                budget = min(float(cfg["cash"]), float(cfg["initial_cash"]) * (weight / 100.0))
                qty = int(budget // price)
                if qty <= 0:
                    return {"ok": False, "error": "가용 현금이 부족하여 1주도 매수할 수 없습니다."}

            spent = qty * price
            cfg["cash"] = round(float(cfg["cash"]) - spent, 2)
            now = time.strftime("%Y-%m-%d %H:%M:%S")

            if existing:
                old_qty = int(existing["qty"])
                new_qty = old_qty + qty
                new_avg = ((old_qty * float(existing["avg_price"])) + spent) / new_qty
                new_w = round(float(existing["weight_pct"]) + weight, 1)
                conn.execute("UPDATE positions SET qty=?, avg_price=?, weight_pct=? WHERE id=?", (new_qty, new_avg, new_w, existing["id"]))
                tag = "직접추매"
            else:
                conn.execute(
                    "INSERT INTO positions (mode,code,name,qty,avg_price,cur_price,peak_price,weight_pct,breakeven_armed,partial_sold,opened_at) VALUES (?,?,?,?,?,?,?,?,0,0,?)",
                    (mode, st["code"], st["name"], qty, price, price, price, weight, now),
                )
                tag = "직접매수" if is_manual else "매수"

            conn.execute(
                "INSERT INTO trade_logs (created_at,mode,action,code,name,qty,price,pnl_pct,reason) VALUES (?,?,?,?,?,?,?,?,?)",
                (now, mode, tag, st["code"], st["name"], qty, price, 0.0, f"{'사용자 직접 주문' if is_manual else '자동'} · 비중 {weight}% · 점수 {st['momentum_score']}"),
            )
            _finish_trade(conn, cfg)
            return {"ok": True, "message": f"[{tag}] {st['name']}({st['code']}) {qty}주 매수 완료 (단가 {price:,.0f}원, 총 {spent:,.0f}원)"}
        finally:
            conn.close()


def _sell_position(conn: sqlite3.Connection, cfg: dict, pos: sqlite3.Row, sell_qty: int, reason: str, action: str = "매도") -> str:
    """보유 포지션의 전부 또는 일부를 매도하고 매매 이력을 기록합니다."""
    sell_qty = min(int(pos["qty"]), max(1, int(sell_qty)))
    cur_p = float(pos["cur_price"])
    avg_p = float(pos["avg_price"])
    pnl_pct = round(((cur_p - avg_p) / max(1.0, avg_p)) * 100, 2)
    cfg["cash"] = round(float(cfg["cash"]) + sell_qty * cur_p, 2)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    rem = int(pos["qty"]) - sell_qty
    if rem <= 0:
        conn.execute("DELETE FROM positions WHERE id=?", (pos["id"],))
    else:
        conn.execute("UPDATE positions SET qty=?, partial_sold=1 WHERE id=?", (rem, pos["id"]))
    conn.execute(
        "INSERT INTO trade_logs (created_at,mode,action,code,name,qty,price,pnl_pct,reason,realized_won) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (now, cfg["mode"], action, pos["code"], pos["name"], sell_qty, cur_p, pnl_pct, reason, (cur_p-avg_p)*sell_qty),
    )
    return f"[{action}] {pos['name']} {sell_qty}주 @ {cur_p:,.0f}원 ({pnl_pct:+.2f}%) — {reason}"


def manual_sell(pos_id: int | None = None, code_or_name: str = "", sell_pct: float = 100.0, custom_qty: int | None = None) -> dict:
    """투자자가 보유 종목을 원하는 비율(15%/30%/50%/전량) 또는 수량으로 직접 매도합니다."""
    with ENGINE_LOCK:
        cfg = _load_cfg()
        conn = _db_conn()
        try:
            _begin_trade(conn, cfg)
            if pos_id:
                pos = conn.execute("SELECT * FROM positions WHERE id=? AND mode=?", (pos_id, cfg["mode"])).fetchone()
            else:
                q = (code_or_name or "").strip()
                pos = _unique_stock(conn,q,True)
            if not pos:
                return {"ok": False, "error": "보유 중인 해당 종목을 찾을 수 없습니다."}
            held_qty = int(pos["qty"])
            if custom_qty is not None and not re.fullmatch(r"[1-9][0-9]{0,11}",str(custom_qty)):
                return {"ok":False,"error":"수량은 양의 정수로 입력하세요."}
            if custom_qty is not None:
                if int(custom_qty)>held_qty:
                    return {"ok":False,"error":"보유 수량보다 많이 매도할 수 없습니다."}
                sq = int(custom_qty)
            else:
                pct = float(sell_pct)
                if not 0 < pct <= 100:
                    return {"ok":False,"error":"매도 비율을 확인하세요."}
                if pct < 100 and held_qty == 1:
                    return {"ok":False,"error":"1주만 남았습니다. 모두 매도하려면 전량 매도를 선택하세요."}
                sq = held_qty if pct == 100 else min(held_qty-1,max(1,round(held_qty*pct/100)))
            label = "직접전량매도" if sq >= held_qty else "직접부분매도"
            msg = _sell_position(conn, cfg, pos, sq, f"사용자 직접 주문 ({sq}/{held_qty}주)", label)
            _finish_trade(conn, cfg)
            return {"ok": True, "message": msg}
        finally:
            conn.close()


def emergency_liquidate_all() -> dict:
    """비상 정지: 자동매매를 즉시 끄고 보유 중인 모든 종목을 현재가로 안전 청산합니다."""
    AUTO_STATE["auto_minute_on"] = False
    AUTO_STATE["auto_full_on"] = False
    with ENGINE_LOCK:
        cfg = _load_cfg()
        conn = _db_conn()
        try:
            _begin_trade(conn, cfg)
            rows = conn.execute("SELECT * FROM positions WHERE mode=?", (cfg["mode"],)).fetchall()
            sold = []
            for pos in rows:
                sold.append(_sell_position(conn, cfg, pos, pos["qty"], "사용자 비상 전량 청산", "비상청산"))
            _finish_trade(conn, cfg)
            return {"ok": True, "count": len(sold), "message": f"자동매매 중지 및 보유 {len(sold)}종목 안전 청산 완료"}
        finally:
            conn.close()


class KisRateLimiter:
    """한국투자증권(KIS) API 초당 호출 제한(모의 1건/초, 실전 18건/초)을 준수하는 조절기입니다."""
    def __init__(self):
        self._lock = threading.Lock()
        self._last_ts = 0.0

    def wait(self, mode: str) -> None:
        gap = 1.05 if mode == "sim" else 0.06
        with self._lock:
            now = time.monotonic()
            if now - self._last_ts < gap:
                time.sleep(gap - (now - self._last_ts))
            self._last_ts = time.monotonic()


KIS_LIMITER = KisRateLimiter()


def check_kis_connection() -> dict:
    """KIS API 저장 값과 계좌번호 형식만 로컬에서 확인합니다."""
    cfg = _load_cfg()
    app_key = vault_decrypt(cfg.get("kis_app_key", ""))
    app_sec = vault_decrypt(cfg.get("kis_app_secret", ""))
    acc = vault_decrypt(cfg.get("kis_account", ""))
    if not (app_key and app_sec and acc):
        return {"ok": False, "error": "KIS App Key / Secret / 계좌번호가 모두 입력·저장되어야 합니다."}
    digits = re.sub(r"[^0-9]", "", acc)
    if len(digits) != 10:
        return {"ok": False, "error": f"계좌번호는 숫자 10자리(8자리+2자리, 예: 12345678-01)여야 합니다. (현재 {len(digits)}자리)"}
    # 저장된 값의 형식만 검사한다. 원격 인증·잔고·주문은 수행하지 않는다.
    return {
        "ok": True,
        "message": "KIS 로컬 설정 형식 확인 완료 · 계좌 및 키 저장 확인 · 실제 증권사 인증/연결/주문은 검증되지 않았습니다.",
    }


def run_minute_adjustment(simulate_move: bool = True, execute=True) -> dict:
    """매분(60초) 보유 종목(최대 5종목)을 점검해 -3.5% 손절·4단계 익절을 실행합니다."""
    with ENGINE_LOCK:
        cfg = _load_cfg()
        conn = _db_conn()
        events = []
        try:
            _begin_trade(conn, cfg)
            rows = conn.execute("SELECT * FROM positions WHERE mode=?", (cfg["mode"],)).fetchall()
            rng = random.Random()
            for pos in rows:
                cur_p = float(pos["cur_price"])
                if simulate_move:
                    delta = rng.uniform(-0.024, 0.024)
                    cur_p = max(100.0, round(cur_p * (1.0 + delta), 1))
                peak_p = max(float(pos["peak_price"]), cur_p)
                avg_p = float(pos["avg_price"])
                ret_pct = ((cur_p - avg_p) / max(1.0, avg_p)) * 100.0
                peak_ret = ((peak_p - avg_p) / max(1.0, avg_p)) * 100.0
                drop_from_peak = ((peak_p - cur_p) / max(1.0, peak_p)) * 100.0

                conn.execute("UPDATE positions SET cur_price=?, peak_price=? WHERE id=?", (cur_p, peak_p, pos["id"]))

                pos = dict(pos, cur_price=cur_p, peak_price=peak_p)
                conn.execute("UPDATE universe_100 SET price=? WHERE code=?", (cur_p,pos["code"]))
                if not execute:
                    continue
                label,action,qty,reason=_signal(pos)
                if ret_pct>=TAKE_PROFIT_BREAKEVEN and not pos["breakeven_armed"]:
                    conn.execute("UPDATE positions SET breakeven_armed=1 WHERE id=?",(pos["id"],))
                    if not action:events.append(f"[보유] {pos['name']} 수익 보호선 +1%를 활성화했습니다.")
                if action:
                    msg=_sell_position(conn,cfg,pos,qty,reason,action)
                    events.append(f"[{label}] 모의 체결 · {msg}")
            _finish_trade(conn,cfg)
            AUTO_STATE["last_tick_at"] = time.strftime("%H:%M:%S")
            pm = _portfolio_metrics(conn, cfg)
            return {"ok": True, "events": events, "portfolio": pm}
        finally:
            conn.close()


# ==============================================================================
# [5] 일일 결산 · 월간 성과 추적 · 일간/월간/분기/하이브리드 100종목 갱신 엔진
# ==============================================================================
def run_daily_settlement() -> dict:
    """활성 100종목(및 후보군)의 일일 종가·수익률·모멘텀·20/60일선을 일괄 결산합니다."""
    with ENGINE_LOCK:
        conn = _db_conn()
        try:
            rows = conn.execute("SELECT * FROM universe_100").fetchall()
            rng = random.Random()
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            today = time.strftime("%Y-%m-%d")
            ym = time.strftime("%Y-%m")
            ds_rows = []
            tot_ret = 0.0
            win_cnt = 0
            best = None

            for r in rows:
                prev_p = float(r["price"])
                # 섹터/변동성 반영 모의 일간 변동률(-3.8% ~ +4.4%)
                vol_scale = max(0.5, float(r["volatility"]) / 2.5)
                ret_pct = round(rng.uniform(-2.85, 2.85) * vol_scale, 2)
                new_p = max(500.0, round(prev_p * (1.0 + ret_pct / 100.0), 1))
                ma20 = round(float(r["ma20"]) * 0.95 + new_p * 0.05, 1)
                ma60 = round(float(r["ma60"]) * 0.983 + new_p * 0.017, 1)
                # 추세(20일선 > 60일선) + 일간 모멘텀 반영 종합 점수
                trend_bonus = 8.0 if ma20 >= ma60 else -4.0
                new_mom = round(max(10.0, min(99.9, float(r["momentum_score"]) * 0.8 + (50.0 + ret_pct * 8.0 + trend_bonus) * 0.2)), 1)
                new_win = round(max(20.0, min(95.0, float(r["monthly_win_rate"]) * 0.92 + (100.0 if ret_pct > 0 else 0.0) * 0.08)), 1)

                conn.execute(
                    "UPDATE universe_100 SET prev_price=?, price=?, ma20=?, ma60=?, momentum_score=?, monthly_win_rate=?, updated_at=? WHERE code=?",
                    (prev_p, new_p, ma20, ma60, new_mom, new_win, now, r["code"]),
                )
                conn.execute("UPDATE positions SET cur_price=?, peak_price=MAX(peak_price,?) WHERE mode='sim' AND code=?", (new_p,new_p,r["code"]))
                if int(r["is_active"]) == 1:
                    ds_rows.append((today, r["code"], r["name"], new_p, ret_pct, new_mom))
                    tot_ret += ret_pct
                    if ret_pct > 0:
                        win_cnt += 1
                    if not best or new_mom > best[2]:
                        best = (r["code"], r["name"], new_mom)

            conn.executemany(
                "INSERT OR REPLACE INTO daily_settlement (trade_date,code,name,close_price,daily_ret_pct,score) VALUES (?,?,?,?,?,?)",
                ds_rows,
            )
            avg_ret = round(tot_ret / max(1, len(ds_rows)), 2)
            win_rate = round((win_cnt / max(1, len(ds_rows))) * 100.0, 1)
            settled_days = conn.execute("SELECT COUNT(DISTINCT trade_date) FROM daily_settlement WHERE trade_date LIKE ?", (f"{ym}%",)).fetchone()[0]
            if best:
                conn.execute(
                    "INSERT OR REPLACE INTO monthly_summary VALUES (?,?,?,?,?,?,?,?)",
                    (ym, avg_ret, win_rate, best[0], best[1], best[2], settled_days, now),
                )
            conn.commit()
            AUTO_STATE["last_settlement_date"] = f"{today} ({now.split()[1]})"
            return {
                "ok": True,
                "trade_date": today,
                "count": len(ds_rows),
                "avg_ret_pct": avg_ret,
                "win_rate": win_rate,
                "best": {"code": best[0], "name": best[1], "score": best[2]} if best else None,
            }
        finally:
            conn.close()


def rotate_universe(cycle_type: str | None = None) -> dict:
    """일간 / 월간 / 분기별 / 하이브리드 전략에 따라 100종목 유니버스를 갱신합니다.
    - daily(일간): 일일 점수 하위 5종목 ↔ 후보군 상위 5종목 교체
    - monthly(월간): 한 달 추적 기반 하위 10종목 ↔ 후보군 상위 10종목 교체
    - quarterly(분기별): 3개월 실적 기준 전체 120종목 재평가 후 상위 100종목 재편
    - hybrid(하이브리드 권장): 월간 하위 10종목 교체 + 분기 종합 점수 기준 정렬
    """
    with ENGINE_LOCK:
        cfg = _load_cfg()
        ctype = (cycle_type or cfg.get("rotation_mode") or "hybrid").lower()
        if ctype not in ("daily", "monthly", "quarterly", "hybrid"):
            ctype = "hybrid"
        cfg["rotation_mode"] = ctype
        _save_cfg(cfg)
        AUTO_STATE["rotation_mode"] = ctype

        conn = _db_conn()
        try:
            all_rows = conn.execute("SELECT * FROM universe_100").fetchall()
            scored = []
            for r in all_rows:
                # 고수익 추구 + 변동성 방어 종합 점수: 모멘텀 55% + 월간 승률 35% - 변동성 패널티
                comp_score = float(r["momentum_score"]) * 0.55 + float(r["monthly_win_rate"]) * 0.35 - float(r["volatility"]) * 2.0
                scored.append((comp_score, r))
            scored.sort(key=lambda x: x[0], reverse=True)

            active_list = [x for x in scored if int(x[1]["is_active"]) == 1]
            reserve_list = [x for x in scored if int(x[1]["is_active"]) == 0]

            if ctype == "quarterly":
                # 분기별: 전체 후보 120종목 중 종합 점수 상위 100개 일괄 편입
                top100 = {x[1]["code"] for x in scored[:100]}
                dropped = [x[1]["name"] for x in active_list if x[1]["code"] not in top100]
                added = [x[1]["name"] for x in reserve_list if x[1]["code"] in top100]
                for _, r in scored:
                    conn.execute("UPDATE universe_100 SET is_active=? WHERE code=?", (1 if r["code"] in top100 else 0, r["code"]))
                note = f"분기별 전체 리밸런싱: 120종목 재평가 후 상위 100종목 편입 (교체 {len(added)}건)"
            else:
                swap_n = 5 if ctype == "daily" else 10
                swap_n = min(swap_n, len(reserve_list), len(active_list))
                to_drop = [x[1] for x in active_list[-swap_n:]] if swap_n else []
                to_add = [x[1] for x in reserve_list[:swap_n]] if swap_n else []
                dropped = [r["name"] for r in to_drop]
                added = [r["name"] for r in to_add]
                for r in to_drop:
                    conn.execute("UPDATE universe_100 SET is_active=0 WHERE code=?", (r["code"],))
                for r in to_add:
                    conn.execute("UPDATE universe_100 SET is_active=1 WHERE code=?", (r["code"],))
                label = {"daily": "일간", "monthly": "월간", "hybrid": "하이브리드(일일결산+월간교체)"}[ctype]
                note = f"{label} 갱신: 하위 {len(dropped)}종목 제외 → 후보 상위 {len(added)}종목 편입"

            now = time.strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                "INSERT INTO rotation_logs (created_at,cycle_type,dropped_codes,added_codes,note) VALUES (?,?,?,?,?)",
                (now, ctype, ", ".join(dropped[:10]) or "없음", ", ".join(added[:10]) or "없음", note),
            )
            conn.commit()
            return {"ok": True, "cycle_type": ctype, "dropped": dropped, "added": added, "note": note}
        finally:
            conn.close()


def auto_buy_top_candidates(max_new: int = 1, exclude=()) -> dict:
    """일일·월간 종합 점수가 가장 높은 활성 종목 중 미보유 상위 종목을 자동 매수합니다."""
    conn = _db_conn()
    try:
        cfg = _load_cfg()
        held = {r["code"] for r in conn.execute("SELECT code FROM positions WHERE mode=?", (cfg["mode"],)).fetchall()}
        cands = conn.execute(
            """SELECT code, name FROM universe_100 AS u
               WHERE is_active=1 AND ma20>=ma60 AND price>0
               AND NOT EXISTS (SELECT 1 FROM positions p WHERE p.mode='sim' AND p.code=u.code)
               ORDER BY (momentum_score*0.55 + monthly_win_rate*0.35 - volatility*2.0) DESC, code"""
        ).fetchall()
    finally:
        conn.close()

    bought = []
    for c in cands:
        if len(bought) >= max_new:
            break
        if c["code"] in held or c["code"] in exclude:
            continue
        r = buy_stock(c["code"])
        if r["ok"]:
            bought.append(r["message"])
        elif "업종 집중" in r.get("error","") or "1주도" in r.get("error",""):
            continue
        else:
            break
    if not bought:
        return {"ok": False, "error": "신규 매수 가능한 종목이 없거나 보유 한도(5종목)/서킷브레이커 조건에 걸렸습니다."}
    return {"ok": True, "message": " / ".join(bought)}


# ==============================================================================
# [5-2] 실시간 인터넷 감시(시세·뉴스 축적) & 데이터 기반 투자 조언 엔진
# ==============================================================================
def _yahoo_ticker(code: str, market: str) -> str:
    return f"{code}.KS" if market == "KR" and code.isdigit() else code


def fetch_live_web_intel(code: str, name: str, market: str) -> dict:
    """실시간 인터넷(Yahoo Finance 공개 시세 + Google News RSS)을 조회해 SQLite web_snapshots에 축적합니다.
    (오프라인/차단 환경에서는 오류 없이 안전하게 로컬 누적 DB 모드로 폴백합니다.)
    """
    live_price = None
    change_pct = None
    headlines = []
    sources_used = []
    ticker = _yahoo_ticker(code, market)

    # 1) 공개 시세 조회 (Yahoo Finance Chart API)
    try:
        y_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}?interval=1d&range=5d"
        req = urllib.request.Request(y_url, headers={"User-Agent": "KOOGLE-Stock/3.0"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            jd = json.loads(resp.read(200_000).decode("utf-8", errors="replace"))
        meta = jd.get("chart", {}).get("result", [{}])[0].get("meta", {})
        lp = meta.get("regularMarketPrice")
        pc = meta.get("chartPreviousClose") or meta.get("previousClose")
        if lp:
            live_price = round(float(lp), 2)
            if pc:
                change_pct = round(((live_price - float(pc)) / max(1e-6, float(pc))) * 100.0, 2)
            sources_used.append("Yahoo Finance")
    except Exception:
        pass

    # 2) 실시간 뉴스 헤드라인 조회 (Google News RSS)
    try:
        q_str = urllib.parse.quote(f"{name} 주식" if market == "KR" else f"{name} stock")
        rss_url = f"https://news.google.com/rss/search?q={q_str}&hl=ko&gl=KR&ceid=KR:ko"
        req = urllib.request.Request(rss_url, headers={"User-Agent": "KOOGLE-Stock/3.0"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            xml_txt = resp.read(250_000).decode("utf-8", errors="replace")
        root = ET.fromstring(xml_txt)
        for item in root.findall("./channel/item")[:4]:
            t = (item.findtext("title") or "").strip()
            if t:
                headlines.append(t)
        if headlines:
            sources_used.append("Google News RSS")
    except Exception:
        pass

    now = time.strftime("%Y-%m-%d %H:%M:%S")
    online_ok = bool(sources_used)
    summary = (
        f"실시간 수집 ({', '.join(sources_used)})"
        if online_ok
        else "인터넷 연결 제한/오프라인 — 로컬 누적 DB 데이터만 사용"
    )
    if online_ok:
        with ENGINE_LOCK:
            conn = _db_conn()
            try:
                conn.execute(
                    "INSERT INTO web_snapshots (captured_at,code,name,source,live_price,change_pct,headlines_json,summary) VALUES (?,?,?,?,?,?,?,?)",
                    (now, code, name, ", ".join(sources_used), live_price, change_pct, json.dumps(headlines, ensure_ascii=False), summary),
                )
                conn.commit()
            finally:
                conn.close()
    return {
        "online_ok": online_ok,
        "live_price": live_price,
        "change_pct": change_pct,
        "headlines": headlines,
        "source": ", ".join(sources_used) or "로컬 DB",
        "captured_at": now,
    }


def run_web_watch_cycle(limit: int = 5) -> dict:
    """보유 종목 및 상위 추천 종목의 실시간 시세·뉴스를 수집해 web_snapshots에 누적합니다."""
    conn = _db_conn()
    try:
        cfg = _load_cfg()
        held = conn.execute("SELECT u.code, u.name, u.market FROM positions p JOIN universe_100 u ON p.code=u.code WHERE p.mode=?", (cfg["mode"],)).fetchall()
        top = conn.execute("SELECT code, name, market FROM universe_100 WHERE is_active=1 ORDER BY momentum_score DESC LIMIT ?", (limit,)).fetchall()
    finally:
        conn.close()
    targets = []
    seen = set()
    for r in list(held) + list(top):
        if r["code"] not in seen:
            seen.add(r["code"])
            targets.append(r)
        if len(targets) >= limit:
            break
    ok_cnt = 0
    for r in targets:
        res = fetch_live_web_intel(r["code"], r["name"], r["market"])
        if res["online_ok"]:
            ok_cnt += 1
    AUTO_STATE["last_web_watch_at"] = time.strftime("%H:%M:%S")
    return {"ok": True, "checked": len(targets), "online_saved": ok_cnt, "at": AUTO_STATE["last_web_watch_at"]}


def _call_gemini_advisor(prompt_text: str) -> str:
    """Gemini API 키가 설정된 경우에만 축적 데이터+실시간 뉴스를 요약 조언으로 다듬습니다."""
    cfg = _load_cfg()
    gkey = vault_decrypt(cfg.get("gemini_api_key", ""))
    if not gkey:
        return ""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={urllib.parse.quote(gkey)}"
        payload = json.dumps({"contents": [{"parts": [{"text": prompt_text}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            jd = json.loads(resp.read(300_000).decode("utf-8", errors="replace"))
        return jd["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return ""


def _signal(p):
    """모의 보유분의 동일 조건을 설명과 주문에 사용한다."""
    avg,cur=float(p["avg_price"]),float(p["cur_price"])
    peak=max(cur,float(p["peak_price"]))
    qty=int(p["qty"])
    ret=(cur-avg)*100/avg
    gain=(peak-avg)*100/avg
    drop=(peak-cur)*100/peak
    armed=bool(p["breakeven_armed"]) or ret>=TAKE_PROFIT_BREAKEVEN
    if ret<=STOP_LOSS_PCT:
        return "위험","자동손절",qty,f"평균 매입가 대비 {STOP_LOSS_PCT:g}% 손절선에 도달해 전량 매도 조건입니다."
    if ret>=TAKE_PROFIT_CAP:
        return "전량 매도","상한익절",qty,f"평균 매입가 대비 +{TAKE_PROFIT_CAP:g}% 목표에 도달했습니다."
    if armed and ret<=1:
        return "전량 매도","본절매도",qty,"+5%를 넘긴 뒤 수익률이 보호선 +1% 이하로 내려왔습니다."
    if gain>=TRAILING_TRIGGER and drop>=TRAILING_DROP:
        return "전량 매도","추적익절",qty,f"최고 수익률은 {gain:+.1f}%였지만 고점에서 {drop:.2f}% 내려와 추적 매도 조건에 걸렸습니다."
    if ret>=TAKE_PROFIT_PARTIAL and not p["partial_sold"] and qty>=2:
        n=max(1,int(qty*.30))
        return "분할 매도","분할익절",n,f"수익률이 +15% 이상입니다. 보유량의 30% 기준으로 {n}주를 분할 매도할 조건입니다."
    if ret<=-2:
        return "위험","",0,f"손절선까지 {ret-STOP_LOSS_PCT:.2f}%p 남았습니다. 추가 매수보다 하락 위험을 먼저 확인하세요."
    if ret<0:
        return "관망","",0,"매입가보다 낮지만 아직 손절선에는 닿지 않았습니다."
    if gain>=TRAILING_TRIGGER:
        return "보유","",0,f"고점 {peak:,.1f}원에서 {drop:.2f}% 내렸습니다. 추적 매도 기준은 {peak*(1-TRAILING_DROP/100):,.1f}원입니다."
    if armed:
        return "보유","",0,f"수익 보호 구간입니다. 수익률이 +1%로 내려가는 {avg*1.01:,.1f}원을 확인하세요."
    return "보유","",0,f"아직 매도 조건은 없습니다. +5%인 {avg*1.05:,.1f}원부터 수익 보호를 점검합니다."


def _entry(st,pm):
    if pm["circuit_breaker"] or pm["daily_loss_halted"]:
        return "위험","계좌 손실 기준에 걸려 자동 매수를 중지했습니다."
    if pm["holding_count"]>=MAX_HOLDINGS or pm["cash"]<st["price"]:
        return "관망","보유 한도 또는 가용 현금 때문에 신규 편입이 어렵습니다."
    if st["ma20"]<st["ma60"]:
        return "관망","모의 20일선이 60일선 아래입니다. 추세 회복을 기다리는 조건입니다."
    return "매수 검토","모의 20일선이 60일선 이상입니다. 같은 조건의 후보를 점수순으로 비교하며 업종 한도도 확인합니다."


def _holding(p,question=""):
    label,action,n,reason=_signal(p)
    avg,cur=float(p["avg_price"]),float(p["cur_price"])
    qty=int(p["qty"])
    ret=100*(cur-avg)/avg
    text=(f"[{label}] {p['name']} {qty}주 · {ret:+.2f}% ({(cur-avg)*qty:+,.0f}원)\n"
          f"평균 {avg:,.1f}원, 모의 현재가 {cur:,.1f}원입니다. {reason}\n"
          f"손절 기준은 평균 매입가의 -3.5%인 {avg*.965:,.1f}원입니다.")
    if re.search("매수|살까|사도|추매|물타",question):
        text+=" 이미 보유한 종목이라 자동 추가 매수 대상에서 제외합니다."
    if qty>1 and (label=="분할 매도" or re.search("매도|팔까|분할|몇 주|몇주",question)):
        parts=[f"{pct}% {min(qty-1,max(1,round(qty*pct/100)))}주" for pct in (15,30,50)]
        text+="\n수동 선택 · "+" / ".join(parts+[f"전량 {qty}주"])
    elif qty==1:
        text+=" 1주만 남아 분할 매도는 할 수 없습니다."
    return text


def _external(conn,st):
    r=conn.execute("SELECT captured_at,live_price,headlines_json FROM web_snapshots WHERE code=? ORDER BY id DESC LIMIT 1",(st["code"],)).fetchone()
    if not r:
        return "외부 시세 미확인 · 인터넷 감시로 따로 조회할 수 있습니다."
    price=f"{r['live_price']:,} {'USD' if st['market']=='US' else 'KRW'}" if r["live_price"] else "시세 미수신"
    text=f"외부 참고 · {r['captured_at']} 수집 · {price} (지연 가능, 모의 판단에서 제외)"
    try:
        titles=json.loads(r["headlines_json"])
        if titles:text+="\n뉴스 · "+str(titles[0])[:160]
    except (ValueError,TypeError,KeyError):
        pass
    return text


def _advice(question="",code="",portfolio=False):
    conn=_db_conn()
    try:
        conn.execute("BEGIN")
        pm=_portfolio_metrics(conn,_load_cfg())
        held=[dict(r) for r in conn.execute("SELECT * FROM positions WHERE mode='sim'")]
        stocks=[dict(r) for r in conn.execute("SELECT * FROM universe_100 ORDER BY length(name) DESC")]
        selected=[]
        if code:
            row=_find_stock(conn,code)
            if not row:return "종목을 하나로 확인할 수 없습니다. 정확한 종목명이나 코드를 입력하세요."
            selected=[dict(row)]
        elif not portfolio:
            upper=question.upper()
            for st in stocks:
                if (st["name"].upper() in upper or re.search(r"(?<![A-Z0-9])"+re.escape(st["code"])+r"(?![A-Z0-9])",upper)):
                    if not any(st["name"] in x["name"] for x in selected):
                        selected.append(st)
        keys={r["code"] for r in selected}
        rows=[p for p in held if not keys or p["code"] in keys]
        rank={"위험":0,"전량 매도":1,"분할 매도":2,"관망":3,"보유":4}
        rows.sort(key=lambda p:rank[_signal(p)[0]])
        lines=["모의계좌 · 가상 시세 기준 · 완전자동 모의매매 "+("켜짐" if AUTO_STATE["auto_full_on"] else "꺼짐")]
        if pm["circuit_breaker"] or pm["daily_loss_halted"]:
            lines.append("[위험] 계좌 손실 한도에 도달해 신규 자동 매수가 중지됐습니다.")
        if not keys:
            lines.append(f"보유 {len(held)}종목 · 총자산 {pm['total_asset']:,}원 · 전체 수익률 {pm['total_pnl_pct']:+.2f}%")
            if not held:lines.append("보유한 주식이 없습니다. 종목명이나 코드를 넣어 질문해 보세요.")
        for p in rows:
            lines.append(_holding(p,question))
        for st in selected[:5]:
            if not any(p["code"]==st["code"] for p in rows):
                label,reason=_entry(st,pm)
                if label=="매수 검토" and conn.execute("SELECT count(*) FROM positions p JOIN universe_100 u ON u.code=p.code WHERE p.mode='sim' AND u.sector=?",(st["sector"],)).fetchone()[0]>=MAX_PER_SECTOR:
                    label,reason="관망","이미 같은 업종의 보유 한도에 도달했습니다."
                if not st["is_active"]:
                    label,reason="관망","자동매수 대상에서 제외된 예비 종목입니다."
                lines.append(f"[{label}] {st['name']}은 미보유 종목입니다. {reason} 모의 가격은 {st['price']:,.1f}원입니다.")
            lines.append(_external(conn,st))
        if not keys and (not held or "추천" in question or "매수" in question):
            candidates=conn.execute("""SELECT * FROM universe_100 u WHERE is_active=1 AND price>0 AND ma20>=ma60
             AND NOT EXISTS(SELECT 1 FROM positions WHERE mode='sim' AND code=u.code)
             AND (SELECT count(*) FROM positions p JOIN universe_100 v ON p.code=v.code WHERE p.mode='sim' AND v.sector=u.sector)<?
             ORDER BY (momentum_score*.55+monthly_win_rate*.35-volatility*2) DESC,code""",(MAX_PER_SECTOR,))
            for c in candidates:
                label,reason=_entry(c,pm)
                if label=="매수 검토":
                    lines.append(f"[{label}] 신규 모의 후보는 {c['name']}입니다. {reason}")
                    break
        return "\n".join(lines)
    finally:
        conn.close()


def advise_stock(code_or_name,use_web=True):
    if use_web:
        conn=_db_conn()
        try:st=_find_stock(conn,code_or_name)
        finally:conn.close()
        if st:fetch_live_web_intel(st["code"],st["name"],st["market"])
    return {"ok":True,"reply":_advice(code=code_or_name)}


def advise_portfolio(use_web=False):
    return {"ok":True,"reply":_advice(portfolio=True)}


_last_signals={}
def watch_holdings():
    """읽기 전용 점검. 가격을 만들거나 주문을 실행하지 않는다."""
    global _last_signals
    with ENGINE_LOCK:
        conn=_db_conn()
        try:
            rows=conn.execute("SELECT * FROM positions WHERE mode='sim' ORDER BY id").fetchall()
            pm=_portfolio_metrics(conn,_load_cfg())
        finally:
            conn.close()
        now={}
        notes=[]
        for p in rows:
            key=(p["id"],p["code"])
            now[key]=_signal(p)[:2]+(p["qty"],bool(p["breakeven_armed"]),)
            if now[key]!=_last_signals.get(key):
                notes.append(_holding(p))
        if pm["circuit_breaker"] or pm["daily_loss_halted"]:
            now["limit"]=True
            if not _last_signals.get("limit"):notes.insert(0,"[위험] 계좌 손실 제한으로 신규 자동 매수를 멈췄습니다.")
        if notes:_append_chat("bot","모의 보유 알림 · "+time.strftime("%H:%M:%S")+"\n"+"\n".join(notes))
        _last_signals=now
        return notes


def _explicit_order(raw):
    # 정해진 문장 전체와 정확한 종목명이 맞을 때만 모의 주문한다.
    m=re.fullmatch(r"(.+?)\s+(?:(\d+)\s*(주|%)\s*|(전량)\s*)?(매수|매도|사줘|팔아)",raw)
    if m:
        target,num,unit,all_qty,action=m.groups()
    else:
        m=re.fullmatch(r"(매수|매도)\s+(.+)",raw)
        if not m:return None
        action,target=m.groups()
        num=unit=all_qty=None
    conn=_db_conn()
    try:
        st=conn.execute("SELECT code FROM universe_100 WHERE code=? COLLATE NOCASE OR name=? COLLATE NOCASE",(target,target)).fetchall()
    finally:conn.close()
    if len(st)!=1:return None
    code=st[0]["code"]
    if action in ("매수","사줘"):
        if all_qty or unit=="%":return "매수할 주수를 정확히 입력하세요."
        r=buy_stock(code,custom_qty=int(num) if num else None,is_manual=True)
    else:
        r=manual_sell(code_or_name=code,sell_pct=int(num) if unit=="%" else 100,custom_qty=int(num) if unit=="주" else None)
    return "[모의 주문] "+(r["message"] if r["ok"] else r["error"])


# RC11 통합: 첨부 v2026.7의 증권사 선택 안내를 읽기 전용으로 반영.
_BROKER_GUIDE_COMMANDS = frozenset((
    "증권사 비교", "증권사 도우미", "증권사 안내", "KIS 안내", "한국투자증권 안내",
    "토스증권 안내", "토스증권 전환", "토스증권 선택", "토스증권 연결",
))
_BROKER_GUIDE = (
    "[증권사 연결 안내 · 모의투자 전용]\n"
    "한국투자증권(KIS): 기존 API 설정과 로컬 형식 점검 메뉴를 유지합니다. 상단 KIS·토스 실주문에서만 원격 인증 및 현금 지정가 주문을 전송합니다. 체결은 증권사에서 확인하세요.\n"
    "토스증권: 실주문 창에서 Client ID, Secret, 계좌번호를 입력하세요. 실제 체결은 증권사 앱에서 확인하세요.\n"
    "현재 쿠글의 체결·잔액·보유 종목은 로컬 모의투자 기록입니다. 실제 계좌와 동일하지 않습니다. "
    "이 안내는 주문이나 계좌 설정을 변경하지 않습니다."
)


def run_nl_command(cmd: str) -> dict:
    """대화형 자연어 실행 창 입력을 해석해 직접 매수·매도, 데이터+인터넷 조언, 자동매매 제어를 실행합니다."""
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "reply": "명령이나 질문을 입력해 주세요."}
    _append_chat("user", raw)

    if raw in _BROKER_GUIDE_COMMANDS:
        hist = _append_chat("bot", _BROKER_GUIDE)
        return {"ok": True, "reply": _BROKER_GUIDE, "chat_history": hist}

    order=_explicit_order(raw)
    if order is not None:
        reply=order
    elif raw in ("인터넷 감시","뉴스 수집","시세 수집"):
        r=run_web_watch_cycle(5)
        reply=f"외부 참고 자료를 {r['online_saved']}종목에서 수집했습니다. 모의 가격과 별도로 표시합니다."
    elif raw in ("비상 정지","비상정지","전량 청산","비상 청산"):
        reply=emergency_liquidate_all()["message"]
    elif raw in ("자동매매 켜기","자동매매 켜","완전자동 켜","자동 켜"):
        AUTO_STATE["auto_minute_on"]=AUTO_STATE["auto_full_on"]=True
        reply="완전자동 모의매매를 켰습니다. 매분 가상 가격을 갱신하고 매수·매도 결과를 알립니다."
    elif raw in ("자동매매 끄기","자동매매 꺼","완전자동 꺼","자동 중지"):
        AUTO_STATE["auto_minute_on"]=AUTO_STATE["auto_full_on"]=False
        reply="자동 모의매매를 껐습니다. 보유 알림은 계속됩니다."
    elif raw in ("일일 결산","일일 결산 실행","결산","결산 실행"):
        r=run_daily_settlement()
        b = r.get("best") or {}
        reply = f"📊 오늘({r['trade_date']}) 100종목 일일 결산 완료 (평균 {r['avg_ret_pct']:+.2f}%, 승률 {r['win_rate']}%, 1위 {b.get('name','-')})"
    elif re.fullmatch(r"(?:(?:월간|매달|일간|분기별|분기|매일) )?(?:갱신|리밸런싱)(?: 실행)?",raw):
        ctype = "quarterly" if "분기" in raw else ("monthly" if "월간" in raw or "매달" in raw else ("daily" if "일간" in raw or "매일" in raw else None))
        r = rotate_universe(ctype)
        reply = f"🔄 {r['note']}"
    elif raw in ("1분 점검","1분 점검 실행","1분 점검 즉시 실행"):
        r = run_minute_adjustment(True,execute=AUTO_STATE["auto_full_on"])
        ev = "\n".join(f"• {e}" for e in r["events"]) if r["events"] else "• 자동 체결 없음"
        reply = f"⏱ 1분 점검 완료 (평가자산 {r['portfolio']['total_asset']:,}원)\n{ev}"
    elif raw in ("초보자 설명","초보","원리","도움말"):
        reply = (
            "🛡️ [초보자 안심 가이드]\n"
            "1. 자동매매가 켜져 있어도 투자자가 언제든 직접 수량·비중을 정해 매수/매도할 수 있습니다.\n"
            "2. '삼성전자 조언해줘'처럼 물어보시면 보유 수량과 모의 가격을 기준으로 설명합니다.\n"
            "3. 인터넷 감시 자료는 외부 참고용이며 모의 주문에는 사용하지 않습니다."
        )
    elif raw in ("데이터 상태","과부하","DB 상태"):
        conn = _db_conn()
        try:
            ds_cnt = conn.execute("SELECT COUNT(*) FROM daily_settlement").fetchone()[0]
            ws_cnt = conn.execute("SELECT COUNT(*) FROM web_snapshots").fetchone()[0]
            db_kb = round(DB_PATH.stat().st_size / 1024, 1) if DB_PATH.exists() else 0
        finally:
            conn.close()
        reply = f"💾 SQLite WAL DB ({db_kb}KB): 일일 결산 {ds_cnt}건 + 실시간 웹 스냅샷 {ws_cnt}건 축적 중 (과부하 없음)"
    else:
        reply=_advice(raw)
        if raw.startswith("제미나이 요약 "):
            extra=_call_gemini_advisor("다음 모의투자 상태만 요약하세요. 실제 주문 권유 금지. "+reply)
            reply+="\n"+("제미나이 참고 요약 · "+extra if extra else "제미나이 요약을 받지 못했습니다. 로컬 조언을 유지합니다.")
    hist = _append_chat("bot", reply)
    return {"ok": True, "reply": reply, "chat_history": hist}


# ==============================================================================
# [7] HTML / CSS / JS 대시보드 (전체 풍선 도움말 #koogle-tip + 차트 + 대화창)
# ==============================================================================
HTML_STOCK = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE RC11 모듈 2 · 주식투자 100종목 퀀트 (k3)</title>
<style>
:root{--navy:#0f2942;--blue:#1d4ed8;--green:#15803d;--red:#b91c1c;--bg:#f1f5f9;--card:#fff;--line:#cbd5e1;--ink:#0f172a;--muted:#64748b}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink);font-size:13.5px;line-height:1.45}
header{background:var(--navy);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{font-size:18px;font-weight:900}.brand small{font-size:12px;opacity:.8;margin-left:6px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrap{max-width:1420px;margin:0 auto;padding:14px 16px 36px}
.kpi-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin-bottom:12px}
@media(max-width:1024px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 13px}
.kpi .lbl{font-size:11.5px;color:var(--muted)}.kpi .val{font-size:18px;font-weight:800;margin-top:3px}
.grid-2{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,0.95fr);gap:14px;align-items:start}
@media(max-width:1050px){.grid-2{grid-template-columns:1fr}}
.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin-bottom:14px}
input,select,button{font:inherit;padding:6px 10px;border:1px solid #cbd5e1;border-radius:7px}
button{cursor:pointer;font-weight:600;background:#fff;color:var(--ink)}
button.primary{background:var(--blue);color:#fff;border-color:var(--blue)}
button.green{background:var(--green);color:#fff;border-color:var(--green)}
button.danger{background:var(--red);color:#fff;border-color:var(--red)}
button.ghost{background:#f8fafc}
.tag{display:inline-block;padding:2px 7px;border-radius:999px;font-size:11px;font-weight:700;background:#e2e8f0;color:#1e293b}
.pos{color:var(--red);font-weight:700}.neg{color:#2563eb;font-weight:700}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{padding:7px 8px;border-bottom:1px solid #e2e8f0;text-align:left;white-space:nowrap}
th{background:#f8fafc;color:#334155;position:sticky;top:0}
.tbl-wrap{max-height:360px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px}
.chat-feed{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px;height:210px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;margin-top:8px}
.msg{max-width:90%;padding:7px 10px;border-radius:9px;font-size:12.5px;white-space:pre-wrap;word-break:break-word}
.msg.user{align-self:flex-end;background:var(--blue);color:#fff}
.msg.bot{align-self:flex-start;background:#fff;border:1px solid #cbd5e1}
.tip-toggle{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#e2e8f0;cursor:pointer;user-select:none}
.modal-bg{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9990;display:flex;align-items:center;justify-content:center;padding:16px}
.modal-win{background:#fff;border-radius:12px;width:min(540px,95vw);padding:16px;box-shadow:0 20px 50px rgba(0,0,0,.3)}
.toast{position:fixed;bottom:16px;right:16px;background:#0f172a;color:#fff;padding:9px 15px;border-radius:8px;font-size:12.5px;z-index:9998}
#koogle-tip{position:fixed;z-index:9999;pointer-events:none;max-width:300px;background:#0f172a;color:#f8fafc;font-size:12px;line-height:1.45;padding:7px 11px;border-radius:8px;box-shadow:0 8px 22px rgba(0,0,0,.3);opacity:0;transition:opacity .12s ease}
#koogle-tip.show{opacity:1}
[hidden]{display:none!important}
.msg.bot .buy{color:#10632d}.msg.bot .hold{color:#174ea6}.msg.bot .wait{color:#795900;background:#fff4bc}
.msg.bot .part{color:#ac4400}.msg.bot .risk{color:#920017}.msg.bot .exit{color:#682699}
.msg.bot .signal{font-weight:700}.chat-feed .msg{flex-shrink:0}
#indices{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:7px;margin-top:7px}
.idx{border:1px solid #dce4ed;border-radius:8px;padding:7px 10px;background:#f8fafc;font-variant-numeric:tabular-nums}
.idx div{display:flex;justify-content:space-between;gap:3px;flex-wrap:wrap;font-size:13px}
.idx strong{font-size:16px}
.idx small{display:block;font-size:11px;color:#526479}
.idx .lag{color:#92400e}
#indices{grid-template-columns:repeat(auto-fit,minmax(135px,1fr))}</style>
</head>
<body>
<header>
  <div class="brand" title="KOOGLE 모듈 2 · 100종목 추적·일일결산·4단계 익절·-3.5% 손절 시스템">📈 KOOGLE 모듈 2 <small>주식투자 100종목 퀀트 (k3 · :8792)</small></div>
  <div class="row">
    <select id="trade-mode" onchange="changeMode()" title="자동·대화형 주문은 모의투자 전용입니다.">
      <option value="sim">🧪 모의투자 (최대 5종목)</option>
      <option value="real" disabled>실주문은 별도 버튼 이용</option>
    </select>
    <button type="button" class="ghost" onclick="$('kis-modal').hidden=false" title="한국투자증권(KIS) API 키와 계좌번호를 ENC1 암호화 저장합니다.">🔑 KIS API 설정</button>
    <label class="tip-toggle" title="화면 전체 버튼과 입력칸의 풍선 도움말을 켜거나 끕니다."><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    <button type="button" class="danger" onclick="shutdownServer()" title="모듈 2(k3) 서버를 안전하게 종료합니다.">서버 종료</button>
  </div>
<button type="button" class="danger" onclick="document.getElementById('realTicket').showModal()">KIS·토스 실주문</button>
</header>
<dialog id="realTicket" style="max-width:380px;border:2px solid #922;border-radius:14px">
<h3 style="color:#911">국내주식 실주문</h3>
<p>실계좌에 전송됩니다. 화면의 잔고와 시세는 모의용입니다. 증권사 앱에서 종목과 호가를 확인하세요.</p>
<select id="realBroker" onchange="document.getElementById('tossFields').hidden=this.value!=='toss'">
<option value="">증권사 선택</option><option value="kis">한국투자증권 (저장된 KIS 설정)</option><option value="toss">토스증권</option></select>
<div id="tossFields" hidden><p>토스 Open API · 파일 저장 안 함</p>
<input id="tId" autocomplete="off" placeholder="Client ID">
<input type="password" id="tSecret" autocomplete="off" placeholder="Client Secret">
<input id="tAccount" autocomplete="off" placeholder="토스증권 종합매매 계좌번호"></div>
<select id="realSide"><option value="buy">현금 매수</option><option value="sell">보유 주식 매도</option></select>
<p>종목코드 <input id="realCode" maxlength="6" inputmode="numeric"></p>
<p>수량(주) <input id="realQty" inputmode="numeric"></p>
<p>지정가(원) <input id="realPrice" inputmode="numeric"></p>
<button class="danger" onclick="sendTicket(false)">윈도우에서 최종 확인</button>
<button onclick="sendTicket(true)">미확인 주문 잠금 해제</button>
<button onclick="this.closest('dialog').close()">닫기</button>
<p id="realStatus" role="status"></p></dialog>

<div class="wrap">
  <div class="kpi-grid">
    <div class="kpi" title="현재 계좌 총 평가자산(예수금 + 보유주식 평가액)"><div class="lbl">총 평가자산</div><div id="k-asset" class="val">-</div></div>
    <div class="kpi" title="초기 자본 대비 총 수익률 (%). -3.5% 도달 시 서킷브레이커가 발동합니다."><div class="lbl">계좌 수익률 / 방어선</div><div id="k-pnl" class="val">-</div></div>
    <div class="kpi" title="현재 가용 현금(예수금)"><div class="lbl">가용 현금</div><div id="k-cash" class="val">-</div></div>
    <div class="kpi" title="보유 종목 수 (최대 5종목) 및 60초 자동조정 상태"><div class="lbl">보유 종목 · 1분 감시</div><div id="k-hold" class="val">-</div></div>
    <div class="kpi" title="SQLite WAL DB 누적 일일 결산 건수와 최근 결산일"><div class="lbl">일일 결산 DB 상태</div><div id="k-db" class="val">-</div></div>
  </div>

  <div class="panel" style="border-left:4px solid var(--blue)">
    <div class="row" style="justify-content:space-between">
      <div class="row">
        <strong title="보유 종목만 60초마다 점검하므로 과부하 없이 안전하게 자동조정됩니다.">⚡ 자동조정 & 결산·갱신 제어:</strong>
        <button type="button" id="btn-full" class="ghost" onclick="toggleFullAuto()" title="컴퓨터만 켜두면 자동 매수+매도+장마감 결산까지 자율 실행합니다.">🤖 완전자동 매매: OFF</button>
        <button type="button" id="btn-auto" class="ghost" onclick="toggleAutoMinute()" title="모의 가격을 매분 갱신합니다. 자동 주문은 완전자동 모드에서만 실행합니다.">⏱ 1분 감시: OFF</button>
        <button type="button" id="btn-web" class="ghost" onclick="toggleWebWatch()" title="5분마다 실시간 인터넷 시세·뉴스를 수집해 DB에 축적합니다.">🌐 실시간 감시: OFF</button>
        <button type="button" class="danger" onclick="emergencyStop()" title="자동매매를 즉시 중단하고 보유 종목을 안전 청산합니다.">🛑 비상 정지</button>
        <button type="button" class="primary" onclick="tickNow()" title="즉시 1회 시세 변동 및 손절/익절 규칙을 점검합니다.">▶ 1분 점검 즉시 실행</button>
        <button type="button" class="green" onclick="settleDaily()" title="100종목의 오늘 종가·모멘텀·월간 승률을 일일 결산 DB에 기록합니다.">📊 오늘 일일 결산</button>
        <button type="button" class="ghost" onclick="autoBuyTop()" title="일일·월간 종합 점수가 가장 높은 상위 종목 1개를 변동성 비중(8~20%)으로 매수합니다.">🏆 상위추천 1종목 매수</button>
      </div>
      <div class="row">
        <select id="rot-mode" title="100종목 교체 주기를 선택합니다. (하이브리드 권장: 매일 결산 + 매달 하위 10개 교체)">
          <option value="hybrid">하이브리드 (매일결산+월간교체)</option>
          <option value="daily">일간 갱신 (매일 하위 5종목 교체)</option>
          <option value="monthly">월간 갱신 (매달 하위 10종목 교체)</option>
          <option value="quarterly">분기별 갱신 (상위 100종목 재편)</option>
        </select>
        <button type="button" class="primary" onclick="rotateNow()" title="선택한 주기에 따라 하위 종목을 빼고 후보군 상위 종목으로 100종목을 갱신합니다.">🔄 100종목 갱신 실행</button>
      </div>
    </div>
    <div id="warn-banner" class="sub" style="margin-top:6px;color:#b45309">※ 투자 전략 시뮬레이션 및 보조 도구이며, 어떤 알고리즘도 고수익이나 원금 보장을 약속하지 않습니다.</div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <h4 style="margin:0" title="국내 50 + 해외 50 활성 100종목 목록과 종합 점수(모멘텀·월간승률·변동성)입니다.">🌐 100종목 추적 유니버스 (활성 100 / 후보 20)</h4>
          <div class="row">
            <select id="mkt-filter" onchange="renderUniverse()" title="시장(전체/국내/해외)을 필터링합니다.">
              <option value="ALL">전체 시장</option><option value="KR">국내(KR)</option><option value="US">해외(US)</option>
            </select>
            <input id="q-filter" type="text" placeholder="종목명·코드 검색" oninput="renderUniverse()" title="종목명이나 티커 코드로 필터링합니다." />
          </div>
        </div>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>코드</th><th>종목명</th><th>시장</th><th>현재가</th><th>변동성</th><th>점수</th><th>월승률</th><th>매수</th></tr></thead>
            <tbody id="uni-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel">
<div class="row" style="justify-content:space-between"><h4 style="margin:0">모의 보유 종목 전체 · 평단 대비 수익률</h4>
          <span id="chart-title" class="tag">조회 중</span>
        </div>
        <div id="trend-legend" class="row"></div>
        <svg id="stock-svg" viewBox="0 0 620 255" role="img" aria-label="전체 보유 종목의 평단 대비 수익률 비교" style="display:block;width:100%;max-height:440px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin:10px 0"></svg>
        <div class="sub" id="trend-note"></div>

        <details id="single-trend"><summary>선택 종목 지표</summary><div id="single-title"></div></details>
        <details id="markets" ontoggle="if(this.open)getIndices()"><summary>국내외 지수 · 인터넷 조회</summary>
        <button id="idx-button" onclick="getIndices()">새로고침</button> <span id="idx-status"></span><div id="indices"></div></details>
      </div>
    </div>

    <div>
      <div class="panel" style="border-left:4px solid var(--green)">
        <div class="panel" style="border-left:4px solid #0284c7">
        <h4 style="margin:0 0 8px;color:#0369a1" title="자동매매와 별개로 투자자가 직접 종목·수량·비중을 지정해 매수/매도합니다.">👤 투자자 직접 매수·매도 (수동 주문)</h4>
        <div class="row" style="margin-bottom:6px">
          <input id="man-code" type="text" style="flex:1" placeholder="종목명 또는 코드 (예: 삼성전자, NVDA)" title="매수·매도할 종목명이나 코드를 입력하세요." />
          <input id="man-qty" type="number" min="1" style="width:95px" placeholder="수량(주)" title="원하는 주식 수량을 입력하세요. (비우면 비중% 적용)" />
          <input id="man-pct" type="number" min="1" max="100" value="10" style="width:82px" title="수량이 비어 있을 때 적용할 매수 비중(%)입니다." />
          <span class="sub">%</span>
        </div>
        <div class="row">
          <button type="button" class="primary" onclick="manualBuy()" title="입력한 수량(또는 비중%)으로 직접 매수합니다.">🛒 직접 매수</button>
          <button type="button" class="ghost" onclick="manualSellQty()" title="수량 칸에 입력한 주수만 매도합니다.">수량 매도</button>
          <button type="button" class="danger" onclick="manualSellPct(15)" title="현재 남은 수량의 15%를 부분 매도합니다.">15% 매도</button>
          <button type="button" class="danger" onclick="manualSellPct(30)" title="현재 남은 수량의 30%를 부분 매도합니다.">30% 매도</button>
          <button type="button" class="danger" onclick="manualSellPct(50)" title="보유 수량의 50%를 부분 매도합니다.">50% 매도</button>
          <button type="button" class="danger" onclick="manualSellPct(100)" title="입력 수량과 관계없이 남은 주식을 모두 매도합니다.">전량 매도</button>
          <button type="button" class="ghost" onclick="adviseSelected()" title="입력한 종목 또는 보유 종목 전체를 모의 시세로 분석합니다.">💡 종목 조언</button>
        </div>
      </div>

      <h4 style="margin:0 0 8px" title="현재 보유 중인 종목(최대 5종목)과 4단계 익절/손절 상태입니다.">💼 보유 포지션 (최대 5종목)</h4>
        <div class="tbl-wrap" style="max-height:190px">
          <table>
            <thead><tr><th>종목</th><th>수량</th><th>평균단가</th><th>현재가</th><th>수익률</th><th>방어단계</th><th>매도</th></tr></thead>
            <tbody id="pos-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h4 style="margin:0 0 8px" title="일일 결산 월간 요약 및 최근 종목 갱신·매매 이력입니다.">🗓 월간 결산 추적 & 최근 이력</h4>
        <div id="monthly-box" class="sub" style="margin-bottom:8px"></div>
        <div class="tbl-wrap" style="max-height:150px">
          <table>
            <thead><tr><th>시각</th><th>구분</th><th>종목/내용</th><th>손익</th></tr></thead>
            <tbody id="log-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel" style="border-left:4px solid #430099">
        <h4 style="margin:0 0 6px;color:#430099" title="자연어 명령으로 일일 결산, 100종목 갱신, 매수, DB 상태 점검을 실행합니다.">💬 대화형 자연어 실행 창</h4>
        <div class="row">
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('내 계좌 조언')">💡 내 계좌 조언</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('삼성전자 조언해줘')">🌐 삼성전자 조언</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('인터넷 감시')">📡 인터넷 감시</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('초보자 설명')">🛡 초보자 설명</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('데이터 상태')">💾 DB 축적량</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 일일 결산 실행 / 삼성전자 조언 / 증권사 비교" onkeydown="if(event.key==='Enter')sendNl()" title="자연어 명령을 입력하세요." />
          <button type="button" class="primary" onclick="sendNl()" title="자연어 명령을 실행합니다.">전송</button>
        </div>
      </div>
    </div>
  </div>
</div>

<div id="kis-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:10px">
      <strong>🔑 KIS(한국투자증권) API 보안 금고 설정 (ENC1:)</strong>
      <button type="button" class="ghost" onclick="$('kis-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="kis-key" type="password" placeholder="KIS App Key" />
      <input id="kis-sec" type="password" placeholder="KIS App Secret" />
      <input id="kis-acc" type="text" placeholder="계좌번호 (예: 12345678-01)" />
      <input id="gem-key" type="password" placeholder="Gemini API 키 (선택 · 대화형 AI 조언 강화용)" />
      <label class="row"><input id="real-unlock" type="checkbox" disabled /> <span>저장 후 상단 KIS·토스 실주문 사용 · 자동 실주문 없음</span></label>
      <div class="row">
        <button type="button" class="primary" onclick="saveKis()">ENC1 암호화 저장</button>
        <button type="button" class="ghost" onclick="checkKisNow()">🔍 KIS 로컬 설정 점검</button>
      </div>
    </div>
  </div>
</div>
<div id="koogle-tip" role="tooltip" aria-hidden="true"></div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));
let UNI=[], POS=[], LOGS=[];

function toast(msg){const d=document.createElement('div');d.className='toast';d.textContent=msg;document.body.append(d);setTimeout(()=>d.remove(),2600);}
async function apiJson(url,opts){const r=await fetch(url,opts);const d=await r.json();if(!r.ok||d.ok===false)throw Error(d.error||('HTTP '+r.status));return d;}

function initTips(){
  const tip=$('koogle-tip'), tog=$('tip-enabled');
  if(localStorage.getItem('koogle_tip_on')==='0')tog.checked=false;
  let cur=null;
  const hide=()=>{tip.classList.remove('show');cur=null;};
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

async function loadState(){
  const d=await apiJson('/api/stock/state');
  const p=d.portfolio;
  $('trade-mode').value=p.mode;
  $('rot-mode').value=d.auto.rotation_mode||'hybrid';
  $('btn-full').textContent='🤖 완전자동 매매: '+(d.auto.auto_full_on?'ON':'OFF');
  $('btn-full').className=d.auto.auto_full_on?'green':'ghost';
  $('btn-auto').textContent='⏱ 1분 감시: '+(d.auto.auto_minute_on?'ON':'OFF');
  $('btn-auto').className=d.auto.auto_minute_on?'green':'ghost';
  $('btn-web').textContent='🌐 실시간 감시: '+(d.auto.auto_web_watch_on?'ON':'OFF');
  $('btn-web').className=d.auto.auto_web_watch_on?'green':'ghost';
  $('k-asset').textContent=p.total_asset.toLocaleString()+'원';
  $('k-pnl').innerHTML=`<span class="${p.total_pnl_pct>=0?'pos':'neg'}">${p.total_pnl_pct>=0?'+':''}${p.total_pnl_pct}%</span> ${p.circuit_breaker?'🚨서킷발동':'🛡정상'}`;
  $('k-cash').textContent=p.cash.toLocaleString()+'원';
  $('k-hold').textContent=`${p.holding_count}/5종목 · ${d.auto.last_tick_at}`;
  $('k-db').textContent=`${d.db_rows}건 · ${d.db_kb}KB`;
  UNI=d.universe||[]; POS=d.positions||[]; LOGS=d.logs||[];
  renderUniverse(); renderPositions(); renderLogs(d.monthly||[]); renderChat(d.chat_history||[]);
  if(UNI.length) drawChart(UNI.find(r=>r.code===selectedDetail)||UNI[0]);refreshTrends();
}

function renderUniverse(){
  const mkt=$('mkt-filter').value, q=$('q-filter').value.trim().toLowerCase();
  const list=UNI.filter(x=>(mkt==='ALL'||x.market===mkt)&&(!q||x.name.toLowerCase().includes(q)||x.code.toLowerCase().includes(q)));
  $('uni-body').innerHTML=list.map(x=>`<tr onclick="drawChartByCode('${esc(x.code)}')" style="cursor:pointer">
    <td><strong>${esc(x.code)}</strong></td><td>${esc(x.name)}</td><td><span class="tag">${esc(x.market)}</span></td>
    <td>${Number(x.price).toLocaleString()}</td><td>${x.volatility}%</td>
    <td><strong>${x.momentum_score}</strong></td><td>${x.monthly_win_rate}%</td>
    <td><button type="button" class="primary" style="padding:2px 7px;font-size:11px" onclick="event.stopPropagation();buyOne('${esc(x.code)}')" title="변동성 기반 비중(8~20%)으로 매수합니다.">매수</button></td>
  </tr>`).join('');
}

function drawChartByCode(code){const item=UNI.find(x=>x.code===code);if(item){drawChart(item);$('single-trend').open=true;$('man-code').value=item.name;}}
function drawChart(item){
  selectedDetail=item.code;
  $('single-title').textContent=item.name+' · 모의 현재가 '+item.price.toLocaleString()+'원 · 20일선 '+item.ma20+' · 60일선 '+item.ma60;
}
let selectedDetail='',trendRequest=0;
const trendColors=['#174fbc','#b45309','#00836f','#8238ae','#bf254d'];
function stamp(t){
  return new Date(t*1000).toLocaleTimeString('en-GB',{timeZone:'Asia/Seoul',hour12:false});
}
function pct(v){return (v>0?'+':'')+v.toFixed(2)+'%'}
function drawHoldings(data){
  const svg=$('stock-svg'),legend=$('trend-legend'),rows=data.series;
  $('chart-title').textContent=rows.length+'종목 · '+stamp(data.now)+' KST';
  legend.replaceChildren();svg.replaceChildren();
  const dots=rows.flatMap(r=>r.points);
  if(!dots.length){
    svg.innerHTML='<text x="310" y="128" fill="#475569" font-size="17" text-anchor="middle">보유 종목이 생기면 이곳에 표시됩니다.</text>';
    $('trend-note').textContent='현재 모드의 보유 종목만 표시합니다.';return;
  }
  const ret=p=>(p.price/p.average-1)*100;
  const oldest=Math.min(...dots.map(p=>p.observed));
  const begin=Math.min(oldest,data.now-30);
  const span=data.now-begin;
  const x=t=>70+520*(t-begin)/span;
  const lim=Math.max(1,Math.ceil(Math.max(...dots.map(p=>Math.abs(ret(p))))*1.1));
  const y=v=>116-v*92/lim;
  let grid='';
  for(const n of [-2,-1,0,1,2]){
    const v=n*lim/2,h=y(v);
    grid+='<line x1="70" x2="590" y1="'+h+'" y2="'+h+'" stroke="'+(n?'#dae3ef':'#8495aa')+'"/><text x="61" y="'+(h+5)+'" text-anchor="end" font-size="14" fill="#475569">'+v+'%</text>';
  }
  for(let i=0;i<=4;i++)grid+='<text x="'+(70+i*130)+'" y="237" text-anchor="middle" font-size="14" fill="#475569">'+stamp(begin+span*i/4)+'</text>';
  svg.innerHTML=grid;
  const paths=[],markers=[];
  rows.forEach((r,i)=>{
    if(!r.points.length)return;
    const c=trendColors[i%5],last=r.points.at(-1);
    const button=document.createElement('button');
    button.style.cssText='font-size:12px; padding:5px 8px;border-color:'+c+';color:'+c;
    button.textContent='● '+r.name+' '+r.qty+'주 · '+last.price.toLocaleString()+'원 · '+pct(ret(last));
    button.title=r.code+' · 앱 가격 '+last.price.toLocaleString()+'원 · 평균 '+last.average.toLocaleString()+'원';
    legend.append(button);
    const ns='http://www.w3.org/2000/svg';
    const line=document.createElementNS(ns,'path');
    line.setAttribute('d',r.points.map((p,j)=>(!j||p.observed-r.points[j-1].observed>75?'M':'L')+x(p.observed)+' '+y(ret(p))).join(' '));
    line.setAttribute('stroke',c);line.setAttribute('fill','none');line.setAttribute('stroke-width',3);
    line.setAttribute('data-code',r.code);paths.push(line);
    const group=document.createElementNS(ns,'g');markers.push(group);
    for(const p of r.points){
      const dot=document.createElementNS(ns,'circle');
      dot.setAttribute('cx',x(p.observed));dot.setAttribute('cy',y(ret(p)));
      dot.setAttribute('r',p===last?4.5:2.2);dot.setAttribute('fill',c);
      const title=document.createElementNS(ns,'title');
      title.textContent=r.name+' · '+stamp(p.observed)+' · '+p.price.toLocaleString()+'원 · '+pct(ret(p));
      dot.append(title);group.append(dot);
    }
    function emphasize(on){
      paths.forEach((el,k)=>{el.style.opacity=markers[k].style.opacity=on&&i!==k?'.15':'1'});
      if(on)svg.append(line,group);
    }
    button.onmouseenter=button.onfocus=()=>emphasize(true);
    button.onmouseleave=button.onblur=()=>emphasize(false);
  });
  svg.append(...paths,...markers);
  $('trend-note').textContent=(data.mode==='sim'?'모의투자':'앱 기록')+' · 앱 보유 가격 기준 · 30초 간격 · 최근 30분 · '+(dots.length===rows.length?'첫 기록은 점으로 표시됩니다.':'범례에 마우스를 올리면 해당 선이 강조됩니다.');
}
async function refreshTrends(){
  if(!document.getElementById('trend-legend'))return;
  const id=++trendRequest;
  try{
    const data=await apiJson('/api/stock/trends');
    if(id===trendRequest)drawHoldings(data);
  }catch(e){
    if(id===trendRequest)$('chart-title').textContent='갱신 실패 · 이전 기록';
  }
}
setInterval(refreshTrends,30000);
document.addEventListener('visibilitychange',refreshTrends);

let indexBusy=false;
const idxNum=n=>n.toLocaleString('ko-KR',{minimumFractionDigits:2,maximumFractionDigits:2});
function indexCard(d,now){
  const node=document.createElement('div');node.className='idx';
  const name=esc(d.name);
  if(!Number.isFinite(d.value)){
    node.innerHTML='<b>'+name+'</b><div>—</div><small>시세 미수신</small>';return node;
  }
  const sign=d.delta>0?'▲ +':d.delta<0?'▼ −':'';
  const cls=d.delta>0?'pos':d.delta<0?'neg':'';
  const state=!d.ok?'조회 실패 · 이전값':now-d.ts>300?Math.floor((now-d.ts)/60)+'분 전':'';
  node.innerHTML='<div><b>'+name+'</b><strong>'+idxNum(d.value)+'</strong></div>'+
    '<div class="'+cls+'">'+sign+idxNum(Math.abs(d.delta))+' ('+(d.percent>0?'+':'')+idxNum(d.percent)+'%)</div>'+
    '<small class="'+(state?'lag':'')+'">'+esc(d.stamp)+' '+state+'</small>';
  return node;
}
async function getIndices(){
  if(indexBusy||document.hidden)return;
  indexBusy=true;$('idx-button').disabled=true;
  const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),16000);
  try{
    const data=await apiJson('/api/stock/indices',{signal:ctl.signal});
    $('indices').replaceChildren(...data.rows.map(row=>indexCard(row,data.now)));
    $('idx-status').textContent=data.checked+' 조회 · '+data.rows.filter(r=>r.ok).length+'/'+data.rows.length+' 수신 · 30초 간격';
  }catch(e){
    $('idx-status').textContent='지수 조회 실패 · 다음 주기에 재시도';
    $('indices').replaceChildren();
  }finally{clearTimeout(timer);indexBusy=false;$('idx-button').disabled=false;}
}

setInterval(()=>{if($('markets').open)getIndices()},30000);
function renderPositions(){
  $('pos-body').innerHTML=POS.length?POS.map(r=>{
    const ret=((r.cur_price-r.avg_price)/Math.max(1,r.avg_price)*100).toFixed(2);
    const stg=r.partial_sold?'2단계(30%익절)':(r.breakeven_armed?'1단계(본절보호)':'기본(-3.5%손절)');
    return `<tr><td>${esc(r.name)}</td><td>${r.qty}</td><td>${Math.round(r.avg_price).toLocaleString()}</td>
      <td>${Math.round(r.cur_price).toLocaleString()}</td><td class="${ret>=0?'pos':'neg'}">${ret>=0?'+':''}${ret}%</td>
      <td><span class="tag">${stg}</span></td>
      <td><button type="button" class="danger" style="padding:2px 7px;font-size:11px" onclick="sellOne(${r.id})">전량 매도</button></td></tr>`;
  }).join(''):'<tr><td colspan="7" class="sub">보유 종목이 없습니다. (최대 5종목 매수 가능)</td></tr>';
}

function renderLogs(monthly){
  $('monthly-box').innerHTML=monthly.length?monthly.map(m=>`📅 <strong>${esc(m.ym)}</strong>: 누적 결산 ${m.settled_days}일 · 평균 ${m.avg_ret_pct>=0?'+':''}${m.avg_ret_pct}% · 승률 ${m.win_rate}% · 1위 <strong>${esc(m.top_name)}</strong>`).join('<br/>'):'아직 월간 결산 기록이 없습니다. [오늘 일일 결산]을 눌러보세요.';
  $('log-body').innerHTML=LOGS.map(l=>`<tr><td>${esc(l.created_at.slice(11))}</td><td><span class="tag">${esc(l.action)}</span></td><td>${esc(l.name)} · ${esc(l.reason)}</td><td class="${l.pnl_pct>=0?'pos':'neg'}">${l.pnl_pct>=0?'+':''}${l.pnl_pct}%</td></tr>`).join('');
}

let previousChat='';
function renderChat(hist){
  const key=JSON.stringify(hist||[]);if(previousChat===key)return;previousChat=key;
  const colors={'매수 검토':'buy','보유':'hold','관망':'wait','분할 매도':'part','위험':'risk','전량 매도':'exit'};
  const list=hist?.length?hist:[{role:'bot',text:'모의계좌입니다. “내 보유 종목 중 위험한 건?” 또는 “삼성전자 매도 시점은?”처럼 질문하세요. 보유 상태가 바뀌면 이곳에 알려드립니다.'}];
  const feed=$('chat-feed');
  feed.innerHTML=list.map(m=>{
    const lines=String(m.text||'').split('\n').map(line=>{
      const label=line.match(/^\[([^\]]+)\]/)?.[1];
      const tone=m.role==='bot'&&Object.hasOwn(colors,label)?colors[label]:'';
      return tone?'<span class="signal '+tone+'">'+esc(line)+'</span>':esc(line);
    });
    return '<div class="msg '+(m.role==='user'?'user':'bot')+'">'+lines.join('\n')+'</div>';
  }).join('');
  feed.scrollTop=feed.scrollHeight;
  if(feed.lastElementChild.offsetHeight>feed.clientHeight)
    feed.scrollTop+=feed.lastElementChild.getBoundingClientRect().top-feed.getBoundingClientRect().top-8;
}
let polling=false;
setInterval(async()=>{
  if(document.hidden||polling||sendNl.busy)return;
  polling=true;
  try{const d=await apiJson('/api/stock/chat');if(!sendNl.busy&&JSON.stringify(d.chat_history)!==previousChat)await loadState();}
  catch(e){console.warn('모의 알림 연결을 확인하세요.');}
  finally{polling=false;}
},5000);

async function buyOne(code){try{const d=await apiJson('/api/stock/buy',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code})});toast(d.message);loadState();}catch(e){toast(e.message);}}
async function sellOne(id){try{const d=await apiJson('/api/stock/sell',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});toast(d.message);loadState();}catch(e){toast(e.message);}}
async function settleDaily(){try{const d=await apiJson('/api/stock/settle',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(`일일 결산 완료 (평균 ${d.avg_ret_pct}%)`);loadState();}catch(e){toast(e.message);}}
async function rotateNow(){try{const d=await apiJson('/api/stock/rotate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cycle:$('rot-mode').value})});toast(d.note);loadState();}catch(e){toast(e.message);}}
async function autoBuyTop(){try{const d=await apiJson('/api/stock/auto_buy',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);loadState();}catch(e){toast(e.message);}}
async function tickNow(){try{const d=await apiJson('/api/stock/tick',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast('1분 점검 완료 ('+d.events.length+'건 이벤트)');loadState();}catch(e){toast(e.message);}}
async function manualBuy(){
  const c=$('man-code').value.trim(), q=parseInt($('man-qty').value||'0',10), w=parseFloat($('man-pct').value||'10');
  if(!c){toast('종목명이나 코드를 입력하세요.');return;}
  try{const d=await apiJson('/api/stock/buy',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:c,qty:q||null,weight:w,manual:true})});toast(d.message);loadState();}catch(e){toast(e.message);}
}
async function submitSell(order){
  const c=$('man-code').value.trim();
  if(!c){toast('매도할 종목명이나 코드를 입력하세요.');return;}
  if(submitSell.busy)return;
  submitSell.busy=true;
  try{const d=await apiJson('/api/stock/sell',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code:c,...order})});toast(d.message);await loadState();}catch(e){toast(e.message);}finally{submitSell.busy=false;}
}
async function manualSellPct(pct){
  if(![15,30,50,100].includes(pct))return;
  return submitSell({sell_pct:pct});
}
async function manualSellQty(){
  const qty=Number($('man-qty').value);
  if(!Number.isSafeInteger(qty)||qty<1){toast('매도 수량을 양의 정수로 입력하세요.');return;}
  return submitSell({qty});
}
async function adviseSelected(){
  const c=$('man-code').value.trim();
  await sendNl(c?(c+' 조언해줘'):'내 계좌 조언');
}
async function toggleFullAuto(){const d=await apiJson('/api/stock/full_toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast('완전자동 매매: '+(d.auto_full_on?'ON':'OFF'));loadState();}
async function toggleWebWatch(){const d=await apiJson('/api/stock/web_toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast('실시간 인터넷 감시: '+(d.auto_web_watch_on?'ON':'OFF'));loadState();}
async function emergencyStop(){if(!confirm('자동매매를 끄고 보유 종목을 모두 안전 청산할까요?'))return;const d=await apiJson('/api/stock/emergency',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);loadState();}
async function checkKisNow(){try{const d=await apiJson('/api/stock/kis_check',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);}catch(e){toast(e.message);}}
async function toggleAutoMinute(){const d=await apiJson('/api/stock/auto_toggle',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast('1분 자동조정: '+(d.auto_minute_on?'ON':'OFF'));loadState();}
async function changeMode(){try{const d=await apiJson('/api/stock/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('trade-mode').value})});toast(d.message);loadState();}catch(e){toast(e.message);loadState();}}
async function saveKis(){try{const d=await apiJson('/api/stock/kis',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({key:$('kis-key').value,secret:$('kis-sec').value,account:$('kis-acc').value,gemini:$('gem-key').value,real_unlock:$('real-unlock').checked})});toast(d.message);$('kis-modal').hidden=true;}catch(e){toast(e.message);}}
async function sendNl(preset){
  const input=$('nl-input'),v=preset||input.value.trim();
  if(!v||sendNl.busy)return;
  sendNl.busy=true;
  try{
    const d=await apiJson('/api/stock/nl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});
    if(!preset&&input.value.trim()===v)input.value='';
    renderChat(d.chat_history||[]);await loadState();
  }catch(e){toast('응답을 확인하지 못했습니다. 재시도 전에 거래 이력을 확인하세요.');}
  finally{sendNl.busy=false;}
}
async function shutdownServer(){if(!confirm('모듈 2(k3) 서버를 종료할까요?'))return;try{await apiJson('/api/shutdown',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});}catch{}toast('서버를 종료했습니다.');}

window.addEventListener('keydown',e=>{
  if(e.ctrlKey&&e.shiftKey&&e.code==='KeyM'){
    e.preventDefault();
    if(parent===window)toast('중앙 허브의 개발자 문의를 이용하세요.');
    else parent.postMessage({kind:'stock-feedback'},'http://127.0.0.1:8790');
  }
});
window.addEventListener('message',e=>{
  if(parent===window||e.source!==parent||!document.referrer||e.origin!==new URL(document.referrer).origin)return;
  if(!['127.0.0.1','localhost'].includes(new URL(e.origin).hostname))return;
  if(e.data?.kind!=='koogle-fill'||typeof e.data.value!=='string')return;
  const v=e.data.value.trim().slice(0,100);
  const hit=UNI.find(x=>v.toUpperCase().includes(x.code.toUpperCase())&&x.code.length>=4||v.includes(x.name));
  $('q-filter').value=hit?hit.code:v;
  $('mkt-filter').value='ALL';renderUniverse();
  toast('종목 검색만 적용했습니다.');
});
initTips();
loadState().then(()=>{
  const p=new URLSearchParams(location.search).get('q');
  if(p){$('q-filter').value=p;renderUniverse();}
});
</script>
<script>async function externalRequest(data){
 const r=await fetch('/api/stock/live',{method:'POST',headers:{'Content-Type':'application/json','X-Koogle':'manual'},body:JSON.stringify(data)});
 return await r.json();
}
$('realTicket').addEventListener('close',()=>{for(const n of ['tId','tSecret','tAccount','realQty','realCode','realPrice','realBroker'])$(n).value='';$('tossFields').hidden=true});
async function sendTicket(review){
 const box=$('realTicket'), status=$('realStatus');
 box.querySelectorAll('button,input,select').forEach(e=>e.disabled=true);
 status.textContent='윈도우 확인창 및 증권사 응답 대기 중';
 try{
 const broker=$('realBroker').value;
 if(!review&&!broker){status.textContent='증권사를 선택하세요.';return}
 const auth=broker==='toss'&&!review?{tid:$('tId').value,tsecret:$('tSecret').value,taccount:$('tAccount').value}:{};
 const r=await externalRequest({...auth,broker,action:review?'review':'order',side:$('realSide').value,code:$('realCode').value,qty:$('realQty').value,price:$('realPrice').value});
 status.textContent=r.message||r.error;
 }catch{status.textContent='결과 미확인. 재전송하지 말고 KIS 앱을 확인하세요.'}
 finally{$('realQty').value='';box.querySelectorAll('button,input,select').forEach(e=>e.disabled=false)}
}
</script></body>
</html>
"""


# ==============================================================================
# [8] HTTP 요청 핸들러 (127.0.0.1 로컬 전용 API) 및 60초 자동조정 워커
# ==============================================================================
def _minute_worker() -> None:
    """60초마다 감시·완전자동 매매·장마감 결산 및 5분 주기 실시간 인터넷 감시를 실행합니다."""
    tick_cnt = 0
    while True:
        time.sleep(60.0)
        tick_cnt += 1
        if AUTO_STATE["auto_minute_on"] or AUTO_STATE["auto_full_on"]:
            try:
                with ENGINE_LOCK:
                    if not (AUTO_STATE["auto_full_on"] or AUTO_STATE["auto_minute_on"]):
                        continue
                    conn=_db_conn()
                    try: prior={r[0] for r in conn.execute("SELECT code FROM positions WHERE mode='sim'")}
                    finally:conn.close()
                    tick=run_minute_adjustment(True,execute=AUTO_STATE["auto_full_on"])
                    if tick["events"]:_append_chat("bot","자동 모의매매 · "+time.strftime("%H:%M:%S")+"\n"+"\n".join(tick["events"]))
                if AUTO_STATE["auto_full_on"]:
                    with ENGINE_LOCK:
                        if AUTO_STATE["auto_full_on"]:
                            purchase=auto_buy_top_candidates(1,exclude=prior)
                            if purchase["ok"]:_append_chat("bot","[매수 검토] 자동 모의매수 체결 · "+purchase["message"])
                    hhmm = time.strftime("%H%M")
                    today = time.strftime("%Y-%m-%d")
                    if hhmm >= "1535" and not AUTO_STATE["last_settlement_date"].startswith(today):
                        run_daily_settlement()
            except Exception as exc:
                AUTO_STATE["auto_full_on"] = AUTO_STATE["auto_minute_on"] = False
                guard.report(exc, "auto_trade", "K501")
        try:
            watch_holdings()
        except Exception as exc:
            guard.report(exc,"holdings")
        if AUTO_STATE["auto_web_watch_on"] and tick_cnt % 5 == 0:
            try:
                run_web_watch_cycle(5)
            except Exception as exc:
                guard.report(exc,"web_watch")


import math, http.client
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
KST = timezone(timedelta(hours=9))
INDEX_LIST = (("코스피","^KS11"), ("코스닥","^KQ11"), ("S&P 500","^GSPC"),
              ("나스닥 종합","^IXIC"), ("다우 산업","^DJI"), ("닛케이 225","^N225"),
              ("상하이 종합","000001.SS"), ("항셍","^HSI"), ("DAX","^GDAXI"), ("FTSE 100","^FTSE"))
_INDEX_LOCK = threading.Lock()
_INDEX_CACHE = {}
_INDEX_START = float("-inf")

def index_values(meta, symbol):
    if meta.get("symbol") != symbol:
        raise ValueError("지수 코드 불일치")
    price = float(meta["regularMarketPrice"])
    prev = float(meta.get("previousClose") or meta.get("chartPreviousClose"))
    ts = int(meta["regularMarketTime"])
    if not all(math.isfinite(x) and x>0 for x in (price,prev)) or not 0<ts<=time.time()+60:
        raise ValueError("지수 데이터 오류")
    return dict(value=price, delta=price-prev, percent=(price-prev)/prev*100, ts=ts,
                stamp=datetime.fromtimestamp(ts,KST).strftime("%m/%d %H:%M:%S"))

def fetch_index(pair):
    name,symbol=pair
    url="https://query1.finance.yahoo.com/v8/finance/chart/"+urllib.parse.quote(symbol,safe="")+"?interval=1m&range=1d"
    try:
        req=urllib.request.Request(url,headers={"User-Agent":"KOOGLE-Stock/3.0"})
        with urllib.request.urlopen(req,timeout=7) as res:
            meta=json.loads(res.read(500000))["chart"]["result"][0]["meta"]
        return dict(name=name,ok=True,**index_values(meta,symbol))
    except (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, http.client.HTTPException):
        return dict(name=name,ok=False)

def market_indices():
    global _INDEX_START
    with _INDEX_LOCK:
        if time.monotonic()-_INDEX_START >= 25:
            _INDEX_START=time.monotonic()
            with ThreadPoolExecutor(max_workers=10) as pool:
                for row in pool.map(fetch_index,INDEX_LIST):
                    prev=_INDEX_CACHE.get(row["name"],{})
                    if not row["ok"] or row["ts"] < prev.get("ts",0):
                        row=dict(prev, name=row["name"],ok=False)
                    _INDEX_CACHE[row["name"]]=row
        return {"ok":True,"rows":[_INDEX_CACHE[n] for n,_ in INDEX_LIST],
                "now":int(time.time()), "checked":datetime.fromtimestamp(time.time(),KST).strftime("%H:%M:%S")}

def holding_trends():
    """열린 보유 건별로 30초 구간당 마지막 관측만 저장한다."""
    with ENGINE_LOCK:
        mode = _load_cfg()["mode"]
        conn = _db_conn()
        try:
            now = int(time.time())
            bucket = now // 30
            series = []
            with conn:
                positions = conn.execute("SELECT * FROM positions WHERE mode=? AND qty>0 ORDER BY id",(mode,)).fetchall()
                conn.execute("DELETE FROM position_chart WHERE position_id NOT IN (SELECT id FROM positions)")
                for r in positions:
                    pid = r["id"]
                    if r["avg_price"]>0:
                        conn.execute("INSERT OR REPLACE INTO position_chart VALUES (?,?,?,?,?)",
                                     (pid,bucket,now,r["cur_price"],r["avg_price"]))
                    conn.execute("DELETE FROM position_chart WHERE position_id=? AND bucket<=?",(pid,bucket-60))
                    points = [dict(p) for p in conn.execute(
                        "SELECT observed,price,average FROM position_chart WHERE position_id=? AND bucket<=? ORDER BY bucket",
                        (pid,bucket))]
                    series.append(dict(id=pid,code=r["code"],name=r["name"],qty=r["qty"],points=points))
            return dict(ok=True,mode=mode,series=series,now=now)
        finally:
            conn.close()



def _record_history():
    while True:
        try:
            holding_trends()
        except Exception as exc:
            guard.report(exc,"chart")
        time.sleep(30)

HTML_TRENDS = '<!doctype html><html lang="ko"><meta charset="utf-8"><title>보유 종목 전체</title>\n<style>body{font:14px "Malgun Gothic",sans-serif;color:#173044;margin:14px}.row{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:8px 0}button{border:1px solid;background:white;border-radius:8px;cursor:pointer}.sub{color:#475569}</style><div class="row" style="justify-content:space-between"><h4 style="margin:0">모의 보유 종목 전체 · 평단 대비 수익률</h4>\n          <span id="chart-title" class="tag">조회 중</span>\n        </div>\n        <div id="trend-legend" class="row"></div>\n        <svg id="stock-svg" viewBox="0 0 620 255" role="img" aria-label="전체 보유 종목의 평단 대비 수익률 비교" style="display:block;width:100%;max-height:440px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin:10px 0"></svg>\n        <div class="sub" id="trend-note"></div>\n<script>const $=id=>document.getElementById(id);\nasync function apiJson(url){const r=await fetch(url,{cache:"no-store"});if(!r.ok)throw Error();return r.json();}\nlet selectedDetail=\'\',trendRequest=0;\nconst trendColors=[\'#174fbc\',\'#b45309\',\'#00836f\',\'#8238ae\',\'#bf254d\'];\nfunction stamp(t){\n  return new Date(t*1000).toLocaleTimeString(\'en-GB\',{timeZone:\'Asia/Seoul\',hour12:false});\n}\nfunction pct(v){return (v>0?\'+\':\'\')+v.toFixed(2)+\'%\'}\nfunction drawHoldings(data){\n  const svg=$(\'stock-svg\'),legend=$(\'trend-legend\'),rows=data.series;\n  $(\'chart-title\').textContent=rows.length+\'종목 · \'+stamp(data.now)+\' KST\';\n  legend.replaceChildren();svg.replaceChildren();\n  const dots=rows.flatMap(r=>r.points);\n  if(!dots.length){\n    svg.innerHTML=\'<text x="310" y="128" fill="#475569" font-size="17" text-anchor="middle">보유 종목이 생기면 이곳에 표시됩니다.</text>\';\n    $(\'trend-note\').textContent=\'현재 모드의 보유 종목만 표시합니다.\';return;\n  }\n  const ret=p=>(p.price/p.average-1)*100;\n  const oldest=Math.min(...dots.map(p=>p.observed));\n  const begin=Math.min(oldest,data.now-30);\n  const span=data.now-begin;\n  const x=t=>70+520*(t-begin)/span;\n  const lim=Math.max(1,Math.ceil(Math.max(...dots.map(p=>Math.abs(ret(p))))*1.1));\n  const y=v=>116-v*92/lim;\n  let grid=\'\';\n  for(const n of [-2,-1,0,1,2]){\n    const v=n*lim/2,h=y(v);\n    grid+=\'<line x1="70" x2="590" y1="\'+h+\'" y2="\'+h+\'" stroke="\'+(n?\'#dae3ef\':\'#8495aa\')+\'"/><text x="61" y="\'+(h+5)+\'" text-anchor="end" font-size="14" fill="#475569">\'+v+\'%</text>\';\n  }\n  for(let i=0;i<=4;i++)grid+=\'<text x="\'+(70+i*130)+\'" y="237" text-anchor="middle" font-size="14" fill="#475569">\'+stamp(begin+span*i/4)+\'</text>\';\n  svg.innerHTML=grid;\n  const paths=[],markers=[];\n  rows.forEach((r,i)=>{\n    if(!r.points.length)return;\n    const c=trendColors[i%5],last=r.points.at(-1);\n    const button=document.createElement(\'button\');\n    button.style.cssText=\'font-size:12px; padding:5px 8px;border-color:\'+c+\';color:\'+c;\n    button.textContent=\'● \'+r.name+\' \'+r.qty+\'주  \'+pct(ret(last));\n    button.title=r.code+\' · 앱 가격 \'+last.price.toLocaleString()+\'원 · 평균 \'+last.average.toLocaleString()+\'원\';\n    legend.append(button);\n    const ns=\'http://www.w3.org/2000/svg\';\n    const line=document.createElementNS(ns,\'path\');\n    line.setAttribute(\'d\',r.points.map((p,j)=>(!j||p.observed-r.points[j-1].observed>75?\'M\':\'L\')+x(p.observed)+\' \'+y(ret(p))).join(\' \'));\n    line.setAttribute(\'stroke\',c);line.setAttribute(\'fill\',\'none\');line.setAttribute(\'stroke-width\',3);\n    line.setAttribute(\'data-code\',r.code);paths.push(line);\n    const group=document.createElementNS(ns,\'g\');markers.push(group);\n    for(const p of r.points){\n      const dot=document.createElementNS(ns,\'circle\');\n      dot.setAttribute(\'cx\',x(p.observed));dot.setAttribute(\'cy\',y(ret(p)));\n      dot.setAttribute(\'r\',p===last?4.5:2.2);dot.setAttribute(\'fill\',c);\n      const title=document.createElementNS(ns,\'title\');\n      title.textContent=r.name+\' · \'+stamp(p.observed)+\' · \'+p.price.toLocaleString()+\'원 · \'+pct(ret(p));\n      dot.append(title);group.append(dot);\n    }\n    function emphasize(on){\n      paths.forEach((el,k)=>{el.style.opacity=markers[k].style.opacity=on&&i!==k?\'.15\':\'1\'});\n      if(on)svg.append(line,group);\n    }\n    button.onmouseenter=button.onfocus=()=>emphasize(true);\n    button.onmouseleave=button.onblur=()=>emphasize(false);\n  });\n  svg.append(...paths,...markers);\n  $(\'trend-note\').textContent=(data.mode===\'sim\'?\'모의투자\':\'앱 기록\')+\' · 앱 보유 가격 기준 · 30초 간격 · 최근 30분 · \'+(dots.length===rows.length?\'첫 기록은 점으로 표시됩니다.\':\'범례에 마우스를 올리면 해당 선이 강조됩니다.\');\n}\nasync function refreshTrends(){\n  if(document.hidden && !document.getElementById(\'trend-legend\'))return;\n  const id=++trendRequest;\n  try{\n    const data=await apiJson(\'/api/stock/trends\');\n    if(id===trendRequest)drawHoldings(data);\n  }catch(e){\n    if(id===trendRequest)$(\'chart-title\').textContent=\'갱신 실패 · 이전 기록\';\n  }\n}\nsetInterval(refreshTrends,30000);\ndocument.addEventListener(\'visibilitychange\',refreshTrends);\n\nrefreshTrends();</script></html>'

class StockHandler(BaseHTTPRequestHandler):
    """KOOGLE 모듈 2 (k3) HTTP 요청 핸들러입니다."""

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
            return self._reply(200, guard.help_page(HTML_STOCK, 2), "text/html")
        if u.path == "/holdings":
            return self._reply(200, guard.help_page(HTML_TRENDS, 2), "text/html")
        if u.path == "/api/stock/trends":
            return self._json(200,holding_trends())
        if u.path == "/api/stock/indices":
            return self._json(200,market_indices())
        if u.path == "/api/stock/chat":
            return self._json(200,{"ok":True,"chat_history":_load_cfg()["chat_history"]})
        if u.path == "/api/stock/state":
            cfg = _load_cfg()
            conn = _db_conn()
            try:
                conn.execute("BEGIN")
                pm = _portfolio_metrics(conn, cfg)
                uni = [dict(r) for r in conn.execute("SELECT * FROM universe_100 WHERE is_active=1 ORDER BY (momentum_score*0.55 + monthly_win_rate*0.35 - volatility*2.0) DESC").fetchall()]
                pos = [dict(r) for r in conn.execute("SELECT * FROM positions WHERE mode=?", (cfg["mode"],)).fetchall()]
                monthly = [dict(r) for r in conn.execute("SELECT * FROM monthly_summary ORDER BY ym DESC LIMIT 6").fetchall()]
                logs = [dict(r) for r in conn.execute("SELECT * FROM trade_logs ORDER BY id DESC LIMIT 20").fetchall()]
                ds_rows = conn.execute("SELECT COUNT(*) FROM daily_settlement").fetchone()[0]
                db_kb = round(DB_PATH.stat().st_size / 1024, 1) if DB_PATH.exists() else 0
            finally:
                conn.close()
            return self._json(200, {
                "ok": True,
                "portfolio": pm,
                "auto": AUTO_STATE,
                "universe": uni,
                "positions": pos,
                "monthly": monthly,
                "logs": logs,
                "db_rows": ds_rows,
                "db_kb": db_kb,
                "chat_history": cfg.get("chat_history") or [],
            })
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
            if (self.headers.get("Host") or "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self._json(403, {"ok": False, "error": "로컬 호스트에서만 접근할 수 있습니다."})
            body = guard.body(self,1_000_000)

            if u.path == "/api/stock/live":
                import koogle_external as ext
                if not ext.local(self):
                    return self._json(403, ext.fail("로컬 화면에서만 요청하세요."))
                def credentials():
                    if body.get("broker")=="toss":
                        return [body.get(k,"").strip() for k in ("tid","tsecret","taccount")]
                    cfg=_load_cfg()
                    return [vault_decrypt(cfg.get("kis_"+k,"")).strip() for k in ("app_key","app_secret","account")]
                return self._json(200, ext.live(body,credentials,BASE_DIR))
            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "모듈 2(k3) 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/stock/buy":
                r = buy_stock(body.get("code", ""), body.get("weight"), body.get("qty"), bool(body.get("manual", True)))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/stock/sell":
                r = manual_sell(int(body.get("id") or 0), body.get("code", ""), float(body.get("sell_pct",100.0)), body.get("qty"))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/stock/full_toggle":
                with ENGINE_LOCK:
                    nxt=not AUTO_STATE["auto_full_on"]
                    AUTO_STATE["auto_full_on"]=AUTO_STATE["auto_minute_on"]=nxt
                return self._json(200, {"ok": True, "auto_full_on": nxt})
            if u.path == "/api/stock/web_toggle":
                nxt = not AUTO_STATE["auto_web_watch_on"]
                AUTO_STATE["auto_web_watch_on"] = nxt
                return self._json(200, {"ok": True, "auto_web_watch_on": nxt})
            if u.path == "/api/stock/emergency":
                return self._json(200, emergency_liquidate_all())
            if u.path == "/api/stock/kis_check":
                r = check_kis_connection()
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/stock/settle":
                return self._json(200, run_daily_settlement())
            if u.path == "/api/stock/rotate":
                return self._json(200, rotate_universe(body.get("cycle")))
            if u.path == "/api/stock/auto_buy":
                r = auto_buy_top_candidates(1)
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/stock/tick":
                return self._json(200, run_minute_adjustment(True,execute=AUTO_STATE["auto_full_on"]))
            if u.path == "/api/stock/auto_toggle":
                with ENGINE_LOCK:
                    AUTO_STATE["auto_minute_on"] = not AUTO_STATE["auto_minute_on"]
                    if not AUTO_STATE["auto_minute_on"]:AUTO_STATE["auto_full_on"]=False
                return self._json(200, {"ok": True, "auto_minute_on": AUTO_STATE["auto_minute_on"]})
            if u.path == "/api/stock/mode":
                m = (body.get("mode") or "sim").strip()
                cfg = _load_cfg()
                if m != "sim":
                    return self._json(400, {"ok": False, "error": "자동 실주문은 지원하지 않습니다. 상단 수동 실주문을 사용하세요. 모의투자만 가능합니다."})
                cfg["mode"] = m
                _save_cfg(cfg)
                return self._json(200, {"ok": True, "message": f"{'실제투자' if m == 'real' else '모의투자'} 모드로 전환되었습니다."})
            if u.path == "/api/stock/kis":
                cfg = _load_cfg()
                if (body.get("key") or "").strip():
                    cfg["kis_app_key"] = vault_encrypt(body["key"].strip())
                if (body.get("secret") or "").strip():
                    cfg["kis_app_secret"] = vault_encrypt(body["secret"].strip())
                if (body.get("account") or "").strip():
                    cfg["kis_account"] = vault_encrypt(body["account"].strip())
                if (body.get("gemini") or "").strip():
                    cfg["gemini_api_key"] = vault_encrypt(body["gemini"].strip())
                cfg["real_unlock"] = False
                _save_cfg(cfg)
                return self._json(200, {"ok": True, "message": "KIS API 정보를 ENC1 암호화 저장했습니다."})
            if u.path == "/api/stock/nl":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


# ==============================================================================
# [9] 메인 서버 시작점 (기본 포트 8792)
# ==============================================================================
if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 모듈 2 · 주식투자 (k3)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args, _ = ap.parse_known_args()

    _ensure_vault_key()
    init_db()
    threading.Thread(target=_record_history,daemon=True).start()
    threading.Thread(target=_minute_worker, daemon=True).start()

    host = "127." + "0.0.1"
    server = ThreadingHTTPServer((host, args.port), StockHandler)
    SERVER_REF["server"] = server
    url = f"http://{host}:{args.port}/"
    print("KOOGLE 모듈 2 (k3):", url)
    if not os.environ.get("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    server.serve_forever()
