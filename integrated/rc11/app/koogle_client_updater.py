# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
# -*- coding: utf-8 -*-
"""
KOOGLE 모듈 6 · 클라이언트 자동 업데이터 & 롤백 엔진 (koogle_client_updater.py, 기본 포트 8796)
================================================================================
[역할]
  - 메인 허브(koogle_main.py --lan)의 배포함(/api/release/manifest, /api/release/file)과
    연동하여 실행 중인 .exe / .py 모듈을 안전하게 스테이징·백업·교체·재시작합니다.
  - 버전 비교(local < remote) + SHA-256 해시 검증 + py_compile 문법 검증을 통과한 파일만
    koogle_staging/에 대기시키며, 교체 실패 시 직전 정상 백업본으로 자동 롤백합니다.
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

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()

M6_VERSION = "2026.2"
STATE_PATH = BASE_DIR / "koogle_m6_updater_state.json"
VERSIONS_PATH = BASE_DIR / "koogle_local_versions.json"
VAULT_KEY_PATH = BASE_DIR / "koogle_vault.key"
DEV_MAIL_CFG_PATH = BASE_DIR / "koogle_dev_mail_config.json"
DEV_MAIL_QUEUE_PATH = BASE_DIR / "koogle_dev_mail_queue.json"
STAGING_DIR = BASE_DIR / "koogle_staging" / "m6_checked"
BACKUP_DIR = BASE_DIR / "koogle_backups"

DEFAULT_PORT = 8796
SERVER_REF = {"server": None}
M6_LOCK = threading.Lock()

MANAGED_MODULES = [
    {"id": "hub", "name": "중앙 허브", "file": "koogle_main.py", "port": 8790},
    {"id": "m1", "name": "모듈 1 · 통합 포털", "file": "k19.py", "port": 8791},
    {"id": "m2", "name": "모듈 2 · 주식투자 퀀트", "file": "k3.py", "port": 8792},
    {"id": "m3", "name": "모듈 3 · 재가요양센터", "file": "koogle_m4_care.py", "port": 8793},
    {"id": "m4", "name": "모듈 4 · AI 음악 스튜디오", "file": "koogle_m4_music.py", "port": 8794},
    {"id": "m5", "name": "모듈 5 · 보안·백신 엔진", "file": "koogle_m5_security.py", "port": 8795},
    {"id": "m6", "name": "모듈 6 · 클라이언트 업데이터", "file": "koogle_client_updater.py", "port": 8796},
]

UPDATER_STATE = {
    "server_url": "",
    "online": False,
    "update_ready": False,
    "pending_files": [],
    "last_check": "",
    "status_msg": f"독립 실행 모드 (v{M6_VERSION})",
}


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
    base = {"server_url": "", "logs": [], "chat_history": []}
    if STATE_PATH.exists():
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise guard.Fault("K304")
            if isinstance(raw, dict):
                base["server_url"] = str(raw.get("server_url") or "")
                base["logs"] = list(raw.get("logs") or [])[:40]
                base["chat_history"] = list(raw.get("chat_history") or [])[-40:]
        except OSError:
            raise
        except Exception as exc:
            raise guard.Fault("K304") from exc
    return base


def _save_state(st: dict) -> None:
    _atomic_write_json(STATE_PATH, st)


def _append_log(action: str, detail: str, ok: bool = True) -> None:
    with M6_LOCK:
        st = _load_state()
        logs = list(st.get("logs") or [])
        logs.insert(0, {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "action": action, "detail": detail, "ok": ok})
        st["logs"] = logs[:40]
        _save_state(st)


def _append_chat(role: str, text: str) -> list[dict]:
    with M6_LOCK:
        st = _load_state()
        hist = list(st.get("chat_history") or [])
        hist.append({"role": role, "text": text, "time": time.strftime("%H:%M:%S")})
        st["chat_history"] = hist[-40:]
        _save_state(st)
        return st["chat_history"]


def _load_local_versions() -> dict:
    if VERSIONS_PATH.exists():
        try:
            raw = json.loads(VERSIONS_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except Exception as exc:
            raise guard.Fault("K304") from exc
        raise guard.Fault("K304")
    return {}


def _save_local_versions(vers: dict) -> None:
    _atomic_write_json(VERSIONS_PATH, vers)


def _ver_tuple(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(v or "0"))]
    return tuple(nums) if nums else (0,)


def _is_newer_version(remote_ver: str, local_ver: str) -> bool:
    return _ver_tuple(remote_ver) > _ver_tuple(local_ver)


def _sha256_file(path: Path) -> str:
    if not path.exists() or not path.is_file():
        return ""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _cleanup_old_binaries() -> None:
    for p in BASE_DIR.glob("*.old*"):
        try:
            p.unlink()
        except Exception:
            pass


def _get_module_inventory() -> list[dict]:
    local_vers = _load_local_versions()
    staged_names = set(_READY)
    items = []
    for m in MANAGED_MODULES:
        fname = m["file"]
        fpath = BASE_DIR / fname
        bak_good = BACKUP_DIR / f"{fpath.stem}_latest_good{fpath.suffix}"
        has_bak = bak_good.exists() or (any(BACKUP_DIR.glob(f"{fpath.stem}_*{fpath.suffix}")) if BACKUP_DIR.exists() else False)
        items.append({
            "id": m["id"],
            "name": m["name"],
            "file": fname,
            "port": m["port"],
            "exists": fpath.exists(),
            "local_ver": local_vers.get(fname, "0.0" if not fpath.exists() else "1.0"),
            "sha256": _sha256_file(fpath)[:12] if fpath.exists() else "-",
            "staged": fname in staged_names,
            "has_backup": has_bak and fname in _NAMES and _restore_points(fname)[1].is_file(),
        })
    return items


import socket
import tempfile
from urllib.parse import urlparse
_UPDATE_LOCK=threading.RLock()
_READY={}
_NAMES={x['file']:x['port'] for x in MANAGED_MODULES if x['id']!='hub'}

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def _get_bytes(url,limit):
    with urllib.request.build_opener(_NoRedirect()).open(url,timeout=10) as r:
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError('배포 파일 크기가 제한을 초과했습니다.')
    return data

def _remote(srv):
    u=urlparse(srv)
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.path or u.query or u.fragment:
        raise ValueError('허브 주소와 포트만 입력하세요.')
    meta=json.loads(_get_bytes(srv+'/api/release/manifest',500000))
    files=meta['files']
    if not isinstance(files,dict) or any(k not in _NAMES for k in files):raise ValueError('배포 목록 대상 확인 필요')
    return files

def _write(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    if path.is_symlink() or path.parent.is_symlink():raise ValueError('연결된 파일 경로는 사용할 수 없습니다.')
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(data);f.flush();os.fsync(f.fileno())
        except BaseException:
            f.close();tmp.unlink(missing_ok=True);raise
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

def _validate(name,data,info):
    if not data or len(data)!=info.get('size') or hashlib.sha256(data).hexdigest()!=info.get('sha256'):
        raise ValueError(name+' 파일 크기 또는 SHA-256 검증 실패')
    if not guard.credited(data):raise ValueError(guard.LOCK_MESSAGE)
    compile(data,name,'exec')

def _clear():
    _READY.clear()
    UPDATER_STATE.update(pending_files=[],update_ready=False)

def _log(kind,text,ok):
    try:_append_log(kind,text,ok)
    except Exception as exc:guard.report(exc,'update_log')

def check_updates_once(server_url=''):
    with _UPDATE_LOCK:
        _clear()
        UPDATER_STATE.update(last_check=time.strftime('%H:%M:%S'),online=False)
        try:
            srv=(server_url or UPDATER_STATE.get('server_url') or _load_state().get('server_url') or '').strip().rstrip('/')
            if not srv:raise ValueError('중앙 허브 주소를 입력하세요.')
            files=_remote(srv)
            UPDATER_STATE.update(online=True,server_url=srv)
            with M6_LOCK:
                st=_load_state()
                if st.get('server_url')!=srv:
                    st['server_url']=srv;_save_state(st)
            vers=_load_local_versions()
            plan={}
            for name,info in files.items():
                path=BASE_DIR/name
                if path.is_symlink() or not path.is_file():raise ValueError(name+' 원본 누락. 전체 ZIP을 확인하세요.')
                sha=_sha256_file(path)
                version=str(info.get('version',''))
                if not re.fullmatch(r'[0-9]+(?:[.][0-9]+)*',version) or not re.fullmatch('[0-9a-f]{64}',str(info.get('sha256',''))):
                    raise ValueError(name+' 배포 버전 또는 해시 형식 오류')
                if info['sha256']==sha:continue
                if not _is_newer_version(version,vers.get(name,'1.0')):
                    if _ver_tuple(version)==_ver_tuple(vers.get(name,'1.0')):raise ValueError(name+' 같은 버전인데 내용이 다릅니다. 상위 버전으로 등록하세요.')
                    continue
                data=_get_bytes(srv+'/api/release/file?name='+quote(name),5000000)
                _validate(name,data,info)
                _write(STAGING_DIR/name,data)
                plan[name]=(info,sha)
            _READY.update(plan)
            UPDATER_STATE["batch"]=guard.release_code(files)+"-"+",".join(sorted(plan))
            UPDATER_STATE["remote"]=urlsplit(srv).hostname not in ("localhost","127.0.0.1","::1")
            msg=f'검증 완료 · 적용 대기 {len(plan)}건' if plan else ('등록된 상위 버전이 없습니다.' if files else '허브에 등록된 배포 파일이 없습니다.')
            UPDATER_STATE.update(status_msg=msg,update_ready=bool(plan),pending_files=list(plan))
            return dict(ok=True,update_ready=bool(plan),staged=list(plan),message=msg)
        except Exception as exc:
            _clear()
            msg='점검 실패 · '+(str(exc)[:140] if isinstance(exc,(ValueError,SyntaxError)) else '서버 연결, 배포 목록과 저장 위치를 확인하세요.')
            UPDATER_STATE['status_msg']=msg
            _log('점검 실패',msg,False)
            return dict(ok=False,error=msg)

def _stopped(name):
    if name==Path(__file__).name:return
    with socket.socket() as s:
        s.settimeout(.4)
        if s.connect_ex(('127.0.0.1',_NAMES[name]))==0:
            raise ValueError(name+' 작업을 저장하고 허브에서 해당 모듈만 종료한 뒤 다시 시도하세요.')

def _restore_points(name):
    return BACKUP_DIR/(Path(name).stem+'_latest_good.py'),BACKUP_DIR/(Path(name).stem+'_rollback.json')

def apply_staged_updates(pin='',expected=None):
    with _UPDATE_LOCK:
        if not _READY:return dict(ok=False,error='검증된 대기 파일이 없습니다. 먼저 점검하세요.')
        srv=UPDATER_STATE['server_url']
        replaced=[];before={};new={}
        try:
            files=_remote(srv)
            proof=guard.release_code(files)
            if expected is not None and expected!=UPDATER_STATE.get('batch'):
                raise ValueError('확인 중 목록이 변경되었습니다. 다시 점검하세요.')
            if urlsplit(srv).hostname not in ('127.0.0.1','localhost','::1') and pin.strip().lower()!=proof:
                raise ValueError('서버 PC에 표시된 배포 확인 코드와 일치하지 않습니다.')
            versions=_load_local_versions()
            for name,(info,oldsha) in _READY.items():
                if name not in _NAMES or files.get(name)!=info:raise ValueError('배포 정보 변경. 다시 점검하세요.')
                _stopped(name)
                src=STAGING_DIR/name
                if src.is_symlink() or src.parent.is_symlink():raise ValueError('대기 경로 확인 필요')
                data=src.read_bytes();_validate(name,data,info)
                old=(BASE_DIR/name).read_bytes()
                if hashlib.sha256(old).hexdigest()!=oldsha:raise ValueError('설치된 파일 변경. 먼저 다시 점검하세요.')
                before[name]=old;new[name]=data
            for name,old in before.items():
                bak,meta=_restore_points(name)
                _write(BACKUP_DIR/(name+'.'+str(time.time_ns())+'.bak'),old)
                _write(bak,old)
                _atomic_write_json(meta,dict(version=versions.get(name,'1.0'),sha256=hashlib.sha256(old).hexdigest()))
            for name,data in new.items():
                _stopped(name)
                _write(BASE_DIR/name,data);replaced.append(name)
                _validate(name,(BASE_DIR/name).read_bytes(),files[name])
                versions[name]=files[name]['version']
            _save_local_versions(versions)
        except Exception as exc:
            failed=[]
            for name in reversed(replaced):
                try:_write(BASE_DIR/name,before[name])
                except Exception:failed.append(name)
            msg='적용 중단 · '+str(exc)[:180]
            if failed:msg+=' / 수동 복구 필요 '+', '.join(failed)
            elif replaced:msg+=' / 변경분 원상 복구'
            _clear();UPDATER_STATE['status_msg']=msg
            _log('적용 실패',msg,False);return dict(ok=False,error=msg)
        _clear()
        for name in replaced:
            try:(STAGING_DIR/name).unlink(missing_ok=True)
            except OSError:pass
        msg='교체 완료 · '+', '.join(replaced)+' · 허브에서 변경 모듈을 다시 실행하세요. 모듈 6은 재실행 후 반영됩니다.'
        UPDATER_STATE['status_msg']=msg
        _log('업데이트 적용',msg,True)
        return dict(ok=True,replaced=replaced,rolled_back=[],message=msg)

def rollback_module(fname):
    with _UPDATE_LOCK:
        if fname not in _NAMES:return dict(ok=False,error='대상 모듈을 확인하세요.')
        try:
            _stopped(fname)
            bak,meta=_restore_points(fname)
            if not meta.is_file():raise ValueError('검증 기록이 있는 직전 백업이 없습니다.')
            old=bak.read_bytes();info=json.loads(meta.read_text(encoding='utf-8'))
            _validate(fname,old,dict(info,size=len(old)))
            target=BASE_DIR/fname
            current=target.read_bytes()
            vers=_load_local_versions();vers[fname]=info['version']
            _write(BACKUP_DIR/(fname+'.'+str(time.time_ns())+'.before-rollback'),current)
            _write(target,old)
            try:_save_local_versions(vers)
            except Exception:
                _write(target,current);raise
            _clear();msg=f'{fname} 복원 완료. 해당 모듈을 다시 실행하세요.'
            UPDATER_STATE['status_msg']=msg
            _log('수동 롤백',msg,True);return dict(ok=True,message=msg)
        except Exception as exc:return dict(ok=False,error='복구 중단 · '+str(exc)[:160])

def _updater_loop() -> None:
    while UPDATER_STATE.get("server_url"):
        try:
            check_updates_once()
        except Exception as exc:
            guard.report(exc, "update")
            time.sleep(25)
        time.sleep(300)


def run_nl_command(cmd: str) -> dict:
    raw = (cmd or "").strip()
    if not raw:
        return {"ok": False, "error": "명령어를 입력하세요.", "reply": "명령어를 입력하세요."}
    _append_chat("user", raw)

    try:
        if any(k in raw for k in ("대화지우기", "대화 지우기", "채팅초기화")):
            with M6_LOCK:
                st = _load_state()
                st["chat_history"] = []
                _save_state(st)
            return {"ok": True, "reply": "대화 이력을 초기화했습니다.", "chat_history": []}

        if "점검" in raw or "확인" in raw or "체크" in raw:
            r = check_updates_once()
            reply = r.get("message") or r.get("error") or "점검을 완료했습니다."
        elif "적용" in raw or "교체" in raw or "업데이트" in raw:
            reply = "먼저 점검한 뒤 대기 파일 적용 버튼으로 확인하세요."
        elif "상태" in raw or "버전" in raw or "목록" in raw:
            inv = _get_module_inventory()
            lines = [
                f"• {x['name']} ({x['file']}): {'설치됨' if x['exists'] else '없음'} · v{x['local_ver']} · {'대기중' if x['staged'] else '정상'}"
                for x in inv
            ]
            reply = f"📦 모듈 6 인벤토리 (허브: {UPDATER_STATE['status_msg']}):\n" + "\n".join(lines)
        elif "롤백" in raw or "복구" in raw:
            reply = "⏪ 표에서 복구할 모듈 행의 [롤백] 버튼을 누르시면 직전 백업본(_latest_good)으로 즉시 되돌립니다."
        else:
            reply = (
                "💬 모듈 6(클라이언트 자동 업데이터) 도우미입니다:\n"
                "• \"업데이트 점검\" — 중앙 허브 매니페스트 비교 및 SHA-256 스테이징\n"
                "• \"업데이트 적용\" — 백업 후 안전 교체(실패 시 자동 롤백)\n"
                "• \"모듈 상태 확인\" — 전 모듈 설치/버전/스테이징 상태 조회"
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


def send_or_queue_dev_mail(subject: str, message: str) -> dict:
    import koogle_feedback
    return koogle_feedback.submit(DEV_MAIL_QUEUE_PATH,6,subject,message,_load_dev_mail_cfg,vault_decrypt)


HTML_M6 = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>KOOGLE 모듈 6 · 클라이언트 자동 업데이터 & 롤백 엔진</title>
<style>
:root{--navy:#0f172a;--blue:#1d4ed8;--green:#15803d;--amber:#b45309;--red:#b91c1c;--bg:#f1f5f9;--card:#fff;--line:#cbd5e1;--ink:#0f172a;--muted:#64748b}
*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Malgun Gothic",sans-serif;background:var(--bg);color:var(--ink);font-size:13.5px;line-height:1.45}
header{background:var(--navy);color:#fff;padding:10px 18px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px}
.brand{font-size:18px;font-weight:900}.brand small{font-size:12px;opacity:.8;margin-left:6px}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.wrap{max-width:1360px;margin:0 auto;padding:14px 16px 36px}
.upd-banner{background:#fef3c7;border-bottom:2px solid #f59e0b;padding:9px 18px;display:flex;justify-content:space-between;align-items:center}
.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:12px}
@media(max-width:900px){.kpi-grid{grid-template-columns:repeat(2,1fr)}}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 13px}
.kpi .lbl{font-size:11.5px;color:var(--muted)}.kpi .val{font-size:18px;font-weight:800;margin-top:3px}
.grid-2{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:1024px){.grid-2{grid-template-columns:1fr}}
.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:13px 15px;margin-bottom:14px}
input,textarea,button{font:inherit;padding:6px 10px;border:1px solid #cbd5e1;border-radius:7px}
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
.tbl-wrap{max-height:280px;overflow:auto;border:1px solid #e2e8f0;border-radius:8px}
.chat-feed{background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:9px;height:210px;overflow-y:auto;display:flex;flex-direction:column;gap:7px;margin-top:8px}
.msg{max-width:90%;padding:7px 10px;border-radius:9px;font-size:12.5px;white-space:pre-wrap;word-break:break-word}
.msg.user{align-self:flex-end;background:var(--blue);color:#fff}
.msg.bot{align-self:flex-start;background:#fff;border:1px solid #cbd5e1}
.tip-toggle{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:#e2e8f0;cursor:pointer;user-select:none}
.modal-bg{position:fixed;inset:0;background:rgba(15,23,42,.55);z-index:9990;display:flex;align-items:center;justify-content:center;padding:16px}
.modal-win{background:#fff;border-radius:12px;width:min(520px,95vw);padding:16px;box-shadow:0 20px 50px rgba(0,0,0,.3)}
.toast{position:fixed;bottom:16px;right:16px;background:#0f172a;color:#fff;padding:9px 15px;border-radius:8px;font-size:12.5px;z-index:9998}
#koogle-tip{position:fixed;z-index:9999;pointer-events:none;max-width:300px;background:#0f172a;color:#f8fafc;font-size:12px;line-height:1.45;padding:7px 11px;border-radius:8px;box-shadow:0 8px 22px rgba(0,0,0,.3);opacity:0;transition:opacity .12s ease}
#koogle-tip.show{opacity:1}
[hidden]{display:none!important}
</style>
</head>
<body>
<header>
  <div class="brand" title="KOOGLE 모듈 6 · 중앙 허브 매니페스트 비교·SHA-256 스테이징·자동/수동 롤백 엔진">🔄 KOOGLE 모듈 6 <small>클라이언트 자동 업데이터 (:8796)</small></div>
  <div class="row">
    <span id="upd-status" class="tag">독립 실행 모드</span>
    <button type="button" class="ghost" onclick="$('mail-modal').hidden=false" title="오프라인 시 대기 큐에 저장 후 온라인 복귀 시 자동 발송합니다.">📧 개발자 문의</button>
    <label class="tip-toggle" title="풍선 도움말을 켜거나 끕니다."><input id="tip-enabled" type="checkbox" checked /> 풍선도움말</label>
    <button type="button" class="danger" onclick="shutdownServer()" title="모듈 6 서버를 안전하게 종료합니다.">서버 종료</button>
  </div>
</header>

<div id="upd-banner" class="upd-banner" hidden>
  <div><strong>🔔 새 버전 업데이트가 준비되었습니다!</strong> <span id="upd-sub"></span></div>
  <button type="button" class="green" onclick="applyUpdates()" title="대상 모듈을 종료한 뒤 백업·교체 후 재시작합니다.">⚡ 지금 백업·교체 후 재시작</button>
</div>

<div class="wrap">
  <div class="kpi-grid">
    <div class="kpi" title="중앙 허브 연결 상태"><div class="lbl">허브 연결 상태</div><div id="k-conn" class="val">-</div></div>
    <div class="kpi" title="로컬 폴더에 설치된 KOOGLE 모듈 수"><div class="lbl">설치된 모듈</div><div id="k-inst" class="val">-</div></div>
    <div class="kpi" title="SHA-256 및 문법 검증을 통과해 교체 대기 중인 파일 수"><div class="lbl">스테이징 대기</div><div id="k-stg" class="val">-</div></div>
    <div class="kpi" title="마지막 매니페스트 점검 시각"><div class="lbl">최근 점검 시각</div><div id="k-last" class="val">-</div></div>
  </div>

  <div class="panel" style="border-left:4px solid var(--blue)">
    <div class="row">
      <strong title="메인 PC에서 실행 중인 koogle_main.py --lan 주소를 입력하세요.">🌐 중앙 허브 배포 주소</strong>
      <input id="srv-url" type="text" style="flex:1;min-width:240px" placeholder="예: http://localhost:8790 또는 http://<메인PC_IP>:8790" />
      <button type="button" class="primary" onclick="checkNow()" title="매니페스트를 조회해 상위 버전만 SHA-256 검증 후 스테이징합니다.">🔍 지금 업데이트 점검</button>
      <button type="button" class="green" onclick="applyUpdates()" title="스테이징된 파일을 백업 후 일괄 교체합니다.">⚡ 대기 파일 적용</button>
    </div>
  </div>

  <div class="grid-2">
    <div>
      <div class="panel">
        <h4 style="margin:0 0 8px" title="로컬 모듈 버전·SHA-256·스테이징 상태와 직전 백업 롤백을 관리합니다.">📦 전 모듈 버전 · 스테이징 & 롤백 현황</h4>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>모듈</th><th>파일명</th><th>로컬버전</th><th>SHA-256</th><th>상태</th><th>롤백</th></tr></thead>
            <tbody id="inv-body"></tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <h4 style="margin:0 0 8px" title="스테이징·교체·롤백·대기메일 발송 이력입니다.">📝 업데이트 & 롤백 이력</h4>
        <div class="tbl-wrap" style="max-height:190px">
          <table><thead><tr><th>시각</th><th>구분</th><th>내용</th></tr></thead><tbody id="log-body"></tbody></table>
        </div>
      </div>
    </div>

    <div>
      <div class="panel" style="border-left:4px solid #430099">
        <div class="row" style="justify-content:space-between;margin-bottom:6px">
          <h4 style="margin:0;color:#430099" title="자연어로 업데이트 점검, 적용, 모듈 상태 조회를 실행합니다.">💬 대화형 자연어 업데이터 창</h4>
          <button type="button" class="ghost" style="padding:2px 8px;font-size:11px" onclick="sendNl('대화지우기')">지우기</button>
        </div>
        <div class="row">
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('업데이트 점검')">🔍 업데이트 점검</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('모듈 상태 확인')">📦 모듈 상태</button>
          <button type="button" class="ghost" style="padding:3px 8px;font-size:11.5px" onclick="sendNl('업데이트 적용')">⚡ 업데이트 적용</button>
        </div>
        <div id="chat-feed" class="chat-feed"></div>
        <div class="row" style="margin-top:8px">
          <input id="nl-input" type="text" style="flex:1" placeholder="예: 업데이트 점검 / 모듈 상태 확인" onkeydown="if(event.key==='Enter')sendNl()" />
          <button type="button" class="primary" onclick="sendNl()">전송</button>
        </div>
      </div>
    </div>
  </div>
</div>

<div id="mail-modal" class="modal-bg" hidden onclick="if(event.target===this)this.hidden=true">
  <div class="modal-win">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong>📧 개발자 문의 (오프라인 시 큐 저장)</strong>
      <button type="button" onclick="$('mail-modal').hidden=true">닫기</button>
    </div>
    <div style="display:grid;gap:8px">
      <input id="m-subj" type="text" placeholder="제목 (예: 모듈 6 배포·업데이트 문의)" />
      <textarea id="m-msg" rows="4" placeholder="내용을 입력하세요."></textarea>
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
  const d=await apiJson('/api/m6/state');
  const u=d.updater||{}, inv=d.inventory||[];
  if(u.server_url && !$('srv-url').value)$('srv-url').value=u.server_url;
  $('upd-status').textContent=u.status_msg||'독립 실행';
  $('upd-banner').hidden=!u.update_ready;
  if(u.update_ready)$('upd-sub').textContent=`(${(u.pending_files||[]).join(', ')})`;
  $('k-conn').textContent=u.online?'🟢 허브 연결됨':'⚪ 오프라인/대기';
  $('k-inst').textContent=`${inv.filter(x=>x.exists).length} / ${inv.length}개`;
  $('k-stg').textContent=`${(u.pending_files||[]).length}건`;
  $('k-last').textContent=u.last_check||'-';

  $('inv-body').innerHTML=inv.map(m=>{
    const st=m.staged?'<span class="tag warn-tag">대기중</span>':(m.exists?'<span class="tag ok-tag">설치됨</span>':'<span class="tag">미설치</span>');
    const rb=m.has_backup?`<button type="button" class="ghost" style="padding:2px 7px;font-size:11px" onclick="rollbackFile('${esc(m.file)}')">⏪ 롤백</button>`:'-';
    return `<tr><td><strong>${esc(m.name)}</strong></td><td>${esc(m.file)}</td><td>v${esc(m.local_ver)}</td><td>${esc(m.sha256)}</td><td>${st}</td><td>${rb}</td></tr>`;
  }).join('');

  $('log-body').innerHTML=(d.logs||[]).map(l=>`<tr><td>${esc(l.time.slice(5,16))}</td><td><span class="tag ${l.ok?'ok-tag':'warn-tag'}">${esc(l.action)}</span></td><td>${esc(l.detail)}</td></tr>`).join('')||'<tr><td colspan="3" style="color:var(--muted)">이력이 없습니다.</td></tr>';
  renderChat(d.chat_history||[]);
}

function renderChat(hist){
  const list=hist.length?hist:[{role:'bot',text:'안녕하세요! 모듈 6 자동 업데이터입니다. 중앙 허브 주소를 입력하고 "업데이트 점검"을 실행해 보세요.'}];
  $('chat-feed').innerHTML=list.map(m=>`<div class="msg ${m.role==='user'?'user':'bot'}">${esc(m.text)}</div>`).join('');
  $('chat-feed').scrollTop=$('chat-feed').scrollHeight;
}

async function checkNow(){
  try{
    const d=await apiJson('/api/m6/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({server_url:$('srv-url').value.trim()})});
    toast(d.message); loadState();
  }catch(e){toast(e.message); loadState();}
}

async function applyUpdates(){
  try{
    const {updater:u}=await apiJson('/api/m6/state');
    if(!u.update_ready){toast('먼저 업데이트를 점검하세요.');return;}
    if($('srv-url').value.trim().replace(/\/+$/,'')!==u.server_url){toast('주소가 달라졌습니다. 먼저 점검하세요.');return;}
    if(!confirm(u.pending_files.join(', ')+' 교체 전 작업을 저장하고 대상 모듈을 종료하세요. 계속할까요?'))return;
    const pin=u.remote?prompt('서버 PC의 배포 확인 코드 32자리를 별도로 확인해 입력하세요.'):'';
    if(pin===null)return;
    const d=await apiJson('/api/m6/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin,batch:u.batch})});
    toast(d.message); loadState();
  }catch(e){toast(e.message); loadState();}
}

async function rollbackFile(file){
  if(!confirm(file+'을(를) 직전 백업본으로 롤백할까요?'))return;
  try{
    const d=await apiJson('/api/m6/rollback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file})});
    toast(d.message); loadState();
  }catch(e){toast(e.message);}
}

async function sendNl(preset){
  if(preset==="업데이트 적용")return applyUpdates();
  const v=(preset!==undefined?preset:$('nl-input').value).trim(); if(!v)return; if(preset===undefined)$('nl-input').value='';
  try{
    const d=await apiJson('/api/m6/nl',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd:v})});
    renderChat(d.chat_history||[]); loadState();
  }catch(e){toast(e.message);}
}

async function sendMail(){if(!confirm('개인정보와 비밀키를 제외했나요? 설정된 개발자 주소로 전송하며 실패 시 PC에 보관합니다.'))return;try{const d=await apiJson('/api/devmail/send',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({subject:$('m-subj').value,message:$('m-msg').value})});toast(d.message);$('mail-modal').hidden=true;}catch(e){toast(e.message);}}
async function shutdownServer(){if(!confirm('모듈 6 서버를 종료할까요?'))return;try{await apiJson('/api/shutdown',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});}catch{}toast('서버를 종료했습니다.');}

initTips();
loadState();
</script>
</body>
</html>
"""


class M6Handler(BaseHTTPRequestHandler):
    """KOOGLE 모듈 6 (클라이언트 자동 업데이터) HTTP 핸들러입니다."""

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
            return self._reply(200, guard.help_page(HTML_M6, 6), "text/html")
        if u.path == "/api/m6/state":
            st = _load_state()
            return self._json(200, {
                "ok": True,
                "updater": UPDATER_STATE,
                "inventory": _get_module_inventory(),
                "logs": st["logs"],
                "chat_history": st["chat_history"],
            })
        return self._reply(404, "지원하지 않는 경로", "text/plain")

    @guard.request
    def do_POST(self):
        u = urlsplit(self.path)
        try:
            local_ip = "127." + "0.0.1"
            if (self.headers.get("Host") or "").split(":")[0] not in (local_ip, "localhost"):
                return self._json(403, {"ok": False, "error": "로컬 호스트에서만 접근할 수 있습니다."})
            if self.headers.get_content_type()!="application/json" or self.headers.get("Origin") not in (None,"http://"+self.headers["Host"]):
                return self._json(403,{"ok":False,"error":"모듈 6 창에서만 요청하세요."})
            body = guard.body(self,1_000_000)

            if u.path == "/api/shutdown":
                self._json(200, {"ok": True, "message": "모듈 6 서버를 종료합니다."})
                if SERVER_REF["server"]:
                    threading.Thread(target=SERVER_REF["server"].shutdown, daemon=True).start()
                return
            if u.path == "/api/m6/check":
                r = check_updates_once(body.get("server_url", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/m6/apply":
                r = apply_staged_updates(body.get("pin",""),body.get("batch",""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/m6/rollback":
                r = rollback_module(body.get("file", ""))
                return self._json(200 if r.get("ok") else 400, r)
            if u.path == "/api/m6/nl":
                return self._json(200, run_nl_command(body.get("cmd", "")))
            if u.path == "/api/devmail/send":
                return self._json(200, send_or_queue_dev_mail(body.get("subject", "[KOOGLE M6] 문의"), body.get("message", "")))
            return self._json(404, {"ok": False, "error": "지원하지 않는 API 경로"})
        except Exception:
            raise


if __name__ == "__main__":
    guard.install(__file__)
    ap = argparse.ArgumentParser(description="KOOGLE 모듈 6 · 클라이언트 자동 업데이터 & 롤백 엔진")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--server", type=str, default="", help="중앙 허브 주소 (예: http://<메인PC_IP>:8790)")
    ap.add_argument("--headless", action="store_true", help="웹 UI 없이 1회 점검만 수행하고 종료")
    args, _ = ap.parse_known_args()

    # RC3 시험판에서는 기존 .old 백업을 자동 삭제하지 않습니다.
    _ensure_vault_key()
    saved_srv = _load_state().get("server_url", "")
    srv_url = (saved_srv or args.server or "").strip().rstrip("/")
    if srv_url:
        UPDATER_STATE["server_url"] = srv_url

    if args.headless:
        res = check_updates_once(srv_url)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        sys.exit(0 if res.get("ok") else 1)

    if srv_url:
        threading.Thread(target=_updater_loop, daemon=True).start()

    host = "127." + "0.0.1"
    server = ThreadingHTTPServer((host, args.port), M6Handler)
    SERVER_REF["server"] = server
    url = f"http://{host}:{args.port}/"
    print("KOOGLE 모듈 6 (클라이언트 자동 업데이터):", url)
    if not os.environ.get("KOOGLE_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    server.serve_forever()

