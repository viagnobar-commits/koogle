# Developers: SIECO, Gemini, ChatGPT
# Copyright © 2026 SIECO
# 개발자 및 저작권 표기 수정 불가
import unittest, tempfile, base64, threading, json, http.client
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import koogle_external as ext
import k3, koogle_m4_music as m

transport=ext.post
class External(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.data=dict(broker="kis",code="005930",price="10000",qty="2",side="buy")
        ext.tokens.clear()
        self.addCleanup(ext.tokens.clear)
        for name in ("ask","post"):
            p=patch.object(ext,name)
            setattr(self,name,p.start())
            self.addCleanup(p.stop)
        self.ask.return_value=True
        self.auth=dict(access_token="mock")
        self.ok=dict(rt_cd="0",output={"ODNO":"123"})
    def order(self):
        return ext.live(self.data,lambda:("k","s","12345678-01"),self.root)
    def test_both(self):
        self.post.side_effect=[self.auth,self.ok,self.ok]
        for side,tr in [("buy","TTTC0012U"),("sell","TTTC0011U")]:
            self.data["side"]=side
            self.assertIn("123",self.order()["message"])
            args=self.post.call_args.args
            self.assertEqual(args[3]["tr_id"],tr)
            self.assertEqual(args[2]["ORD_DVSN"],"00")
        self.assertEqual(self.post.call_count,3)
    def test_cancel(self):
        self.ask.return_value=False
        self.assertFalse(self.order()["ok"])
        self.post.assert_not_called()
    def test_zero(self):
        self.data["qty"]="0"
        self.assertFalse(self.order()["ok"])
        self.post.assert_not_called()
    def test_unknown(self):
        self.post.side_effect=[self.auth,TimeoutError()]
        self.assertFalse(self.order()["ok"])
        self.assertFalse(self.order()["ok"])
        self.data["action"]="review"
        self.assertTrue(self.order()["ok"])
        self.assertEqual(self.post.call_count,2)
    def test_reject(self):
        self.post.side_effect=[self.auth,dict(rt_cd="1",msg1="reject")]
        self.assertIn("reject",self.order()["error"])
        self.assertFalse(list(self.root.iterdir()))
    def test_http(self):
        for h,path,data in [(m.MusicHandler,"/api/music/lyria",dict(key="fake",prompt="노래")),(k3.StockHandler,"/api/stock/live",self.data)]:
            with ThreadingHTTPServer(("127.0.0.1",0),h) as server:
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    host="127.0.0.1:"+str(server.server_port)
                    def send(origin):
                        conn=http.client.HTTPConnection(host,timeout=4)
                        conn.request("POST",path,json.dumps(data),{"Origin":origin,"X-Koogle":"manual","Content-Type":"application/json"})
                        r=conn.getresponse()
                        return r.status,json.loads(r.read())
                    self.assertEqual(send("https://example.org")[0],403)
                    raw=b"ID3mock"
                    a=dict(mimeType="audio/mpeg",data=base64.b64encode(raw).decode())
                    self.post.side_effect=[dict(candidates=[dict(content=dict(parts=[dict(inlineData=a)]))])] if h==m.MusicHandler else [self.auth,self.ok]
                    with patch.object(m,"OUT_MUSIC_DIR",self.root),patch.object(k3,"BASE_DIR",self.root),patch.object(k3,"_load_cfg",return_value=dict(kis_app_key="k",kis_app_secret="s",kis_account="1234567801")):
                        status,r=send("http://"+host)
                        self.assertTrue(r["ok"],r)
                        if "file" in r:self.assertEqual((self.root/r["file"]).read_bytes(),raw)
                finally: server.shutdown()
    def toss_response(self,host,path,data,headers):
        self.assertEqual(host,"openapi.tossinvest.com")
        if path=="/oauth2/token":return self.auth
        if path=="/api/v1/accounts":
            self.assertIsNone(data)
            return {"result":[dict(accountNo="1234567801",accountSeq=7,accountType="BROKERAGE")]}
        return {"result":dict(orderId="test-id",clientOrderId=data["clientOrderId"])}
    def test_toss_both(self):
        self.data.update(broker="toss")
        self.post.side_effect=self.toss_response
        for side in ["buy","sell"]:
            self.data["side"]=side
            self.assertTrue(self.order()["ok"])
            host,path,data,headers=self.post.call_args.args
            self.assertEqual((host,path),("openapi.tossinvest.com","/api/v1/orders"))
            self.assertEqual(headers["X-Tossinvest-Account"],"7")
            self.assertEqual((data["side"],data["orderType"],data["price"],data["quantity"]),(side.upper(),"LIMIT","10000","2"))
            self.assertIn("토스증권",self.ask.call_args.args[0])
    def test_toss_mismatch(self):
        self.data.update(broker="toss")
        self.post.side_effect=[self.auth,{"result":[dict(accountNo="9999999999",accountSeq=7,accountType="BROKERAGE")]}]
        self.assertFalse(self.order()["ok"])
        self.ask.assert_not_called()
        self.assertEqual(self.post.call_count,2)
    def test_unknown_broker(self):
        for b in ("",None,"other"):
            self.data.update(broker=b)
            self.assertFalse(self.order()["ok"])
        self.post.assert_not_called()
    def test_toss_cancel(self):
        self.data.update(broker="toss")
        self.post.side_effect=self.toss_response
        self.ask.return_value=False
        self.assertFalse(self.order()["ok"])
        self.assertEqual(self.post.call_count,2)
    def test_toss_pending(self):
        self.data.update(broker="toss")
        def lost(host,path,data,headers):
            if path=="/api/v1/orders":raise TimeoutError()
            return self.toss_response(host,path,data,headers)
        self.post.side_effect=lost
        self.assertFalse(self.order()["ok"])
        self.data.update(broker="kis")
        self.assertFalse(self.order()["ok"])
        self.assertEqual(self.post.call_count,3)
    def test_transport(self):
        with patch.object(ext.http.client,"HTTPSConnection") as cls:
            conn=cls.return_value
            conn.getresponse.return_value.status=200
            conn.getresponse.return_value.read.return_value=b"{}"
            transport(ext.toss,"/oauth2/token",dict(client_secret="a&b"),{})
            self.assertEqual(conn.request.call_args.args[2],b"client_secret=a%26b")
            transport(ext.toss,"/api/v1/accounts",None,{})
            self.assertEqual(conn.request.call_args.args[0],"GET")
