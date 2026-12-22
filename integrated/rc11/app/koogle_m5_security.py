# -*- coding: utf-8 -*-
"""
KOOGLE 모듈 5 · 보안·백신 통합 엔진 (koogle_m5_security.py, 기본 포트 8795)
================================================================================
[설계 원칙 — 가볍고 강력한 이중 방어]
  - 실시간 파일 감시와 실제 악성코드 치료는 OS 내장 백신(Windows Defender)에 위임합니다.
  - 모듈 5는 업데이트 가능한 표준 YARA 호환 룰셋(koogle_m5_rules.json) 기반의
    정밀 사전 검사, 매직 바이트·블록별 엔트로피 포렌식, URL 피싱 탐지,
    백업/스테이징 폴더 사전 스캔, 전 모듈 SHA-256 무결성 감시에 집중합니다.

[v2026.2 업그레이드 사양]
  1. 표준 YARA 호환 룰 엔진 고도화: and/or/not, filesize, at 0, fullword, #str, Hex 와일드카드(??), tags 필터
  2. ZIP/DOCX/APK(50 4B 03 04) 및 PE(MZ)/ELF 위장 문서 정밀 탐지
  3. koogle_staging / koogle_backups 복원·업데이트 전 사전 악성코드 검사
  4. [🔄 업데이트 확인] 모달 + 1.2초 생존 검증 자동 롤백 + [⏪ 백업 복구] 안전장치
  5. #koogle-tip 전체 풍선 도움말 + ON/OFF 토글 · 대화형 자연어 관제 창 · /api/shutdown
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
import py_compile
import re
import secrets
import shutil
import smtplib
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

# ==============================================================================
# [1] 기본 경로 설정 (sys.frozen 단일 실행 파일 환경에서도 고정 경로 유지)
# ==============================================================================
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

SECURITY_VERSION = "2026.2"
STATE_PATH = BASE_DIR / "koogle_m5_state.json"
RULES_PATH = BASE_DIR / "koogle_m5_rules.json"
QUARANTINE_DIR = BASE_DIR / "koogle_quarantine"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"
DEV_MAIL_CFG_PATH = BASE_DIR / "koogle_dev_mail_config.json"
DEV_MAIL_QUEUE_PATH = BASE_DIR / "koogle_dev_mail_queue.json"
STAGING_DIR = BASE_DIR / "koogle_staging"
BACKUP_DIR = BASE_DIR / "koogle_backups"

DEFAULT_PORT = 8795
ENTROPY_THRESHOLD = 7.2
SERVER_REF = {"server": None}
SEC_LOCK = threading.Lock()
UPDATER_STATE = {
    "server_url": "",
    "online": False,
    "update_ready": False,
    "pending_file": "",
    "pending_sha": "",
    "pending_ver": "",
    "last_check": "",
    "status_msg": f"독립 실행 모드 (v{SECURITY_VERSION})",
}

CORE_MODULES = [
    "koogle_main.py",
    "koogle_beta.py",
    "k19.py",
    "k3.py",
    "koogle_m4_care.py",
    "koogle_m4_music.py",
    "koogle_m5_security.py",
    "koogle_client_updater.py",
]


def _atomic_write_json(path: Path, data) -> None:
    guard.write_json(path,data)


# ==============================================================================
# [2] 공통 보안 금고 (koogle_vault.key) 및 ENC1: 인증 암호화
# ==============================================================================
def _ensure_vault_key() -> bytes:
    return guard.vault(VAULT_KEY_PATH)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    cnt = 0
    while len(out) < length:
        out.extend(hashlib.sha256(key + nonce + cnt.to_bytes(4, "big")).digest())
        cnt += 1
    return bytes(out[:length])


def vault_encrypt(plain: str) -> str:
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
        if not hmac.compare_digest(hmac.new(key, nonce + ct, hashlib.sha256).digest(), mac):
            return ""
        ks = _keystream(key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
    except Exception:
        return ""


def _load_state() -> dict:
    """보안 스캔 이력, URL 검사 이력, 격리함, 무결성 기준선, 대화 이력, 허브 주소를 불러옵니다."""
    base = {
        "scan_logs": [],
        "url_logs": [],
        "quarantine": [],
        "baseline": {},
        "chat_history": [],
        "server_url": "",
    }
    if STATE_PATH.exists():
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                for k in ("scan_logs", "url_logs", "quarantine", "chat_history"):
                    base[k] = list(raw.get(k) or [])
                if isinstance(raw.get("baseline"), dict):
                    base["baseline"] = raw["baseline"]
                base["server_url"] = str(raw.get("server_url") or "")
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return base


def _save_state(st: dict) -> None:
    _atomic_write_json(STATE_PATH, st)


def _append_chat(role: str, text: str) -> list[dict]:
    with SEC_LOCK:
        st = _load_state()
        hist = list(st.get("chat_history") or [])
        hist.append({"role": role, "text": text, "time": time.strftime("%H:%M:%S")})
        st["chat_history"] = hist[-40:]
        _save_state(st)
        return st["chat_history"]


# ==============================================================================
# [3] 표준 YARA 호환 룰셋(koogle_m5_rules.json) · 조건식 파서 · 바이트 포렌식
# ==============================================================================
DEFAULT_YARA_RULES = {
    "version": "2026.2",
    "updated_at": "2026-12-22",
    "rules": [
        {
            "id": "YARA_PY_EVAL_OBFUSCATION",
            "name": "Python_Eval_Base64_Obfuscation",
            "tags": ["obfuscation", "python"],
            "meta": {
                "severity": "HIGH",
                "description": "Python eval/exec + base64/zlib 난독화 실행 체인 탐지",
                "author": "KOOGLE Security",
                "date": "2026-12",
                "version": "1.1",
            },
            "strings": [
                {"id": "$e1", "type": "regex", "pattern": r"\b(?:eval|exec)\s*\(", "nocase": False},
                {"id": "$b1", "type": "text", "pattern": "b64decode", "nocase": False, "fullword": True},
                {"id": "$z1", "type": "text", "pattern": "zlib.decompress", "nocase": False},
            ],
            "condition": "$e1 and ($b1 or $z1)",
        },
        {
            "id": "YARA_PS_DOWNLOAD_CRADLE",
            "name": "PowerShell_Hidden_Download_Cradle",
            "tags": ["downloader", "powershell"],
            "meta": {
                "severity": "CRITICAL",
                "description": "PowerShell 숨김 창 + 원격 다운로드/인코딩 실행 패턴 탐지",
                "author": "KOOGLE Security",
                "date": "2026-12",
                "version": "1.1",
            },
            "strings": [
                {"id": "$ps1", "type": "text", "pattern": "powershell", "nocase": True, "fullword": True},
                {"id": "$enc", "type": "regex", "pattern": r"-(?:enc|encodedcommand|w\s+hidden|windowstyle\s+hidden)", "nocase": True},
                {"id": "$dl", "type": "regex", "pattern": r"(?:DownloadString|Invoke-WebRequest|iwr\s+http|FromBase64String)", "nocase": True},
            ],
            "condition": "$ps1 and ($enc or $dl)",
        },
        {
            "id": "YARA_WEBSHELL_PHP_JSP",
            "name": "Generic_WebShell_Backdoor",
            "tags": ["webshell", "backdoor"],
            "meta": {
                "severity": "CRITICAL",
                "description": "PHP/JSP/ASP 웹쉘 원격 명령 실행 패턴 탐지",
                "author": "KOOGLE Security",
                "date": "2026-12",
                "version": "1.0",
            },
            "strings": [
                {"id": "$php", "type": "regex", "pattern": r"<\?php.*?(?:system|shell_exec|passthru|eval)\s*\(\s*\$_(?:GET|POST|REQUEST)", "nocase": True},
                {"id": "$jsp", "type": "regex", "pattern": r"Runtime\.getRuntime\(\)\.exec\(", "nocase": False},
            ],
            "condition": "any of them",
        },
        {
            "id": "YARA_PE_HEADER_BYTES",
            "name": "Windows_PE_Executable_Header",
            "tags": ["pe", "executable"],
            "meta": {
                "severity": "INFO",
                "description": "Windows PE 실행 파일(MZ) 헤더 식별 (오프셋 0 검사)",
                "author": "KOOGLE Security",
                "date": "2026-12",
                "version": "1.1",
            },
            "strings": [
                {"id": "$mz", "type": "hex", "pattern": "4D 5A"},
                {"id": "$pe", "type": "hex", "pattern": "50 45 00 00"},
            ],
            "condition": "$mz at 0 and $pe",
        },
        {
            "id": "YARA_ZIP_ARCHIVE_HEADER",
            "name": "ZIP_Based_Container_Header",
            "tags": ["archive", "filetype"],
            "meta": {
                "severity": "INFO",
                "description": "ZIP/DOCX/XLSX/APK 컨테이너(PK 03 04) 헤더 식별",
                "author": "KOOGLE Security",
                "date": "2026-12",
                "version": "1.0",
            },
            "strings": [
                {"id": "$pk", "type": "hex", "pattern": "50 4B 03 04"},
            ],
            "condition": "$pk at 0",
        },
        {
            "id": "YARA_BATCH_OBFUSCATION",
            "name": "Windows_Batch_Env_Obfuscation",
            "tags": ["obfuscation", "batch"],
            "meta": {
                "severity": "HIGH",
                "description": "Windows 배치 파일(%...:~...% / ^) 난독화 구문 탐지",
                "author": "KOOGLE Security",
                "date": "2026-12",
                "version": "1.0",
            },
            "strings": [
                {"id": "$bat", "type": "regex", "pattern": r"%[A-Za-z0-9_]+:~\d+,\d+%", "nocase": True},
                {"id": "$car", "type": "regex", "pattern": r"(?:\^[A-Za-z]){4,}", "nocase": False},
            ],
            "condition": "any of them",
        },
    ],
}

BUILTIN_EXTRA_YARA_RULES = [
    {
        "id": "YARA_PS_ENCODED_DOWNLOADER",
        "name": "PowerShell_Encoded_Downloader",
        "tags": ["downloader", "powershell"],
        "meta": {
            "severity": "CRITICAL",
            "description": "PowerShell IEX/DownloadString/EncodedCommand 원격 드로퍼 탐지",
            "author": "KOOGLE ThreatIntel",
            "date": "2026-12",
            "version": "1.1",
        },
        "strings": [
            {"id": "$iex", "type": "regex", "pattern": r"(?:IEX|Invoke-Expression)\s*\(", "nocase": True},
            {"id": "$wc", "type": "regex", "pattern": r"Net\.WebClient|DownloadString|DownloadFile", "nocase": True},
            {"id": "$b64", "type": "regex", "pattern": r"-[eE](?:nc|ncodedCommand)?\s+[A-Za-z0-9+/=]{24,}", "nocase": False},
        ],
        "condition": "any of them",
    },
    {
        "id": "YARA_DOC_AUTOEXEC_MACRO",
        "name": "Suspicious_Document_AutoExec",
        "tags": ["macro", "document"],
        "meta": {
            "severity": "HIGH",
            "description": "문서 매크로(AutoOpen/Document_Open) + 외부 쉘 실행 패턴 탐지",
            "author": "KOOGLE ThreatIntel",
            "date": "2026-12",
            "version": "1.1",
        },
        "strings": [
            {"id": "$a1", "type": "regex", "pattern": r"\b(?:AutoOpen|Auto_Open|Document_Open|Workbook_Open)\b", "nocase": True},
            {"id": "$sh", "type": "regex", "pattern": r"\b(?:WScript\.Shell|Shell\.Application|CreateObject)\b", "nocase": True},
        ],
        "condition": "$a1 and $sh",
    },
    {
        "id": "YARA_RANSOM_SHADOWCOPY_DEL",
        "name": "Ransomware_ShadowCopy_Delete",
        "tags": ["ransomware"],
        "meta": {
            "severity": "CRITICAL",
            "description": "랜섬웨어 볼륨 섀도우 복사본 삭제(vssadmin/wmic/bcdedit) 명령 탐지",
            "author": "KOOGLE ThreatIntel",
            "date": "2026-12",
            "version": "1.1",
        },
        "strings": [
            {"id": "$vss", "type": "regex", "pattern": r"vssadmin(?:\.exe)?\s+delete\s+shadows", "nocase": True},
            {"id": "$wmic", "type": "regex", "pattern": r"wmic\s+shadowcopy\s+delete", "nocase": True},
            {"id": "$bcd", "type": "regex", "pattern": r"bcdedit\s+/set\s+\{default\}\s+recoveryenabled\s+no", "nocase": True},
        ],
        "condition": "any of them",
    },
    {
        "id": "YARA_RANSOM_PLAY_INDICATORS",
        "name": "Ransomware_Encryption_Note_Traits",
        "tags": ["ransomware"],
        "meta": {
            "severity": "CRITICAL",
            "description": "랜섬웨어 암호화 마커(.PLAY/.locked) 및 복구 방해 행위 탐지",
            "author": "KOOGLE ThreatIntel",
            "date": "2026-12",
            "version": "1.0",
        },
        "strings": [
            {"id": "$ext1", "type": "text", "pattern": ".PLAY", "nocase": False, "fullword": True},
            {"id": "$note1", "type": "regex", "pattern": r"(?:All your files have been encrypted|decrypt_instructions|ReadMe_Decrypt)", "nocase": True},
            {"id": "$enc1", "type": "text", "pattern": "encrypt:", "nocase": True},
        ],
        "condition": "($ext1 and $enc1) or $note1",
    },
]

SECRET_PATTERNS = [
    ("Google_API_Key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("AWS_Access_Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub_Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{24,}")),
    ("OpenAI_Style_Key", re.compile(r"sk-[A-Za-z0-9]{24,}")),
]

DOUBLE_EXT_RE = re.compile(
    r"\.(?:pdf|doc|docx|xls|xlsx|hwp|hwpx|txt|jpg|jpeg|png|zip)\.(?:exe|bat|cmd|ps1|vbs|js|scr|msi|com|pif)$",
    re.IGNORECASE,
)


def load_rules() -> dict:
    """koogle_m5_rules.json에서 YARA 호환 룰셋을 불러오거나 기본 룰셋을 생성합니다."""
    if not RULES_PATH.exists():
        _atomic_write_json(RULES_PATH, DEFAULT_YARA_RULES)
        return json.loads(json.dumps(DEFAULT_YARA_RULES))
    try:
        data = json.loads(RULES_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("rules"), list):
            return data
    except Exception:
        pass
    return json.loads(json.dumps(DEFAULT_YARA_RULES))


def save_custom_rule(rule_obj: dict) -> dict:
    """사용자 정의 YARA 호환 룰을 koogle_m5_rules.json에 추가/갱신합니다."""
    rid = (rule_obj.get("id") or f"YARA_CUSTOM_{int(time.time())}").strip()
    name = re.sub(r"[^A-Za-z0-9_]", "_", (rule_obj.get("name") or rid).strip()) or rid
    sev = (rule_obj.get("severity") or "HIGH").strip().upper()
    pat = (rule_obj.get("pattern") or "").strip()
    ptype = (rule_obj.get("type") or "text").strip().lower()
    desc = (rule_obj.get("description") or "사용자 정의 탐지 규칙").strip()
    cond = (rule_obj.get("condition") or "any of them").strip()
    fullword = bool(rule_obj.get("fullword", False))
    tags_raw = str(rule_obj.get("tags") or "custom").strip()
    tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
    if "custom" not in tags:
        tags.append("custom")
    if not pat:
        return {"ok": False, "error": "탐지할 문자열 또는 정규식/Hex 패턴을 입력하세요."}
    data = load_rules()
    new_rule = {
        "id": rid,
        "name": name,
        "tags": tags,
        "meta": {
            "severity": sev,
            "description": desc,
            "author": "User Custom",
            "date": time.strftime("%Y-%m-%d"),
            "version": "1.0",
        },
        "strings": [{"id": "$c1", "type": ptype, "pattern": pat, "nocase": True, "fullword": fullword}],
        "condition": cond,
    }
    rules = [r for r in data["rules"] if r.get("id") != rid]
    rules.append(new_rule)
    data["rules"] = rules
    data["updated_at"] = time.strftime("%Y-%m-%d")
    _atomic_write_json(RULES_PATH, data)
    return {"ok": True, "message": f"YARA 호환 룰 '{name}'이 저장되었습니다.", "total_rules": len(rules)}


def update_yara_rules(source_url: str = "") -> dict:
    """외부 URL·로컬 JSON·배포 서버 또는 내장 최신 시그니처에서 룰셋을 병합 업데이트합니다(사용자 룰 보존)."""
    cur_data = load_rules()
    cur_rules = cur_data.get("rules") or []
    custom_rules = [r for r in cur_rules if "custom" in (r.get("tags") or [])]
    merged: dict[str, dict] = {
        r.get("id"): r for r in cur_rules if r.get("id") and "custom" not in (r.get("tags") or [])
    }
    src_desc = "내장 최신 보안 시그니처 팩"
    incoming_rules = list(BUILTIN_EXTRA_YARA_RULES)
    new_ver = cur_data.get("version") or SECURITY_VERSION

    src = (source_url or "").strip()
    if not src and UPDATER_STATE.get("server_url"):
        src = f"{UPDATER_STATE['server_url']}/api/release/file?name=koogle_m5_rules.json"

    if src:
        try:
            if src.startswith(("http://", "https://")):
                req = urllib.request.Request(src, headers={"User-Agent": f"KOOGLE-M5/{SECURITY_VERSION}"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    ext_data = json.loads(resp.read().decode("utf-8"))
                src_desc = f"원격 룰셋({src[:55]})"
            else:
                p = Path(src).expanduser()
                if not p.exists():
                    return {"ok": False, "error": f"룰셋 파일을 찾을 수 없습니다: {p}"}
                ext_data = json.loads(p.read_text(encoding="utf-8"))
                src_desc = f"로컬 룰셋({p.name})"
            if isinstance(ext_data, dict) and isinstance(ext_data.get("rules"), list):
                incoming_rules.extend(ext_data["rules"])
                new_ver = str(ext_data.get("version") or new_ver)
        except Exception as e:
            if source_url.strip():
                return {"ok": False, "error": f"룰셋 다운로드/파싱 실패: {e}"}

    added, updated = 0, 0
    for r in incoming_rules:
        rid = r.get("id")
        if not rid or not isinstance(r.get("strings"), list):
            continue
        if rid in merged:
            if merged[rid] != r:
                merged[rid] = r
                updated += 1
        else:
            merged[rid] = r
            added += 1

    final_rules = list(merged.values()) + custom_rules
    out_data = {
        "version": new_ver,
        "updated_at": time.strftime("%Y-%m-%d"),
        "rules": final_rules,
    }
    _atomic_write_json(RULES_PATH, out_data)
    return {
        "ok": True,
        "added": added,
        "updated": updated,
        "custom_kept": len(custom_rules),
        "total_rules": len(final_rules),
        "source": src_desc,
        "message": (
            f"🔄 {src_desc} 병합 완료 — 신규 {added}개 · 갱신 {updated}개 "
            f"(사용자 커스텀 룰 {len(custom_rules)}개 보존 · 총 {len(final_rules)}개 활성)"
        ),
    }

def shannon_entropy(raw: bytes) -> float:
    """바이트 데이터의 샤논 엔트로피(0.0 ~ 8.0)를 계산합니다."""
    if not raw:
        return 0.0
    freq = [0] * 256
    for b in raw:
        freq[b] += 1
    n = len(raw)
    ent = 0.0
    for c in freq:
        if c:
            p = c / n
            ent -= p * math.log2(p)
    return round(ent, 3)


def analyze_entropy_map(raw: bytes, block_size: int = 4096) -> dict:
    """전체 및 4KB 블록별 엔트로피 맵(>= 7.2 고엔트로피 구간)을 분석합니다."""
    overall = shannon_entropy(raw)
    if not raw:
        return {"overall": 0.0, "max_block": 0.0, "high_blocks": 0, "total_blocks": 0}
    blocks = [shannon_entropy(raw[i : i + block_size]) for i in range(0, len(raw), block_size)]
    high_cnt = sum(1 for e in blocks if e >= ENTROPY_THRESHOLD)
    return {
        "overall": overall,
        "max_block": max(blocks) if blocks else 0.0,
        "high_blocks": high_cnt,
        "total_blocks": len(blocks),
    }


def _hex_pattern_to_regex(pat: str) -> bytes | None:
    """YARA Hex 패턴('4D 5A ?? 00')을 바이트 정규식으로 컴파일할 패턴을 만듭니다."""
    tokens = re.findall(r"[0-9A-Fa-f?]{2}", pat or "")
    if not tokens:
        return None
    parts = []
    for tok in tokens:
        if tok == "??":
            parts.append(b".")
        elif "?" in tok:
            # 반바이트(nibble) 와일드카드 처리
            hi, lo = tok[0], tok[1]
            cands = []
            for b in range(256):
                hx = f"{b:02X}"
                if (hi == "?" or hx[0] == hi.upper()) and (lo == "?" or hx[1] == lo.upper()):
                    cands.append(re.escape(bytes([b])))
            parts.append(b"(?:" + b"|".join(cands) + b")" if cands else b"(?!)")
        else:
            parts.append(re.escape(bytes([int(tok, 16)])))
    return b"".join(parts)


def _match_yara_string(s: dict, raw: bytes, text_utf8: str, text_u16: str) -> list[int]:
    """단일 YARA 문자열 정의를 검사해 매칭된 오프셋(인덱스) 리스트를 반환합니다."""
    stype = (s.get("type") or "text").lower()
    pat = s.get("pattern") or ""
    if not pat:
        return []
    nocase = bool(s.get("nocase", False))
    fullword = bool(s.get("fullword", False))
    offsets: list[int] = []
    try:
        if stype == "hex":
            rx_b = _hex_pattern_to_regex(pat)
            if rx_b:
                for m in re.finditer(rx_b, raw, re.DOTALL):
                    offsets.append(m.start())
                    if len(offsets) >= 50:
                        break
        elif stype == "regex":
            flags = re.IGNORECASE if nocase else 0
            rx = re.compile(pat, flags)
            for m in rx.finditer(text_utf8):
                offsets.append(m.start())
                if len(offsets) >= 50:
                    break
            if not offsets and text_u16:
                for m in rx.finditer(text_u16):
                    offsets.append(m.start() * 2)
                    if len(offsets) >= 50:
                        break
        else:
            flags = re.IGNORECASE if nocase else 0
            esc_p = re.escape(pat)
            if fullword:
                esc_p = rf"(?<![A-Za-z0-9_]){esc_p}(?![A-Za-z0-9_])"
            rx = re.compile(esc_p, flags)
            for m in rx.finditer(text_utf8):
                offsets.append(m.start())
                if len(offsets) >= 50:
                    break
            if not offsets and text_u16:
                for m in rx.finditer(text_u16):
                    offsets.append(m.start() * 2)
                    if len(offsets) >= 50:
                        break
    except Exception:
        return []
    return offsets


def _parse_size_literal(num_s: str, unit_s: str) -> int:
    val = int(num_s)
    u = (unit_s or "").upper()
    if u == "KB":
        return val * 1024
    if u == "MB":
        return val * 1024 * 1024
    return val


def _eval_yara_condition(cond_str: str, str_offsets: dict[str, list[int]], filesize: int) -> bool:
    """YARA 조건식(and/or/not, 괄호, filesize, at 0, #id, N of ($p*), any/all of them)을 안전 평가합니다."""
    if not str_offsets:
        return False
    expr = (cond_str or "any of them").strip()
    all_ids = list(str_offsets.keys())
    hit_cnt = sum(1 for v in str_offsets.values() if v)

    # 1) N of ($prefix*) / any of ($prefix*) / all of ($prefix*) 치환
    def _rep_group(m: re.Match) -> str:
        quant = m.group(1).lower()
        pref = m.group(2).rstrip("*")
        grp = [sid for sid in all_ids if sid.startswith(pref)]
        ghit = sum(1 for sid in grp if str_offsets.get(sid))
        if quant == "any":
            res = ghit >= 1
        elif quant == "all":
            res = bool(grp) and ghit == len(grp)
        else:
            res = ghit >= int(quant)
        return "True" if res else "False"

    expr = re.sub(r"\b(any|all|\d+)\s+of\s+\(\s*(\$[A-Za-z0-9_]+\*?)\s*\)", _rep_group, expr, flags=re.IGNORECASE)

    # 2) any of them / all of them / N of them 치환
    expr = re.sub(r"\bany\s+of\s+them\b", "True" if hit_cnt >= 1 else "False", expr, flags=re.IGNORECASE)
    expr = re.sub(r"\ball\s+of\s+them\b", "True" if hit_cnt == len(all_ids) else "False", expr, flags=re.IGNORECASE)
    expr = re.sub(
        r"\b(\d+)\s+of\s+them\b",
        lambda m: "True" if hit_cnt >= int(m.group(1)) else "False",
        expr,
        flags=re.IGNORECASE,
    )

    # 3) $id at <offset> 치환
    def _rep_at(m: re.Match) -> str:
        sid = m.group(1)
        pos = int(m.group(2), 0)
        return "True" if pos in (str_offsets.get(sid) or []) else "False"

    expr = re.sub(r"(\$[A-Za-z0-9_]+)\s+at\s+(0x[0-9A-Fa-f]+|\d+)", _rep_at, expr, flags=re.IGNORECASE)

    # 4) #id (매칭 횟수) 및 $id (존재 여부) 치환
    expr = re.sub(r"#([A-Za-z0-9_]+)", lambda m: str(len(str_offsets.get("$" + m.group(1)) or [])), expr)
    expr = re.sub(r"\$([A-Za-z0-9_]+)", lambda m: "True" if (str_offsets.get("$" + m.group(1))) else "False", expr)

    # 5) filesize 및 단위(KB/MB) 치환
    expr = re.sub(r"\b(\d+)\s*(KB|MB)\b", lambda m: str(_parse_size_literal(m.group(1), m.group(2))), expr, flags=re.IGNORECASE)
    expr = re.sub(r"\bfilesize\b", str(filesize), expr, flags=re.IGNORECASE)

    # 6) 안전 토큰 검증 후 제한 평가 (임의 코드 실행 원천 차단)
    safe_check = re.sub(r"\b(?:True|False|and|or|not)\b|[()<>!=+\-*/\s\d]+", "", expr)
    if safe_check:
        return hit_cnt >= 1
    try:
        return bool(eval(expr, {"__builtins__": {}}, {}))
    except Exception:
        return hit_cnt >= 1


def _eval_yara_rule(rule: dict, raw: bytes, text_utf8: str, text_u16: str) -> bool:
    """단일 YARA 호환 룰의 문자열과 고도화 조건식을 평가합니다."""
    strings = rule.get("strings") or []
    str_offsets: dict[str, list[int]] = {}
    for idx, s in enumerate(strings):
        sid = s.get("id") or f"$s{idx}"
        str_offsets[sid] = _match_yara_string(s, raw, text_utf8, text_u16)
    return _eval_yara_condition(rule.get("condition") or "any of them", str_offsets, len(raw))


def scan_file(path: Path, rules_data: dict | None = None, tag_filter: str = "") -> dict:
    """단일 파일을 정적 포렌식 검사하여 위험도(SAFE/WARN/DANGER)와 탐지 사유를 반환합니다."""
    rules_data = rules_data or load_rules()
    if not path.exists() or not path.is_file():
        return {"ok": False, "error": f"파일을 찾을 수 없습니다: {path}"}

    raw = path.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    ext = path.suffix.lower()
    text_utf8 = raw.decode("utf-8", errors="ignore")
    text_u16 = raw.decode("utf-16-le", errors="ignore") if b"\x00" in raw[:512] else ""

    findings = []
    score = 0

    # 1) 이중 확장자 검사
    if DOUBLE_EXT_RE.search(path.name):
        findings.append({"type": "이중확장자", "severity": "CRITICAL", "detail": f"문서 위장 이중 확장자 탐지 ({path.name})"})
        score += 70

    # 2) 파일 헤더 매직 바이트 위장 탐지 (PE/ELF/ZIP)
    doc_exts = {".pdf", ".txt", ".md", ".jpg", ".jpeg", ".png", ".gif", ".doc", ".docx", ".xls", ".xlsx", ".hwp"}
    plain_text_exts = {".txt", ".md", ".csv", ".py", ".js", ".json", ".pdf", ".jpg", ".jpeg", ".png"}
    is_pe = raw.startswith(b"MZ")
    is_elf = raw.startswith(b"\x7fELF")
    is_zip = raw.startswith(b"PK\x03\x04")
    if ext in doc_exts and (is_pe or is_elf):
        kind = "Windows PE(MZ)" if is_pe else "Linux ELF"
        findings.append({"type": "위장문서", "severity": "CRITICAL", "detail": f"{ext} 확장자 내부에 {kind} 실행 파일 헤더 발견"})
        score += 85
    elif ext in plain_text_exts and is_zip and ext not in {".docx", ".xlsx", ".pptx", ".hwpx"}:
        findings.append({"type": "위장아카이브", "severity": "HIGH", "detail": f"{ext} 파일 내부에 ZIP/APK 컨테이너(PK 03 04) 헤더가 위장되어 있음"})
        score += 55

    # 3) 블록별 샤논 엔트로피(>= 7.2) 검사 (본래 고엔트로피 압축/미디어 포맷 제외)
    ent_info = analyze_entropy_map(raw)
    compressed_exts = {".zip", ".7z", ".gz", ".png", ".jpg", ".jpeg", ".mp3", ".mp4", ".wav", ".woff2", ".docx", ".xlsx"}
    if ext not in compressed_exts and (ent_info["overall"] >= ENTROPY_THRESHOLD or ent_info["high_blocks"] >= 2):
        findings.append({
            "type": "고엔트로피",
            "severity": "HIGH",
            "detail": f"엔트로피 {ent_info['overall']} (최대블록 {ent_info['max_block']}, >=7.2 구간 {ent_info['high_blocks']}개) — 패커/난독화/암호화 의심",
        })
        score += 45

    # 4) 표준 YARA 호환 룰셋 매칭 (태그 필터 지원)
    tf = (tag_filter or "").strip().lower()
    for rule in rules_data.get("rules", []):
        rtags = [str(t).lower() for t in (rule.get("tags") or [])]
        if tf and tf != "all" and tf not in rtags:
            continue
        if _eval_yara_rule(rule, raw, text_utf8, text_u16):
            sev = (rule.get("meta") or {}).get("severity", "HIGH")
            if sev == "INFO" and ext in (".exe", ".dll", ".sys", ".zip", ".docx", ".xlsx", ".apk"):
                continue
            findings.append({
                "type": f"YARA:{rule.get('name', rule.get('id'))}",
                "severity": sev,
                "detail": (rule.get("meta") or {}).get("description") or rule.get("name"),
            })
            score += 65 if sev == "CRITICAL" else (45 if sev == "HIGH" else 20)

    # 5) 평문 API 키 / 시크릿 유출 검사 (자체 소스 정의 패턴은 제외)
    if path.name != "koogle_m5_security.py":
        for kname, pat in SECRET_PATTERNS:
            if pat.search(text_utf8):
                findings.append({"type": "시크릿유출", "severity": "HIGH", "detail": f"평문 {kname} 노출 의심 (ENC1 암호화 권장)"})
                score += 40

    verdict = "DANGER" if score >= 65 else ("WARN" if score >= 25 else "SAFE")
    return {
        "ok": True,
        "path": str(path),
        "name": path.name,
        "size": len(raw),
        "sha256": sha256,
        "entropy": ent_info,
        "score": min(100, score),
        "verdict": verdict,
        "findings": findings,
    }


def scan_target(target_str: str = "", tag_filter: str = "") -> dict:
    """지정 파일 또는 폴더(기본값: BASE_DIR)를 일괄 스캔하고 이력을 기록합니다."""
    target = Path(target_str).expanduser() if (target_str or "").strip() else BASE_DIR
    if not target.exists():
        return {"ok": False, "error": f"검사 대상을 찾을 수 없습니다: {target}"}

    rules_data = load_rules()
    files = [target] if target.is_file() else [
        p for p in sorted(target.iterdir())
        if p.is_file() and p.suffix.lower() not in {".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".qtn"}
    ]
    results = []
    for p in files[:120]:
        r = scan_file(p, rules_data, tag_filter=tag_filter)
        if r.get("ok"):
            results.append(r)

    danger_cnt = sum(1 for x in results if x["verdict"] == "DANGER")
    warn_cnt = sum(1 for x in results if x["verdict"] == "WARN")
    summary = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "target": str(target),
        "tag_filter": tag_filter or "전체",
        "total": len(results),
        "danger": danger_cnt,
        "warn": warn_cnt,
        "safe": len(results) - danger_cnt - warn_cnt,
    }
    with SEC_LOCK:
        st = _load_state()
        st["scan_logs"] = ([summary] + st.get("scan_logs", []))[:30]
        _save_state(st)
    return {"ok": True, "summary": summary, "results": results}


def scan_staging_and_backups() -> dict:
    """복원/업데이트 전 koogle_staging 및 koogle_backups 폴더의 파일을 YARA 룰로 사전 검사합니다."""
    rules_data = load_rules()
    checked = []
    threats = []
    for folder_lbl, folder in [("staging", STAGING_DIR), ("backups", BACKUP_DIR)]:
        if not folder.exists():
            continue
        for p in sorted(folder.iterdir()):
            if not p.is_file():
                continue
            r = scan_file(p, rules_data)
            if r.get("ok"):
                r["folder"] = folder_lbl
                checked.append(r)
                if r["verdict"] in ("DANGER", "WARN"):
                    threats.append(r)
    return {
        "ok": True,
        "total": len(checked),
        "threats": len(threats),
        "clean": len(threats) == 0,
        "results": checked,
        "message": (
            f"🚨 스테이징/백업 사전 검사에서 위험/주의 {len(threats)}건 발견! (총 {len(checked)}개)"
            if threats
            else f"✅ 스테이징/백업 사전 검사 완료 — 총 {len(checked)}개 파일 모두 깨끗함"
        ),
    }


# ==============================================================================
# [4] 안전 격리함 (.qtn) — 실행 차단 격리 · 복원 · 영구 삭제
# ==============================================================================
def quarantine_file(file_path_str: str, reason: str = "보안 검사 위험 탐지") -> dict:
    src = Path(file_path_str).expanduser()
    if not src.exists() or not src.is_file():
        return {"ok": False, "error": f"격리할 파일을 찾을 수 없습니다: {src}"}
    if src.name == Path(__file__).name:
        return {"ok": False, "error": "실행 중인 보안 엔진 자체는 격리할 수 없습니다."}

    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    qid = f"Q{int(time.time())}_{secrets.token_hex(3)}"
    q_path = QUARANTINE_DIR / f"{qid}_{src.name}.qtn"
    shutil.move(str(src), str(q_path))
    item = {
        "qid": qid,
        "orig_path": str(src),
        "orig_name": src.name,
        "q_path": str(q_path),
        "reason": reason,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with SEC_LOCK:
        st = _load_state()
        st["quarantine"] = [item] + st.get("quarantine", [])
        _save_state(st)
    return {"ok": True, "item": item, "message": f"🛡 '{src.name}' 파일이 안전 격리함(.qtn)으로 이동되었습니다."}


def restore_quarantine(qid: str) -> dict:
    with SEC_LOCK:
        st = _load_state()
        q_list = st.get("quarantine", [])
        target = next((x for x in q_list if x["qid"] == qid), None)
        if not target:
            return {"ok": False, "error": "격리 항목을 찾을 수 없습니다."}
        q_path = Path(target["q_path"])
        orig_path = Path(target["orig_path"])
        if q_path.exists():
            orig_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(q_path), str(orig_path))
        st["quarantine"] = [x for x in q_list if x["qid"] != qid]
        _save_state(st)
    return {"ok": True, "message": f"♻️ '{target['orig_name']}' 파일이 원래 위치로 복원되었습니다."}


def delete_quarantine(qid: str) -> dict:
    with SEC_LOCK:
        st = _load_state()
        q_list = st.get("quarantine", [])
        target = next((x for x in q_list if x["qid"] == qid), None)
        if not target:
            return {"ok": False, "error": "격리 항목을 찾을 수 없습니다."}
        q_path = Path(target["q_path"])
        if q_path.exists():
            q_path.unlink()
        st["quarantine"] = [x for x in q_list if x["qid"] != qid]
        _save_state(st)
    return {"ok": True, "message": f"🗑 '{target['orig_name']}' 격리 파일을 영구 삭제했습니다."}

# ==============================================================================
# [5] URL 피싱·타이포스쿼팅 검사 · 전 모듈 SHA-256 무결성 · OS 백신 위임
# ==============================================================================
KNOWN_BRANDS = [
    "google.com", "naver.com", "kakao.com", "daum.net", "nhis.or.kr",
    "longtermcare.or.kr", "gov.kr", "hometax.go.kr", "github.com",
    "microsoft.com", "apple.com", "kis.co.kr",
]
SUSPICIOUS_TLDS = {".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".click", ".zip", ".mov"}


def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        cur = [i + 1]
        for j, cb in enumerate(b):
            cur.append(min(prev[j + 1] + 1, cur[j] + 1, prev[j] + (0 if ca == cb else 1)))
        prev = cur
    return prev[-1]


def check_url(url_str: str) -> dict:
    """URL 피싱 위험(IP 접속, @ 트릭, Punycode, 위험 TLD, 브랜드 유사도)을 점수화합니다."""
    raw = (url_str or "").strip()
    if not raw:
        return {"ok": False, "error": "검사할 URL을 입력하세요."}
    if not raw.startswith(("http://", "https://")):
        raw = "http://" + raw
    u = urlsplit(raw)
    host = (u.hostname or "").lower()
    reasons = []
    score = 0

    if u.scheme == "http":
        reasons.append("비암호화 HTTP 연결 사용 (+15)")
        score += 15
    if "@" in (u.netloc or ""):
        reasons.append("URL 인증구문(@) 위장 트릭 포함 (+45)")
        score += 45
    if re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", host):
        reasons.append("도메인 대신 IP 주소 직접 접속 (+40)")
        score += 40
    if "xn--" in host:
        reasons.append("Punycode(xn--) 다국어 호모그래프 의심 (+35)")
        score += 35
    for tld in SUSPICIOUS_TLDS:
        if host.endswith(tld):
            reasons.append(f"고위험/남용 빈번 TLD({tld}) 사용 (+25)")
            score += 25
            break
    if len(host) > 45 or host.count(".") >= 4:
        reasons.append("과도한 서브도메인/긴 호스트명 (+20)")
        score += 20

    base_host = ".".join(host.split(".")[-2:]) if host.count(".") >= 1 else host
    for brand in KNOWN_BRANDS:
        if base_host == brand:
            break
        d = _levenshtein(base_host, brand)
        if 1 <= d <= 2:
            reasons.append(f"유명 도메인 '{brand}'와 유사한 타이포스쿼팅 의심 (거리 {d}, +50)")
            score += 50
            break

    if any(k in raw.lower() for k in ("login", "verify", "update-password", "secure-bank", "urgent")):
        reasons.append("로그인/인증 유도 피싱 키워드 포함 (+15)")
        score += 15

    verdict = "DANGER" if score >= 50 else ("WARN" if score >= 25 else "SAFE")
    if not reasons:
        reasons.append("특이 피싱 징후가 발견되지 않았습니다.")

    res = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "url": raw,
        "host": host,
        "score": min(100, score),
        "verdict": verdict,
        "reasons": reasons,
    }
    with SEC_LOCK:
        st = _load_state()
        st["url_logs"] = ([res] + st.get("url_logs", []))[:30]
        _save_state(st)
    return {"ok": True, "result": res}


def check_integrity(update_baseline: bool = False) -> dict:
    """쿠글 전 모듈 및 보안 금고 파일의 SHA-256 해시를 기준선과 대조합니다."""
    with SEC_LOCK:
        st = _load_state()
        baseline = dict(st.get("baseline") or {})
        items = []
        tampered = 0
        for fname in CORE_MODULES + ["koogle_vault.key", "koogle_m5_rules.json"]:
            p = BASE_DIR / fname
            if not p.exists():
                items.append({"file": fname, "status": "미설치", "sha256": "-", "baseline": baseline.get(fname, "-")[:12]})
                continue
            sha = hashlib.sha256(p.read_bytes()).hexdigest()
            prev = baseline.get(fname)
            if update_baseline:
                baseline[fname] = sha
                status = "기준등록"
            elif not prev:
                status = "미등록(신규)"
            elif prev == sha:
                status = "정상"
            else:
                status = "🚨 변경됨"
                tampered += 1
            items.append({"file": fname, "status": status, "sha256": sha[:12], "baseline": (prev or sha)[:12]})

        if update_baseline:
            st["baseline"] = baseline
            _save_state(st)

    return {"ok": True, "tampered": tampered, "items": items}


def get_os_av_status() -> dict:
    """OS 내장 백신(Windows Defender 등)의 실시간 감시 상태를 조회합니다."""
    if sys.platform != "win32":
        return {
            "ok": True,
            "os": sys.platform,
            "realtime_on": None,
            "engine": "OS 백신 위임 (Windows 환경에서 Defender 연동)",
            "detail": f"현재 환경({sys.platform})에서는 정적 YARA/엔트로피 검사가 동작하며, Windows PC에서는 Defender 실시간 감시가 자동 연동됩니다.",
        }
    try:
        ps = (
            "Get-MpComputerStatus | Select-Object RealTimeProtectionEnabled,"
            "AntivirusSignatureVersion,AntispywareEnabled | ConvertTo-Json"
        )
        cp = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
        )
        info = json.loads(cp.stdout.strip() or "{}")
        rt = bool(info.get("RealTimeProtectionEnabled"))
        ver = str(info.get("AntivirusSignatureVersion") or "-")
        return {
            "ok": True,
            "os": "win32",
            "realtime_on": rt,
            "engine": "Windows Defender",
            "sig_version": ver,
            "detail": f"Windows Defender 실시간 감시: {'활성(ON)' if rt else '비활성(OFF)'} · 시그니처 {ver}",
        }
    except Exception as e:
        return {
            "ok": True,
            "os": "win32",
            "realtime_on": None,
            "engine": "Windows Defender",
            "detail": f"Defender 상태 조회 권한 대기 ({e})",
        }


def delegate_os_av_scan(target_str: str = "") -> dict:
    """의심 파일 또는 폴더의 정밀 검사 및 치료를 OS 내장 백신(Windows Defender)에 위임합니다."""
    target = Path(target_str).expanduser() if (target_str or "").strip() else BASE_DIR
    if not target.exists():
        return {"ok": False, "error": f"OS 백신에 전달할 경로가 없습니다: {target}"}

    if sys.platform != "win32":
        return {
            "ok": True,
            "delegated": False,
            "message": f"ℹ️ 현재 OS({sys.platform})에는 Windows Defender가 없어, 모듈 5의 YARA·격리함 기능을 우선 사용해 주세요.",
        }

    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe",
        Path(r"C:\ProgramData\Microsoft\Windows Defender\Platform"),
    ]
    exe_path = None
    if candidates[0].exists():
        exe_path = candidates[0]
    elif candidates[1].exists():
        vers = sorted(candidates[1].glob("*/MpCmdRun.exe"), reverse=True)
        if vers:
            exe_path = vers[0]

    if not exe_path:
        return {"ok": False, "error": "Windows Defender 실행 파일(MpCmdRun.exe)을 찾을 수 없습니다."}

    try:
        cp = subprocess.run(
            [str(exe_path), "-Scan", "-ScanType", "3", "-File", str(target)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        out = (cp.stdout or cp.stderr or "").strip()
        if cp.returncode == 0:
            msg = f"🛡 Windows Defender 정밀 검사 완료 — '{target.name}' 위협 없음 (OS 치료/감시 정상)"
        elif cp.returncode == 2:
            msg = f"🚨 Windows Defender가 '{target.name}'에서 위협을 탐지하여 OS 치료/격리를 수행했습니다!\n{out[:250]}"
        else:
            msg = f"ℹ️ Windows Defender 검사 종료 (코드 {cp.returncode}): {out[:200]}"
        return {"ok": True, "delegated": True, "returncode": cp.returncode, "message": msg}
    except Exception as e:
        return {"ok": False, "error": f"OS 백신 위임 실행 실패: {e}"}


# ==============================================================================
# [6] 대화형 자연어 보안 관제 창
# ==============================================================================
def run_nl_command(cmd: str) -> dict:
    """대화형 자연어 실행 창 입력을 해석해 스캔·스테이징/백업검사·룰업데이트·OS백신·URL·무결성을 실행합니다."""
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "error": "명령이나 검사할 URL·경로를 입력해 주세요.", "reply": "명령이나 검사할 URL·경로를 입력해 주세요."}
    _append_chat("user", raw)

    try:
        if any(k in raw for k in ("대화지우기", "대화 지우기", "채팅초기화")):
            with SEC_LOCK:
                st = _load_state()
                st["chat_history"] = []
                _save_state(st)
            return {"ok": True, "reply": "대화 이력을 초기화했습니다.", "chat_history": []}

        m_url = re.search(r"https?://\S+", raw)
        if m_url or ("url" in raw.lower() and "." in raw):
            target_url = m_url.group(0) if m_url else raw.split()[-1]
            r = check_url(target_url)
            res = r["result"]
            reply = (
                f"🌐 URL 피싱·유사도 검사 결과: [{res['verdict']}] (위험점수 {res['score']}/100)\n"
                f"- 대상: {res['url']}\n"
                + "\n".join(f"• {x}" for x in res["reasons"])
            )
        elif "스테이징" in raw or "백업" in raw:
            r = scan_staging_and_backups()
            reply = r["message"]
        elif "업데이트" in raw and ("룰" in raw or "시그니처" in raw or "yara" in raw.lower() or "바이러스" in raw):
            r = update_yara_rules("")
            reply = r.get("message") or r.get("error", "")
        elif "os" in raw.lower() or "실시간" in raw or "치료" in raw or "defender" in raw.lower():
            if "치료" in raw or "위임" in raw:
                r = delegate_os_av_scan(str(BASE_DIR))
                reply = r.get("message") or r.get("error", "")
            else:
                av = get_os_av_status()
                reply = (
                    f"🩺 OS 내장 백신 상태: {av['detail']}\n"
                    "• 실시간 감시와 악성코드 치료는 OS 백신이 담당하며, 모듈 5는 YARA 사전 검사·URL·무결성 감시에 집중합니다."
                )
        elif "무결성" in raw or "변조" in raw or "해시" in raw:
            upd = "갱신" in raw or "등록" in raw or "기준" in raw
            r = check_integrity(update_baseline=upd)
            lines = [f"• {it['file']}: {it['status']} ({it['sha256']})" for it in r["items"]]
            reply = f"🔏 전 모듈 SHA-256 무결성 감시 결과 (변조 의심 {r['tampered']}건):\n" + "\n".join(lines)
        elif "격리" in raw:
            st = _load_state()
            q = st.get("quarantine", [])
            if not q:
                reply = "🛡 현재 안전 격리함(koogle_quarantine)에 보관된 파일이 없습니다."
            else:
                reply = f"🛡 격리함 보관 파일 {len(q)}건:\n" + "\n".join(
                    f"• [{x['qid']}] {x['orig_name']} — {x['reason']}" for x in q[:10]
                )
        elif "룰" in raw or "yara" in raw.lower():
            rdata = load_rules()
            reply = f"📜 현재 YARA 호환 룰셋({RULES_PATH.name})에는 {len(rdata['rules'])}개 규칙이 활성화되어 있습니다:\n" + "\n".join(
                f"• [{r['meta'].get('severity','HIGH')}] {r['name']} ({','.join(r.get('tags') or [])}): {r['meta'].get('description','')}"
                for r in rdata["rules"]
            )
        elif "검사" in raw or "스캔" in raw or "백신" in raw:
            r = scan_target(str(BASE_DIR))
            s = r["summary"]
            dangers = [x for x in r["results"] if x["verdict"] in ("DANGER", "WARN")]
            detail = "\n".join(f"• [{x['verdict']}] {x['name']} ({x['findings'][0]['detail']})" for x in dangers[:8]) if dangers else "• 탐지된 위험/주의 파일이 없습니다."
            reply = (
                f"🛡 현재 쿠글 폴더({s['target']}) 정밀 검사 완료:\n"
                f"- 총 {s['total']}개 파일 · 위험 {s['danger']}건 · 주의 {s['warn']}건 · 안전 {s['safe']}건\n"
                f"{detail}"
            )
        else:
            reply = (
                f"💬 모듈 5(보안·백신 통합 엔진 v{SECURITY_VERSION}) 대화형 도우미입니다:\n"
                "• \"현재 폴더 검사\" — YARA 룰·매직 바이트·엔트로피(>=7.2)·API키 유출 스캔\n"
                "• \"스테이징 백업 검사\" — 업데이트/백업 폴더 사전 악성코드 검사\n"
                "• \"룰 업데이트\" — 최신 시그니처 병합 업데이트 (사용자 룰 보존)\n"
                "• \"OS 실시간 감시 상태\" / \"OS 치료 위임\" — OS 백신 상태 확인 및 치료 위임\n"
                "• \"무결성 점검\" / \"URL 검사 https://...\""
            )
    except Exception as e:
        reply = f"⚠️ 보안 명령 처리 중 오류가 발생했습니다: {e}"

    hist = _append_chat("bot", reply)
    return {"ok": True, "reply": reply, "chat_history": hist}


# ==============================================================================
# [7] 개발자 메일 알림 & --server 연동 notify_click 자동 업데이트 · 1.2초 롤백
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
    cfg = _load_dev_mail_cfg()
    payload = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "subject": subject.strip() or "[KOOGLE M5] 문의",
        "body": f"[모듈] KOOGLE 모듈 5 (보안·백신 통합 엔진 · v{SECURITY_VERSION})\n[OS] {sys.platform}\n\n{message.strip()}",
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
    return {"ok": True, "queued": True, "message": "📨 대기 큐에 저장했습니다."}


def _cleanup_old_binaries() -> None:
    for p in BASE_DIR.glob("*.old*"):
        try:
            p.unlink()
        except Exception:
            pass


def check_update_once(server_url: str = "") -> dict:
    """중앙 허브 매니페스트를 1회 조회해 SHA-256 · 문법 · YARA 사전 검사 후 스테이징합니다."""
    srv = (server_url or UPDATER_STATE.get("server_url") or "").strip().rstrip("/")
    if srv:
        UPDATER_STATE["server_url"] = srv
        with SEC_LOCK:
            st = _load_state()
            if st.get("server_url") != srv:
                st["server_url"] = srv
                _save_state(st)
    if not srv:
        UPDATER_STATE["online"] = False
        UPDATER_STATE["status_msg"] = f"독립 실행 모드 (v{SECURITY_VERSION})"
        return {"ok": False, "error": "중앙 허브 주소(예: http://localhost:8790)를 입력하세요."}

    target_name = Path(sys.executable).name if getattr(sys, "frozen", False) else Path(__file__).name
    UPDATER_STATE["last_check"] = time.strftime("%H:%M:%S")
    try:
        req = urllib.request.Request(f"{srv}/api/release/manifest", headers={"User-Agent": f"KOOGLE-M5/{SECURITY_VERSION}"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        UPDATER_STATE["online"] = True
        UPDATER_STATE["status_msg"] = f"중앙 허브 연결됨 (v{SECURITY_VERSION})"
        files = data.get("files") or {}
        info = files.get(target_name)
        cur_path = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
        cur_sha = hashlib.sha256(cur_path.read_bytes()).hexdigest() if cur_path.exists() else ""
        if info and info.get("sha256") and info["sha256"] != cur_sha:
            STAGING_DIR.mkdir(parents=True, exist_ok=True)
            stg = STAGING_DIR / target_name
            with urllib.request.urlopen(f"{srv}/api/release/file?name={quote(target_name)}", timeout=10) as fr:
                raw = fr.read()
            if hashlib.sha256(raw).hexdigest() != info["sha256"]:
                return {"ok": False, "error": "다운로드된 파일의 SHA-256 해시 검증에 실패했습니다."}
            stg.write_bytes(raw)
            if stg.suffix == ".py":
                py_compile.compile(str(stg), doraise=True)
            # 모듈 5 자체 사전 악성코드 검사
            pre = scan_file(stg)
            if pre.get("verdict") == "DANGER":
                stg.unlink(missing_ok=True)
                return {"ok": False, "error": "스테이징 파일에서 위험 패턴이 탐지되어 차단되었습니다."}
            UPDATER_STATE["update_ready"] = True
            UPDATER_STATE["pending_file"] = target_name
            UPDATER_STATE["pending_sha"] = info["sha256"][:12]
            UPDATER_STATE["pending_ver"] = str(info.get("version") or "신규")
            UPDATER_STATE["status_msg"] = "업데이트 대기 중"
            return {"ok": True, "update_ready": True, "message": f"🔔 새 버전({UPDATER_STATE['pending_ver']}) 스테이징 완료! 상단 배너에서 교체하세요."}
        UPDATER_STATE["update_ready"] = False
        return {"ok": True, "update_ready": False, "message": f"✅ 현재 최신 상태입니다. (v{SECURITY_VERSION})"}
    except Exception as e:
        UPDATER_STATE["online"] = False
        UPDATER_STATE["status_msg"] = "오프라인 로컬 업무 중"
        return {"ok": False, "error": f"배포 서버에 연결할 수 없습니다: {e}"}


def _updater_loop() -> None:
    while UPDATER_STATE.get("server_url"):
        try:
            check_update_once()
        except Exception as exc:
            guard.report(exc, "update")
            time.sleep(25)
        time.sleep(5)


def apply_update_and_restart() -> dict:
    """직전 정상 백업(_latest_good) 보호 + 교체 후 1.2초 생존 검증 실패 시 자동 롤백합니다."""
    if not UPDATER_STATE.get("update_ready"):
        return {"ok": False, "error": "대기 중인 업데이트가 없습니다."}
    fname = UPDATER_STATE["pending_file"]
    stg = STAGING_DIR / fname
    cur = Path(sys.executable) if getattr(sys, "frozen", False) else BASE_DIR / fname
    if not stg.exists():
        return {"ok": False, "error": "스테이징 파일이 없습니다."}
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cur, BACKUP_DIR / f"{cur.stem}_{time.strftime('%Y%m%d_%H%M%S')}{cur.suffix}")
    shutil.copy2(cur, BACKUP_DIR / f"{cur.stem}_latest_good{cur.suffix}")
    old_path = cur.with_name(cur.name + ".old")
    if old_path.exists():
        old_path.unlink()
    try:
        os.replace(cur, old_path)
        shutil.copy2(stg, cur)
        cmd = [sys.executable, str(cur), *sys.argv[1:]] if cur.suffix == ".py" else [str(cur), *sys.argv[1:]]
        proc = subprocess.Popen(cmd)
        time.sleep(1.2)
        if proc.poll() is not None and proc.returncode != 0:
            raise RuntimeError(f"새 버전 프로세스가 즉시 종료되었습니다 (코드 {proc.returncode})")
    except Exception as e:
        if old_path.exists():
            os.replace(old_path, cur)
        return {"ok": False, "error": f"업데이트 실패로 직전 정상 버전으로 자동 롤백되었습니다: {e}"}

    if SERVER_REF["server"]:
        threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
    return {"ok": True, "message": "⚡ 백업·교체 완료! 새 버전으로 재시작합니다."}


def rollback_latest_backup() -> dict:
    """직전 정상 백업본(_latest_good)을 YARA 사전 검사 후 수동 복구합니다."""
    cur = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
    lg = BACKUP_DIR / f"{cur.stem}_latest_good{cur.suffix}"
    if not lg.exists():
        cands = sorted(BACKUP_DIR.glob(f"{cur.stem}_*{cur.suffix}"), reverse=True) if BACKUP_DIR.exists() else []
        if not cands:
            return {"ok": False, "error": "복구할 수 있는 직전 백업본이 없습니다."}
        lg = cands[0]
    pre = scan_file(lg)
    if pre.get("verdict") == "DANGER":
        return {"ok": False, "error": f"백업 파일({lg.name})에서 위험 패턴이 감지되어 복구를 중단했습니다."}
    shutil.copy2(lg, cur)
    return {"ok": True, "message": f"⏪ 백업({lg.name})으로 복구 완료! 재실행 시 반영됩니다."}


# ==============================================================================
# [8] 웹 대시보드 UI (HTML / CSS / JS · #koogle-tip 전체 풍선 도움말 포함)
# ==============================================================================
HTML_SEC = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE 모듈 5 · 보안·백신 통합 엔진 (v""" + SECURITY_VERSION + r""")</title>
<style>
:root{--navy:#0f172a;--red:#b91c1c;--amber:#b45309;--green:#15803d;--blue:#1d4ed8;--bg:#f1f5f9;--card:#fff;--line:#cbd5e1;--ink:#0f172a;--muted:#64748b}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink);font-size:13.5px;line-height:1.45}
header{background:var(--navy);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{font-size:18px;font-weight:900}.brand small{font-size:12px;opacity:.8;margin-left:6px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrap{max-width:1420px;margin:0 auto;padding:14px 16px 36px}
.upd-banner{background:#fef3c7;border-bottom:2px solid #f59e0b;padding:8px 18px;display:flex;justify-content:space-between;align-items:center}
.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:12px}
@media(max-width:960px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 13px}
.kpi .lbl{font-size:11.5px;color:var(--muted)}.kpi .val{font-size:18px;font-weight:800;margin-top:3px}
.grid-2{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:1050px){.grid-2{grid-template-columns:1fr}}
.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin-bottom:14px}
input,select,textarea,button{font:inherit;padding:6px 10px;border:1px solid #cbd5e1;border-radius:7px}
button{cursor:pointer;font-weight:600;background:#fff;color:var(--ink)}
button.primary{background:var(--blue);color:#fff;border-color:var(--blue)}
button.green{background:var(--green);color:#fff;border-color:var(--green)}
button.danger{background:var(--red);color:#fff;border-color:var(--red)}
button.ghost{background:#f8fafc}
.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#e2e8f0;color:#1e293b}
.v-SAFE{background:#dcfce7;color:#166534}.v-WARN{background:#fef3c7;color:#92400e}.v-DANGER{background:#fee2e2;color:#991b1b}
.sub{font-size:12px;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{padding:7px 8px;border-bottom:1px solid #e2e8f0;text-align:left}
th{background:#f8fafc;position:sticky;top:0}
.tbl-wrap{max-height:250px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px}
.res-box{margin-top:8px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px 11px;white-space:pre-wrap;font-size:12.5px}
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
</style>
</head>
<body>
<header>
  <div class="brand" title="KOOGLE 모듈 5 · YARA 룰·바이트 포렌식·피싱URL·무결성 감시 · OS 백신 위임 엔진">🛡 KOOGLE 모듈 5 <small>보안·백신 통합 엔진 (:8795 · v""" + SECURITY_VERSION + r""")</small></div>
  <div class="row">
    <span id="upd-status" class="tag">독립 실행 모드</span>
    <button type="button" class="ghost" onclick="$('rules-upd-modal').hidden=false" title="외부 JSON·배포 서버·내장 시그니처 팩에서 바이러스 탐지 룰셋을 병합 업데이트합니다(커스텀 룰 보존).">🔄 탐지 룰 업데이트</button>
    <button type="button" class="ghost" onclick="$('rule-modal').hidden=false" title="koogle_m5_rules.json에 새 YARA 호환 탐지 규칙을 추가합니다.">📜 YARA 룰 추가</button>
    <button type="button" class="ghost" onclick="delegateOsScan()" title="실시간 감시 및 실제 악성코드 치료를 OS 내장 백신(Windows Defender)에 위임합니다.">🩺 OS 치료 위임</button>
    <button type="button" class="ghost" onclick="$('upd-modal').hidden=false" title="중앙 허브(koogle_main)의 새 버전이 있는지 확인하고 스테이징합니다.">🔄 업데이트 확인</button>
    <button type="button" class="ghost" onclick="rollbackBackup()" title="업데이트 문제 시 직전 정상 백업본으로 안전 복구합니다.">⏪ 백업 복구</button>
    <button type="button" class="ghost" onclick="$('mail-modal').hidden=false" title="개발자에게 보안 룰 보완·수정 요청을 보냅니다.">📧 개발자 문의</button>
    <label class="tip-toggle" title="풍선 도움말을 켜거나 끕니다."><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    <button type="button" class="danger" onclick="shutdownServer()" title="모듈 5 서버를 안전하게 종료합니다.">서버 종료</button>
  </div>
</header>

<div id="upd-banner" class="upd-banner" hidden>
  <div><strong>🔔 새 버전 업데이트가 준비되었습니다!</strong> <span id="upd-sub"></span></div>
  <button type="button" class="green" onclick="applyUpdate()">⚡ 지금 백업·교체 후 재시작</button>
</div>

<div class="wrap">
  <div class="kpi-grid">
    <div class="kpi" title="활성 YARA 호환 탐지 규칙 수 (업데이트 시 사용자 룰 보존)"><div class="lbl">YARA 호환 룰셋</div><div id="k-rules" class="val">-</div></div>
    <div class="kpi" title="최근 파일 정적 포렌식 검사 결과 요약"><div class="lbl">최근 정적 스캔</div><div id="k-scan" class="val">-</div></div>
    <div class="kpi" title="실행 차단(.qtn)으로 안전 격리된 파일 수"><div class="lbl">안전 격리함</div><div id="k-quar" class="val">-</div></div>
    <div class="kpi" title="쿠글 전 모듈 SHA-256 변조 감시 및 OS 백신 실시간 감시 상태"><div class="lbl">무결성 · OS 실시간 감시</div><div id="k-int" class="val">-</div><div id="k-os" class="sub" style="margin-top:2px">OS 백신 확인 중...</div></div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel" style="border-left:4px solid var(--red)">
        <h4 style="margin:0 0 8px;color:var(--red)" title="YARA 조건식(and/or/not, filesize, at 0, fullword)·매직 바이트 위장(PE/ELF/ZIP)·엔트로피(>=7.2)·API키 유출을 정밀 검사합니다.">🔍 정적 악성코드 & 바이트 포렌식 검사</h4>
        <div class="row" style="margin-bottom:8px">
          <input id="scan-path" type="text" style="flex:1;min-width:190px" placeholder="검사할 폴더 또는 파일 경로 (비우면 현재 쿠글 폴더 전체)" title="검사할 파일 또는 디렉터리 경로를 입력하세요." />
          <select id="scan-tag" title="특정 YARA 태그에 해당하는 규칙만 골라 검사할 수 있습니다.">
            <option value="">전체 룰셋</option>
            <option value="ransomware">랜섬웨어(ransomware)</option>
            <option value="webshell">웹쉘(webshell)</option>
            <option value="obfuscation">난독화(obfuscation)</option>
            <option value="downloader">드로퍼(downloader)</option>
            <option value="macro">문서매크로(macro)</option>
            <option value="custom">커스텀(custom)</option>
          </select>
          <button type="button" class="primary" onclick="runScan()" title="지정한 대상의 정적 악성코드·위장문서·고엔트로피를 검사합니다.">🛡 정밀 검사</button>
          <button type="button" class="ghost" onclick="scanStagingBackups()" title="업데이트/복원 전 koogle_staging과 koogle_backups 폴더의 안전 여부를 사전 검사합니다.">📦 스테이징·백업 검사</button>
        </div>
        <div id="scan-summary" class="sub" style="margin-bottom:6px">[🛡 정밀 검사]를 누르면 현재 쿠글 폴더를 즉시 점검합니다.</div>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>파일명</th><th>판정</th><th>엔트로피</th><th>탐지 내용</th><th>조치</th></tr></thead>
            <tbody id="scan-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel" style="border-left:4px solid var(--amber)">
        <h4 style="margin:0 0 8px;color:var(--amber)" title="유사 도메인 타이포스쿼팅·Punycode(xn--)·@ 트릭·피싱 키워드를 검사합니다.">🌐 URL 피싱 · 타이포스쿼팅 정밀 검사</h4>
        <div class="row">
          <input id="url-in" type="text" style="flex:1" placeholder="예: https://example.com 또는 의심 URL 입력" onkeydown="if(event.key==='Enter')runUrlCheck()" title="의심스러운 URL을 입력하세요." />
          <button type="button" class="primary" onclick="runUrlCheck()" title="도메인 유사도와 피싱 위험도를 즉시 계산합니다.">URL 검사</button>
        </div>
        <div id="url-out" class="res-box">URL을 입력하고 [URL 검사]를 누르세요. (모듈 1 [🛡 모듈5] 버튼과 자동 연동)</div>
      </div>
    </div>

    <div>
      <div class="panel" style="border-left:4px solid var(--green)">
        <div class="row" style="justify-content:space-between;margin-bottom:8px">
          <h4 style="margin:0;color:var(--green)" title="쿠글 핵심 모듈 파일의 SHA-256 해시를 비교해 변조 여부를 감시합니다.">🔏 전 모듈 SHA-256 무결성 감시</h4>
          <div class="row">
            <button type="button" class="ghost" style="padding:4px 9px;font-size:12px" onclick="runIntegrity(false)">🔍 변조 점검</button>
            <button type="button" class="green" style="padding:4px 9px;font-size:12px" onclick="runIntegrity(true)" title="현재 파일들의 SHA-256 해시를 정상 기준선으로 등록합니다.">📌 현재 기준선 등록</button>
          </div>
        </div>
        <div class="tbl-wrap" style="max-height:175px">
          <table>
            <thead><tr><th>모듈 파일</th><th>상태</th><th>현재 SHA-256</th></tr></thead>
            <tbody id="int-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h4 style="margin:0 0 8px" title="위험 파일은 실행을 막기 위해 .qtn 확장자로 격리됩니다. 오탐 시 복원하거나 영구 삭제할 수 있습니다.">🗄 안전 격리함 (koogle_quarantine · .qtn)</h4>
        <div class="tbl-wrap" style="max-height:140px">
          <table>
            <thead><tr><th>원본 파일</th><th>격리 사유</th><th>관리</th></tr></thead>
            <tbody id="quar-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel" style="border-left:4px solid #430099">
        <div class="row" style="justify-content:space-between;margin-bottom:6px">
          <h4 style="margin:0;color:#430099" title="자연어로 폴더 검사, 스테이징/백업 검사, 룰 업데이트, OS 백신 상태 확인, 무결성 감시를 실행합니다.">💬 대화형 자연어 보안 관제 창</h4>
          <button type="button" class="ghost" style="padding:2px 8px;font-size:11px" onclick="sendNl('대화지우기')">지우기</button>
        </div>
        <div class="row">
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('현재 폴더 검사')">🔍 폴더 검사</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('스테이징 백업 검사')">📦 백업검사</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('룰 업데이트')">🔄 룰 업데이트</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('OS 실시간 감시 상태')">🩺 OS 감시</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('무결성 점검')">🔏 무결성</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 현재 폴더 검사 / 스테이징 백업 검사 / 룰 업데이트 / OS 치료 위임" onkeydown="if(event.key==='Enter')sendNl()" />
          <button type="button" class="primary" onclick="sendNl()">전송</button>
        </div>
      </div>
    </div>
  </div>
</div>

<div id="rule-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>📜 YARA 호환 탐지 규칙 추가 (koogle_m5_rules.json)</strong>
      <button type="button" onclick="$('rule-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="r-name" type="text" placeholder="규칙 이름 (영문/숫자/언더스코어, 예: Custom_Rule_01)" />
      <div class="row">
        <select id="r-type"><option value="text">텍스트 문자열</option><option value="regex">정규식(Regex)</option><option value="hex">Hex 바이트(4D 5A ?? 00)</option></select>
        <select id="r-sev"><option value="CRITICAL">CRITICAL</option><option value="HIGH" selected>HIGH</option><option value="MEDIUM">MEDIUM</option></select>
        <label class="sub"><input id="r-fw" type="checkbox" /> fullword(단어경계)</label>
      </div>
      <input id="r-pat" type="text" placeholder="탐지 패턴 입력" />
      <input id="r-tags" type="text" placeholder="태그 (쉼표 구분, 예: ransomware,custom)" value="custom" />
      <input id="r-cond" type="text" placeholder="조건식 (기본: any of them · 예: $c1 and filesize < 1MB)" value="any of them" />
      <input id="r-desc" type="text" placeholder="설명 (예: 의심 원격 실행 구문)" />
      <button type="button" class="primary" onclick="addRule()">규칙 저장</button>
    </div>
  </div>
</div>

<div id="rules-upd-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>🔄 바이러스 탐지 룰셋 업데이트 (사용자 커스텀 룰 보존)</strong>
      <button type="button" onclick="$('rules-upd-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="ru-url" type="text" placeholder="외부 룰 JSON URL 또는 로컬 경로 (비우면 내장 최신 팩/서버 적용)" />
      <div id="ru-msg" class="sub">업데이트 시 직접 추가하신 커스텀 룰(custom 태그)은 덮어쓰지 않고 보존됩니다.</div>
      <button type="button" class="primary" onclick="updateRules()">룰셋 병합 업데이트 실행</button>
    </div>
  </div>
</div>

<div id="upd-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>🔄 중앙 허브 업데이트 확인 (v""" + SECURITY_VERSION + r""")</strong>
      <button type="button" onclick="$('upd-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="u-srv" type="text" placeholder="중앙 허브 주소 (예: http://localhost:8790)" />
      <div id="u-msg" class="sub">허브 주소를 입력하고 [지금 확인]을 누르면 해시·문법·YARA 사전 검사 후 스테이징합니다.</div>
      <button type="button" class="primary" onclick="checkUpdateManual()">지금 확인 및 스테이징</button>
    </div>
  </div>
</div>

<div id="mail-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>📧 개발자 문의 (개인정보 배제)</strong>
      <button type="button" onclick="$('mail-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="m-subj" type="text" placeholder="제목 (예: 모듈 5 신규 탐지 룰 추가 요청)" />
      <textarea id="m-msg" rows="4" placeholder="수정·보완 요청 내용을 입력하세요."></textarea>
      <button type="button" class="primary" onclick="sendMail()">발송 / 대기 큐 저장</button>
    </div>
  </div>
</div>
<div id="koogle-tip" role="tooltip" aria-hidden="true"></div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function toast(m){const d=document.createElement('div');d.className='toast';d.textContent=m;document.body.append(d);setTimeout(()=>d.remove(),2600);}
async function apiJson(u,o){
  const r=await fetch(u,o), t=await r.text();
  let d={}; try{d=JSON.parse(t||'{}');}catch{throw Error('서버 응답 오류 (HTTP '+r.status+')');}
  if(!r.ok||d.ok===false)throw Error(d.error||d.message||('HTTP '+r.status));
  return d;
}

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
    const r=el.getBoundingClientRect(), th=tip.offsetHeight||44;
    tip.style.left=Math.max(8,Math.min(window.innerWidth-310,r.left))+'px';
    tip.style.top=(r.top>th+12?r.top-th-8:r.bottom+8)+'px';
  });
  document.addEventListener('mouseout',e=>{if(cur&&(!e.relatedTarget||!cur.contains(e.relatedTarget)))hide();});
}

async function loadState(){
  const d=await apiJson('/api/sec/state');
  $('k-rules').textContent=d.rule_count+'개 규칙';
  $('k-quar').textContent=(d.quarantine||[]).length+'건';
  const sl=d.scan_logs||[];
  $('k-scan').textContent=sl.length?`위험 ${sl[0].danger} · 주의 ${sl[0].warn} (${sl[0].total}건)`:'대기 중';
  if(d.os_av)$('k-os').textContent=d.os_av.detail||'OS 백신 연동 대기';
  if(d.updater){
    if(d.updater.server_url)$('u-srv').value=d.updater.server_url;
    $('upd-status').textContent=d.updater.status_msg||'독립 실행';
    $('upd-banner').hidden=!d.updater.update_ready;
    if(d.updater.update_ready)$('upd-sub').textContent=`(${d.updater.pending_file} · SHA ${d.updater.pending_sha})`;
  }
  $('quar-body').innerHTML=(d.quarantine||[]).length?d.quarantine.map(q=>`<tr>
    <td><strong>${esc(q.orig_name)}</strong></td><td class="sub">${esc(q.reason)}</td>
    <td><button type="button" class="ghost" style="padding:2px 6px;font-size:11px" onclick="restoreQ('${esc(q.qid)}')">복원</button>
        <button type="button" class="danger" style="padding:2px 6px;font-size:11px" onclick="deleteQ('${esc(q.qid)}')">삭제</button></td>
  </tr>`).join(''):'<tr><td colspan="3" style="color:var(--muted)">격리된 파일이 없습니다.</td></tr>';
  renderChat(d.chat_history||[]);
}

async function runScan(){
  try{
    const d=await apiJson('/api/sec/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      target:$('scan-path').value.trim(), tag_filter:$('scan-tag').value
    })});
    const s=d.summary;
    $('scan-summary').textContent=`대상: ${s.target} (필터: ${s.tag_filter}) · 총 ${s.total}개 · 위험 ${s.danger} · 주의 ${s.warn} · 안전 ${s.safe}`;
    renderScanRows(d.results||[]);
    loadState();
  }catch(e){toast(e.message);}
}

async function scanStagingBackups(){
  try{
    const d=await apiJson('/api/sec/scan_staging',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
    $('scan-summary').textContent=d.message;
    renderScanRows(d.results||[]);
    toast(d.message);
  }catch(e){toast(e.message);}
}

function renderScanRows(rows){
  $('scan-body').innerHTML=rows.map(r=>{
    const det=(r.findings||[]).map(f=>`[${f.severity}] ${f.detail}`).join(' / ')||'이상 없음';
    const act=r.verdict!=='SAFE'
      ? `<button type="button" class="danger" style="padding:2px 6px;font-size:11px" onclick="quarFile('${esc(r.path)}','${esc(det.slice(0,50))}')">격리</button> `
        +`<button type="button" class="ghost" style="padding:2px 6px;font-size:11px" onclick="delegateOsScan('${esc(r.path)}')">OS치료</button>`
      : '-';
    const nameLbl=r.folder?`[${r.folder}] ${r.name}`:r.name;
    return `<tr><td><strong>${esc(nameLbl)}</strong></td><td><span class="tag v-${r.verdict}">${r.verdict}</span></td><td>${r.entropy.overall}</td><td style="max-width:260px;word-break:break-word">${esc(det)}</td><td>${act}</td></tr>`;
  }).join('')||'<tr><td colspan="5" style="color:var(--muted)">표시할 검사 결과가 없습니다.</td></tr>';
}

async function quarFile(path,reason){if(!confirm('이 파일을 안전 격리함(.qtn)으로 이동할까요?'))return;try{const d=await apiJson('/api/sec/quarantine',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path,reason})});toast(d.message);runScan();}catch(e){toast(e.message);}}
async function restoreQ(qid){try{const d=await apiJson('/api/sec/restore',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({qid})});toast(d.message);loadState();}catch(e){toast(e.message);}}
async function deleteQ(qid){if(!confirm('격리 파일을 영구 삭제할까요?'))return;try{const d=await apiJson('/api/sec/delete_q',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({qid})});toast(d.message);loadState();}catch(e){toast(e.message);}}

async function runUrlCheck(){
  try{
    const d=await apiJson('/api/sec/url',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url:$('url-in').value.trim()})});
    const r=d.result;
    $('url-out').innerHTML=`<span class="tag v-${r.verdict}">${r.verdict}</span> <strong>위험점수 ${r.score}/100</strong> (${esc(r.host)})\n`+r.reasons.map(x=>'• '+esc(x)).join('\n');
  }catch(e){$('url-out').textContent='❌ '+e.message;}
}

async function runIntegrity(upd){
  try{
    const d=await apiJson('/api/sec/integrity',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({update_baseline:upd})});
    $('k-int').textContent=d.tampered?`🚨 변조 ${d.tampered}건`:'🛡 정상';
    $('int-body').innerHTML=(d.items||[]).map(it=>`<tr><td><strong>${esc(it.file)}</strong></td><td><span class="tag ${it.status.includes('변경')?'v-DANGER':(it.status==='정상'||it.status==='기준등록'?'v-SAFE':'')}">${esc(it.status)}</span></td><td>${esc(it.sha256)}</td></tr>`).join('');
    if(upd)toast('전 모듈 SHA-256 기준선이 등록되었습니다.');
  }catch(e){toast(e.message);}
}

async function addRule(){
  try{
    const d=await apiJson('/api/sec/rule_add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({
      name:$('r-name').value, type:$('r-type').value, severity:$('r-sev').value, fullword:$('r-fw').checked,
      pattern:$('r-pat').value, tags:$('r-tags').value, condition:$('r-cond').value, description:$('r-desc').value
    })});
    toast(d.message); $('rule-modal').hidden=true; loadState();
  }catch(e){toast(e.message);}
}

async function updateRules(){
  try{
    const d=await apiJson('/api/sec/rules_update',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({source_url:$('ru-url').value.trim()})});
    $('ru-msg').textContent=d.message; toast(d.message); loadState();
  }catch(e){$('ru-msg').textContent='❌ '+e.message; toast(e.message);}
}

async function delegateOsScan(path){
  try{
    const target=path||$('scan-path').value.trim();
    const d=await apiJson('/api/sec/os_scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({target})});
    toast(d.message); alert(d.message);
  }catch(e){toast(e.message);}
}

async function sendNl(preset){
  const v=(preset!==undefined?preset:$('nl-input').value).trim(); if(!v)return; if(preset===undefined)$('nl-input').value='';
  try{
    const d=await apiJson('/api/sec/nl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});
    renderChat(d.chat_history||[]); loadState();
  }catch(e){toast(e.message);}
}

function renderChat(hist){
  const list=hist.length?hist:[{role:'bot',text:'안녕하세요! 모듈 5 보안·백신 도우미입니다. "현재 폴더 검사", "스테이징 백업 검사", "룰 업데이트", "OS 실시간 감시 상태"를 입력해 보세요.'}];
  $('chat-feed').innerHTML=list.map(m=>`<div class="msg ${m.role==='user'?'user':'bot'}">${esc(m.text)}</div>`).join('');
  $('chat-feed').scrollTop=$('chat-feed').scrollHeight;
}

async function checkUpdateManual(){
  try{
    const d=await apiJson('/api/updater/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({server_url:$('u-srv').value.trim()})});
    $('u-msg').textContent=d.message; toast(d.message); loadState();
  }catch(e){$('u-msg').textContent='❌ '+e.message; toast(e.message);}
}

async function rollbackBackup(){
  if(!confirm('직전 정상 백업본으로 복구할까요? (복구 전 YARA 사전 검사를 수행합니다)'))return;
  try{const d=await apiJson('/api/updater/rollback',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);}catch(e){toast(e.message);}
}

async function sendMail(){try{const d=await apiJson('/api/devmail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:$('m-subj').value,message:$('m-msg').value})});toast(d.message);$('mail-modal').hidden=true;}catch(e){toast(e.message);}}
async function applyUpdate(){try{const d=await apiJson('/api/updater/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);}catch(e){toast(e.message);}}
async function shutdownServer(){if(!confirm('모듈 5 서버를 종료할까요?'))return;try{await apiJson('/api/shutdown',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});}catch{}toast('서버를 종료했습니다.');}

window.addEventListener('message',e=>{
  if(parent===window||e.source!==parent||!document.referrer||e.origin!==new URL(document.referrer).origin)return;
  if(!['127.0.0.1','localhost'].includes(new URL(e.origin).hostname))return;
  if(e.data?.kind!=='koogle-fill'||typeof e.data.value!=='string')return;
  if(/^https?:\/\//i.test(e.data.value)){
    $('url-in').value=e.data.value;toast('주소를 확인한 뒤 검사하세요.');
  }
});
initTips();
loadState().then(()=>runIntegrity(false)).then(()=>{
  const u=new URLSearchParams(location.search).get('url');
  if(u){$('url-in').value=u; runUrlCheck();}
});
</script>
</body>
</html>
"""


# ==============================================================================
# [9] HTTP 요청 핸들러 (127.0.0.1 로컬 전용 API) 및 메인 시작점
# ==============================================================================
class SecurityHandler(BaseHTTPRequestHandler):
    """KOOGLE 모듈 5 (보안·백신 통합 엔진) HTTP 핸들러입니다."""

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
            return self._reply(200, HTML_SEC, "text/html")
        if u.path == "/api/sec/state":
            st = _load_state()
            rdata = load_rules()
            return self._json(200, {
                "ok": True,
                "rule_count": len(rdata.get("rules", [])),
                "scan_logs": st["scan_logs"],
                "url_logs": st["url_logs"],
                "quarantine": st["quarantine"],
                "chat_history": st["chat_history"],
                "os_av": get_os_av_status(),
                "updater": UPDATER_STATE,
            })
        return self._reply(404, "지원하지 않는 경로", "text/plain")

    @guard.request
    def do_POST(self):
        u = urlsplit(self.path)
        try:
            local_ip = "127." + "0.0.1"
            if (self.headers.get("Host") or "").split(":")[0] not in (local_ip, "localhost"):
                return self._json(403, {"ok": False, "error": "로컬 호스트에서만 접근할 수 있습니다."})
            body = guard.body(self,1_000_000)

            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "모듈 5 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/sec/scan":
                r = scan_target(body.get("target", ""), body.get("tag_filter", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/sec/scan_staging":
                return self._json(200, scan_staging_and_backups())
            if u.path == "/api/sec/quarantine":
                r = quarantine_file(body.get("path", ""), body.get("reason", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/sec/restore":
                r = restore_quarantine(body.get("qid", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/sec/delete_q":
                r = delete_quarantine(body.get("qid", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/sec/url":
                r = check_url(body.get("url", ""))
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/sec/integrity":
                return self._json(200, check_integrity(bool(body.get("update_baseline"))))
            if u.path == "/api/sec/rule_add":
                r = save_custom_rule(body)
                return self._json(200 if r["ok"] else 400, r)
            if u.path == "/api/sec/rules_update":
                r = update_yara_rules(body.get("source_url", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/sec/os_scan":
                r = delegate_os_av_scan(body.get("target", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/sec/nl":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            if u.path == "/api/devmail/send":
                return self._json(200, send_or_queue_dev_mail(body.get("subject", "[KOOGLE M5] 문의"), body.get("message", "")))
            if u.path == "/api/updater/check":
                r = check_update_once(body.get("server_url", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/updater/rollback":
                r = rollback_latest_backup()
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/updater/apply":
                r = apply_update_and_restart()
                return self._json(200 if r["ok"] else 400, r)
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 모듈 5 · 보안·백신 통합 엔진")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--server", type=str, default="", help="센터 배포 서버 주소 (예: http://<메인PC_IP>:8790)")
    args, _ = ap.parse_known_args()

    # RC3 시험판에서는 기존 .old 백업을 자동 삭제하지 않습니다.
    _ensure_vault_key()
    load_rules()
    saved_srv = _load_state().get("server_url", "")
    srv_url = (args.server or saved_srv or "").strip().rstrip("/")
    if srv_url:
        UPDATER_STATE["server_url"] = srv_url
        threading.Thread(target=_updater_loop, daemon=True).start()

    host = "127." + "0.0.1"
    server = ThreadingHTTPServer((host, args.port), SecurityHandler)
    SERVER_REF["server"] = server
    url = f"http://{host}:{args.port}/"
    print("KOOGLE 모듈 5 (보안·백신 통합 엔진):", url)
    if not os.environ.get("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    server.serve_forever()

