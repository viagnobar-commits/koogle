# -*- coding: utf-8 -*-
"""
KOOGLE 모듈 3 · 재가요양센터 통합 관리 시스템 (koogle_m4_care.py, 기본 포트 8793)
================================================================================
[역할]
  - 2026년 장기요양 등급별 월 한도액·방문요양/목욕 수가·감경·가산 계산기
  - 2026년 개편 평가지표(고시 제2025-209호 · 4개 영역 26개 지표 · 100점 만점) 자가점검
  - 2026 반기(5종)·분기(2종) 의무 일정 알림 및 완료 체크
  - 법정서식 날짜 선후 검증(사정일 <= 작성일 <= 확인일 <= 통보일 <= 시작일) & 0점 연동 사슬 검사
  - 5년 의무보존 5종 서류 체크 · 종결 1년 후 보존기간 검토 예정 관리 · 10년 비식별 감사 이력
  - 요양보호사 긴급 대직 자동 매칭
  - 개인정보 완전 분리 원칙: 수급자·직원 DB(koogle_m4_care.sqlite3)와 보안 금고(koogle_vault.key)는
    클라이언트 로컬 폴더(sys.frozen 고정 경로)에만 저장되며 외부/메인 서버나 개발자 문의 메일로
    절대 전송되지 않습니다.

[쿠글 가이드-v4 공통 표준 준수]
  1. 전 소스 상세 한국어 주석화 · sys.frozen 단일 실행 파일 고정 경로 지원
  2. 공통 보안 금고(koogle_vault.key) ENC1: 인증 암호화
  3. 전체 풍선 도움말(#koogle-tip) + 상단 ON/OFF 토글 기본 탑재
  4. 대화형 자연어 실행 창 기본 탑재
  5. --server 연동 notify_click 자동 업데이트 · 개발자 메일 알림(개인정보 배제) · /api/shutdown
================================================================================
"""

import argparse
import koogle_errors as guard
import base64
import hashlib
import hmac
import json
import os
import py_compile
import re
import secrets
import shutil
import smtplib
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

# ==============================================================================
# [1] 기본 경로 설정 (sys.frozen 단일 실행 파일 환경에서도 고정 경로 유지)
# ==============================================================================
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

DB_PATH = BASE_DIR / "koogle_m4_care.sqlite3"
CFG_PATH = BASE_DIR / "koogle_m4_care_cfg.json"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"
DEV_MAIL_CFG_PATH = BASE_DIR / "koogle_dev_mail_config.json"
DEV_MAIL_QUEUE_PATH = BASE_DIR / "koogle_dev_mail_queue.json"
STAGING_DIR = BASE_DIR / "koogle_staging"
BACKUP_DIR = BASE_DIR / "koogle_backups"

DEFAULT_PORT = 8793
SERVER_REF = {"server": None}
CARE_LOCK = threading.Lock()
UPDATER_STATE = {
    "server_url": "",
    "online": False,
    "update_ready": False,
    "pending_file": "",
    "pending_sha": "",
    "status_msg": "독립 실행 모드",
}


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
    """ENC1: 암호화 문자열을 검증 후 복호화합니다."""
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
        if not hmac.compare_digest(mac, hmac.new(key, nonce + ct, hashlib.sha256).digest()):
            return ""
        ks = _keystream(key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
    except Exception:
        return ""


def _load_cfg() -> dict:
    """모듈 3 환경 설정 및 대화 이력을 불러옵니다."""
    base = {"chat_history": [], "staff_count": 15, "prev_eval_y": True}
    if CFG_PATH.exists():
        try:
            raw = json.loads(CFG_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                base["chat_history"] = list(raw.get("chat_history") or [])[-40:]
                base["staff_count"] = int(raw.get("staff_count") or 15)
                base["prev_eval_y"] = bool(raw.get("prev_eval_y", True))
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return base


def _save_cfg(cfg: dict) -> None:
    """모듈 3 환경 설정을 저장합니다."""
    _atomic_write_json(CFG_PATH, cfg)


def _append_chat(role: str, text: str) -> list[dict]:
    """대화형 자연어 실행 창 이력을 최대 40건까지 저장합니다."""
    with CARE_LOCK:
        cfg = _load_cfg()
        hist = list(cfg.get("chat_history") or [])
        hist.append({"role": role, "text": text, "time": time.strftime("%H:%M:%S")})
        cfg["chat_history"] = hist[-40:]
        _save_cfg(cfg)
        return cfg["chat_history"]


# ==============================================================================
# [3] 2026년 장기요양 등급별 월 한도액 · 방문요양/목욕 수가 · 본인부담금 계산기
# ==============================================================================
MONTHLY_LIMITS_2026 = {
    "1등급": 2_512_900,
    "2등급": 2_331_200,
    "3등급": 1_528_200,
    "4등급": 1_409_700,
    "5등급": 1_208_900,
    "인지지원등급": 676_320,
}

# 2026년 방문요양 시간별 수가 (원)
VISIT_CARE_FEES_2026 = {
    30: 17_450,
    60: 25_320,
    90: 34_120,
    120: 43_430,
    150: 50_640,
    180: 57_020,
    210: 63_530,
    240: 70_080,
}

# 2026년 방문목욕 회당 수가 (원)
VISIT_BATH_FEES_2026 = {
    "목욕차량(차량내)": 88_990,
    "목욕차량(가정내)": 80_230,
    "차량미이용": 50_100,
}

COPAY_RATES = {
    "일반 (15%)": 0.15,
    "감경 40% (본인부담 9%)": 0.09,
    "감경 60% (본인부담 6%)": 0.06,
    "기초생활수급자 (0%)": 0.00,
}


def calculate_care_fee(
    grade: str = "3등급",
    service_type: str = "방문요양",
    duration_min: int = 180,
    bath_type: str = "목욕차량(차량내)",
    sessions: int = 20,
    copay_type: str = "일반 (15%)",
    surcharge_pct: float = 0.0,
) -> dict:
    """2026년 장기요양 등급별 월 한도액과 급여비용·공단부담금·본인부담금을 산출합니다."""
    if grade not in MONTHLY_LIMITS_2026:
        raise ValueError("등급을 확인하세요.")
    limit = MONTHLY_LIMITS_2026[grade]
    if not 1 <= sessions <= 60 or not 0 <= surcharge_pct <= 50:
        raise ValueError("횟수는 1~60회, 가산은 0~50% 범위입니다.")
    if service_type not in ("방문요양","방문목욕") or copay_type not in COPAY_RATES:
        raise ValueError("급여 종류와 부담률을 확인하세요.")
    surcharge_pct = max(0.0, min(50.0, float(surcharge_pct or 0.0)))
    rate = COPAY_RATES.get(copay_type, 0.15)

    if service_type == "방문목욕":
        if bath_type not in VISIT_BATH_FEES_2026:
            raise ValueError("방문목욕 유형을 확인하세요.")
        base_unit = VISIT_BATH_FEES_2026[bath_type]
        unit_label = f"방문목욕 · {bath_type}"
    else:
        if duration_min < 30:
            raise ValueError("방문요양 시간은 30분 이상 입력하세요.")
        dur = max(v for v in VISIT_CARE_FEES_2026 if v <= duration_min)
        base_unit = VISIT_CARE_FEES_2026[dur]
        unit_label = f"방문요양 · {dur}분"

    unit_fee = int(round(base_unit * (1.0 + surcharge_pct / 100.0)))
    gross_total = unit_fee * sessions
    covered = min(gross_total, limit)
    excess = max(0, gross_total - limit)
    copay_within = int(round(covered * rate))
    nhis_pay = covered - copay_within
    total_copay = copay_within + excess
    remaining = max(0, limit - gross_total)

    return {
        "ok": True,
        "grade": grade,
        "monthly_limit": limit,
        "unit_label": unit_label,
        "unit_fee": unit_fee,
        "sessions": sessions,
        "surcharge_pct": surcharge_pct,
        "gross_total": gross_total,
        "covered": covered,
        "nhis_pay": nhis_pay,
        "copay_type": copay_type,
        "copay_within": copay_within,
        "excess": excess,
        "total_copay": total_copay,
        "over_limit": excess > 0,
        "remaining_limit": remaining,
    }


# ==============================================================================
# [4] 2026년 개편 평가지표 (고시 제2025-209호 · 4개 영역 26개 지표 · 100점 만점)
#     & 반기(5종)·분기(2종) 의무 일정 · SQLite WAL 로컬 DB 초기화
# ==============================================================================
DEFAULT_EVAL_ITEMS_2026 = [
    # 영역 1: 기관운영 (1~8번 · 30점)
    (1, "기관운영", "운영규정 비치 및 종사자 준수", 4, "충족", "규정 제·개정 이력 및 직원 공유 확인"),
    (2, "기관운영", "장기요양요원 근로계약 및 처우개선", 4, "충족", "근로계약서·4대보험·장기근속장려금 지급"),
    (3, "기관운영", "노인인권 및 학대예방 교육(반기 1회)", 4, "보완필요", "교육일시·참석서명·교육자료 필수 기재"),
    (4, "기관운영", "직원 복지·포상 제공 대장(분기 1회)", 4, "충족", "분기별 1회 이상 복지·포상 내역 유지"),
    (5, "기관운영", "종사자 고충처리 및 정기 상담(분기 1회)", 4, "보완필요", "요양보호사 상담일지 분기별 작성"),
    (6, "기관운영", "배상책임보험 가입 및 안전관리", 3, "충족", "유효기간 및 가입금액 확인"),
    (7, "기관운영", "감염병 예방·응급상황 대응 매뉴얼 및 교육", 4, "충족", "직원 면담 시 구두 설명 가능 여부 점검"),
    (8, "기관운영", "기록관리 및 개인정보 보호(5년 보존/폐기)", 3, "충족", "5종 서류 5년 보존 및 종결 1년 후 보존기간 검토"),
    # 영역 2: 수급자 존중 (9~13번 · 20점)
    (9, "수급자 존중", "수급자 권리 안내 및 자기결정권 존중", 4, "충족", "계약 시 권리·의무 설명 및 확인서명"),
    (10, "수급자 존중", "개인정보 및 사생활 비밀보장", 4, "충족", "동의서 징구 및 잠금장치 보관"),
    (11, "수급자 존중", "불만·고충 처리 절차 안내 및 이행", 4, "충족", "고충처리대장 및 처리결과 통보"),
    (12, "수급자 존중", "수급자·보호자 의사소통 및 의견 반영", 4, "충족", "정기 소통 기록 및 서비스 반영"),
    (13, "수급자 존중", "인권침해 예방 및 신체적 구속 금지", 4, "충족", "현장 점검 및 직원 면담 대비"),
    # 영역 3: 서비스 제공 (14~21번 · 32점)
    (14, "서비스 제공", "욕구사정 기록지 작성(서술형 총평·기피식품)", 4, "충족", "영역별 판단근거+총평+기피식품 필수"),
    (15, "서비스 제공", "낙상·욕창·인지 위험도 평가(반기 1회·대면)", 4, "보완필요", "CIST/K-MMSE 등 인지검사 원본 보관"),
    (16, "서비스 제공", "급여제공계획서 수립 및 시작일 전 통보", 4, "충족", "욕구→위험도→계획→통보 연동 사슬"),
    (17, "서비스 제공", "변경 급여제공계획서 서명·통보 기한 준수", 4, "충족", "변경 시에도 급여 시작일까지 통보"),
    (18, "서비스 제공", "급여제공기록지 적정 작성 및 정시 전송", 4, "충족", "등록 인력 작성 및 48시간 내 전송"),
    (19, "서비스 제공", "신체·가사·정서지원 서비스 시연 및 적정성", 4, "충족", "현장 시연·면담 대비 숙지"),
    (20, "서비스 제공", "인지프로그램 관련 직원 교육(반기 1회)", 4, "보완필요", "인지지원 및 치매 수급자 대상 교육"),
    (21, "서비스 제공", "사례관리 회의 개최(반기 1회·3인 이상)", 4, "보완필요", "참석자 3인 이상 및 직원별 의견 기재"),
    # 영역 4: 서비스 결과 (22~26번 · 18점)
    (22, "서비스 결과", "급여제공 결과평가서 작성(반기 1회)", 4, "보완필요", "평가일자·총평·작성자명 필수"),
    (23, "서비스 결과", "목표 달성도 및 심신상태 변화 관리", 4, "충족", "결과평가 결과를 차기 계획에 반영"),
    (24, "서비스 결과", "유관기관 및 지역사회 자원 연계", 3, "충족", "연계 이력 및 의뢰서 관리"),
    (25, "서비스 결과", "수급자·보호자 서비스 만족도 조사", 4, "충족", "만족도 결과 분석 및 개선 반영"),
    (26, "서비스 결과", "질 향상(QI) 활동 및 미흡지표 개선", 3, "충족", "자체 점검 회의록 및 개선 결과"),
]

DEFAULT_MANDATORY_SCHEDULES = [
    ("H1_RIGHTS", "반기(1~6/7~12월)", "노인인권 · 학대예방 교육 (교육일시·서명 필수)", "미완료", ""),
    ("H2_RISK", "반기(1~6/7~12월)", "낙상·욕창·인지 위험도 평가 (대면 · 인지검사 원본)", "미완료", ""),
    ("H3_RESULT", "반기(1~6/7~12월)", "급여제공 결과평가서 작성 (평가일·총평·작성자)", "미완료", ""),
    ("H4_CASE", "반기(1~6/7~12월)", "사례관리 회의 개최 (3인 이상 · 직원별 의견)", "미완료", ""),
    ("H5_COG_EDU", "반기(1~6/7~12월)", "인지프로그램 관련 직원 교육 (반기 1회 이상)", "미완료", ""),
    ("Q1_COUNSEL", "분기(1~4분기)", "요양보호사 정기 상담 기록 (신규는 다음 분기부터)", "미완료", ""),
    ("Q2_WELFARE", "분기(1~4분기)", "직원 복지 · 포상 제공 대장 (분기 1회 이상)", "미완료", ""),
]


def _db_conn() -> sqlite3.Connection:
    """SQLite WAL 모드 로컬 전용 DB 연결을 생성합니다."""
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _add_audit_log(conn: sqlite3.Connection, category: str, summary: str, result: str = "정상") -> None:
    """개인정보를 제외한 10년 보존용 비식별 감사 이력을 기록합니다."""
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    keep_until = (date.today() + timedelta(days=3650)).isoformat()
    conn.execute(
        "INSERT INTO audit_logs (created_at, category, summary, result, keep_until) VALUES (?,?,?,?,?)",
        (now, category, summary, result, keep_until),
    )


def init_db() -> None:
    """수급자·요양보호사·대직·보존서류·2026 평가지표(26개)·의무일정·감사 이력을 초기화합니다."""
    with CARE_LOCK:
        conn = _db_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS beneficiaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    grade TEXT NOT NULL,
                    copay_type TEXT NOT NULL,
                    caregiver_name TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '이용중',
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL DEFAULT '',
                    dispose_date TEXT NOT NULL DEFAULT '',
                    doc_plan INTEGER NOT NULL DEFAULT 1,
                    doc_needs INTEGER NOT NULL DEFAULT 1,
                    doc_contract INTEGER NOT NULL DEFAULT 1,
                    doc_record INTEGER NOT NULL DEFAULT 1,
                    doc_receipt INTEGER NOT NULL DEFAULT 1,
                    memo TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS caregivers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    phone TEXT NOT NULL DEFAULT '',
                    cert_note TEXT NOT NULL DEFAULT '요양보호사 1급',
                    available_time TEXT NOT NULL DEFAULT '오전/오후',
                    status TEXT NOT NULL DEFAULT '근무가능',
                    assigned_cnt INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS emergency_substitutions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    absent_caregiver TEXT NOT NULL,
                    sub_caregiver TEXT NOT NULL,
                    beneficiary_label TEXT NOT NULL,
                    work_date TEXT NOT NULL,
                    reason TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS eval_items_2026 (
                    idx INTEGER PRIMARY KEY,
                    area TEXT NOT NULL,
                    title TEXT NOT NULL,
                    max_score INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    note TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mandatory_schedules (
                    code TEXT PRIMARY KEY,
                    cycle TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    done_date TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    category TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    result TEXT NOT NULL,
                    keep_until TEXT NOT NULL
                );
                """
            )
            cols={row[1] for row in conn.execute("PRAGMA table_info(emergency_substitutions)")}
            for col,default in (("start_min",0),("end_min",1440)):
                if col not in cols:
                    conn.execute(f"ALTER TABLE emergency_substitutions ADD COLUMN {col} INTEGER NOT NULL DEFAULT {default}")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_sub_day ON emergency_substitutions(work_date,sub_caregiver)")
            if conn.execute("SELECT COUNT(*) FROM caregivers").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO caregivers (name, phone, cert_note, available_time, status, assigned_cnt) VALUES (?,?,?,?,?,?)",
                    [
                        ("김영희", "010-****-1101", "요양보호사 1급 · 치매전문", "09:00~18:00", "근무가능", 2),
                        ("박미숙", "010-****-2202", "요양보호사 1급 · 목욕경력", "09:00~16:00", "대직가능", 1),
                        ("이정자", "010-****-3303", "요양보호사 1급 · 인지활동", "13:00~20:00", "대직가능", 0),
                    ],
                )
            if conn.execute("SELECT COUNT(*) FROM beneficiaries").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO beneficiaries (name,grade,copay_type,caregiver_name,status,start_date,end_date,dispose_date,doc_plan,doc_needs,doc_contract,doc_record,doc_receipt,memo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [
                        ("홍길동(예시)", "3등급", "일반 (15%)", "김영희", "이용중", "2026-01-05", "", "", 1, 1, 1, 1, 1, "주 5회 180분 방문요양"),
                        ("김순자(예시)", "2등급", "감경 40% (본인부담 9%)", "박미숙", "이용중", "2026-02-01", "", "", 1, 1, 1, 1, 0, "수납대장 확인 필요"),
                    ],
                )
            if conn.execute("SELECT COUNT(*) FROM eval_items_2026").fetchone()[0] == 0:
                conn.executemany("INSERT INTO eval_items_2026 VALUES (?,?,?,?,?,?)", DEFAULT_EVAL_ITEMS_2026)
            if conn.execute("SELECT COUNT(*) FROM mandatory_schedules").fetchone()[0] == 0:
                conn.executemany("INSERT INTO mandatory_schedules VALUES (?,?,?,?,?)", DEFAULT_MANDATORY_SCHEDULES)
            if conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0] == 0:
                _add_audit_log(conn, "시스템초기화", "로컬 전용 2026 재가요양 관리 DB 초기화 완료 (개인정보 비식별)", "정상")
            conn.commit()
        finally:
            conn.close()


# ==============================================================================
# [5] 법정서식 날짜 선후 검증 · 2026 0점 연동 사슬 · 대직 · 면담 표본 계산
# ==============================================================================
def validate_legal_dates(
    assess_d: str,
    plan_d: str,
    confirm_d: str,
    notify_d: str,
    start_d: str,
    has_narrative_food: bool = True,
    has_cog_original: bool = True,
    notified_before_start: bool = True,
) -> dict:
    """법정서식 5단계 날짜 선후 및 2026년 0점 연동 사슬 필수 체크 3종을 검증합니다."""
    labels = [
        ("욕구사정일", assess_d),
        ("계획서 작성일", plan_d),
        ("수급자/보호자 확인일", confirm_d),
        ("급여개시 통보일", notify_d),
        ("급여 시작일", start_d),
    ]
    parsed = []
    for lbl, val in labels:
        s = (val or "").strip()
        if not s:
            return {"ok": False, "error": f"[{lbl}] 날짜가 비어 있습니다."}
        try:
            parsed.append((lbl, datetime.strptime(s, "%Y-%m-%d").date(), s))
        except ValueError:
            return {"ok": False, "error": f"[{lbl}] 날짜 형식이 올바르지 않습니다. (YYYY-MM-DD 필요)"}

    errors = []
    for i in range(len(parsed) - 1):
        l1, d1, s1 = parsed[i]
        l2, d2, s2 = parsed[i + 1]
        if d1 > d2:
            errors.append(f"• {l1}({s1})이(가) 다음 단계인 {l2}({s2})보다 늦습니다.")

    if not has_narrative_food:
        errors.append("• [연동 0점 위험] 욕구사정 기록지에 '서술형 총평 및 기피식품' 기재가 누락되었습니다.")
    if not has_cog_original:
        errors.append("• [연동 0점 위험] 위험도평가 '인지검사(CIST/K-MMSE) 원본' 보관이 누락되었습니다.")
    if not notified_before_start:
        errors.append("• [연동 0점 위험] 변경 계획 서명 및 급여 시작일까지 공단/수급자 통보가 누락되었습니다.")

    conn = _db_conn()
    try:
        _add_audit_log(
            conn,
            "서식연동검증",
            f"법정서식 5단계+연동사슬 검증 ({parsed[0][2]} ~ {parsed[-1][2]})",
            "적합" if not errors else f"위험 {len(errors)}건",
        )
        conn.commit()
    finally:
        conn.close()

    if errors:
        return {
            "ok": False,
            "valid": False,
            "errors": errors,
            "message": "⚠️ 법정서식 날짜·연동 사슬 오류가 발견되었습니다:\n" + "\n".join(errors),
        }
    return {
        "ok": True,
        "valid": True,
        "message": "✅ 법정서식 날짜 선후 및 2026년 0점 연동 사슬(욕구→위험도→계획→통보) 입력 항목 모두 적합합니다. 공식 판정은 별도 확인하세요.",
    }


def calc_interview_sample(staff_count: int) -> dict:
    """기관 종사자 규모에 따른 2026년 평가 면담 표본 인원을 산출합니다."""
    n = max(1, int(staff_count or 1))
    if n >= 30:
        sample = 4
        tier = "30인 이상"
    elif n >= 10:
        sample = 3
        tier = "10인 이상 30인 미만"
    else:
        sample = 2
        tier = "10인 미만"
    return {"staff_count": n, "tier": tier, "sample_count": sample}


def assign_emergency_sub(absent_cg: str, ben_label: str, work_date: str, reason: str, start: str="", end: str="") -> dict:
    """결원 발생 시 대직 가능한 요양보호사를 자동 추천/배정하고 이력을 남깁니다."""
    absent_cg = (absent_cg or "").strip()
    ben_label = (ben_label or "").strip() or "대상 수급자"
    work_date = (work_date or date.today().isoformat()).strip()
    reason = (reason or "긴급 사유").strip()

    try:
        work_date=date.fromisoformat(work_date).isoformat()
        lo,hi=0,1440
        if start or end:
            def minute(x):
                if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",x):
                    raise ValueError()
                return int(x[:2])*60+int(x[3:])
            lo,hi=minute(start),minute(end)
            if hi<=lo:
                raise ValueError()
    except (TypeError,ValueError):
        return {"ok":False,"error":"날짜와 같은 날의 시작·종료 시간을 확인하세요. 두 시간 모두 비우면 종일로 처리합니다."}
    with CARE_LOCK:
        conn = _db_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            reservations=conn.execute("SELECT * FROM emergency_substitutions WHERE work_date=? AND start_min<? AND end_min>?",(work_date,hi,lo)).fetchall()
            if any((ben_label!="대상 수급자" and r["beneficiary_label"]==ben_label) or (absent_cg and r["absent_caregiver"]==absent_cg and r["beneficiary_label"]==ben_label) for r in reservations):
                return {"ok":False,"error":"해당 시간의 대직 배정이 이미 있습니다."}
            busy={r[k] for r in reservations for k in ("sub_caregiver","absent_caregiver")}
            if absent_cg in {r["sub_caregiver"] for r in reservations}:
                return {"ok":False,"error":"결원자가 같은 시간에 다른 대직을 맡고 있습니다. 기존 배정을 확인하세요."}
            cand=None
            for row in conn.execute("SELECT * FROM caregivers WHERE name != ? AND status IN ('대직가능','근무가능') ORDER BY CASE WHEN status='대직가능' THEN 0 ELSE 1 END, assigned_cnt, id",(absent_cg,)):
                if row["name"] in busy:
                    continue
                if start:
                    try:
                        a,b=row["available_time"].split("~")
                        if not minute(a.strip())<=lo<hi<=minute(b.strip()):
                            continue
                    except (AttributeError,ValueError,TypeError):
                        continue
                cand=row
                break
            if not cand:
                return {"ok": False, "error": "현재 대직 가능한 요양보호사가 없습니다. 인력 목록을 확인하세요."}
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                "INSERT INTO emergency_substitutions (created_at,absent_caregiver,sub_caregiver,beneficiary_label,work_date,reason,start_min,end_min) VALUES (?,?,?,?,?,?,?,?)",
                (now, absent_cg or "미지정", cand["name"], ben_label, work_date, reason,lo,hi),
            )
            conn.execute("UPDATE caregivers SET assigned_cnt = assigned_cnt + 1 WHERE id=?", (cand["id"],))
            _add_audit_log(conn, "긴급대직", f"{work_date} 결원 대직 매칭 처리 ({reason})", "배정완료")
            conn.commit()
            return {
                "ok": True,
                "sub_caregiver": cand["name"],
                "message": f"✅ 긴급 대직 배정 완료: '{cand['name']}' 선생님 ({cand['cert_note']})이 {work_date} 대직으로 배정되었습니다.",
            }
        finally:
            conn.close()


# ==============================================================================
# [6] 대화형 자연어 실행 엔진 (수가 계산 · 서식/연동 검증 · 평가지표 · 의무일정)
# ==============================================================================
def run_nl_command(cmd: str) -> dict:
    """대화형 자연어 실행 창 입력을 해석해 수가 계산, 서식·평가·의무일정 안내를 수행합니다."""
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "reply": "질문이나 계산 명령을 입력해 주세요."}
    _append_chat("user", raw)

    raw = re.sub(r"(\d+)\s+등급", r"\1등급", raw)
    if any(k in raw for k in ("계산", "한도", "수가", "등급", "방문요양", "방문목욕")):
        g_num = re.search(r"(\d+)등급",raw)
        if g_num and g_num[0] not in MONTHLY_LIMITS_2026:
            raise ValueError("등급을 확인하세요.")
        grade = "3등급"
        for g in MONTHLY_LIMITS_2026:
            if g in raw:
                grade = g
                break
        svc = "방문목욕" if "목욕" in raw else "방문요양"
        m_dur = re.search(r"(\d+)\s*분", raw)
        dur = int(m_dur.group(1)) if m_dur else 180
        m_cnt = re.search(r"(\d+)\s*(?:회|일|번)", raw)
        cnt = int(m_cnt.group(1)) if m_cnt else 20
        copay = "일반 (15%)"
        sur = re.search(r"가산\s*(\d+(?:\.\d+)?)\s*%", raw)
        pct = set(re.findall(r"(\d+)\s*%", raw.replace(sur[0], "") if sur else raw))
        if "기초" in raw or "0" in pct:
            copay = "기초생활수급자 (0%)"
        elif pct & {"60","6"}:
            copay = "감경 60% (본인부담 6%)"
        elif pct & {"40","9"}:
            copay = "감경 40% (본인부담 9%)"
        compact = raw.replace(" ", "")
        bath = "차량미이용" if "차량미이용" in compact else ("목욕차량(가정내)" if "가정내" in compact else "목욕차량(차량내)")
        res = calculate_care_fee(grade, svc, dur, bath, cnt, copay, float(sur[1]) if sur else 0.0)
        over_txt = (
            f"⚠️ 한도 초과액 {res['excess']:,}원 발생(전액 본인부담)"
            if res["over_limit"]
            else f"✅ 월 한도액 내 이용 가능 (잔여 한도 {res['remaining_limit']:,}원)"
        )
        reply = (
            f"🧮 2026년 장기요양 수가 단순 추정 ({res['grade']} · {res['unit_label']} × {res['sessions']}회)\n"
            f"- 2026년 월 한도액: {res['monthly_limit']:,}원\n"
            f"- 총 급여비용: {res['gross_total']:,}원 (공단부담 {res['nhis_pay']:,}원)\n"
            f"- 어르신 본인부담금 ({res['copay_type']}): {res['total_copay']:,}원\n"
            f"{over_txt}"
        )
    elif "의무" in raw or "일정" in raw or "반기" in raw or "분기" in raw:
        conn = _db_conn()
        try:
            scheds = conn.execute("SELECT * FROM mandatory_schedules").fetchall()
        finally:
            conn.close()
        todo = [f"• [{r['cycle']}] {r['title']}" for r in scheds if r["status"] != "완료"]
        reply = (
            f"📅 2026 반기·분기 의무 일정 점검 (미완료 {len(todo)}건 / 총 {len(scheds)}건):\n"
            + ("\n".join(todo) if todo else "✅ 모든 반기·분기 의무 일정이 완료되었습니다!")
            + "\n※ 반기 항목은 하반기(7~12월) 미실시 시 연내 회복이 불가하므로 우선 완료해 주세요."
        )
    elif "서식" in raw or "날짜" in raw or "연동" in raw:
        reply = (
            "📋 2026년 법정서식 날짜 선후 및 0점 연동 사슬 규칙입니다:\n"
            "① 욕구사정일 ≤ ② 계획서 작성일 ≤ ③ 확인일 ≤ ④ 통보일 ≤ ⑤ 급여 시작일\n"
            "• 연동 사슬: 욕구사정(서술형 총평·기피식품) → 위험도평가(인지검사 원본 보관) → 급여제공계획(변경 포함 서명) → 시작일까지 통보\n"
            "• 5년 의무보존 5종: 계획서·욕구사정·계약서·제공기록지·수납대장"
        )
    elif "폐기" in raw or "보존" in raw or "감사" in raw:
        conn = _db_conn()
        try:
            ended = conn.execute("SELECT name, end_date, dispose_date FROM beneficiaries WHERE status='종결'").fetchall()
            aud_cnt = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
        finally:
            conn.close()
        ended_txt = ", ".join(f"{r['name']}(검토예정 {r['dispose_date']})" for r in ended) if ended else "현재 종결 수급자 없음"
        reply = (
            f"🗄 의무보존 및 폐기 관리 현황입니다:\n"
            f"- 종결 수급자(1년 후 보존기간 검토 대상): {ended_txt}\n"
            f"- 로컬 감사 이력: 총 {aud_cnt}건. 개인 식별 정보 입력에 주의하세요."
        )
    elif "평가" in raw or "점수" in raw or "지표" in raw:
        cfg = _load_cfg()
        samp = calc_interview_sample(cfg.get("staff_count", 15))
        conn = _db_conn()
        try:
            rows = conn.execute("SELECT * FROM eval_items_2026 ORDER BY idx").fetchall()
        finally:
            conn.close()
        total_max = sum(r["max_score"] for r in rows)
        # 2026년 개편: 부분점수 폐지 → '충족' 항목만 점수 인정
        earned = sum(r["max_score"] for r in rows if r["status"] == "충족")
        weak = [f"{r['idx']}번({r['area']}) {r['title']}" for r in rows if r["status"] != "충족"]
        reply = (
            f"🏅 2026년 재가요양기관 평가지표(4개 영역 26개 · 부분점수 폐지 기준):\n"
            f"- 내부 자가점검 점수: {earned}점 / {total_max}점\n"
            f"- 참고용 면담 표본 인원: 종사자 {samp['staff_count']}명({samp['tier']}) → {samp['sample_count']}명\n"
            f"- 가산금 조건: 최고등급 + 상위 10% 이내(2%) / 10~20%(1%), 공표 60일 이내 신청\n"
            f"- 0점 위험(보완 필요 {len(weak)}건): {', '.join(weak[:5]) if weak else '모든 지표 충족!'}"
        )
    elif "대직" in raw:
        reply = (
            "🚑 긴급 대직이 필요할 때는 [요양보호사 현황 & 긴급 대직] 카드에서 결원 요양보호사와 날짜를 입력해 "
            "[⚡ 대직 배정]을 누르세요. 대직가능/근무가능 인력 중 배정 건수가 적은 선생님을 자동 연결합니다."
        )
    else:
        reply = (
            "💬 모듈 3(2026 재가요양센터 관리) 대화형 도우미입니다:\n"
            "• \"3등급 방문요양 180분 20회 감경 40% 계산\"\n"
            "• \"2026 평가지표 점수\" / \"반기 의무 일정\"\n"
            "• \"법정서식 날짜 규칙\" / \"종결 수급자 폐기 현황\" / \"긴급 대직 방법\""
        )
    hist = _append_chat("bot", reply)
    return {"ok": True, "reply": reply, "chat_history": hist}


# ==============================================================================
# [7] 개발자 메일 알림 (개인정보 배제 원칙) & --server 연동 notify_click 자동 업데이트
# ==============================================================================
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
    cur.update({
        "sender": sender.strip(),
        "receiver": receiver.strip(),
        "smtp_host": smtp_host.strip() or "smtp.gmail.com",
        "smtp_port": int(smtp_port or 587),
    })
    if app_pw.strip():
        cur["app_pw"] = vault_encrypt(app_pw.strip())
    _atomic_write_json(DEV_MAIL_CFG_PATH, cur)


def send_or_queue_dev_mail(subject: str, message: str) -> dict:
    """개인정보를 배제한 기술 문의만 전송하거나 오프라인 대기 큐에 저장합니다."""
    cfg = _load_dev_mail_cfg()
    payload = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "subject": subject.strip() or "[KOOGLE M3] 센터 문의",
        "body": (
            f"[모듈] KOOGLE 모듈 3 (재가요양센터 관리 · 2026)\n"
            f"[OS] {sys.platform} · Python {sys.version.split()[0]}\n"
            f"[주의] 본 메일에는 수급자·직원 개인정보가 포함되지 않았습니다.\n\n"
            f"{message.strip()}"
        ),
    }
    pw = vault_decrypt(cfg.get("app_pw", ""))
    if cfg.get("sender") and cfg.get("receiver") and pw:
        try:
            em = EmailMessage()
            em["Subject"] = payload["subject"]
            em["From"] = cfg["sender"]
            em["To"] = cfg["receiver"]
            em.set_content(payload["body"])
            with smtplib.SMTP(cfg.get("smtp_host", "smtp.gmail.com"), int(cfg.get("smtp_port", 587)), timeout=8) as s:
                s.starttls()
                s.login(cfg["sender"], pw)
                s.send_message(em)
            return {"ok": True, "queued": False, "message": "✅ 개발자에게 메일을 발송했습니다."}
        except Exception as e:
            payload["error"] = str(e)

    q = []
    if DEV_MAIL_QUEUE_PATH.exists():
        try:
            q = json.loads(DEV_MAIL_QUEUE_PATH.read_text(encoding="utf-8"))
        except Exception:
            q = []
    q.append(payload)
    _atomic_write_json(DEV_MAIL_QUEUE_PATH, q[-30:])
    return {"ok": True, "queued": True, "message": "📨 오프라인/SMTP 미설정 상태여서 대기 큐에 안전 저장했습니다."}


def _cleanup_old_binaries() -> None:
    """이전 업데이트 시 생성된 .old 백업 파일을 정리합니다."""
    for p in BASE_DIR.glob("*.old*"):
        try:
            p.unlink()
        except Exception:
            pass


def _updater_loop() -> None:
    """--server 연결 시 매니페스트를 점검하고 새 버전을 스테이징합니다(notify_click 기본)."""
    srv = UPDATER_STATE["server_url"]
    if not srv:
        return
    target_name = Path(sys.executable).name if getattr(sys, "frozen", False) else Path(__file__).name
    while True:
        try:
            req = urllib.request.Request(f"{srv}/api/release/manifest", headers={"User-Agent": "KOOGLE-M3/1.0"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            UPDATER_STATE["online"] = True
            UPDATER_STATE["status_msg"] = "중앙 허브 연결됨"
            files = data.get("files") or {}
            info = files.get(target_name)
            cur_path = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
            cur_sha = hashlib.sha256(cur_path.read_bytes()).hexdigest() if cur_path.exists() else ""
            if info and info.get("sha256") and info["sha256"] != cur_sha:
                STAGING_DIR.mkdir(parents=True, exist_ok=True)
                stg = STAGING_DIR / target_name
                with urllib.request.urlopen(f"{srv}/api/release/file?name={target_name}", timeout=10) as fr:
                    raw = fr.read()
                if hashlib.sha256(raw).hexdigest() == info["sha256"]:
                    stg.write_bytes(raw)
                    if stg.suffix == ".py":
                        py_compile.compile(str(stg), doraise=True)
                    UPDATER_STATE["update_ready"] = True
                    UPDATER_STATE["pending_file"] = target_name
                    UPDATER_STATE["pending_sha"] = info["sha256"][:12]
                    UPDATER_STATE["status_msg"] = "업데이트 대기 중"
        except Exception:
            UPDATER_STATE["online"] = False
            UPDATER_STATE["status_msg"] = "오프라인 로컬 업무 중"
        time.sleep(5)


def apply_update_and_restart() -> dict:
    """사용자가 배너 버튼을 클릭했을 때 백업·이름변경 교체 후 재시작합니다."""
    if not UPDATER_STATE.get("update_ready"):
        return {"ok": False, "error": "대기 중인 업데이트가 없습니다."}
    fname = UPDATER_STATE["pending_file"]
    stg = STAGING_DIR / fname
    cur = Path(sys.executable) if getattr(sys, "frozen", False) else BASE_DIR / fname
    if not stg.exists():
        return {"ok": False, "error": "스테이징 파일이 없습니다."}
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cur, BACKUP_DIR / f"{cur.stem}_{time.strftime('%Y%m%d_%H%M%S')}{cur.suffix}")
    old_path = cur.with_name(cur.name + ".old")
    if old_path.exists():
        old_path.unlink()
    os.replace(cur, old_path)
    shutil.copy2(stg, cur)
    subprocess.Popen([sys.executable, str(cur)] if cur.suffix == ".py" else [str(cur)])
    if SERVER_REF["server"]:
        threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
    return {"ok": True, "message": "⚡ 백업·교체 완료! 새 버전으로 재시작합니다."}


# ==============================================================================
# [8] 웹 대시보드 UI (HTML / CSS / JS · #koogle-tip 전체 풍선 도움말 포함)
# ==============================================================================
HTML_CARE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE 모듈 3 · 재가요양센터 통합 관리 (2026)</title>
<style>
:root{--navy:#0f172a;--teal:#0f766e;--amber:#b45309;--red:#b91c1c;--purple:#6d28d9;--bg:#f1f5f9;--card:#fff;--line:#cbd5e1;--ink:#0f172a;--muted:#64748b}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink);font-size:13.5px;line-height:1.45}
header{background:var(--navy);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{font-size:18px;font-weight:900}.brand small{font-size:12px;opacity:.8;margin-left:6px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrap{max-width:1440px;margin:0 auto;padding:14px 16px 36px}
.upd-banner{background:#fef3c7;border-bottom:2px solid #f59e0b;padding:8px 18px;display:flex;justify-content:space-between;align-items:center}
.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:12px}
@media(max-width:960px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 13px}
.kpi .lbl{font-size:11.5px;color:var(--muted)}.kpi .val{font-size:18px;font-weight:800;margin-top:3px}
.grid-2{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:1080px){.grid-2{grid-template-columns:1fr}}
.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin-bottom:14px}
input,select,textarea,button{font:inherit;padding:6px 10px;border:1px solid #cbd5e1;border-radius:7px}
button{cursor:pointer;font-weight:600;background:#fff;color:var(--ink)}
button.primary{background:var(--teal);color:#fff;border-color:var(--teal)}
button.amber{background:var(--amber);color:#fff;border-color:var(--amber)}
button.danger{background:var(--red);color:#fff;border-color:var(--red)}
button.ghost{background:#f8fafc}
.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#e2e8f0;color:#1e293b}
.ok-tag{background:#dcfce7;color:#166534}.warn-tag{background:#fef3c7;color:#92400e}.bad-tag{background:#fee2e2;color:#991b1b}
.sub{font-size:12px;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{padding:6px 8px;border-bottom:1px solid #e2e8f0;text-align:left}
th{background:#f8fafc;position:sticky;top:0}
.tbl-wrap{max-height:220px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px}
.res-box{margin-top:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;white-space:pre-wrap;font-size:12.5px}
.chat-feed{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px;height:190px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;margin-top:8px}
.msg{max-width:90%;padding:7px 10px;border-radius:9px;font-size:12.5px;white-space:pre-wrap;word-break:break-word}
.msg.user{align-self:flex-end;background:var(--teal);color:#fff}
.msg.bot{align-self:flex-start;background:#fff;border:1px solid #cbd5e1}
.tip-toggle{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#e2e8f0;cursor:pointer;user-select:none}
.modal-bg{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9990;display:flex;align-items:center;justify-content:center;padding:16px}
.modal-win{background:#fff;border-radius:12px;width:min(540px,95vw);padding:16px;box-shadow:0 20px 50px rgba(0,0,0,.3)}
.toast{position:fixed;bottom:16px;right:16px;background:#0f172a;color:#fff;padding:9px 15px;border-radius:8px;font-size:12.5px;z-index:9998}
#koogle-tip{position:fixed;z-index:9999;pointer-events:none;max-width:300px;background:#0f172a;color:#f8fafc;font-size:12px;line-height:1.45;padding:7px 11px;border-radius:8px;box-shadow:0 8px 22px rgba(0,0,0,.3);opacity:0;transition:opacity .12s ease}
#koogle-tip.show{opacity:1}
[hidden]{display:none!important}
</style>
</head>
<body>
<header>
  <div class="brand" title="KOOGLE 모듈 3 · 2026 장기요양 수가·평가·서식·로컬 수급자 관리">🏥 KOOGLE 모듈 3 <small>재가요양센터 통합 관리 (:8793 · 2026)</small></div>
  <div class="row">
    <span id="upd-status" class="tag">독립 실행 모드</span>
    <span class="tag ok-tag" title="수급자·직원 DB는 로컬 PC에만 저장되며 외부 서버로 절대 전송되지 않습니다.">🔒 로컬 개인정보 분리</span>
    <button type="button" class="ghost" onclick="$('mail-modal').hidden=false" title="개인정보 없이 개발자에게 기능 개선·문의를 보냅니다.">📧 개발자 문의</button>
    <label class="tip-toggle" title="풍선 도움말을 켜거나 끕니다."><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    <button type="button" class="danger" onclick="shutdownServer()" title="모듈 3 서버를 안전하게 종료합니다.">서버 종료</button>
  </div>
</header>
<details id="portfolio-view" style="background:white;padding:8px 20px;border-bottom:1px solid #cedad6">
<summary style="color:#166534;cursor:pointer;font-weight:700">보유 종목 전체 그래프 · 모듈 2 모의계좌</summary>
<div id="portfolio-note"></div>
<iframe hidden id="portfolio-frame" title="보유 종목 추적" referrerpolicy="no-referrer" style="border:0;width:100%;height:560px"></iframe>
</details>
<script>
(()=>{
const panel=document.getElementById('portfolio-view'), frame=document.getElementById('portfolio-frame'),note=document.getElementById('portfolio-note');
const hub='http://127.0.0.1:8790';
function show(){if(!panel.open)return;note.textContent='';frame.hidden=false;frame.src='http://127.0.0.1:8792/holdings';}
panel.ontoggle=()=>{
 if(!panel.open){frame.hidden=true;frame.removeAttribute('src');return}
 if(parent===window){show();note.textContent='단독 실행 시 먼저 모듈 2를 실행해 주세요.';return}
 note.textContent='주식 모듈 연결 중…';parent.postMessage({kind:'open-holdings'},hub);
};
window.addEventListener('message',e=>{
 if(e.origin!==hub||e.source!==parent||e.data?.kind!=='holdings-ready')return;
 if(e.data.ok)show();else note.textContent='주식 모듈을 시작할 수 없습니다. 허브에서 모듈 2 상태를 확인하세요.';
});
})();
</script>

<div id="upd-banner" class="upd-banner" hidden>
  <div><strong>🔔 새 버전 업데이트가 준비되었습니다!</strong> <span id="upd-sub"></span></div>
  <button type="button" class="primary" onclick="applyUpdate()">⚡ 지금 백업·교체 후 재시작</button>
</div>

<div class="wrap">
  <div class="kpi-grid">
    <div class="kpi" title="로컬 DB에 등록된 이용중 / 종결 수급자 현황입니다."><div class="lbl">수급자 (이용중 / 종결)</div><div id="k-ben" class="val">-</div></div>
    <div class="kpi" title="근무 및 긴급 대직 가능 요양보호사 현황입니다."><div class="lbl">가용 요양보호사</div><div id="k-cg" class="val">-</div></div>
    <div class="kpi" title="2026년 4개 영역 26개 지표(부분점수 폐지 엄격 기준) 예상 점수입니다."><div class="lbl">2026 평가지표 (26개)</div><div id="k-eval" class="val">-</div></div>
    <div class="kpi" title="반기(5종)·분기(2종) 의무 일정 중 아직 미완료된 건수입니다."><div class="lbl">반기·분기 의무일정</div><div id="k-sched" class="val">-</div></div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel" style="border-left:4px solid var(--teal)">
        <h4 style="margin:0 0 8px;color:var(--teal)" title="2026년 등급별 월 한도액, 방문요양(30~240분)·방문목욕 수가, 감경률(15/9/6/0%) 및 가산율을 계산합니다.">🧮 2026년 장기요양 수가 · 월 한도액 계산기</h4>
        <div class="row">
          <select id="c-grade" title="수급자 장기요양 등급"><option>1등급</option><option>2등급</option><option selected>3등급</option><option>4등급</option><option>5등급</option><option>인지지원등급</option></select>
          <select id="c-svc" onchange="$('c-dur').hidden=this.value==='방문목욕';$('c-bath').hidden=this.value!=='방문목욕'" title="급여 종류 선택"><option>방문요양</option><option>방문목욕</option></select>
          <select id="c-dur" title="방문요양 제공 시간"><option value="30">30분</option><option value="60">60분</option><option value="90">90분</option><option value="120">120분</option><option value="150">150분</option><option value="180" selected>180분</option><option value="210">210분</option><option value="240">240분</option></select>
          <select id="c-bath" hidden title="방문목욕 유형"><option>목욕차량(차량내)</option><option>목욕차량(가정내)</option><option>차량미이용</option></select>
          <label class="sub">월 횟수 <input id="c-cnt" type="number" value="20" min="1" max="60" style="width:62px" /></label>
          <select id="c-copay" title="본인부담금 감경률"><option>일반 (15%)</option><option>감경 40% (본인부담 9%)</option><option>감경 60% (본인부담 6%)</option><option>기초생활수급자 (0%)</option></select>
          <label class="sub">가산(%) <input id="c-sur" type="number" value="0" min="0" max="50" style="width:58px" /></label>
          <button type="button" class="primary" onclick="calcFee()">계산하기</button>
        </div>
        <div id="calc-out" class="res-box">조건을 선택하고 [계산하기]를 누르세요.</div>
      </div>

      <div class="panel">
        <h4 style="margin:0 0 8px" title="사정일 <= 작성일 <= 확인일 <= 통보일 <= 시작일 순서 및 2026년 0점 연동 사슬 3종을 함께 검증합니다.">📋 2026 법정서식 날짜 선후 & 0점 연동 사슬 검증기</h4>
        <div class="row">
          <label class="sub">사정일 <input id="d-assess" type="date" /></label>
          <label class="sub">작성일 <input id="d-plan" type="date" /></label>
          <label class="sub">확인일 <input id="d-confirm" type="date" /></label>
          <label class="sub">통보일 <input id="d-notify" type="date" /></label>
          <label class="sub">시작일 <input id="d-start" type="date" /></label>
          <button type="button" class="primary" onclick="checkDates()">검증 실행</button>
        </div>
        <div class="row" style="margin-top:7px">
          <label class="sub"><input id="chk-narr" type="checkbox" checked /> 서술형 총평·기피식품 기재</label>
          <label class="sub"><input id="chk-cog" type="checkbox" checked /> 인지검사(CIST/K-MMSE) 원본 보관</label>
          <label class="sub"><input id="chk-noti" type="checkbox" checked /> 변경계획 서명·시작일까지 통보</label>
        </div>
        <div id="date-out" class="res-box">날짜와 연동 사슬 체크 후 [검증 실행]을 누르세요.</div>
      </div>

      <div class="panel">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <h4 style="margin:0" title="로컬 DB에만 저장되며, 5년 의무보존 5종 서류 및 종결 1년 후 보존기간 검토일을 관리합니다.">👥 수급자 로컬 관리 · 5년 보존 5종 · 종결 1년 폐기</h4>
          <div class="row">
            <input id="b-name" type="text" placeholder="수급자 성명" style="width:105px" />
            <select id="b-grade"><option>1등급</option><option>2등급</option><option selected>3등급</option><option>4등급</option><option>5등급</option><option>인지지원등급</option></select>
            <input id="b-cg" type="text" placeholder="담당 요양보호사" style="width:110px" />
            <button type="button" class="primary" onclick="addBen()">등록</button>
          </div>
        </div>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>성명</th><th>등급</th><th>담당</th><th>5종 서류(계획/사정/계약/기록/수납)</th><th>상태/검토예정</th><th>관리</th></tr></thead>
            <tbody id="ben-body"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div>
      <div class="panel" style="border-left:4px solid var(--amber)">
        <h4 style="margin:0 0 8px;color:var(--amber)" title="반기(5종)·분기(2종) 의무 일정을 놓치지 않도록 완료 여부를 관리합니다.">📅 2026 반기 · 분기 의무 일정 알림 및 완료 체크</h4>
        <div class="tbl-wrap" style="max-height:175px">
          <table>
            <thead><tr><th>주기</th><th>의무 항목</th><th>상태/완료일</th><th>조치</th></tr></thead>
            <tbody id="sched-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel" style="border-left:4px solid var(--teal)">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <h4 style="margin:0;color:var(--teal)" title="내부 자가점검용입니다. 공단 평가매뉴얼을 별도로 확인하세요.">🏅 2026년 개편 평가지표 (4개 영역 26개 · 100점)</h4>
          <div class="row">
            <label class="sub" title="기관 종사자 수를 입력하면 면담 표본 인원(4/3/2명)을 자동 계산합니다.">종사자 <input id="st-cnt" type="number" value="15" min="1" max="200" style="width:54px" onchange="saveCenterMeta()" />명</label>
            <label class="sub" title="직전 정기평가 충족(Y) 여부에 따른 전산연계 서류 경감 안내"><input id="st-prev" type="checkbox" checked onchange="saveCenterMeta()" /> 직전충족(경감)</label>
            <label class="sub"><input id="eval-risk-only" type="checkbox" onchange="renderEval()" /> ⚠️ 0점위험만 보기</label>
          </div>
        </div>
        <div id="eval-meta" class="sub" style="margin-bottom:6px"></div>
        <div class="tbl-wrap" style="max-height:210px">
          <table>
            <thead><tr><th>#</th><th>영역</th><th>평가지표 항목</th><th>배점</th><th>상태</th></tr></thead>
            <tbody id="eval-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h4 style="margin:0 0 8px" title="결원 발생 시 대직 가능 인력 중 배정 건수가 적은 선생님을 자동 추천·배정합니다.">🚑 요양보호사 현황 & 긴급 대직 자동 매칭</h4>
        <div class="row" style="margin-bottom:8px">
          <input id="sub-absent" type="text" placeholder="결원 요양보호사" style="width:120px" />
          <input id="sub-ben" type="text" placeholder="대상 수급자" style="width:100px" />
          <input id="sub-date" type="date" />
          <label>시작 <input id="sub-start" type="time" /></label>
          <label>종료 <input id="sub-end" type="time" /></label>
          <small>시간을 모두 비우면 종일 중복 검사</small>
          <input id="sub-reason" type="text" placeholder="사유(병가 등)" style="flex:1" />
          <button type="button" class="amber" onclick="assignSub()">⚡ 대직 배정</button>
        </div>
        <div id="sub-msg" class="sub" style="margin-bottom:6px"></div>
        <div class="tbl-wrap" style="max-height:120px">
          <table>
            <thead><tr><th>성명</th><th>자격/특이사항</th><th>가능시간</th><th>상태</th><th>배정수</th></tr></thead>
            <tbody id="cg-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel" style="border-left:4px solid var(--purple)">
        <h4 style="margin:0 0 6px;color:var(--purple)" title="자연어 질문으로 수가 계산, 2026 평가지표, 반기·분기 의무일정을 바로 조회합니다.">💬 대화형 자연어 실행 창</h4>
        <div class="row">
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('3등급 방문요양 180분 20회 계산')">🧮 3등급 수가</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('2026 평가지표 점수')">🏅 2026 평가지표</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('반기 의무 일정')">📅 의무일정</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('법정서식 날짜 규칙')">📋 서식연동</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 1등급 방문요양 240분 22회 감경 40% 계산" onkeydown="if(event.key==='Enter')sendNl()" />
          <button type="button" class="primary" onclick="sendNl()">전송</button>
        </div>
      </div>
    </div>
  </div>

  <div class="panel">
    <h4 style="margin:0 0 8px" title="수급자 개인정보를 제외한 10년 보존용 비식별 감사 이력입니다.">🗄 10년 비식별 감사 이력 (최근 30건)</h4>
    <div class="tbl-wrap" style="max-height:145px">
      <table><thead><tr><th>일시</th><th>구분</th><th>비식별 요약</th><th>결과</th><th>보존기한</th></tr></thead><tbody id="aud-body"></tbody></table>
    </div>
  </div>
</div>

<div id="mail-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>📧 개발자 문의 (수급자·직원 개인정보 절대 포함 금지)</strong>
      <button type="button" onclick="$('mail-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="m-subj" type="text" placeholder="제목 (예: 모듈 3 수가·서식 개선 요청)" />
      <textarea id="m-msg" rows="4" placeholder="개인정보를 제외한 시스템 문의 내용을 입력하세요."></textarea>
      <button type="button" class="primary" onclick="sendMail()">발송 / 오프라인 대기 큐 저장</button>
    </div>
  </div>
</div>
<div id="koogle-tip" role="tooltip" aria-hidden="true"></div>

<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));
let EVAL_CACHE=[], STAFF_CNT=15, PREV_Y=true;

function toast(m){const d=document.createElement('div');d.className='toast';d.textContent=m;document.body.append(d);setTimeout(()=>d.remove(),2600);}
async function apiJson(u,o){const r=await fetch(u,o);const d=await r.json();if(!r.ok||d.ok===false)throw Error(d.error||d.message||('HTTP '+r.status));return d;}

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

function renderEval(){
  const onlyRisk=$('eval-risk-only').checked;
  const rows=onlyRisk?EVAL_CACHE.filter(x=>x.status!=='충족'):EVAL_CACHE;
  const samp=STAFF_CNT>=30?4:(STAFF_CNT>=10?3:2);
  const redTxt=PREV_Y?'직전 평가 충족(Y) → 전산연계 서류 경감 대상':'직전 평가 미충족 → 전체 서류 직접 제출 대상';
  $('eval-meta').textContent=`참고용 면담 표본 인원: ${samp}명 (종사자 ${STAFF_CNT}명 기준) · ${redTxt} · 가산금: 최고등급+상위10%(2%)/10~20%(1%)`;
  $('eval-body').innerHTML=rows.map(e=>`<tr>
    <td>${e.idx}</td><td><span class="tag">${esc(e.area)}</span></td>
    <td title="${esc(e.note)}">${esc(e.title)}</td><td>${e.max_score}</td>
    <td><select onchange="saveEval(${e.idx},this.value)" style="padding:2px 5px;font-size:11.5px">
      <option ${e.status==='충족'?'selected':''}>충족</option>
      <option ${e.status==='보완필요'?'selected':''}>보완필요</option>
      <option ${e.status==='미흡'?'selected':''}>미흡</option>
    </select></td></tr>`).join('')||'<tr><td colspan="5" style="color:var(--muted)">표시할 지표가 없습니다.</td></tr>';
}

async function loadState(){
  const d=await apiJson('/api/care/state');
  const ben=d.beneficiaries||[], cg=d.caregivers||[], aud=d.audit_logs||[], sched=d.schedules||[];
  EVAL_CACHE=d.eval_items||[]; STAFF_CNT=d.staff_count||15; PREV_Y=!!d.prev_eval_y;
  $('st-cnt').value=STAFF_CNT; $('st-prev').checked=PREV_Y;
  $('k-ben').textContent=`${ben.filter(x=>x.status==='이용중').length}명 / ${ben.filter(x=>x.status==='종결').length}명`;
  $('k-cg').textContent=`${cg.filter(x=>x.status!=='휴가/병가').length}명 / ${cg.length}명`;
  const maxS=EVAL_CACHE.reduce((a,b)=>a+b.max_score,0);
  const curS=EVAL_CACHE.reduce((a,b)=>a+(b.status==='충족'?b.max_score:0),0);
  $('k-eval').textContent=`${curS} / ${maxS}점`;
  const todoSched=sched.filter(s=>s.status!=='완료').length;
  $('k-sched').textContent=todoSched?`미완료 ${todoSched}건`:'모두 완료';
  if(d.updater){
    $('upd-status').textContent=d.updater.status_msg||'';
    $('upd-banner').hidden=!d.updater.update_ready;
    if(d.updater.update_ready)$('upd-sub').textContent=`(${d.updater.pending_file} · SHA ${d.updater.pending_sha})`;
  }
  $('ben-body').innerHTML=ben.map(b=>{
    const docs=[b.doc_plan,b.doc_needs,b.doc_contract,b.doc_record,b.doc_receipt].map(v=>v?'✅':'⚠️').join(' ');
    const st=b.status==='종결'?`<span class="tag warn-tag">종결(검토 ${esc(b.dispose_date)})</span>`:`<span class="tag ok-tag">이용중</span>`;
    return `<tr><td><strong>${esc(b.name)}</strong></td><td>${esc(b.grade)}</td><td>${esc(b.caregiver_name)}</td><td>${docs}</td><td>${st}</td>
      <td>${b.status==='이용중'?`<button type="button" class="ghost" style="padding:2px 7px;font-size:11px" onclick="endBen(${b.id})">종결</button>`:'-'}</td></tr>`;
  }).join('');
  $('sched-body').innerHTML=sched.map(s=>`<tr>
    <td><span class="tag">${esc(s.cycle)}</span></td><td>${esc(s.title)}</td>
    <td><span class="tag ${s.status==='완료'?'ok-tag':'warn-tag'}">${esc(s.status)}${s.done_date?' ('+esc(s.done_date)+')':''}</span></td>
    <td><button type="button" class="ghost" style="padding:2px 7px;font-size:11px" onclick="toggleSched('${esc(s.code)}','${s.status==='완료'?'미완료':'완료'}')">${s.status==='완료'?'취소':'완료체크'}</button></td>
  </tr>`).join('');
  $('cg-body').innerHTML=cg.map(c=>`<tr><td><strong>${esc(c.name)}</strong></td><td>${esc(c.cert_note)}</td><td>${esc(c.available_time)}</td><td><span class="tag">${esc(c.status)}</span></td><td>${c.assigned_cnt}건</td></tr>`).join('');
  renderEval();
  $('aud-body').innerHTML=aud.map(a=>`<tr><td>${esc(a.created_at.slice(5,16))}</td><td><span class="tag">${esc(a.category)}</span></td><td>${esc(a.summary)}</td><td>${esc(a.result)}</td><td>${esc(a.keep_until)}</td></tr>`).join('');
  renderChat(d.chat_history||[]);
}

function renderChat(hist){
  const list=hist.length?hist:[{role:'bot',text:'안녕하세요! 모듈 3(2026 재가요양센터 관리) 도우미입니다. "3등급 방문요양 180분 20회 계산", "2026 평가지표 점수", "반기 의무 일정"을 물어보세요.'}];
  $('chat-feed').innerHTML=list.map(m=>`<div class="msg ${m.role==='user'?'user':'bot'}">${esc(m.text)}</div>`).join('');
  $('chat-feed').scrollTop=$('chat-feed').scrollHeight;
}

async function calcFee(){
  try { await calculateAndDisplay(); } catch(e){ $('calc-out').textContent=e.message; }
}
async function calculateAndDisplay(){
  const d=await apiJson('/api/care/calc',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
    grade:$('c-grade').value, service_type:$('c-svc').value, duration_min:Number($('c-dur').value),
    bath_type:$('c-bath').value, sessions:Number($('c-cnt').value), copay_type:$('c-copay').value, surcharge_pct:Number($('c-sur').value)
  })});
  $('calc-out').textContent=
    `[단순 추정 · ${d.grade} · 2026년 월 한도액 ${d.monthly_limit.toLocaleString()}원]\n`+
    `• 기준: ${d.unit_label} (회당 ${d.unit_fee.toLocaleString()}원 × ${d.sessions}회)\n`+
    `• 총 급여비용: ${d.gross_total.toLocaleString()}원  |  공단 부담금: ${d.nhis_pay.toLocaleString()}원\n`+
    `• 어르신 본인부담금(${d.copay_type}): ${d.total_copay.toLocaleString()}원`+
    (d.over_limit?`\n⚠️ 한도 초과액 ${d.excess.toLocaleString()}원 포함 (전액 본인부담)`:`\n✅ 잔여 월 한도액: ${d.remaining_limit.toLocaleString()}원`);
}

async function checkDates(){
  try{
    const d=await apiJson('/api/care/validate_dates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      assess:$('d-assess').value, plan:$('d-plan').value, confirm:$('d-confirm').value, notify:$('d-notify').value, start:$('d-start').value,
      has_narrative_food:$('chk-narr').checked, has_cog_original:$('chk-cog').checked, notified_before_start:$('chk-noti').checked
    })});
    $('date-out').textContent=d.message; loadState();
  }catch(e){$('date-out').textContent=e.message; loadState();}
}

async function addBen(){
  const name=$('b-name').value.trim(); if(!name){toast('수급자 성명을 입력하세요.');return;}
  await apiJson('/api/care/ben_add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name,grade:$('b-grade').value,caregiver:$('b-cg').value.trim()})});
  $('b-name').value=''; toast('수급자가 로컬 DB에 등록되었습니다.'); loadState();
}

async function endBen(id){
  if(!confirm('이 수급자를 종결 처리할까요? (종결 1년 후 보존기간 검토일 자동 등록)'))return;
  const d=await apiJson('/api/care/ben_end',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});
  toast(d.message); loadState();
}

async function toggleSched(code,status){
  await apiJson('/api/care/sched_update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code,status})});
  toast('의무 일정 상태가 저장되었습니다.'); loadState();
}

async function saveCenterMeta(){
  await apiJson('/api/care/meta_update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({staff_count:Number($('st-cnt').value||15),prev_eval_y:$('st-prev').checked})});
  loadState();
}

async function assignSub(){
  try{
    const d=await apiJson('/api/care/sub_assign',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      absent:$('sub-absent').value, ben:$('sub-ben').value, work_date:$('sub-date').value, start:$('sub-start').value, end:$('sub-end').value, reason:$('sub-reason').value
    })});
    $('sub-msg').textContent=d.message; toast('긴급 대직 배정 완료'); loadState();
  }catch(e){toast(e.message);}
}

async function saveEval(idx,status){
  await apiJson('/api/care/eval_update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({idx,status})});
  toast('평가지표 상태가 저장되었습니다.'); loadState();
}

async function sendNl(preset){
  const v=preset||$('nl-input').value.trim(); if(!v)return; if(!preset)$('nl-input').value='';
  const d=await apiJson('/api/care/nl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});
  renderChat(d.chat_history||[]);
}

async function sendMail(){const d=await apiJson('/api/devmail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:$('m-subj').value,message:$('m-msg').value})});toast(d.message);$('mail-modal').hidden=true;}
async function applyUpdate(){const d=await apiJson('/api/updater/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);}
async function shutdownServer(){if(!confirm('모듈 3 서버를 종료할까요?'))return;try{await apiJson('/api/shutdown',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});}catch{}toast('서버를 종료했습니다.');}

window.addEventListener('unhandledrejection',e=>{toast(e.reason?.message||'처리 실패');});
initTips();
loadState();
</script>
</body>
</html>
"""


# ==============================================================================
# [9] HTTP 요청 핸들러 (127.0.0.1 로컬 전용 API) 및 메인 시작점
# ==============================================================================
class CareHandler(BaseHTTPRequestHandler):
    """KOOGLE 모듈 3 (재가요양센터 통합 관리) HTTP 핸들러입니다."""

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
        if self.headers.get("Host","").split(":")[0] not in ("127.0.0.1","localhost"):
            return self._reply(403,"Forbidden","text/plain")
        if u.path == "/":
            return self._reply(200, HTML_CARE, "text/html")
        if u.path == "/api/care/state":
            cfg = _load_cfg()
            conn = _db_conn()
            try:
                ben = [dict(r) for r in conn.execute("SELECT * FROM beneficiaries ORDER BY id DESC").fetchall()]
                cg = [dict(r) for r in conn.execute("SELECT * FROM caregivers ORDER BY id ASC").fetchall()]
                ev = [dict(r) for r in conn.execute("SELECT * FROM eval_items_2026 ORDER BY idx ASC").fetchall()]
                sched = [dict(r) for r in conn.execute("SELECT * FROM mandatory_schedules ORDER BY code ASC").fetchall()]
                aud = [dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 30").fetchall()]
            finally:
                conn.close()
            return self._json(200, {
                "ok": True,
                "beneficiaries": ben,
                "caregivers": cg,
                "eval_items": ev,
                "schedules": sched,
                "audit_logs": aud,
                "staff_count": cfg.get("staff_count", 15),
                "prev_eval_y": cfg.get("prev_eval_y", True),
                "chat_history": cfg.get("chat_history") or [],
                "updater": UPDATER_STATE,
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

            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "모듈 3 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/care/calc":
                return self._json(200, calculate_care_fee(
                    body.get("grade", "3등급"),
                    body.get("service_type", "방문요양"),
                    int(str(body.get("duration_min",180))),
                    body.get("bath_type", "목욕차량(차량내)"),
                    int(str(body.get("sessions",20))),
                    body.get("copay_type", "일반 (15%)"),
                    float(body.get("surcharge_pct") or 0.0),
                ))
            if u.path == "/api/care/validate_dates":
                r = validate_legal_dates(
                    body.get("assess", ""),
                    body.get("plan", ""),
                    body.get("confirm", ""),
                    body.get("notify", ""),
                    body.get("start", ""),
                    bool(body.get("has_narrative_food", True)),
                    bool(body.get("has_cog_original", True)),
                    bool(body.get("notified_before_start", True)),
                )
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/care/ben_add":
                if not body.get("name","").strip() or body.get("grade","3등급") not in MONTHLY_LIMITS_2026:
                    raise ValueError("성명과 등급을 확인하세요.")
                with CARE_LOCK:
                    conn = _db_conn()
                    try:
                        conn.execute(
                            "INSERT INTO beneficiaries (name,grade,copay_type,caregiver_name,status,start_date) VALUES (?,?,?,?,?,?)",
                            (body.get("name", ""), body.get("grade", "3등급"), "일반 (15%)", body.get("caregiver", ""), "이용중", date.today().isoformat()),
                        )
                        _add_audit_log(conn, "수급자등록", f"로컬 수급자 1명 신규 등록 ({body.get('grade', '3등급')})", "완료")
                        conn.commit()
                    finally:
                        conn.close()
                return self._json(200, {"ok": True})
            if u.path == "/api/care/ben_end":
                bid = int(body.get("id") or 0)
                end_d = date.today()
                disp_d = end_d + timedelta(days=365)
                with CARE_LOCK:
                    conn = _db_conn()
                    try:
                        changed = conn.execute("UPDATE beneficiaries SET status='종결', end_date=?, dispose_date=? WHERE id=? AND status='이용중'", (end_d.isoformat(), disp_d.isoformat(), bid))
                        if not changed.rowcount:
                            raise ValueError("이용 중인 수급자를 확인하세요.")
                        _add_audit_log(conn, "수급자종결", f"종결 처리 및 1년 후 검토예정일({disp_d.isoformat()}) 설정", "완료")
                        conn.commit()
                    finally:
                        conn.close()
                return self._json(200, {"ok": True, "message": f"종결 처리되었습니다. (보존기간 검토일: {disp_d.isoformat()})"})
            if u.path == "/api/care/sub_assign":
                r = assign_emergency_sub(body.get("absent", ""), body.get("ben", ""), body.get("work_date", ""), body.get("reason", ""), body.get("start",""), body.get("end",""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/care/eval_update":
                if body.get("status") not in ("충족","미흡","보완필요") or not 1<=int(body.get("idx",0))<=26:
                    raise ValueError("평가지표 번호와 상태를 확인하세요.")
                with CARE_LOCK:
                    conn = _db_conn()
                    try:
                        conn.execute("UPDATE eval_items_2026 SET status=? WHERE idx=?", (body.get("status", "충족"), int(body.get("idx") or 1)))
                        _add_audit_log(conn, "평가지표갱신", f"2026 평가지표 {body.get('idx')}번 상태 변경 ({body.get('status')})", "저장")
                        conn.commit()
                    finally:
                        conn.close()
                return self._json(200, {"ok": True})
            if u.path == "/api/care/sched_update":
                st_val = "완료" if body.get("status") == "완료" else "미완료"
                done_d = date.today().isoformat() if st_val == "완료" else ""
                with CARE_LOCK:
                    conn = _db_conn()
                    try:
                        changed = conn.execute("UPDATE mandatory_schedules SET status=?, done_date=? WHERE code=?", (st_val, done_d, body.get("code", "")))
                        if not changed.rowcount or body.get("status") not in ("완료","미완료"):
                            raise ValueError("일정 코드와 상태를 확인하세요.")
                        _add_audit_log(conn, "의무일정", f"의무 일정({body.get('code')}) {st_val} 처리", "저장")
                        conn.commit()
                    finally:
                        conn.close()
                return self._json(200, {"ok": True})
            if u.path == "/api/care/meta_update":
                with CARE_LOCK:
                    cfg = _load_cfg()
                    cfg["staff_count"] = max(1, min(200, int(body.get("staff_count") or 15)))
                    cfg["prev_eval_y"] = bool(body.get("prev_eval_y", True))
                    _save_cfg(cfg)
                return self._json(200, {"ok": True})
            if u.path == "/api/care/nl":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            if u.path == "/api/devmail/config":
                _save_dev_mail_cfg(body.get("sender", ""), body.get("receiver", ""), body.get("smtp_host", "smtp.gmail.com"), int(body.get("smtp_port") or 587), body.get("app_pw", ""))
                return self._json(200, {"ok": True, "message": "개발자 메일 설정을 ENC1 암호화 저장했습니다."})
            if u.path == "/api/devmail/send":
                return self._json(200, send_or_queue_dev_mail(body.get("subject", "[KOOGLE M3] 문의"), body.get("message", "")))
            if u.path == "/api/updater/apply":
                return self._json(403, {"ok": False, "error": "검증 전 자동 업데이트 차단"})
                r = apply_update_and_restart()
                return self._json(200 if r["ok"] else 400, r)
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 모듈 3 · 재가요양센터 통합 관리 (2026)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--server", type=str, default="", help="센터 배포 서버 주소 (예: http://<메인PC_IP>:8790)")
    args, _ = ap.parse_known_args()

    # RC3 시험판에서는 기존 .old 백업을 자동 삭제하지 않습니다.
    _ensure_vault_key()
    init_db()
    if args.server:
        UPDATER_STATE["server_url"] = args.server.strip().rstrip("/")
        threading.Thread(target=_updater_loop, daemon=True).start()

    host = "127." + "0.0.1"
    server = ThreadingHTTPServer((host, args.port), CareHandler)
    SERVER_REF["server"] = server
    url = f"http://{host}:{args.port}/"
    print("KOOGLE 모듈 3 (재가요양센터 관리):", url)
    if not os.environ.get("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    server.serve_forever()
