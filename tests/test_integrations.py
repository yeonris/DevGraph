"""Optional MCP server and live viewer, exercised against real Git projects."""
import contextlib
import http.client
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dev_task_graph import cli, development_graph as graph, mcp_server as mcp, orchestrator as orch, view_server as view

SOURCE=Path(__file__).resolve().parents[1]
PLAN=SOURCE/"examples/plan.json"
META={mcp.META+"protocolVersion":mcp.MODERN,mcp.META+"clientCapabilities":{}}

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,encoding="utf-8").strip()

class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve();self.root=self.project("one")
    def project(self,name,mission=None):
        root=self.base/name;root.mkdir()
        git(root,"init","-q");git(root,"config","user.name","Fixture");git(root,"config","user.email","fixture@example.invalid")
        (root/"README.md").write_text("Fixture",encoding="utf-8");self.commit(root)
        return root
    def commit(self,root):
        git(root,"add",".");git(root,"commit","-qm","fixture")
    def initialize(self,root,**changes):
        plan=self.base/"plan.json"
        plan.write_text(json.dumps({**json.loads(PLAN.read_text(encoding="utf-8")),**changes}),encoding="utf-8")
        self.run_cli(root,"init","--plan",str(plan));self.commit(root)
    def run_cli(self,root,*args):
        out=io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):code=cli.main(["--project",str(root),*args])
        self.assertEqual(code,0,out.getvalue())
    def implement(self,root):
        (root/"src").mkdir(exist_ok=True);(root/"src/config.py").write_text("VALUE=2\n",encoding="utf-8")
        (root/"docs/RUN_x.md").write_text("- A1: PASS — 확인\n- A2: PASS — 확인\n",encoding="utf-8")

class Mcp(Fixture):
    def setUp(self):
        super().setUp();self.initialize(self.root,mission="설정을 검증한다.")
    def ask(self,server,method,**params):
        message={"jsonrpc":"2.0","id":1,"method":method,"params":{"_meta":META,**params}}
        return server.handle(json.dumps(message))
    def call(self,server,name,success=True,**arguments):
        r=self.ask(server,"tools/call",name=name,arguments=arguments)["result"]
        self.assertEqual(r["isError"],not success,r);return r["content"][0]["text"]
    def test_current_protocol_is_stateless(self):
        s=mcp.Server(self.root)
        r=self.ask(s,"server/discover")["result"]
        self.assertEqual((r["resultType"],r["supportedVersions"],r["capabilities"]),("complete",[mcp.MODERN],{"tools":{}}))
        tools=self.ask(s,"tools/list")["result"]
        self.assertEqual({t["name"] for t in tools["tools"]},{"overview","get_task","brief","check","delivery_check"})
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools["tools"]));self.assertIn("ttlMs",tools)
        old={**META,mcp.META+"protocolVersion":"1900-01-01"}
        self.assertEqual(s.handle(json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/list","params":{"_meta":old}}))["error"]["code"],-32022)
        self.assertEqual(s.handle('{"jsonrpc":"2.0","id":1,"method":"tools/list"}')["error"]["code"],-32602)
        self.assertEqual(self.ask(s,"resources/list")["error"]["code"],-32601)
        self.assertEqual(s.handle("not json")["error"]["code"],-32700)
        self.assertEqual(s.handle("[]")["error"]["code"],-32600)
        self.assertIsNone(s.handle('{"jsonrpc":"2.0","method":"notifications/cancelled"}'))
    def test_initialize_clients_still_work(self):
        s=mcp.Server(self.root)
        def ask(method,**params):return s.handle(json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}))["result"]
        self.assertEqual(ask("initialize",protocolVersion="2025-06-18")["protocolVersion"],"2025-06-18")
        self.assertEqual(ask("initialize",protocolVersion="2099-01-01")["protocolVersion"],mcp.LEGACY[0])
        self.assertEqual(ask("ping"),{});self.assertNotIn("resultType",ask("tools/list"))
        self.assertIn("P01.01",ask("tools/call",name="brief")["content"][0]["text"])
    def test_read_access_cannot_change_anything(self):
        s=mcp.Server(self.root)
        r=self.ask(s,"tools/call",name="begin")
        self.assertEqual(r["error"]["code"],-32602);self.assertIn("--access work",r["error"]["message"])
        o=json.loads(self.call(s,"overview"))
        self.assertEqual((o["mission"],o["next"],o["active"]),("설정을 검증한다.","P01.01",None))
        t=json.loads(self.call(s,"get_task",id="P01.01"))
        self.assertEqual(t["required_by"],["P02.01"]);self.assertEqual(t["contract"]["acceptance"][0]["id"],"A1")
        self.assertIn("Unknown task",self.call(s,"get_task",success=False,id="P09.01"))
        self.assertIn("id is required",self.call(s,"get_task",success=False))
        self.assertIn("Unknown argument",self.call(s,"brief",success=False,project="/other"))
        self.assertIn('"ready": false',self.call(s,"delivery_check",through="P01"))
        self.assertEqual(git(self.root,"status","--porcelain"),"")
        self.assertFalse(orch.git_path(self.root,mcp.AUDIT).exists())
    def test_work_cycle_is_checked_and_audited(self):
        s=mcp.Server(self.root,"work")
        self.assertIn("P01.01",self.call(s,"begin"));self.implement(self.root)
        self.assertIn("Scope PASS",self.call(s,"check"))
        finish={"status":"verified","report":"docs/RUN_x.md","note":"--완료"}
        self.assertIn("Commit scoped",self.call(s,"finish",success=False,**finish))
        self.commit(self.root);self.assertIn("Recorded P01.01",self.call(s,"finish",**finish))
        self.assertIn("must be one of",self.call(s,"finish",success=False,**{**finish,"status":"done"}))
        log=[json.loads(l) for l in orch.git_path(self.root,mcp.AUDIT).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(l["tool"],l["ok"]) for l in log],[("begin",True),("finish",False),("finish",True),("finish",False)])
        self.assertIn("error",self.ask(s,"tools/call",name="focus",arguments={}))
    def test_planning_and_supervisor_lock(self):
        s=mcp.Server(self.root,"plan");contract=json.loads((SOURCE/"examples/contract.json").read_text(encoding="utf-8"))
        self.call(s,"add_task",parent="P01",title="-옵션처럼 보이는 제목",note="승인됨",contract=contract);self.commit(self.root)
        self.call(s,"focus",id="P01.02",reason="승인됨");self.commit(self.root)
        self.assertEqual(json.loads(self.call(s,"overview"))["next"],"P01.02")
        lock=orch.git_path(self.root,orch.LOCK);lock.mkdir()
        try:self.assertIn("supervisor active",self.call(s,"begin",success=False))
        finally:lock.rmdir()
    def test_stdio_process(self):
        lines=[{"jsonrpc":"2.0","id":i,"method":"tools/call","params":{"_meta":META,"name":n}} for i,n in enumerate(["overview","brief","begin"])]
        env={**os.environ,"PYTHONPATH":str(SOURCE),"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"0","PYTHONIOENCODING":"cp949"}
        r=subprocess.run([sys.executable,"-m","dev_task_graph","--project",str(self.root),"mcp","--access","work"],env=env,capture_output=True,timeout=30,
                         input="\n".join(map(json.dumps,lines)).encode()+b"\n\n")
        self.assertEqual(r.returncode,0,r.stderr)
        replies=[json.loads(l) for l in r.stdout.decode("utf-8").splitlines()]
        self.assertEqual([m["id"] for m in replies],[0,1,2]);self.assertFalse(any(m["result"]["isError"] for m in replies),replies)
        self.assertIn("설정을 검증한다.",replies[0]["result"]["content"][0]["text"])

class View(Fixture):
    def start(self,roots,scan=()):
        server=view.create(roots,scan);self.port=server.server_address[1]
        threads=[threading.Thread(target=f,daemon=True) for f in (server.watcher.run,server.serve_forever)]
        for t in threads:t.start()
        def stop():
            server.watcher.stop();server.shutdown();server.server_close()
            for t in threads:t.join(10)
        self.addCleanup(stop);return server
    def get(self,path,host=None,method="GET"):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10)
        try:
            c.request(method,path,headers={"Host":host} if host else {});r=c.getresponse();return r.status,r.read(),r.headers
        finally:c.close()
    def events(self):
        """Yield each published project list from the live stream."""
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=10);self.addCleanup(c.close)
        c.request("GET","/api/events");r=c.getresponse()
        while True:
            line=r.readline()
            if line.startswith(b"data: "):yield json.loads(line[6:])["projects"]
    def until(self,events,test):
        """Read the stream until the project data satisfies test, and return that data."""
        end=time.monotonic()+20
        while time.monotonic()<end:
            for p in next(events):
                data=json.loads(self.get("/api/project/"+p["id"])[1])
                if test(p,data):return p,data
        self.fail("The live stream never reached the expected state")
    def test_changes_are_pushed_while_the_page_is_open(self):
        self.initialize(self.root);self.start([self.root]);events=self.events()
        _,r=self.until(events,lambda p,r:r["data"])
        self.assertEqual((r["data"]["next"],r["data"]["active"]),("P01.01",None))
        self.run_cli(self.root,"begin")
        self.until(events,lambda p,r:p["active"] and r["data"]["active"]["node"]=="P01.01")
        self.implement(self.root)
        self.until(events,lambda p,r:"src/config.py" in (r["data"]["active"].get("files") or []))
        self.commit(self.root);self.run_cli(self.root,"finish","verified","--report","docs/RUN_x.md","--note","done")
        p,r=self.until(events,lambda p,r:p["verified"]==1 and not p["active"])
        self.assertEqual(r["data"]["tasks"][0]["results"]["A1"]["evidence"],"확인");self.assertEqual(r["data"]["next"],"P02.01")
    def test_projects_are_separate_and_found_by_scan(self):
        two=self.project("two");self.initialize(two,name="Second")
        self.start([self.root],[self.base]);events=self.events()
        self.until(events,lambda p,r:p["name"]=="Second" and p["total"]==2)
        self.until(iter([next(self.events())]),lambda p,r:p["name"]=="one" and p["error"]=="not_initialized")
        self.initialize(self.root,name="First")
        self.until(events,lambda p,r:p["name"]=="First" and r["data"]["name"]=="First")
    def test_invalid_graph_keeps_the_last_valid_state(self):
        self.initialize(self.root);self.start([self.root]);events=self.events();self.until(events,lambda p,r:r["data"])
        path=self.root/"tracking/graph.json";old=path.read_text(encoding="utf-8")
        path.write_text("{",encoding="utf-8")
        _,r=self.until(events,lambda p,r:p["error"]);self.assertEqual(len(r["data"]["tasks"]),2)
        path.write_text(old,encoding="utf-8");self.until(events,lambda p,r:not p["error"])
    def test_only_local_read_requests_are_served(self):
        self.initialize(self.root);self.start([self.root])
        for path,kind in (("/","text/html"),("/app.js","text/javascript"),("/app.css","text/css")):
            status,_,headers=self.get(path);self.assertEqual(status,200);self.assertTrue(headers["Content-Type"].startswith(kind))
            self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
        self.assertEqual(self.get("/",host="attacker.example")[0],403)
        self.assertEqual(self.get("/../cli.py")[0],404);self.assertEqual(self.get("/api/project/unknown")[0],404)
        self.assertEqual(self.get("/",method="POST")[0],501)
        self.assertEqual(git(self.root,"status","--porcelain"),"")
    def test_write_waits_for_a_reader(self):
        path=self.root/"README.md";reader=path.open(encoding="utf-8")
        timer=threading.Timer(.1,reader.close);timer.start();self.addCleanup(timer.join)
        graph.write(path,"new");self.assertEqual(path.read_text(encoding="utf-8"),"new")
