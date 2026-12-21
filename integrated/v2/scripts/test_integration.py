import importlib.util,sys,tempfile,secrets,json,threading,io,os,re,subprocess
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import http.client
spec=importlib.util.spec_from_file_location("koogle_full",str(Path(__file__).resolve().parents[1]/"k.py"))
k=importlib.util.module_from_spec(spec);sys.modules[spec.name]=k;spec.loader.exec_module(k)
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    k.BASE_DIR=root/"data";k.BASE_DIR.mkdir();k.LOCAL_REPO_DIR=k.BASE_DIR/"sources";k.LOCAL_REPO_DIR.mkdir()
    k.DB_PATH=k.BASE_DIR/"koogle_private_v1.sqlite3"
    store=k.AuthStore(root/"security")
    user,password=secrets.token_urlsafe(8),secrets.token_urlsafe(8)
    store.initialize(user,password)
    master=k.private_key(store,k.DB_PATH);k.VAULT=k.DocumentVault(master)
    with k.database(): pass
    server=k.make_server(0,auth_store=store)
    server.portal=k.PortalBackend(store,master)
    backend=server.portal
    node_pid=backend.process.pid
    node_port=backend.port
    t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    base=f"http://127.0.0.1:{server.server_port}"
    cookie="";csrf=""
    def request(path,method="GET",data=None,headers=None,auth=True):
        head=dict(headers or {})
        if auth and cookie: head["Cookie"]=cookie
        if auth and csrf and method not in ("GET","HEAD"):head["X-Koogle-Session"]=csrf
        if isinstance(data,dict):head["Content-Type"]="application/json";data=json.dumps(data).encode()
        req=Request(base+path,data=data,method=method,headers=head)
        with urlopen(req,timeout=65) as r:return r.status,r.headers,r.read()
    try:
        assert "보안 로그인" in request("/")[2].decode()
        for route in ("/api/transfers","/api/portal/memo","/api/health","/api/markets"):
            try:request(route,auth=False)
            except HTTPError as e:assert e.code==401,(route,e.code)
            else:raise AssertionError(route)
        c=http.client.HTTPConnection("127.0.0.1",node_port,timeout=4);c.request("GET","/");r=c.getresponse();assert r.status==403;c.close()
        status,headers,body=request("/api/auth/login","POST",{"user":user,"password":password},{"X-Koogle-Login":"1"})
        cookie=headers["Set-Cookie"].split(";",1)[0]
        csrf=json.loads(request("/api/health")[2])["session"]
        markers={
            "/":"오늘의 뉴스와 생활 정보", "/module1":"통합결과", "/search-page":"웹 페이지별 검색",
            "/news/world":"국제 뉴스", "/news/domestic":"국내 뉴스", "/news/breaking":"사건·사고·재난",
            "/music":"Python 음악 스튜디오", "/music-studio":"오프라인 합성 음악",
            "/video":"YouTube", "/files":"업로드", "/markets":"모의 매매", "/ai":"멀티 AI",
            "/work":"업무", "/apps":"Google 앱", "/mail":"메일", "/memo":"암호화 저장",
            "/weather":"날씨", "/support":"고객지원", "/help":"도움말", "/browse":"인터넷 주소"
        }
        for route,marker in markers.items():
            print("Checking",route,flush=True);status,_,body=request(route);assert status==200 and marker in body.decode(),(route,marker)
            if route!="/module1": assert csrf.encode() in body and backend.token.encode() not in body and backend.key.hex().encode() not in body,route
            # Save rendered scripts for Node syntax validation without rendering credentials outside temp.
            if route not in ("/module1",):
                for i,script in enumerate(re.findall(r"<script(?: [^>]*)?>(.*?)</script>",body.decode(),re.S)):
                    file=root/"temp_script.js";file.write_text(script)
                    r=subprocess.run(["node","--check",str(file)],capture_output=True,text=True)
                    assert r.returncode==0,(route,i,r.stderr[:250])
        print("PASS authenticated home and 19 routes; original UI scripts parse; backend direct access denied")
        # CSRF: authenticated cookie without the session header is not sufficient.
        try:request("/api/ai/status","POST",{"provider":"openai"},{"Cookie":cookie},auth=False)
        except HTTPError as e:assert e.code==409
        else:raise AssertionError("CSRF")
        assert json.loads(request("/api/ai/status","POST",{"provider":"openai"})[2])["ok"]
        marker=secrets.token_hex(24)
        assert request("/api/portal/memo","POST",{"memo":marker})[0]==200
        assert json.loads(request("/api/portal/memo")[2])["memo"]==marker
        raw=(store.directory/"portal-memo.kf").read_bytes();assert marker.encode() not in raw and raw.startswith(b"KM1")
        draft={"mail-to":"fixture@example.invalid","mail-subject":"test","mail-body":marker}
        assert request("/api/portal/mail-draft","POST",{"draft":draft})[0]==200
        assert json.loads(request("/api/portal/mail-draft")[2])["draft"]==draft
        raw=(store.directory/"portal-mail-draft.kf").read_bytes()
        assert marker.encode() not in raw and b"fixture@example.invalid" not in raw and raw.startswith(b"KM1")

        name="test-"+marker+".txt"
        from urllib.parse import urlencode
        q=urlencode({"name":name,"type":"text/plain"})
        uploaded=json.loads(request("/api/transfers?"+q,"POST",marker.encode(),{"Content-Type":"application/octet-stream"})[2])
        assert uploaded["ok"]
        ident=uploaded["id"]
        stored=list((store.directory/"portal-files-encrypted").glob("*.kf"));assert len(stored)==2
        assert all(marker.encode() not in f.read_bytes() and f.read_bytes().startswith(b"KF1") for f in stored)
        assert json.loads(request("/api/transfers")[2])["files"][0]["name"]==name
        assert request("/api/transfers/download?id="+ident)[2]==marker.encode()
        assert request("/api/transfers?id="+ident,"DELETE")[0]==200
        assert json.loads(request("/api/transfers")[2])["files"]==[]
        print("PASS encrypted file upload/list/download/delete, encrypted memo, AI status, CSRF")
        assert request("/api/auth/logout","POST",{})[0]==200
        try:request("/api/transfers")
        except HTTPError as e:assert e.code==401
        else:raise AssertionError("logout")
        print("PASS logout invalidates portal access")
    finally:
        server.shutdown();server.server_close();t.join(timeout=3)
        proc=backend.process;backend.close();assert proc.poll() is not None
        print("PASS Python/Node process shutdown - no resident background process")
