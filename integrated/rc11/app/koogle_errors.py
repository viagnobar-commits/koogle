"""KOOGLE RC5 · 모듈별 오류 처리. 요청 본문, 인수, 경로 및 예외 원문은 기록하지 않는다."""
import base64
import errno
import functools
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import threading
import traceback
from datetime import datetime
from urllib.error import URLError

ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "logs"
LOCK = threading.RLock()
MODULE = "koogle"
HELP = {
    "K101": (400,"입력 형식이나 값이 잘못되었습니다. 필수 항목과 숫자 범위를 확인하세요."),
    "K102": (413,"요청 크기가 허용 범위를 넘었습니다. 입력 자료 크기를 줄이세요."),
    "K103": (408,"요청 수신 시간이 초과됐습니다. 연결 상태를 확인하세요."),
    "K201": (409,"포트를 사용 중입니다. 이미 실행 중인 쿠글 창과 콘솔을 확인하세요."),
    "K202": (503,"모듈 파일이 없거나 시작하지 못했습니다. KOOGLE_CHECK.bat와 해당 모듈 로그를 확인하세요."),
    "K203": (503,"외부 연결에 실패했습니다. 네트워크와 서비스 상태를 확인하세요."),
    "K301": (500,"파일 접근 권한이 없습니다. 현재 폴더의 쓰기 권한을 확인하세요."),
    "K302": (507,"저장 공간이 부족합니다. 여유 공간을 확인하세요."),
    "K303": (500,"파일 또는 장치 오류입니다. 압축 해제 상태와 저장 위치를 확인하세요."),
    "K304": (500,"설정을 읽을 수 없습니다. 원본을 보존하고 해당 JSON 파일과 백업을 확인하세요."),
    "K305": (500,"기존 키를 확인할 수 없습니다. 키 파일을 보존하고 원래 키의 백업을 확인하세요."),
    "K401": (503,"DB가 사용 중입니다. 중복 실행을 확인하고 처리 결과를 먼저 조회하세요."),
    "K402": (500,"DB 오류입니다. 작업을 중지하고 DB 원본과 백업 상태를 확인하세요."),
    "K501": (500,"자동매매 점검 중 오류로 자동 실행을 중지했습니다. 잔액과 거래 이력을 확인하세요."),
    "K900": (500,"예상하지 못한 오류입니다. 처리 결과와 logs 폴더를 확인하세요."),
}

class Fault(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)

def classify(exc):
    if isinstance(exc, Fault):
        return exc.code
    if isinstance(exc, sqlite3.Error):
        number = (getattr(exc,"sqlite_errorcode",0) or 0) & 255
        if number in (5,6) or "locked" in str(exc).lower():
            return "K401"
        return "K302" if number == 13 else "K402"
    if isinstance(exc, (TimeoutError,URLError,ConnectionError)):
        return "K203"
    if isinstance(exc, PermissionError):
        return "K301"
    if isinstance(exc, OSError):
        if exc.errno == errno.EADDRINUSE or getattr(exc,"winerror",None)==10048:
            return "K201"
        return "K302" if exc.errno==errno.ENOSPC else "K303"
    if isinstance(exc, (ValueError,OverflowError)):
        return "K101"
    return "K900"

def report(exc, stage, code=None):
    code = code or classify(exc)
    status, tip = HELP[code]
    frames = traceback.extract_tb(exc.__traceback__)
    line = frames[-1].lineno if frames else 0
    event = dict(time=datetime.now().astimezone().isoformat(timespec="seconds"),
                 module=MODULE, stage=stage, code=code, kind=type(exc).__name__, line=line)
    message = f"[{MODULE} {code}] {tip}"
    try:
        with LOCK:
            LOG_DIR.mkdir(exist_ok=True)
            path = LOG_DIR / (MODULE+".log")
            if path.exists() and path.stat().st_size >= 512*1024:
                os.replace(path,path.with_suffix(".log.1"))
            with path.open("a",encoding="utf-8") as fp:
                fp.write(json.dumps(event)+"\n")
    except Exception:
        message += " 로그 저장도 실패했습니다."
    try:
        print(message,file=sys.stderr,flush=True)
    except Exception:
        pass
    return status, {"ok":False,"error":message,"code":code}

def install(filename):
    global MODULE
    MODULE = Path(filename).stem
    def main_hook(t,e,tb):
        if not issubclass(t,KeyboardInterrupt):
            report(e,"startup")
    sys.excepthook = main_hook
    threading.excepthook = lambda a: report(a.exc_value,"thread") if a.exc_type is not SystemExit else None

def request(fn):
    @functools.wraps(fn)
    def guarded(handler):
        try:
            return fn(handler)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            handler.close_connection = True
        except Exception as exc:
            handler.close_connection = True
            status,body = report(exc,fn.__name__)
            if not getattr(handler,"_reply_started",False):
                try:
                    handler._json(status,body)
                except OSError:
                    pass
    return guarded

def reject_constant(value):
    raise Fault("K101")

def finite(value):
    n = float(value)
    if not math.isfinite(n):
        raise Fault("K101")
    return n

def body(handler,limit):
    lengths = handler.headers.get_all("Content-Length",[])
    if len(lengths)!=1 or handler.headers.get("Transfer-Encoding") is not None:
        raise Fault("K101")
    raw = lengths[0]
    if not raw.isascii() or not raw.isdecimal() or len(raw)>12:
        raise Fault("K101")
    size = int(raw)
    if size>limit:
        raise Fault("K102")
    try:
        data = handler.rfile.read(size)
    except TimeoutError:
        raise Fault("K103") from None
    if len(data)!=size:
        raise Fault("K101")
    try:
        obj = json.loads(data.decode("utf-8") or "{}",parse_constant=reject_constant,parse_float=finite)
    except (ValueError,RecursionError):
        raise Fault("K101") from None
    if not isinstance(obj,dict):
        raise Fault("K101")
    return obj

def write_json(path,data):
    payload=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False).encode("utf-8")
    with LOCK:
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,prefix=".koogle-") as f:
                temp=Path(f.name)
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp,path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

def vault(path):
    with LOCK:
        if not path.exists():
            # 보관된 암호화 설정이 있는 경우 새 키로 바꾸지 않는다.
            for cfg in path.parent.glob("koogle*.json"):
                if b"ENC1:" in cfg.read_bytes():
                    raise Fault("K305")
            try:
                with path.open("xb") as f:
                    f.write(base64.urlsafe_b64encode(secrets.token_bytes(32)))
                    f.flush()
                    os.fsync(f.fileno())
            except FileExistsError:
                pass
        try:
            raw=base64.b64decode(path.read_bytes().strip(),altchars=b"-_",validate=True)
            if len(raw)==32:
                return raw
        except ValueError:
            pass
        raise Fault("K305")

START_LOCK = threading.Lock()
def serial_start(fn):
    @functools.wraps(fn)
    def wrapped(*args,**kwargs):
        with START_LOCK:
            return fn(*args,**kwargs)
    return wrapped
