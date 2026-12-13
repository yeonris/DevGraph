"""Foreground supervisor tests: deterministic subprocess agents, no model API."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dev_task_graph import cli, orchestrator as orch, task_directive as task

PLAN=Path(__file__).resolve().parents[1]/"examples/plan.json"

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,text=True).strip()

AGENT="""
import os,sys
from pathlib import Path
root=Path.cwd()
prompt=sys.stdin.read()
assert os.environ["DEV_TASK_NODE"] in prompt
report=Path(os.environ["DEV_TASK_REPORT"])
node=os.environ["DEV_TASK_NODE"]
mode=sys.argv[1]
if mode=="empty":
    print("Premature summary");sys.exit(0)
if mode=="sleep":
    import time
    time.sleep(10);sys.exit(0)
if mode=="error":
    sys.exit(7)
if mode=="outside":
    Path("../other/file.py").write_text("UNAUTHORIZED=1\\n");sys.exit(0)
if mode=="commit":
    import subprocess
    subprocess.run(["git","commit","--allow-empty","-m","worker bypass"],check=True)
    sys.exit(0)
if mode=="tamper":
    import json
    p=Path("tracking/contracts.json");d=json.loads(p.read_text());d["mission"]="different";p.write_text(json.dumps(d));sys.exit(0)
if mode=="block":
    report.write_text("- A1: NOT_RUN — fixture blocked\\n- A2: NOT_RUN — fixture blocked\\n");sys.exit(0)
if mode=="first_empty":
    p=Path(os.environ["TEST_AGENT_COUNTER"])
    count=int(p.read_text()) if p.exists() else 0
    p.write_text(str(count+1))
    if count==0:print("Premature summary");sys.exit(0)
if node=="P01.01":
    Path("src/config.py").write_text("VALUE=2\\n")
    lines=["- A1: PASS — fixture subprocess outcome","- A2: PASS — fixture subprocess outcome"]
else:
    Path("src/service.py").write_text("HEALTH='ok'\\n")
    lines=["- A1: PASS — fixture subprocess outcome"]
if mode=="fail":lines[0]=lines[0].replace("PASS","FAIL")
if mode=="incomplete":lines=lines[:1]
report.write_text("\\n".join(lines)+"\\n")
print("Worker exits normally")
"""

class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name)/"repo";self.repo.mkdir()
        git(self.repo,"init","-q");git(self.repo,"config","user.name","Fixture");git(self.repo,"config","user.email","fixture@example.invalid")
        self.root=self.repo/"project";self.root.mkdir()
        (self.root/"README.md").write_text("Fixture")
        (self.root/"src").mkdir()
        (self.root/"src/config.py").write_text("VALUE=1\n")
        (self.repo/"other").mkdir();(self.repo/"other/file.py").write_text("VALUE=1\n")
        git(self.repo,"add",".");git(self.repo,"commit","-qm","baseline")
        with contextlib.redirect_stdout(io.StringIO()):cli.init(self.root,cli.load_json(PLAN))
        git(self.repo,"add",".");git(self.repo,"commit","-qm","tracking")
        self.agent=Path(self.tmp.name)/"agent.py";self.agent.write_text(AGENT)
        self.counter=Path(self.tmp.name)/"counter"
    def invoke(self,mode,through="P02",**kw):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ,{"TEST_AGENT_COUNTER":str(self.counter)}):
            return orch.run(self.root,through,[sys.executable,str(self.agent),mode],max_seconds=20,**kw)
    def command(self,*args):
        out=io.StringIO();err=io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            code=cli.main(["--project",str(self.root),*args])
        return code,out.getvalue(),err.getvalue()
    def test_plan_only_and_delivery(self):
        head=git(self.repo,"rev-parse","HEAD")
        code,out,_=self.command("run","--through","P02")
        self.assertEqual(code,0);self.assertIn("plan_only",out)
        self.assertFalse(task.session_path(self.root).exists())
        self.assertEqual(head,git(self.repo,"rev-parse","HEAD"))
        self.assertEqual(self.command("delivery-check","--through","P02")[0],1)
    def test_early_exit_retries_and_continues_to_target(self):
        r=self.invoke("first_empty",max_rounds=5,max_attempts=3)
        self.assertTrue(r["ready"]);self.assertEqual(r["rounds"],3)
        self.assertEqual(r["pending"],[])
        self.assertEqual(self.counter.read_text(),"3")
        self.assertTrue(task.clean(self.root))
        self.assertFalse(task.session_path(self.root).exists())
        self.assertEqual(self.command("delivery-check","--through","P02")[0],0)
        events=[json.loads(l)["event"] for l in Path(r["log"]).read_text().splitlines()]
        self.assertIn("retry",events);self.assertEqual(events.count("outcome"),2)
    def test_stops_at_requested_prefix(self):
        r=self.invoke("pass",through="P01",max_rounds=4)
        self.assertTrue(r["ready"]);self.assertEqual(r["rounds"],1)
        g,_,_=cli.load(self.root)
        self.assertEqual([n["status"] for n in g["nodes"]],["verified","open"])
        self.assertFalse((self.root/"src/service.py").exists())
    def test_attempt_limit_and_resume(self):
        r=self.invoke("empty",max_rounds=8,max_attempts=2)
        self.assertFalse(r["ready"]);self.assertEqual(r["rounds"],2)
        self.assertEqual(r["reason"],"node_attempt_limit")
        with self.assertRaises(ValueError):self.invoke("pass",max_rounds=4)
        r=self.invoke("pass",max_rounds=4,resume=True)
        self.assertTrue(r["ready"])
    def test_actual_failure_remains_failed(self):
        r=self.invoke("fail",through="P01",max_rounds=2,max_attempts=2)
        self.assertFalse(r["ready"])
        g,_,_=cli.load(self.root)
        self.assertEqual(g["nodes"][0]["status"],"failed")
        self.assertEqual(len(g["events"]),2)
        self.assertTrue(task.clean(self.root))
    def test_blocker_stops(self):
        r=self.invoke("block",max_rounds=5)
        self.assertFalse(r["ready"]);self.assertEqual(r["reason"],"documented_blocker")
        self.assertEqual(r["rounds"],1)
        g,_,_=cli.load(self.root);self.assertEqual(g["nodes"][0]["status"],"blocked")
    def test_scope_violation_preserves_changes(self):
        head=git(self.repo,"rev-parse","HEAD")
        with self.assertRaisesRegex(ValueError,"Out-of-scope"):
            self.invoke("outside")
        self.assertEqual(head,git(self.repo,"rev-parse","HEAD"))
        self.assertIn("UNAUTHORIZED",(self.repo/"other/file.py").read_text())
        self.assertTrue(task.session_path(self.root).exists())
        self.assertFalse(orch.git_path(self.root,orch.LOCK).exists())
    def test_worker_cannot_commit(self):
        with self.assertRaisesRegex(ValueError,"supervisor owns Git writes"):
            self.invoke("commit")
        self.assertTrue(task.session_path(self.root).exists())
    def test_timeout_preserves_active_task(self):
        r=self.invoke("sleep",timeout=1,max_rounds=5)
        self.assertEqual(r["reason"],"worker_timeout_preserved")
        self.assertEqual(r["rounds"],1)
        self.assertTrue(task.session_path(self.root).exists())
    def test_invalid_report_never_advances(self):
        r=self.invoke("incomplete",max_rounds=2,max_attempts=2)
        self.assertFalse(r["ready"]);self.assertEqual(r["rounds"],2)
        self.assertTrue(task.session_path(self.root).exists())
        g,_,_=cli.load(self.root);self.assertEqual(g["nodes"][0]["status"],"open")
    def test_contract_tamper_rejected(self):
        head=git(self.repo,"rev-parse","HEAD")
        with self.assertRaises(ValueError):self.invoke("tamper")
        self.assertEqual(head,git(self.repo,"rev-parse","HEAD"))
        self.assertTrue(task.session_path(self.root).exists())
    def test_worker_error_preserves_task(self):
        r=self.invoke("error",max_rounds=5)
        self.assertFalse(r["ready"]);self.assertEqual(r["reason"],"worker_error_preserved")
        self.assertEqual(r["rounds"],1)
        self.assertTrue(task.session_path(self.root).exists())
    def test_output_is_bounded(self):
        r=orch.worker(self.root,[sys.executable,"-c","import sys; sys.stdout.write('x'*300000)"],"",{},5)
        self.assertEqual(r["exit_code"],0)
        self.assertEqual(r["output_bytes"],300000)
        self.assertEqual(len(r["output_tail"]),orch.LOG_LIMIT)
    def test_lock_rejects_manual_mutation(self):
        lock=orch.git_path(self.root,orch.LOCK);lock.mkdir()
        try:
            self.assertEqual(self.command("begin")[0],1)
            with self.assertRaises(FileExistsError):self.invoke("pass")
        finally:lock.rmdir()
