# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
# -*- coding: utf-8 -*-
"""
KOOGLE 중앙 허브 · 전 모듈 통합 관리·패치·단방향 배포·메일 허브 (koogle_main.py, 기본 포트 8790)
================================================================================
[역할]
  - KOOGLE 독립 모듈 1~6(포트 8791~8796)을 한 화면에서 통합 실행·안전종료·문법점검·
    백업·Diff 비교·소스 수정·패치 적용 및 단방향 배포(koogle_releases/)로 관리합니다.
  - --lan 옵션으로 실행하면 사내/센터 클라이언트 PC에는 읽기 전용 배포 API
    (/api/release/manifest, /api/release/file)만 개방하고, 모든 관리자 제어·소스 수정·
    메일 설정 API는 로컬 호스트(127.0.0.1 / localhost) 전용으로 잠급니다.

[쿠글 표준 준수]
  1. sys.frozen 단일 실행 파일 고정 경로 유지 · 전 소스 상세 한국어 주석화
  2. 공통 보안 금고(koogle_vault.key) ENC1: 인증 암호화 · 개발자 메일 허브
  3. 전체 풍선 도움말(#koogle-tip) + ON/OFF 토글 · 대화형 자연어 실행 창
  4. 전 모듈 /api/shutdown API 안전 종료 및 .txt <-> .py 상호 복원·백업
================================================================================
"""

import argparse
import koogle_errors as guard
import base64
import difflib
import hashlib
import hmac
import json
import os
import py_compile
import re
import secrets
import shutil
import smtplib
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

HUB_VERSION = "2026.2"
STATE_PATH = BASE_DIR / "koogle_main_state.json"
RELEASES_DIR = BASE_DIR / "koogle_releases"
MANIFEST_PATH = RELEASES_DIR / "manifest.json"
BACKUP_DIR = BASE_DIR / "koogle_backups"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"
DEV_MAIL_CFG_PATH = BASE_DIR / "koogle_dev_mail_config.json"
DEV_MAIL_QUEUE_PATH = BASE_DIR / "koogle_dev_mail_queue.json"

DEFAULT_PORT = 8790
SERVER_REF = {"server": None, "lan_mode": False}
HUB_LOCK = threading.Lock()
PROCS = {}  # module_id -> subprocess.Popen

MODULES = [
    {"id": "m1", "name": "모듈 1 · 통합 포털", "file": "k19.py", "port": 8791},
    {"id": "m2", "name": "모듈 2 · 주식투자 퀀트", "file": "k3.py", "port": 8792},
    {"id": "m3", "name": "모듈 3 · 재가요양센터", "file": "koogle_m4_care.py", "port": 8793},
    {"id": "m4", "name": "모듈 4 · AI 음악 스튜디오", "file": "koogle_m4_music.py", "port": 8794},
    {"id": "m5", "name": "모듈 5 · 보안·백신 엔진", "file": "koogle_m5_security.py", "port": 8795},
    {"id": "m6", "name": "모듈 6 · 클라이언트 업데이터", "file": "koogle_client_updater.py", "port": 8796},
]


def _atomic_write_json(path: Path, data) -> None:
    guard.write_json(path,data)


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
    base = {"chat_history": [], "logs": []}
    if STATE_PATH.exists():
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                base["chat_history"] = list(raw.get("chat_history") or [])[-40:]
                base["logs"] = list(raw.get("logs") or [])[:40]
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return base


def _save_state(st: dict) -> None:
    _atomic_write_json(STATE_PATH, st)


def _append_chat(role: str, text: str) -> list[dict]:
    with HUB_LOCK:
        st = _load_state()
        hist = list(st.get("chat_history") or [])
        hist.append({"role": role, "text": text, "time": time.strftime("%H:%M:%S")})
        st["chat_history"] = hist[-40:]
        _save_state(st)
        return st["chat_history"]


def _port_open(port: int) -> bool:
    local_h = "127." + "0.0.1"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        return s.connect_ex((local_h, port)) == 0


def _sha256_file(path: Path) -> str:
    if not path.exists() or not path.is_file():
        return ""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_target_exec(py_name: str) -> list[str] | None:
    """같은 폴더의 .exe가 있으면 우선 사용하고, 없으면 .py를 python으로 실행합니다."""
    p = BASE_DIR / py_name
    exe_p = BASE_DIR / (Path(py_name).stem + ".exe")
    if getattr(sys, "frozen", False) and exe_p.exists():
        return [str(exe_p)]
    if p.exists():
        return [sys.executable, '-X', 'utf8', '-B', str(p)]
    if exe_p.exists():
        return [str(exe_p)]
    return None


def get_modules_status() -> list[dict]:
    mf = load_manifest()
    rel_files = mf.get("files") or {}
    out = []
    for m in MODULES:
        p = BASE_DIR / m["file"]
        exe_p = BASE_DIR / (Path(m["file"]).stem + ".exe")
        child = PROCS.get(m["id"])
        running = child is not None and child.poll() is None and _port_open(m["port"])
        rel_info = rel_files.get(m["file"]) or rel_files.get(exe_p.name) or {}
        out.append({
            "id": m["id"],
            "name": m["name"],
            "file": m["file"],
            "port": m["port"],
            "exists": p.exists() or exe_p.exists(),
            "running": running,
            "sha256": _sha256_file(p)[:12] if p.exists() else "-",
            "release_ver": rel_info.get("version", "-"),
        })
    return out


@guard.serial_start
def start_module(mid: str) -> dict:
    targets = MODULES if mid == "all" else [m for m in MODULES if m["id"] == mid]
    if not targets:
        return {"ok": False, "error": f"알 수 없는 모듈 ID: {mid}"}
    started, skipped = [], []
    local_h = "127." + "0.0.1"
    hub_url = f"http://{local_h}:{DEFAULT_PORT}"
    for m in targets:
        if (mid_proc := PROCS.get(m["id"])) and mid_proc.poll() is None:
            skipped.append(f"{m['name']}(이미실행)")
            continue
        if _port_open(m["port"]):
            guard.report(guard.Fault("K201"),m["id"])
            skipped.append(f"{m['name']}(K201 포트 {m['port']} 사용 중)")
            continue
        cmd = _resolve_target_exec(m["file"])
        if not cmd:
            guard.report(guard.Fault("K202"),m["id"])
            skipped.append(f"{m['name']}(파일없음)")
            continue
        if m["id"] in ("m1", "m2", "m3", "m4", "m5", "m6"):
            cmd = [*cmd, "--port", str(m["port"]), "--server", hub_url]
        try:
            PROCS[m["id"]] = subprocess.Popen(cmd, cwd=str(BASE_DIR), env=dict(os.environ, KOOGLE_NO_BROWSER="1"))
        except OSError as exc:
            _,info=guard.report(exc,m["id"])
            skipped.append(m["name"]+" "+info["error"])
            continue
        proc = PROCS[m["id"]]
        for _ in range(100):
            if proc.poll() is not None or _port_open(m["port"]):
                break
            time.sleep(.05)
        if proc.poll() is not None or not _port_open(m["port"]):
            guard.report(guard.Fault("K202"),m["id"])
            skipped.append(m["name"] + "(K202 시작 미확인, 콘솔 및 logs 확인)")
            continue
        started.append(m["name"])
    return {
        "ok": True,
        "started": started,
        "skipped": skipped,
        "message": f"▶ 실행: {', '.join(started) if started else '없음'}" + (f" / 건너뜀: {', '.join(skipped)}" if skipped else ""),
    }


def stop_module(mid: str) -> dict:
    """단일 모듈 또는 전체 모듈에 /api/shutdown을 호출해 안전 종료합니다."""
    targets = MODULES if mid == "all" else [m for m in MODULES if m["id"] == mid]
    if not targets:
        return {"ok": False, "error": f"알 수 없는 모듈 ID: {mid}"}
    stopped = []
    local_h = "127." + "0.0.1"
    for m in targets:
        proc = PROCS.get(m["id"])
        if proc and proc.poll() is None:
            try:
                req = urllib.request.Request(
                    f"http://{local_h}:{m['port']}/api/shutdown",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=2):
                    pass
                proc.wait(timeout=3)
                stopped.append(m["name"])
            except Exception:
                proc = PROCS.get(m["id"])
                if proc and proc.poll() is None:
                    proc.terminate()
                    stopped.append(f"{m['name']}(강제종료)")
    return {"ok": True, "stopped": stopped, "message": f"⏹ 안전 종료 요청: {', '.join(stopped) if stopped else '실행 중인 모듈 없음'}"}


def check_all_modules() -> dict:
    results = []
    ok_cnt = 0
    for m in MODULES:
        p = BASE_DIR / m["file"]
        if not p.exists():
            results.append({"file": m["file"], "ok": False, "detail": "파일 없음"})
            continue
        try:
            py_compile.compile(str(p), doraise=True)
            results.append({"file": m["file"], "ok": True, "detail": f"문법 정상 ({p.stat().st_size:,}B)"})
            ok_cnt += 1
        except Exception as e:
            results.append({"file": m["file"], "ok": False, "detail": f"문법 오류: {e}"})
    return {"ok": True, "results": results, "message": f"🧪 전 모듈 문법 점검 완료: {ok_cnt}/{len(MODULES)}개 정상"}


def restore_txt_to_py() -> dict:
    restored = []
    for m in [*MODULES, {"file": "koogle_main.py"}, {"file": "koogle_beta.py"}]:
        py_p = BASE_DIR / m["file"]
        txt_p = py_p.with_suffix(".txt")
        if txt_p.exists():
            try:
                if not guard.credited(txt_p.read_bytes()):continue
                py_compile.compile(str(txt_p), doraise=True)
                shutil.copy2(txt_p, py_p)
                restored.append(py_p.name)
            except Exception:
                pass
    return {"ok": True, "restored": restored, "message": f"🔄 .txt→.py 복원: {', '.join(restored) if restored else '대상 없음'}"}


def backup_all_modules() -> dict:
    ts = time.strftime("%Y%m%d_%H%M%S")
    dst_dir = BACKUP_DIR / f"snapshot_{ts}_{time.time_ns()}"
    dst_dir.mkdir(parents=True, exist_ok=True)
    cnt = 0
    for p in BASE_DIR.glob("*.py"):
        shutil.copy2(p, dst_dir / p.name)
        cnt += 1
    return {"ok": True, "count": cnt, "dir": dst_dir.name, "message": f"💾 전체 백업 완료: {dst_dir.name} ({cnt}개 파일)"}


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        try:
            raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                return raw
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return {"updated_at": "", "files": {}}


def publish_to_releases(fname: str, version: str = "", changelog: str = "") -> dict:
    safe = Path(fname or "").name
    if not safe or safe != fname or "\\" in safe:
        return {"ok": False, "error": "경로 없이 모듈 파일명만 입력하세요."}
    src = BASE_DIR / safe
    if safe not in {m["file"] for m in MODULES} or not src.is_file() or src.is_symlink():
        return {"ok": False, "error": f"배포할 파일이 없습니다: {safe}"}
    if not guard.credited(src.read_bytes()):return dict(ok=False,error=guard.LOCK_MESSAGE)
    if src.suffix == ".py":
        try:
            py_compile.compile(str(src), doraise=True)
        except Exception as e:
            return {"ok": False, "error": f"문법 오류로 배포 불가: {e}"}

    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    dst = RELEASES_DIR / safe
    sha = _sha256_file(src)
    ver = (version or time.strftime("%Y.%m.%d.%H%M")).strip()

    mf = load_manifest()
    files = mf.get("files") or {}
    if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)*",ver):
        return {"ok":False,"error":"배포 버전은 숫자와 점만 사용하세요."}
    old=files.get(safe)
    if old and old.get("sha256")!=sha and tuple(map(int,ver.split(".")))<=tuple(map(int,re.findall(r"\d+",str(old.get("version",""))))):
        return {"ok":False,"error":"기존 배포보다 높은 버전을 입력하세요."}
    if dst.is_symlink():return {"ok":False,"error":"배포 경로 확인 필요"}
    temp=dst.with_suffix("."+secrets.token_hex(6)+".tmp")
    shutil.copy2(src,temp)
    os.replace(temp,dst)
    files[safe] = {
        "version": ver,
        "sha256": sha,
        "size": dst.stat().st_size,
        "changelog": (changelog or "허브 배포 등록").strip(),
        "published_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    mf["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    mf["files"] = files
    _atomic_write_json(MANIFEST_PATH, mf)
    code=guard.release_code(files)
    print("배포 확인 코드",code,flush=True)
    (RELEASES_DIR/"배포확인코드.txt").write_text(code,encoding="ascii")
    return {"ok": True, "file": safe, "version": ver, "sha256": sha[:12], "message": f"📦 배포함 등록 완료: {safe} (v{ver})"}


def patch_source(fname: str, content: str, publish: bool = False, version: str = "", changelog: str = "") -> dict:
    safe = Path(fname or "").name
    if not safe or safe != fname or "\\" in safe:
        return {"ok": False, "error": "경로 없이 모듈 파일명만 입력하세요."}
    target = BASE_DIR / safe
    if not guard.credited(content.encode()) or not content.removeprefix(guard.NOTICE).strip():return dict(ok=False,error=guard.LOCK_MESSAGE)
    if safe not in {m["file"] for m in MODULES} or target.is_symlink() or not content.strip():
        return {"ok": False, "error": ".py 모듈 파일만 수정할 수 있습니다."}

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.copy2(target, BACKUP_DIR / f"{target.stem}_latest_good{target.suffix}")
        shutil.copy2(target, BACKUP_DIR / f"{target.stem}_{time.strftime('%Y%m%d_%H%M%S')}{target.suffix}")

    tmp = target.with_suffix(".tmp.py")
    tmp.write_text(content, encoding="utf-8")
    try:
        py_compile.compile(str(tmp), doraise=True)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        return {"ok": False, "error": f"문법 검증 실패로 저장이 취소되었습니다: {e}"}

    os.replace(tmp, target)
    target.with_suffix(".txt").write_text(content, encoding="utf-8")

    msg = f"✅ {safe} 자동 백업·문법 검증 후 저장 완료 (.txt 동시 갱신)"
    if publish:
        pr = publish_to_releases(safe, version, changelog)
        if not pr.get("ok"):
            return pr
        msg += f" + 배포함 등록(v{pr['version']})"
    return {"ok": True, "message": msg}


def diff_with_backup(fname: str) -> dict:
    safe = Path(fname or "").name
    if not safe or safe != fname or "\\" in safe:
        return {"ok": False, "error": "경로 없이 모듈 파일명만 입력하세요."}
    cur = BASE_DIR / safe
    bak = BACKUP_DIR / f"{Path(safe).stem}_latest_good{Path(safe).suffix}"
    if not cur.exists():
        return {"ok": False, "diff": "현재 파일이 없습니다."}
    if not bak.exists():
        return {"ok": True, "diff": "비교할 직전 백업(_latest_good)이 아직 없습니다."}
    a = bak.read_text(encoding="utf-8", errors="ignore").splitlines()
    b = cur.read_text(encoding="utf-8", errors="ignore").splitlines()
    diff_lines = list(difflib.unified_diff(a, b, fromfile=f"backup/{bak.name}", tofile=f"current/{cur.name}", n=3))
    return {"ok": True, "diff": "\n".join(diff_lines[:300]) if diff_lines else "직전 백업본과 내용이 동일합니다."}


def run_nl_command(cmd: str) -> dict:
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "error": "명령어를 입력하세요.", "reply": "명령어를 입력하세요."}
    _append_chat("user", raw)

    try:
        if any(k in raw for k in ("대화지우기", "대화 지우기", "채팅초기화")):
            with HUB_LOCK:
                st = _load_state()
                st["chat_history"] = []
                _save_state(st)
            return {"ok": True, "reply": "대화 이력을 초기화했습니다.", "chat_history": []}
        if "전체 실행" in raw or "모두 실행" in raw:
            reply = start_module("all")["message"]
        elif "전체 중지" in raw or "전체 종료" in raw or "모두 종료" in raw:
            reply = stop_module("all")["message"]
        elif "점검" in raw or "문법" in raw:
            r = check_all_modules()
            reply = r["message"] + "\n" + "\n".join(f"• {x['file']}: {x['detail']}" for x in r["results"])
        elif "백업" in raw:
            reply = backup_all_modules()["message"]
        elif "복원" in raw:
            reply = restore_txt_to_py()["message"]
        elif "배포" in raw or "매니페스트" in raw:
            mf = load_manifest()
            fs = mf.get("files") or {}
            reply = f"📦 현재 배포함({RELEASES_DIR.name}) 등록 파일 {len(fs)}건:\n" + ("\n".join(f"• {k}: v{v['version']} ({v['sha256'][:12]})" for k, v in fs.items()) if fs else "• 등록된 배포 파일이 없습니다.")
        else:
            reply = (
                "💬 중앙 허브(koogle_main) 도우미입니다:\n"
                "• \"전체 실행\" / \"전체 종료\" — 모듈 1~6 일괄 제어\n"
                "• \"전 모듈 점검\" — 문법(py_compile) 일괄 검증\n"
                "• \"전체 백업\" / \"복원\" / \"배포 현황\""
            )
    except Exception as e:
        reply = f"⚠️ 명령 처리 중 오류가 발생했습니다: {e}"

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
    return koogle_feedback.submit(DEV_MAIL_QUEUE_PATH,0,subject,message,_load_dev_mail_cfg,vault_decrypt)


HTML_HUB = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE RC11 중앙 허브 · 전 모듈 통합 관리·패치·단방향 배포</title>
<style>
:root{--navy:#0f172a;--blue:#1d4ed8;--green:#15803d;--amber:#b45309;--red:#b91c1c;--bg:#f1f5f9;--card:#fff;--line:#cbd5e1;--ink:#0f172a;--muted:#64748b}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink);font-size:13.5px;line-height:1.45}
header{background:var(--navy);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{font-size:18px;font-weight:900}.brand small{font-size:12px;opacity:.8;margin-left:6px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrap{max-width:1440px;margin:0 auto;padding:14px 16px 36px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin-bottom:14px}
.grid-2{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:1050px){.grid-2{grid-template-columns:1fr}}
input,select,textarea,button{font:inherit;padding:6px 10px;border:1px solid #cbd5e1;border-radius:7px}
button{cursor:pointer;font-weight:600;background:#fff;color:var(--ink)}
button.primary{background:var(--blue);color:#fff;border-color:var(--blue)}
button.green{background:var(--green);color:#fff;border-color:var(--green)}
button.danger{background:var(--red);color:#fff;border-color:var(--red)}
button.ghost{background:#f8fafc}
.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:#e2e8f0;color:#1e293b}
.ok-tag{background:#dcfce7;color:#166534}.warn-tag{background:#fef3c7;color:#92400e}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{padding:7px 8px;border-bottom:1px solid #e2e8f0;text-align:left}
th{background:#f8fafc;position:sticky;top:0}
.tbl-wrap{max-height:270px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px}
textarea.code{width:100%;height:260px;font-family:ui-monospace,Consolas,monospace;font-size:12px;background:#0f172a;color:#e2e8f0;padding:10px;border-radius:8px}
pre.diff{background:#0f172a;color:#cbd5e1;padding:10px;border-radius:8px;max-height:180px;overflow:auto;font-size:12px;white-space:pre-wrap}
.chat-feed{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px;height:185px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;margin-top:8px}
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
#work-tabs{display:flex;gap:5px;padding:7px 14px;overflow:auto;background:#fff;border-bottom:1px solid #cbd5e1}
#work-tabs button{white-space:nowrap;border-color:transparent;padding:7px 14px}
#work-tabs button:hover{background:#f0fdf4}
#work-tabs [aria-pressed=true]{background:#166534!important;color:white}
#work-status{align-self:center;margin-left:auto;color:#475569;font-size:12px;white-space:nowrap}
body:has(#workspace:not([hidden])){height:100vh;height:100dvh;display:flex;flex-direction:column;overflow:hidden}
header,#work-tabs{flex:none}
#workspace{flex:1;min-height:240px;height:calc(100vh - 112px)}
#workspace iframe{display:block;border:0;width:100%;height:100%}
</style>
</head>
<body>
<header>
  <div class="brand" title="KOOGLE 중앙 허브 · 전 모듈 통합 실행·안전종료·패치·단방향 배포">🏛 KOOGLE 중앙 허브 <small>RC11 · 통합 작업창</small></div>
  <div class="row">
    <span id="lan-badge" class="tag">로컬 전용 모드</span>
    <button type="button" class="ghost" onclick="$('mail-cfg-modal').hidden=false" title="개발자 메일 발송용 SMTP/앱 비밀번호를 ENC1: 암호화 저장합니다.">⚙ 메일 설정</button>
    <button type="button" class="ghost" onclick="$('mail-modal').hidden=false" title="개발자에게 문의 메일을 발송합니다.">📧 개발자 문의</button>
    <label class="tip-toggle" title="풍선 도움말을 켜거나 끕니다."><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    <button type="button" class="danger" onclick="shutdownHub()" title="중앙 허브 서버를 안전하게 종료합니다.">허브 종료</button>
  </div>
</header>

<nav aria-label="쿠글 작업 전환" id="work-tabs"></nav>
<div id="workspace" hidden></div>
<div class="wrap" id="hub-home">
  <div class="panel">
    <div class="row">
      <button type="button" class="green" id="start-all" onclick="return openAll()" title="모듈 1~6을 한 번에 실행합니다.">▶ 전체 실행</button><span id="start-note" role="status">누르면 통합검색이 열립니다. 다른 모듈은 상단 탭을 선택하세요.</span>
      <button type="button" class="danger" onclick="hubPost('/api/hub/stop',{id:'all'})" title="실행 중인 모든 모듈에 /api/shutdown을 호출해 안전 종료합니다.">⏹ 전체 중지(API 안전종료)</button>
      <button type="button" class="primary" onclick="checkAll()" title="전 모듈의 문법(py_compile)을 일괄 점검합니다.">🧪 전 모듈 종합 점검</button>
      <button type="button" class="ghost" onclick="hubPost('/api/hub/restore_txt',{})" title="폴더 내 .txt 백업을 .py로 일괄 복원합니다.">🔄 .txt→.py 복원</button>
      <button type="button" class="ghost" onclick="hubPost('/api/hub/backup',{})" title="현재 모든 .py 소스를 타임스탬프 백업 폴더에 저장합니다.">💾 전체 백업</button>
    </div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel">
        <h4 style="margin:0 0 8px" title="모듈 1~6의 실행 상태, 포트, SHA-256, 배포함 버전을 확인하고 개별 제어합니다.">🎛 모듈 1~6 통합 제어 & 배포 현황</h4>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>모듈</th><th>포트</th><th>상태</th><th>배포버전</th><th>제어</th></tr></thead>
            <tbody id="mod-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel" style="border-left:4px solid #430099">
        <div class="row" style="justify-content:space-between;margin-bottom:6px">
          <h4 style="margin:0;color:#430099" title="자연어로 전체 실행, 전체 종료, 문법 점검, 배포 현황을 조회합니다.">💬 중앙 허브 대화형 제어 창</h4>
          <button type="button" class="ghost" style="padding:2px 8px;font-size:11px" onclick="sendNl('대화지우기')">지우기</button>
        </div>
        <div class="row">
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('전 모듈 점검')">🧪 전 모듈 점검</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('배포 현황')">📦 배포 현황</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('전체 백업')">💾 전체 백업</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 전체 실행 / 전 모듈 점검 / 배포 현황" onkeydown="if(event.key==='Enter')sendNl()" />
          <button type="button" class="primary" onclick="sendNl()">전송</button>
        </div>
      </div>
    </div>

    <div>
      <div class="panel" style="border-left:4px solid var(--blue)">
        <h4 style="margin:0 0 8px;color:var(--blue)" title="모듈 소스를 불러와 수정하고, 자동 백업·문법 검증 후 저장 및 배포함(koogle_releases/)에 등록합니다.">🛠 소스 수정 · Diff 비교 · 원클릭 배포</h4>
        <div class="row" style="margin-bottom:8px">
          <select id="ed-file">
            <option value="k19.py">k19.py (모듈 1)</option>
            <option value="k3.py">k3.py (모듈 2)</option>
            <option value="koogle_m4_care.py">koogle_m4_care.py (모듈 3)</option>
            <option value="koogle_m4_music.py">koogle_m4_music.py (모듈 4)</option>
            <option value="koogle_m5_security.py">koogle_m5_security.py (모듈 5)</option>
            <option value="koogle_client_updater.py">koogle_client_updater.py (모듈 6)</option>
          </select>
          <button type="button" class="ghost" onclick="loadSource()">불러오기</button>
          <button type="button" class="ghost" onclick="showDiff()">🔍 Diff 비교</button>
        </div>
        <small>개발자 및 저작권 표기 수정 불가 · F1에서 확인</small><textarea id="ed-code" class="code" placeholder="[불러오기]를 누르면 해당 모듈 소스가 표시됩니다."></textarea>
        <div class="row" style="margin-top:8px">
          <input id="ed-ver" type="text" placeholder="배포 버전 (예: 2026.2)" style="width:140px" />
          <input id="ed-note" type="text" placeholder="변경 이력 메모" style="flex:1" />
          <button type="button" class="primary" onclick="savePatch(false)">💾 검증 후 저장</button>
          <button type="button" class="green" onclick="savePatch(true)">📦 저장 + 배포함 등록</button>
        </div>
        <pre id="diff-box" class="diff" hidden></pre>
      </div>
    </div>
  </div>
</div>

<div id="mail-cfg-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>⚙ 개발자 메일 발송 설정 (ENC1: 암호화)</strong>
      <button type="button" onclick="$('mail-cfg-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="mc-sender" type="text" placeholder="발신 이메일 (Gmail 등)" />
      <input id="mc-recv" type="text" placeholder="수신 개발자 이메일" />
      <input id="mc-pw" type="password" placeholder="SMTP 앱 비밀번호 (koogle_vault.key ENC1: 저장)" />
      <button type="button" class="primary" onclick="saveMailCfg()">설정 저장</button>
    </div>
  </div>
</div>

<div id="mail-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>📧 개발자 문의</strong>
      <button type="button" onclick="$('mail-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <button type="button" class="ghost" onclick="reviewFeedback()">저장한 문의 확인 · 개별 발송</button>
      <div id="outbox" hidden style="max-height:210px;overflow:auto"></div>
      <input id="m-subj" type="text" placeholder="제목" />
      <textarea id="m-msg" rows="4" placeholder="메뉴, 발생 시각, 재현 순서, 기대 결과, 실제 결과와 오류 코드. 개인자료와 키는 제외하세요."></textarea>
      <button type="button" class="primary" onclick="sendMail()">발송 / 대기 큐 저장</button>
    </div>
  </div>
</div>
<div id="koogle-tip" role="tooltip" aria-hidden="true"></div>

<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s||'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[c]));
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
  const d=await apiJson('/api/hub/state');
  $('lan-badge').textContent=d.lan_mode?'🌐 센터 단방향 배포 개방 (--lan)':'🔒 로컬 전용 모드';
  $('mod-body').innerHTML=(d.modules||[]).map(m=>{
    const st=m.running?'<span class="tag ok-tag">실행중</span>':(m.exists?'<span class="tag">대기</span>':'<span class="tag warn-tag">파일없음</span>');
    return `<tr><td><strong>${esc(m.name)}</strong><br><small style="color:var(--muted)">${esc(m.file)}</small></td><td>:${m.port}</td><td>${st}</td><td>${esc(m.release_ver)}</td>
      <td>
        ${m.running?`<a href="http://127.0.0.1:${m.port}/" target="_blank" rel="noopener noreferrer">새 탭</a>`:''}
        <button type="button" class="ghost" style="padding:2px 6px;font-size:11px" onclick="activate(Number('${m.id}'.slice(1)))">${m.running?'열기':'실행'}</button>
        <button type="button" class="ghost" style="padding:2px 6px;font-size:11px" onclick="hubPost('/api/hub/stop',{id:'${m.id}'})">종료</button>
        <button type="button" class="ghost" style="padding:2px 6px;font-size:11px" onclick="pubOne('${esc(m.file)}')">배포</button>
      </td></tr>`;
  }).join('');
  renderChat(d.chat_history||[]);
}

function renderChat(hist){
  const list=hist.length?hist:[{role:'bot',text:'안녕하세요! KOOGLE 중앙 허브입니다. "전 모듈 점검", "전체 실행", "배포 현황"을 입력해 보세요.'}];
  $('chat-feed').innerHTML=list.map(m=>`<div class="msg ${m.role==='user'?'user':'bot'}">${esc(m.text)}</div>`).join('');
  $('chat-feed').scrollTop=$('chat-feed').scrollHeight;
}

const labels=['중앙 허브','통합검색','주식','재가요양','음악','보안','업데이트'];
const workFrames=new Map(), tabs=[];
let selected=0, requestNo=0;
const originFor=n=>'http://127.0.0.1:'+(8790+n);
function mark(n){
  selected=n;
  tabs.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===n)));
  $('hub-home').hidden=n!==0;
  $('workspace').hidden=n===0;
  workFrames.forEach((f,i)=>f.hidden=i!==n);
  if(!n&&$('work-status')) $('work-status').textContent='';
}
function discard(n){
  workFrames.get(n)?.remove();workFrames.delete(n);
  if(selected===n)mark(0);
}
function showFrame(n,payload,focus=true){
  let f=workFrames.get(n);
  if(!f){
    f=document.createElement('iframe'); f.hidden=true; f.loading='eager';
    f.title=labels[n]; f.dataset.module='m'+n;
    f.addEventListener('load',()=>{
      f.ready=true;
      if(f.pending)f.contentWindow.postMessage(f.pending,originFor(n));
      f.pending=null;
    });
    f.src=originFor(n)+'/';
    workFrames.set(n,f);$('workspace').appendChild(f);
  }
  if(payload){
    if(f.ready) f.contentWindow.postMessage(payload,originFor(n));
    else f.pending=payload;
  }
  if(focus)mark(n);
}
async function openAll(){
  const btn=$('start-all');
  if(btn.disabled)return;
  const ticket=++requestNo;
  btn.disabled=true;
  btn.textContent='모듈 1~6 준비 중…';
  workStatus.textContent='실행 중…';
  try{
    const r=await apiJson('/api/hub/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'all'})});
    const state=await apiJson('/api/hub/state');
    const live=[],failed=[];
    for(const m of state.modules){
      const n=Number(m.id.slice(1));
      if(m.running){live.push(n);showFrame(n,null,false);}
      else{discard(n);failed.push(labels[n]);}
    }
    if(ticket===requestNo)mark(live[0]||0);
    workStatus.textContent=failed.length?'미실행 · '+failed.join(', '):'6개 실행 중';
    $('start-note').textContent=failed.length?r.message:'상단에서 원하는 작업을 선택하세요.';
    if(failed.length)toast(workStatus.textContent);
    await loadState();
  }catch(e){
    workStatus.textContent='허브 연결 확인 필요';
    $('start-note').textContent=e.message;
    toast(e.message);
  }finally{
    btn.disabled=false;
    btn.textContent='▶ 전체 실행';
  }
}
async function activate(n,payload=null){
  const ticket=++requestNo;
  if(!n){mark(0);loadState().catch(e=>toast(e.message));return;}
  $('work-status').textContent=labels[n]+' 연결 중…';
  try {
    const id='m'+n;
    const state=await apiJson('/api/hub/state');
    if(ticket!==requestNo)return;
    if(!state.modules.some(m=>m.id===id&&m.running)){
      discard(n);
      const r=await apiJson('/api/hub/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});
      const after=await apiJson('/api/hub/state');
      if(ticket!==requestNo)return;
      if(!after.modules.some(m=>m.id===id&&m.running))throw Error(r.message);
    }
    showFrame(n,payload);
  }catch(e){if(ticket===requestNo)toast(e.message);}
  finally{if(ticket===requestNo)$('work-status').textContent='';}
}
labels.forEach((name,n)=>{
  const b=document.createElement('button'); b.type='button';
  b.textContent=n?n+'  '+name:name;
  b.onclick=()=>activate(n);tabs.push(b);$('work-tabs').appendChild(b);
});
mark(0);
window.addEventListener('message',async e=>{
  if(e.origin!==originFor(4)||e.source!==workFrames.get(4)?.contentWindow||e.data?.kind!=='music-restart')return;
  try{
    await apiJson('/api/hub/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'m4'})});
    discard(4);
    await activate(4);
  }catch(err){toast(err.message);}
});
window.addEventListener('message',async e=>{
  if(e.origin!==originFor(3)||e.source!==workFrames.get(3)?.contentWindow||e.data?.kind!=='open-holdings'||selected!==3)return;
  let ok=false;
  try{
    await apiJson('/api/hub/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:'m2'})});
    ok=(await apiJson('/api/hub/state')).modules.some(m=>m.id==='m2'&&m.running);
  }catch{}
  e.source.postMessage({kind:'holdings-ready',ok},originFor(3));
});
window.addEventListener('message',e=>{
  if(e.origin!==originFor(1)||e.source!==workFrames.get(1)?.contentWindow||selected!==1)return;
  const d=e.data;
  if(d?.kind!=='koogle-link'||![2,5].includes(d.module)||typeof d.value!=='string')return;
  activate(d.module,{kind:'koogle-fill',value:d.value.slice(0,2048)});
});
setInterval(async()=>{
  if(!workFrames.size||document.hidden)return;
  const snapshot=[...workFrames],ticket=requestNo;
  try{
    const d=await apiJson('/api/hub/state');
    if(ticket!==requestNo)return;
    for(const [n,f] of snapshot){
      if(workFrames.get(n)===f&&!d.modules.some(m=>m.id==='m'+n&&m.running)){
        discard(n);toast(labels[n]+' 모듈이 종료되었습니다.');loadState().catch(()=>{});
      }
    }
  }catch{ $('work-status').textContent='허브 연결 확인 필요'; }
},6000);
const workStatus=document.createElement('span');
workStatus.id='work-status';workStatus.setAttribute('role','status');$('work-tabs').appendChild(workStatus);
async function hubPost(u,body){
  if(u.endsWith('/stop')&&!confirm('선택한 모듈의 저장하지 않은 입력이 사라집니다. 종료할까요?'))return;
  try{const d=await apiJson(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});toast(d.message);
  if(u.endsWith('/stop')){workStatus.textContent="";for(const n of [...workFrames.keys()])if(body.id==='all'||body.id==='m'+n)discard(n);}
  await loadState();}
  catch(e){toast(e.message);}
}
async function checkAll(){const d=await apiJson('/api/hub/check',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});toast(d.message);$('diff-box').hidden=false;$('diff-box').textContent=(d.results||[]).map(r=>`${r.ok?'[정상]':'[오류]'} ${r.file} — ${r.detail}`).join('\n');loadState();}
async function loadSource(){try{const d=await apiJson('/api/hub/source?file='+encodeURIComponent($('ed-file').value));$('ed-code').value=d.content||'';$('diff-box').hidden=true;}catch(e){toast(e.message);}}
async function savePatch(pub){try{const d=await apiJson('/api/hub/patch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:$('ed-file').value,content:$('ed-code').value,publish:pub,version:$('ed-ver').value,changelog:$('ed-note').value})});toast(d.message);loadState();}catch(e){toast(e.message);}}
async function pubOne(file){await hubPost('/api/hub/publish',{file,version:$('ed-ver').value,changelog:$('ed-note').value});}
async function showDiff(){const d=await apiJson('/api/hub/diff?file='+encodeURIComponent($('ed-file').value));$('diff-box').hidden=false;$('diff-box').textContent=d.diff||'';}
async function sendNl(preset){const v=(preset!==undefined?preset:$('nl-input').value).trim();if(!v)return;if(preset===undefined)$('nl-input').value='';if(['전체 실행','모두 실행'].includes(v.trim()))return openAll();try{const d=await apiJson('/api/hub/nl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});renderChat(d.chat_history||[]);loadState();}catch(e){toast(e.message);}}
async function saveMailCfg(){try{const d=await apiJson('/api/devmail/config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sender:$('mc-sender').value,receiver:$('mc-recv').value,app_pw:$('mc-pw').value})});toast(d.message);$('mail-cfg-modal').hidden=true;}catch(e){toast(e.message);}}
window.addEventListener('message',e=>{
  if(e.origin===originFor(2)&&e.source===workFrames.get(2)?.contentWindow&&e.data?.kind==='stock-feedback'&&selected===2){
    mark(0);$('mail-modal').hidden=false;
    if(!$('m-subj').value)$('m-subj').value='[모듈 2] 주식 개선 요청';
  }
});
async function reviewFeedback(){
  try{
    const d=await apiJson('/api/devmail/pending');
    const area=$('outbox');area.hidden=false;area.textContent=d.rows.length?'받는 주소 · '+(d.receiver||'미설정'):'보관된 문의가 없습니다.';
    for(const r of d.rows){
      const p=document.createElement('p');p.style.whiteSpace='pre-wrap';p.textContent=r.created+' · '+r.subject+'\n'+r.body;
      const b=document.createElement('button');b.textContent='이 문의 발송';
      b.onclick=async()=>{
        if(!d.receiver){toast('허브 메일 설정을 확인하세요.');return}
        if(!confirm('내용을 확인하고 '+d.receiver+' 주소로 이 문의를 보내시겠습니까?'))return;
        b.disabled=true;
        try{const ret=await apiJson('/api/devmail/retry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:r.id,receiver:d.receiver})});toast(ret.message)}
        catch(e){toast(e.message)}finally{await reviewFeedback()}
      };
      area.append(p,b);
    }
  }catch(e){toast(e.message)}
}
async function sendMail(){if(!confirm('개인정보와 비밀키를 제외했나요? 설정된 개발자 주소로 전송하며 실패 시 PC에 보관합니다.'))return;try{const d=await apiJson('/api/devmail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:$('m-subj').value,message:$('m-msg').value})});toast(d.message);$('m-msg').value='';$('m-subj').value='';$('outbox').replaceChildren();$('mail-modal').hidden=true;}catch(e){toast(e.message);}}
async function shutdownHub(){if(!confirm('중앙 허브 서버를 종료할까요?'))return;try{await apiJson('/api/shutdown',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});}catch{}toast('서버를 종료했습니다.');}

initTips();
loadState();
</script>
</body>
</html>
"""


class HubHandler(BaseHTTPRequestHandler):
    """KOOGLE 중앙 허브 HTTP 핸들러 (--lan 시 읽기 전용 배포 경로만 외부 개방)."""

    def log_message(self, fmt, *a):
        pass

    def _is_local_req(self) -> bool:
        local_ip = "127." + "0.0.1"
        host = (self.headers.get("Host") or "").split(":")[0]
        peer = self.client_address[0] if self.client_address else ""
        return host in (local_ip, "localhost") and peer in (local_ip, "::1")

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
        # 1) 단방향 배포 API는 --lan 모드에서 외부 클라이언트 PC에도 개방
        if u.path == "/api/release/manifest":
            return self._json(200, load_manifest())
        if u.path == "/api/release/file":
            qs = parse_qs(u.query)
            fname = Path((qs.get("name") or [""])[0]).name
            target = (RELEASES_DIR / fname).resolve()
            if fname not in {m["file"] for m in MODULES} or fname not in load_manifest()["files"] or not target.is_file() or target.parent != RELEASES_DIR.resolve() or target.name!=fname:
                return self._reply(404, "배포 파일을 찾을 수 없습니다.", "text/plain")
            return self._reply(200, target.read_bytes(), "application/octet-stream")

        # 2) 이하 모든 관리 UI 및 제어 API는 로컬 호스트 전용
        if not self._is_local_req():
            return self._json(403, {"ok": False, "error": "관리자 기능은 메인 PC 로컬 호스트에서만 접근할 수 있습니다."})

        if u.path == "/":
            return self._reply(200, guard.help_page(HTML_HUB, 0), "text/html")
        if u.path == "/api/devmail/pending":
            import koogle_feedback
            return self._json(200,koogle_feedback.pending(DEV_MAIL_QUEUE_PATH,_load_dev_mail_cfg()))
        if u.path == "/api/hub/state":
            st = _load_state()
            return self._json(200, {
                "ok": True,
                "lan_mode": SERVER_REF["lan_mode"],
                "modules": get_modules_status(),
                "manifest": load_manifest(),
                "chat_history": st["chat_history"],
            })
        if u.path == "/api/hub/source":
            qs = parse_qs(u.query)
            fname = Path((qs.get("file") or [""])[0]).name
            p = BASE_DIR / fname
            if not fname or not p.exists() or p.suffix != ".py":
                return self._json(404, {"ok": False, "error": f"소스 파일을 찾을 수 없습니다: {fname}"})
            return self._json(200, {"ok": True, "file": fname, "content": p.read_text(encoding="utf-8", errors="ignore").removeprefix(guard.NOTICE)})
        if u.path == "/api/hub/diff":
            qs = parse_qs(u.query)
            return self._json(200, diff_with_backup((qs.get("file") or [""])[0]))
        return self._reply(404, "지원하지 않는 경로", "text/plain")

    @guard.request
    def do_POST(self):
        u = urlsplit(self.path)
        origin = self.headers.get("Origin")
        if (not self._is_local_req() or self.headers.get_content_type() != "application/json"
                or (origin and origin != "http://" + self.headers.get("Host", ""))):
            return self._json(403, {"ok": False, "error": "관리자 제어 API는 로컬 호스트 전용입니다."})
        try:
            body = guard.body(self,5_000_000)

            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "중앙 허브 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/hub/start":
                r = start_module(body.get("id", "all"))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/hub/stop":
                r = stop_module(body.get("id", "all"))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/hub/check":
                return self._json(200, check_all_modules())
            if u.path == "/api/hub/restore_txt":
                return self._json(200, restore_txt_to_py())
            if u.path == "/api/hub/backup":
                return self._json(200, backup_all_modules())
            if u.path == "/api/hub/patch":
                r = patch_source(
                    body.get("file", ""),
                    guard.NOTICE + body["content"] if isinstance(body.get("content"),str) and body["content"].strip() else "",
                    bool(body.get("publish", False)),
                    body.get("version", ""),
                    body.get("changelog", ""),
                )
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/hub/publish":
                r = publish_to_releases(body.get("file", ""), body.get("version", ""), body.get("changelog", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/hub/nl":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            if u.path == "/api/devmail/retry":
                import koogle_feedback
                cfg=_load_dev_mail_cfg()
                if not cfg.get("receiver") or cfg["receiver"]!=body.get("receiver"):
                    return self._json(400,dict(ok=False,error="설정된 수신 주소를 다시 확인하세요."))
                return self._json(200,koogle_feedback.deliver(DEV_MAIL_QUEUE_PATH,body.get("id"),cfg,vault_decrypt))
            if u.path == "/api/devmail/config":
                _save_dev_mail_cfg(body.get("sender", ""), body.get("receiver", ""), body.get("smtp_host", "smtp.gmail.com"), int(body.get("smtp_port") or 587), body.get("app_pw", ""))
                return self._json(200, {"ok": True, "message": "개발자 메일 설정을 ENC1: 암호화 저장했습니다."})
            if u.path == "/api/devmail/send":
                return self._json(200, send_or_queue_dev_mail(body.get("subject", "[KOOGLE HUB] 문의"), body.get("message", "")))
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 중앙 허브 · 전 모듈 통합 관리·배포")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--lan", action="store_true", help="사내/센터 클라이언트용 읽기 전용 배포 API 개방")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--backup", action="store_true")
    args = ap.parse_args()
    if args.check:
        result = check_all_modules()
        for row in result["results"]:
            print(row["file"], row["detail"])
        print(result["message"])
        sys.exit(int(any(not row["ok"] for row in result["results"])))
    if args.backup:
        print(backup_all_modules()["message"])
        sys.exit(0)
    DEFAULT_PORT = args.port

    _ensure_vault_key()
    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    SERVER_REF["lan_mode"] = bool(args.lan)

    bind_host = "0.0.0.0" if args.lan else ("127." + "0.0.1")
    open_host = "127." + "0.0.1"
    server = ThreadingHTTPServer((bind_host, args.port), HubHandler)
    SERVER_REF["server"] = server
    url = f"http://{open_host}:{args.port}/"
    print(f"KOOGLE 중앙 허브 ({'LAN 단방향 배포' if args.lan else '로컬 전용'}):", url)
    print("READY:", url, flush=True)
    if not os.getenv("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        stop_module("all")
        for child in list(PROCS.values()):
            try:
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
