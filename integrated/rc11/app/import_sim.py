# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
"""RC10의 모의 DB를 비어 있는 새 폴더로만 복사한다."""
from pathlib import Path
import os, sqlite3, tempfile, shutil, sys
from contextlib import closing

def transfer(src,dest):
    src=Path(src).resolve()
    if src.is_dir():
        if (src/'app').is_dir(): src=src/'app'
        src=src/'koogle_k3_stock.sqlite3'
    if not src.is_file():raise ValueError('이전 쿠글 폴더에서 모의 DB를 찾지 못했습니다.')
    if any(Path(str(dest)+s).exists() for s in ('','-wal','-shm')):
        raise FileExistsError('새 폴더에 이미 DB가 있습니다. 덮어쓰지 않습니다.')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        snapshot=Path(tmp)/'copy.db'
        with closing(sqlite3.connect(src.as_uri()+'?mode=ro',uri=True)) as old, closing(sqlite3.connect(snapshot)) as new:
            old.backup(new)
            new.execute('PRAGMA journal_mode=DELETE')
            if new.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('이전 DB 점검 실패')
            if not new.execute("SELECT cash FROM sim_wallet WHERE mode='sim'").fetchone():raise ValueError('모의계좌가 없습니다.')
            if new.execute("SELECT 1 FROM positions WHERE mode!='sim'").fetchone():raise ValueError('모의 전용 DB만 지원합니다.')
            n=new.execute("SELECT count(*) FROM positions WHERE mode='sim' AND qty>0").fetchone()[0]
        with snapshot.open('rb') as a,dest.open('xb') as b:
            try:
                shutil.copyfileobj(a,b)
                b.flush()
                os.fsync(b.fileno())
            except Exception:
                b.close()
                dest.unlink()
                raise
    return n

if __name__=='__main__':
    try:
        print('이전 쿠글과 새 쿠글을 모두 종료하세요. 이전 RC10 폴더를 이 창에 끌어놓고 Enter를 누르세요.')
        folder=input().strip().strip('"')
        if not folder:sys.exit(1)
        n=transfer(folder,Path(__file__).resolve().with_name('koogle_k3_stock.sqlite3'))
        print('복사 완료. 모의 보유 종목',n,'개')
    except (OSError, ValueError,sqlite3.Error) as exc:
        print('가져오지 못했습니다. RC10 폴더와 새 폴더를 확인하세요.',exc)
        sys.exit(1)
