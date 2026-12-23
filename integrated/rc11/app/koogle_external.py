# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
import base64, ctypes, http.client, json, re, threading, time, uuid
from pathlib import Path
from urllib.parse import urlencode
toss="openapi.tossinvest.com"

lock = threading.Lock()
music_lock = threading.Lock()
tokens = {}
kis = "openapi.koreainvestment.com"

def post(host, path, data, headers, timeout=15):
    conn = http.client.HTTPSConnection(host,9443 if host==kis else 443,timeout=timeout)
    try:
        form = host==toss and path=="/oauth2/token"
        body = None if data is None else (urlencode(data) if form else json.dumps(data)).encode()
        mime = "application/x-www-form-urlencoded" if form else "application/json; charset=utf-8"
        conn.request("GET" if data is None else "POST",path,body,{"Content-Type":mime, **headers})
        res=conn.getresponse()
        if res.status != 200:
            raise ValueError(res.status)
        return json.loads(res.read(64000000))
    finally:
        conn.close()

def local(handler):
    h=handler.headers
    host=h.get("Host","")
    return (handler.client_address[0]=="127.0.0.1" and
            host in [f"{name}:{handler.server.server_port}" for name in ("localhost","127.0.0.1")] and
            h.get("Origin")=="http://"+host and h.get("X-Koogle")=="manual" and
            h.get_content_type()=="application/json")

def ask(message):
    return ctypes.windll.user32.MessageBoxW(None,message,"KOOGLE · 증권 실계좌",0x10000|0x100|0x30|4)==6

def fail(msg):
    return {"ok":False,"error":msg}

def live(data, credentials, root):
    if not lock.acquire(False):
        return fail("이미 주문 확인 중입니다.")
    sent=False
    try:
        pending=Path(root)/"KIS_pending.txt"  # R5와 같은 설치본의 기존 잠금 유지
        if pending.exists():
            if data.get("action")=="review" and ask("증권사 앱에서 아래 주문의 접수·체결 내역을 확인하셨습니까?\n"+pending.read_text(encoding="utf8")+"\n예를 누르면 잠금만 해제됩니다. 주문 전송이나 취소는 없습니다."):
                pending.unlink()
                return dict(ok=True,message="잠금 해제 완료. 주문 전송 없음.")
            return fail("이전 주문 결과 미확인. 증권사 앱에서 확인 후 잠금을 해제하세요.")
        if data.get("action")=="review":
            return fail("미확인 주문이 없습니다.")
        side,code,q,p=[data.get(k,"") for k in ("side","code","qty","price")]
        if side not in ("buy","sell") or not re.fullmatch("[0-9]{6}",code) or not all(re.fullmatch("[1-9][0-9]{0,8}",n) for n in (q,p)):
            return fail("종목코드 6자리, 수량과 지정가를 양의 정수로 입력하세요.")
        broker=data.get("broker")
        if broker not in ("kis","toss"):
            return fail("증권사를 선택하세요.")
        key,secret,account=credentials()
        if broker=="toss":
            return toss_order(key,secret,account,side,code,q,p,pending)
        if not key or not secret or not re.fullmatch("[0-9]{8}-?[0-9]{2}",account):
            return fail("KIS API 설정에서 실전 앱키, 시크릿, 계좌번호를 저장하세요.")
        acc=account.replace("-","")
        buy=side=="buy"
        info=f"한국투자증권 KRX 현금 {'매수' if buy else '매도'} · 계좌 ****{acc[4:8]}-{acc[8:]}\n종목 {code} · {q}주 × 지정가 {int(p):,}원\n주문금액 {int(q)*int(p):,}원 (세금·수수료 제외)"
        if not ask(info+"\n실제 돈으로 주문합니다. 전송하시겠습니까?"):
            return fail("주문 취소 · 미전송")
        token,expiry=tokens.get((key,secret),("",0))
        if expiry<=time.monotonic():
            auth=post(kis,"/oauth2/tokenP",dict(grant_type="client_credentials",appkey=key,appsecret=secret),{})
            token=auth["access_token"]
            if not token: raise ValueError()
            tokens.pop((key,secret),None)
            tokens[key,secret]=(token,time.monotonic()+int(auth.get("expires_in",3600))-120)
        headers=dict(authorization="Bearer "+token,appkey=key,appsecret=secret,tr_id="TTTC0012U" if buy else "TTTC0011U",custtype="P")
        payload=dict(CANO=acc[:8],ACNT_PRDT_CD=acc[8:],PDNO=code,ORD_DVSN="00",ORD_QTY=q,ORD_UNPR=p,EXCG_ID_DVSN_CD="KRX",SLL_TYPE="" if buy else "01",CNDT_PRIC="")
        with pending.open("x",encoding="utf8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S")+"\n"+info)
        sent=True
        r=post(kis,"/uapi/domestic-stock/v1/trading/order-cash",payload,headers)
        if r.get("rt_cd")=="0":
            number=r["output"]["ODNO"].strip()
            if not number: raise ValueError()
            result=dict(ok=True,message="주문 접수 "+number+" · 체결 여부와 정정·취소는 증권사 앱에서 확인하세요.")
        elif r.get("rt_cd")=="1":
            result=fail("KIS 거절 · "+str(r.get("msg1",""))[:150])
        else: raise ValueError()
        pending.unlink()
        return result
    except Exception:
        return fail("결과 미확인. 재주문하지 말고 증권사 앱에서 확인하세요." if sent else "주문 미전송. 인증 정보와 연결, 폴더 쓰기 권한을 확인하세요.")
    finally:
        lock.release()

def toss_order(key,secret,account,side,code,q,p,pending):
    if not key or not secret or not re.fullmatch(r"[0-9]+(-[0-9]+)*",account):
        return fail("토스 Client ID, Secret과 실제 토스증권 계좌번호를 입력하세요.")
    account=account.replace("-","")
    cache=("toss",key,secret)
    token,expiry=tokens.get(cache,("",0))
    if expiry<=time.monotonic():
        auth=post(toss,"/oauth2/token",dict(grant_type="client_credentials",client_id=key,client_secret=secret),{})
        token=auth["access_token"]
        if not token: raise ValueError()
        tokens[cache]=(token,time.monotonic()+int(auth.get("expires_in",3600))-120)
    headers={"Authorization":"Bearer "+token}
    accounts=post(toss,"/api/v1/accounts",None,headers)["result"]
    matches=[a for a in accounts if str(a.get("accountNo","")).replace("-","")==account and a.get("accountType")=="BROKERAGE"]
    if len(matches)!=1 or not re.fullmatch("[0-9]+",str(matches[0].get("accountSeq",""))):
        return fail("토스 종합매매 계좌가 일치하지 않습니다. 주문 미전송.")
    headers={**headers,"X-Tossinvest-Account":str(matches[0]["accountSeq"])}
    info=f"토스증권 국내 {'매수' if side=='buy' else '매도'} · 계좌 ****{account[-4:]}\n종목 {code} · {q}주 × 지정가 {int(p):,}원\n주문금액 {int(q)*int(p):,}원 (세금·수수료 제외)"
    if not ask(info+"\n실제 돈으로 주문합니다. 전송하시겠습니까?"):
        return fail("주문 취소 · 미전송")
    cid=uuid.uuid4().hex
    order=dict(clientOrderId=cid,symbol=code,side=side.upper(),orderType="LIMIT",quantity=q,price=p)
    with pending.open("x",encoding="utf8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S")+"\n"+info+"\n"+cid)
    try:
        reply=post(toss,"/api/v1/orders",order,headers)["result"]
        number=reply["orderId"].strip()
        if not number or reply.get("clientOrderId")!=cid: raise ValueError()
        pending.unlink()
        return dict(ok=True,message="토스 주문 접수 "+number+" · 체결 및 정정·취소는 토스증권 앱에서 확인하세요.")
    except Exception:
        return fail("토스 주문 결과 미확인. 재주문하지 말고 토스증권 앱을 확인하세요. 요청번호 "+cid)

def music(data,root):
    if not music_lock.acquire(False): return fail("이미 생성 중입니다.")
    try:
        key=data["key"].strip()
        prompt=data["prompt"].strip()
        if not key or not prompt or len(prompt)>12000: return fail("API 키와 12,000자 이하 요청을 확인하세요.")
        r=post("generativelanguage.googleapis.com","/v1beta/models/lyria-4:generateContent",
               {"contents":[{"role":"user","parts":[{"text":prompt}]}]},
               {"x-goog-api-key":key},300)
        for part in r["candidates"][0]["content"]["parts"]:
            a=part.get("inlineData",{})
            if not a.get("mimeType","").startswith("audio/"): continue
            b=base64.b64decode(a["data"],validate=True)
            if b[:4]==b"RIFF" and b[8:12]==b"WAVE": ext=".wav"
            elif b.startswith(b"ID3") or (len(b)>2 and b[0]==255 and b[1]&224==224): ext=".mp3"
            else: continue
            root.mkdir(parents=True,exist_ok=True)
            path=root/("Lyria_"+uuid.uuid4().hex+ext)
            path.write_bytes(b)
            return dict(ok=True,file=path.name)
        raise ValueError()
    except Exception:
        return fail("음악 결과를 받지 못했습니다. Google 키·결제·사용량 및 생성 내역을 확인하세요. 자동 재요청하지 않습니다.")
    finally:
        music_lock.release()
