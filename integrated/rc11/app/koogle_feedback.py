# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
"""Local feedback outbox. No worker, attachments or automatic retries."""
from contextlib import contextmanager
from email.message import EmailMessage
import json, smtplib, ssl, sqlite3, time, uuid

@contextmanager
def db(path):
    c=sqlite3.connect(path.with_suffix('.sqlite3'),timeout=5)
    c.row_factory=sqlite3.Row
    try:
        with c:
            c.execute("CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,subject TEXT,body TEXT,created TEXT,busy INTEGER DEFAULT 0)")
            c.execute("CREATE TABLE IF NOT EXISTS migration(id INTEGER PRIMARY KEY)")
            # Import older drafts once. Never send while migrating.
            if path.exists() and c.execute("INSERT OR IGNORE INTO migration VALUES(1)").rowcount:
                old=json.loads(path.read_text(encoding='utf-8-sig'))
                if not isinstance(old,list):raise ValueError('문의 원본 확인 필요')
                for item in old:
                    if not isinstance(item,dict):continue
                    msg=str(item.get('body') or item.get('message') or '').strip()
                    if msg:
                        c.execute("INSERT INTO outbox(id,subject,body,created) VALUES(?,?,?,?)",(uuid.uuid4().hex,str(item.get('subject') or '이전 문의'),msg,str(item.get('time') or item.get('created_at') or '이전')))
            yield c
    finally:c.close()

def pending(path,cfg):
    with db(path) as c:
        rows=[dict(r) for r in c.execute('SELECT * FROM outbox ORDER BY rowid')]
    return dict(ok=True,receiver=cfg.get('receiver',''),rows=rows)

def submit(path,num,subject,message,loader=None,decrypt=None):
    msg=message.strip()
    if not msg:return dict(ok=False,error='문의 내용을 입력하세요.')
    title=' '.join(subject.splitlines()).strip() or '개선 요청'
    tag='중앙 허브' if not num else f'모듈 {num}'
    uid=uuid.uuid4().hex
    with db(path) as c:
        c.execute("INSERT INTO outbox(id,subject,body,created) VALUES(?,?,?,?)",(uid,f'[RC11 {tag}] {title}',msg,time.strftime('%Y-%m-%d %H:%M:%S')))
    if loader:
        try:return deliver(path,uid,loader(),decrypt)
        except Exception:pass
    return dict(ok=True,queued=True,message='로컬 대기함에 저장했습니다. 허브 개발자 문의에서 발송 여부를 확인하세요.')

def deliver(path,uid,cfg,decrypt):
    sender=cfg.get('sender','').strip()
    receiver=cfg.get('receiver','').strip()
    pw=decrypt(cfg.get('app_pw',''))
    if not sender or not receiver or not pw:
        return dict(ok=True,queued=True,message='메일 설정이 필요합니다. 로컬 대기함에 저장했습니다.')
    with db(path) as c:
        now=int(time.time())
        if not c.execute('UPDATE outbox SET busy=? WHERE id=? AND busy<?',(now,uid,now-300)).rowcount:
            return dict(ok=False,error='처리 중이거나 이미 발송한 문의입니다.')
        row=c.execute('SELECT * FROM outbox WHERE id=?',(uid,)).fetchone()
    accepted=False
    try:
        m=EmailMessage()
        m['From']=sender;m['To']=receiver;m['Subject']=row['subject']
        m['Message-ID']=f'<{uid}@koogle.invalid>'
        m.set_content(row['body'])
        with smtplib.SMTP(cfg.get('smtp_host') or 'smtp.gmail.com',int(cfg.get('smtp_port') or 587),timeout=8) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(sender,pw)
            accepted=not smtp.send_message(m)
    except Exception:
        pass
    with db(path) as c:
        if accepted:c.execute('DELETE FROM outbox WHERE id=?',(uid,))
        else:c.execute('UPDATE outbox SET busy=0 WHERE id=?',(uid,))
    if accepted:return dict(ok=True,queued=False,message='SMTP 서버가 메일을 접수했습니다. 수신 여부는 별도로 확인하세요.')
    return dict(ok=True,queued=True,message='발송을 확인하지 못해 보관했습니다. 중복 방지를 위해 보낸편지함 확인 후 재시도하세요.')
