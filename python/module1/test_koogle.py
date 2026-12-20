# -*- coding: utf-8 -*-
# Copyright (c) 2026 SIECO
# SPDX-License-Identifier: MPL-2.0
"""KOOGLE 모듈 1 회귀 테스트: 외부 인터넷과 API 키 없이 실행."""
import importlib
import json
import base64
import shutil
import ssl
import subprocess
from pathlib import Path
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit, parse_qs
try:
    import KOOGLE_Module1_v1_7_1 as k
except ModuleNotFoundError as exc:
    if exc.name!="KOOGLE_Module1_v1_7_1": raise
    import koogle as k


class FixtureYaCy(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        p=urlsplit(self.path)
        if p.path=="/large":
            body=b"x"*2048
            self.send_response(200);self.send_header("Content-Type","text/plain");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body);return
        if p.path=="/cp949":
            body="한국어 뉴스 본문".encode("cp949")
            self.send_response(200);self.send_header("Content-Type","text/plain; charset=cp949");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body);return
        if p.path=="/redirect_same":
            self.send_response(302);self.send_header("Location","/yacysearch.json?query=redirected");self.end_headers();return
        if p.path=="/redirect":
            self.send_response(302);self.send_header("Location","http://example.com");self.end_headers();return
        if p.path!="/yacysearch.json":
            self.send_error(404);return
        q=parse_qs(p.query)
        if q.get("query")==["empty"]:
            items=[]
        else:
            items=[{"link":"https://example.com/article","title":"반도체 산업",
                    "description":"반도체 수출이 증가했습니다. 투자가 확대되었습니다."}]
        body=json.dumps({"channels":[{"items":items}],"query":q,"host":self.headers.get("Host","")},ensure_ascii=False).encode()
        self.send_response(200);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)


class ModuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.setup=patch.multiple(k,DB_PATH=self.root/"test.sqlite3",LOCAL_REPO_DIR=self.root/"sources",SESSION=k.Session(),_KIWI=None,_KIWI_CHECKED=True)
        self.setup.start();self.addCleanup(self.setup.stop)
        self.a=k.SESSION.register("local://sources/a","A","반도체 수출 증가. 자동차 생산 확대.","local_repo","full")
        self.b=k.SESSION.register("local://sources/b","B","반도체 수출 감소. 배터리 투자 확대.","local_repo","full")
        self.c=k.SESSION.register("local://sources/c","C","의료 연구 지원.","local_repo","full")

    def evaluate(self,expr,prompt=""):
        return k.evaluate_logic_nlp(expr,prompt)
    def result(self,d):
        return k.SESSION.lookup(d["result_id"])
    def test_and(self):
        d=self.evaluate("K-0001 AND K-0002")
        self.assertIn("반도체",d["keywords"]);self.assertIn("수출",d["keywords"]);self.assertNotIn("자동차",d["keywords"])
        self.assertEqual({r["id"] for r in d["evidence"]},{"K-0001","K-0002"})
    def test_or_union(self):
        d=self.evaluate("K-0001 OR K-0002")
        self.assertTrue({"자동차","배터리","반도체"}.issubset(self.result(d).terms))
    def test_eor(self):
        d=self.evaluate("K-0001 XOR K-0002")
        self.assertNotIn("반도체",self.result(d).terms);self.assertIn("자동차",self.result(d).terms)
    def test_not(self):
        d=self.evaluate("K-0001 NOT K-0002")
        self.assertNotIn("반도체",self.result(d).terms);self.assertIn("자동차",self.result(d).terms)
        self.assertTrue(all(r["id"]=="K-0001" for r in d["evidence"]))
    def test_group_and_precedence(self):
        d=self.evaluate("(K-0001 OR K-0002) NOT K-0002")
        e=self.evaluate("K-0001 NOT K-0002")
        self.assertEqual(set(self.result(d).terms),set(self.result(e).terms))
        tree,_,_=k.parse_expr("K-0001 OR K-0002 AND K-0003")
        self.assertEqual(tree,("OR","K-0001",("AND","K-0002","K-0003")))
    def test_empty_and(self):
        d=self.evaluate("K-0001 AND K-0003","자동차")
        self.assertEqual(d["keywords"],[]);self.assertEqual(d["evidence"],[])
    def test_invalid_grammar(self):
        for expr in ["K-0001 AND","(K-0001 OR K-0002","K-0001)","K-0001 K-0002","K-0001 + K-0002","NOT K-0001","K-0001 AND OR K-0002","K-0001 AND K-0001 OR K-0002 NOT K-0003","K-0000","K-0001 AND junk K-0002"]:
            with self.subTest(expr=expr),self.assertRaises(k.UserError): self.evaluate(expr)
        self.assertFalse(k.SESSION.results)
    def test_natural_and(self):
        d=self.evaluate("","K-0001과 K-0002의 공통점을 알려줘")
        self.assertEqual(d["expr"],"K-0001 AND K-0002")
    def test_natural_selected(self):
        d=k.evaluate_logic_nlp("","두 문서를 통합해서 요약해줘",["K-0001","K-0002"])
        self.assertEqual(d["expr"],"K-0001 OR K-0002")
    def test_natural_compare(self):
        d=self.evaluate("","K-0001과 K-0002의 공통점과 차이점을 비교해줘")
        self.assertIn("반도체",d["comparison"]["common"])
        self.assertIn("자동차",d["comparison"]["exclusive"][0]["keywords"])
        self.assertEqual(d["expr"],"K-0001 OR K-0002")
    def test_natural_exclusion_direction(self):
        d=self.evaluate("","K-0002를 제외하고 K-0001을 요약해줘")
        self.assertEqual(d["expr"],"K-0001 NOT K-0002")
    def test_natural_ambiguous(self):
        for p in ["공통점 알려줘","K-0001과 K-0002 공통점과 통합","K-0001과 K-0002 제외","K-0001 차이점"]:
            with self.subTest(p=p),self.assertRaises(k.UserError): self.evaluate("",p)
    def test_result_reuse(self):
        r=self.evaluate("K-0001 AND K-0002")
        result=self.evaluate(r["result_id"]+" OR K-0003")
        self.assertIn("의료",result["keywords"]);self.assertNotIn("자동차",self.result(result).terms)
    def test_stale_id_never_db_id(self):
        k.store_doc("https://example.com/old","old","테스트", "web","snippet")
        with patch.object(k,"SESSION",k.Session()):
            with self.assertRaises(k.UserError): self.evaluate("K-0001")
    def test_id_stable(self):
        d=k.SESSION.register("https://example.com/a?utm_source=x","title","text","web","snippet")
        e=k.SESSION.register("https://example.com/a","title","본문","web","full")
        self.assertEqual(d.id,e.id);self.assertEqual(e.quality,"full")
        f=k.SESSION.register("https://example.com/a","title","낡은 발췌","web","snippet")
        self.assertEqual(f.body,"본문")
    def test_snapshot_unchanged(self):
        r=self.evaluate("K-0001")
        k.SESSION.register(self.a.url,self.a.title,"다른 새 문서",self.a.kind,"full")
        self.assertIn("자동차",self.result(r).terms)
    def test_demo_metadata_not_evidence(self):
        k.create_demo_sources()
        rows=k.unified_search("",mode="saved")["rows"]
        ids=[r["koogle_id"] for r in rows]
        d=k.evaluate_logic_nlp(" AND ".join(ids))
        self.assertNotIn("아닙니다",d["keywords"])
        self.assertTrue(all("실제 뉴스가 아닙니다" not in r["sentence"] for r in d["evidence"]))
        self.assertIn("실제 뉴스가 아닙니다",k.SESSION.lookup(ids[0]).body)

    def test_demo_no_overwrite(self):
        k.create_demo_sources()
        files=list(k.LOCAL_REPO_DIR.glob("KOOGLE_DEMO_*"))
        self.assertEqual(len(files),2)
        files[0].write_text("사용자 수정 문서",encoding="utf-8")
        k.create_demo_sources()
        self.assertEqual(files[0].read_text(encoding="utf-8"),"사용자 수정 문서")
    def test_local_documents(self):
        k.LOCAL_REPO_DIR.mkdir()
        (k.LOCAL_REPO_DIR/"자료.txt").write_text("반도체 산업 관련 투자입니다.",encoding="utf-8")
        (k.LOCAL_REPO_DIR/"other.txt").write_text("의료 뉴스",encoding="utf-8")
        d=k.unified_search("반도체",mode="saved")
        self.assertEqual(len(d["rows"]),1);self.assertEqual(d["rows"][0]["quality"],"full")
        (k.LOCAL_REPO_DIR/"자료.txt").unlink()
        self.assertFalse(k.unified_search("반도체",mode="saved")["rows"])
    def test_html_and_sentences(self):
        t,b=k.extract_page("<html><head><title>문서</title></head><body><nav>광고</nav><article><p>반도체 수출은 10.2% 증가했습니다. 다음 문장이 있습니다.</p><p>이 문서에서는 숫자를 확인합니다.</p><script>evil()</script></article></body></html>")
        self.assertEqual(t,"문서");self.assertNotIn("evil",b);self.assertNotIn("광고",b);self.assertEqual(len(k.split_sentences(b)),3)
    def test_ddg_redirect_link(self):
        p=k.DuckDuckGoParser();p.feed('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">제목</a><a class="result__snippet">설명 <b>본문</b></a>')
        self.assertEqual(p.results[0]["url"],"https://example.com/a");self.assertEqual(p.results[0]["summary"],"설명 본문")
    def test_rss(self):
        raw='<rss><channel><item><title><![CDATA[한국 & 뉴스]]></title><link>https://example.com/a</link><description><![CDATA[<b>수출</b> 증가]]></description><source>매체</source></item></channel></rss>'
        with patch.object(k,"_fetch",return_value=(raw,"https://example.com")):
            r=k._fetch_google_news("반도체")[0]
        self.assertEqual(r["title"],"한국 & 뉴스");self.assertEqual(r["publisher"],"매체");self.assertEqual(r["summary"],"수출 증가")
    def test_failed_live_not_fake(self):
        with patch.multiple(k,_fetch_google_news=lambda q:[],_fetch_bing_news=lambda q:[],_fetch_duckduckgo_web=lambda q:[],_fetch_wikipedia=lambda q:[],LOCAL_YACY_URL="",LOCAL_SEARXNG_URL=""):
            d=k.unified_search("없는 검색어")
        self.assertEqual(d["rows"],[]);self.assertEqual(d["live_count"],0);self.assertEqual(len(d["links"]),4)
        self.assertTrue(all("koogle_id" not in p for p in d["links"]))
    def test_snippet_failure_is_visible(self):
        doc=k.SESSION.register("https://example.com/a","제목","반도체 수출 증가","web","snippet")
        with patch.object(k,"_fetch",side_effect=k.FetchError("시험 실패")):
            d=self.evaluate(doc.id)
        self.assertEqual(d["sources"][0]["quality"],"snippet");self.assertTrue(d["warnings"])
    def test_private_address_blocked(self):
        with self.assertRaises(k.FetchError): k._fetch("http://127.0.0.1/")
        with self.assertRaises(k.FetchError): k._fetch("file:///etc/passwd")
        self.assertFalse(k.public_ip("100.64.0.1"));self.assertFalse(k.public_ip("::ffff:127.0.0.1"))
    def test_local_yacy_fixture(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),FixtureYaCy)
        self.addCleanup(server.server_close)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.shutdown)
        endpoint=f"http://127.0.0.1:{server.server_port}/yacysearch.json"
        with patch.object(k,"LOCAL_YACY_URL",endpoint):
            self.assertTrue(k.check_yacy()["connected"])
            d=k.unified_search("반도체",mode="yacy")
            self.assertEqual(d["live_count"],1);self.assertEqual(d["rows"][0]["source_kind"],"yacy")
            self.assertEqual(k._fetch_yacy("empty"),[])
            raw,_=k._fetch(endpoint+"?query=hello",allow_local=True)
            self.assertIn("channels",json.loads(raw))
            with self.assertRaises(k.FetchError): k._fetch(endpoint.replace("/yacysearch.json","/redirect"),allow_local=True)
    def test_xnor_two_operands(self):
        d=self.evaluate("K-0001 EAND K-0002")
        e=self.evaluate("K-0001 AND K-0002")
        self.assertEqual(set(self.result(d).terms),set(self.result(e).terms))
        self.assertEqual(d["steps"][0]["operation"],"EAND")
    def test_xnor_scope_third_operand(self):
        d=self.evaluate("(K-0001 EAND K-0002) OR K-0003")
        self.assertIn("의료",self.result(d).terms)
        self.assertIn("3개",d["steps"][0]["description"])
        self.assertIn("양쪽 모두에 없는",d["steps"][0]["description"])
    def test_unary_not_compatibility(self):
        a=self.evaluate("K-0001 AND NOT K-0002")
        b=self.evaluate("K-0001 NOT K-0002")
        self.assertEqual(set(self.result(a).terms),set(self.result(b).terms))
        self.assertTrue(all(r["id"]=="K-0001" for r in a["evidence"]))
    def test_narrative_cites_real_evidence(self):
        d=self.evaluate("K-0001 AND K-0002")
        refs={x["evidence_id"]:x for x in d["evidence"]}
        self.assertTrue(d["narrative"]["paragraphs"])
        self.assertTrue(d["pairs"])
        self.assertTrue(any(x["kind"]=="차이 확인 필요" for x in d["pairs"]))
        for item in d["narrative"]["documents"]:
            for key in item["references"]:
                self.assertEqual(refs[key]["id"],item["id"])
                self.assertIn(refs[key]["sentence"],item["text"])
        self.assertIn("상반된 방향 표현", d["report"])
        self.assertIn("local://sources/a",d["report"])
    def test_empty_no_invented_summary(self):
        d=self.evaluate("K-0001 AND K-0003")
        self.assertFalse(d["narrative"]["highlights"])
        self.assertIn("찾지 못했습니다",d["narrative"]["paragraphs"][0])
        self.assertTrue(all(not x["references"] for x in d["narrative"]["documents"]))
    def test_signals_and_report_size(self):
        doc=k.SESSION.register("local://sources/plans","계획 문서","정부는 투자가 늘지 않았다고 밝혔다. 내년에 10% 확대할 계획이다."+ " 추가 연구를 지원한다."*20,"local_repo","full")
        d=k.evaluate_logic_nlp(doc.id,detail="brief")
        self.assertLessEqual(len(d["evidence"]),3)
        flags={flag for e in d["evidence"] for flag in e["signals"]}
        self.assertIn("부정·제한",flags);self.assertIn("계획·전망",flags)
        self.assertTrue(any("10%" in e["numbers"] for e in d["evidence"]))
    def test_github_read_only(self):
        local=Path(k.__file__).read_bytes()
        raw=json.dumps(dict(type="file",encoding="base64",content=base64.b64encode(local).decode(),sha="test"))
        with patch.object(k,"_fetch",return_value=(raw,"https://api.github.com")) as mock:
            result=k.check_github_update()
            self.assertEqual(result["state"],"same")
            self.assertIn("python/module1/koogle.py", mock.call_args.args[0])
        raw=json.dumps(dict(type="file",encoding="base64",content=base64.b64encode(b"other").decode(),sha="test"))
        with patch.object(k,"_fetch",return_value=(raw,"https://api.github.com")):
            self.assertEqual(k.check_github_update()["state"],"different")
        self.assertEqual(Path(k.__file__).read_bytes(),local)
        with patch.object(k,"_fetch",side_effect=k.FetchError("외부 사이트 HTTP 404")):
            self.assertEqual(k.check_github_update()["state"],"missing")
    def test_fetch_mode_fallback(self):
        with patch.multiple(k,FETCH_MODE="auto",_load_requests=lambda:None):
            self.assertEqual(k.active_fetch_mode(),"stdlib")
            with patch.object(k,"_fetch_stdlib",return_value=("OK","https://example.com")) as f:
                self.assertEqual(k._fetch("https://example.com")[0],"OK")
                f.assert_called_once()
        with patch.multiple(k,FETCH_MODE="requests",_load_requests=lambda:None):
            with self.assertRaises(k.FetchError): k.active_fetch_mode()
    @unittest.skipUnless(k._load_requests() is not None,"requests 미설치")
    def test_requests_redirect_size_charset_and_origin(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),FixtureYaCy)
        self.addCleanup(server.server_close)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.shutdown)
        endpoint=f"http://localhost:{server.server_port}"
        with patch.object(k,"FETCH_MODE","requests"):
            raw,final=k._fetch(endpoint+"/redirect_same",allow_local=True)
            self.assertEqual(json.loads(raw)["query"]["query"],["redirected"])
            self.assertEqual(json.loads(raw)["host"],f"localhost:{server.server_port}")
            self.assertEqual(k._fetch(endpoint+"/cp949",allow_local=True)[0],"한국어 뉴스 본문")
            with self.assertRaises(k.FetchError): k._fetch(endpoint+"/redirect",allow_local=True)
            with self.assertRaises(k.FetchError): k._fetch(endpoint+"/yacysearch.json")
            with patch.object(k,"MAX_DOWNLOAD",1024):
                with self.assertRaisesRegex(k.FetchError,"크기"): k._fetch(endpoint+"/large",allow_local=True)
            with self.assertRaisesRegex(k.FetchError,"HTTP 404"): k._fetch(endpoint+"/missing",allow_local=True)
    @unittest.skipUnless(k._load_requests() is not None and shutil.which("openssl"),"requests 또는 openssl 미설치")
    def test_requests_tls_certificate_host_validation(self):
        cert=self.root/"cert.pem";key=self.root/"key.pem"
        subprocess.run([shutil.which("openssl"),"req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost",
                        "-keyout",str(key),"-out",str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        server=ThreadingHTTPServer(("127.0.0.1",0),FixtureYaCy)
        server.handle_error=lambda *args: None  # 의도적인 인증서 불일치 시험의 서버 측 소켓 로그만 생략
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
        server.socket=context.wrap_socket(server.socket,server_side=True)
        self.addCleanup(server.server_close)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();self.addCleanup(server.shutdown)
        endpoint=f"https://localhost:{server.server_port}/yacysearch.json"
        raw,_=k._fetch_requests(endpoint,allow_local=True,_test_ca=cert)
        self.assertTrue(json.loads(raw)["channels"])
        with self.assertRaisesRegex(k.FetchError,"인증서"):
            k._fetch_requests(endpoint.replace("localhost","127.0.0.1"),allow_local=True,_test_ca=cert)
        with self.assertRaisesRegex(k.FetchError,"인증서"):
            k._fetch_requests(endpoint,allow_local=True)
    def test_http_real_server(self):
        server=k.make_server(0);self.addCleanup(server.server_close)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start();self.addCleanup(server.shutdown)
        base=f"http://127.0.0.1:{server.server_port}"
        def post(path,obj,token=k.SESSION_ID,extra=None):
            h={"Content-Type":"application/json","X-Koogle-Session":token}
            h.update(extra or {})
            req=Request(base+path,data=json.dumps(obj).encode(),headers=h,method="POST")
            with urlopen(req,timeout=5) as r: return r.status,json.load(r)
        with urlopen(base+"/",timeout=5) as r: self.assertIn("KOOGLE WWW v1.7.1",r.read().decode())
        with urlopen(base+"/api/health",timeout=5) as r: self.assertEqual(json.load(r)["session"],k.SESSION_ID)
        _,d=post("/api/logic",{"expr":"K-0001 AND K-0002"});self.assertTrue(d["evidence"]);self.assertTrue(d["narrative"]["paragraphs"]);self.assertTrue(d["steps"])
        _,d=post("/api/document",{"id":"K-0001"});self.assertEqual(d["quality"],"full")
        for obj,token,extra,code in [
            ({"expr":"K-0001 AND"} ,k.SESSION_ID,None,422),
            ({"expr":"K-0001"},"old",None,409),
            ({"expr":"K-0001"},k.SESSION_ID,{"Origin":"https://evil.example"},403)]:
            with self.assertRaises(HTTPError) as exc: post("/api/logic",obj,token,extra)
            self.assertEqual(exc.exception.code,code)


if __name__=="__main__":
    unittest.main(verbosity=2)
