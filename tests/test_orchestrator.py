"""Foreground supervisor tests: deterministic subprocess agents, no model API."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from devgraph import cli, gate, orchestrator as orch, task_directive as task

PLAN=Path(__file__).resolve().parents[1]/"examples/plan.json"

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,text=True).strip()

AGENT="""
import os,sys
from pathlib import Path
root=Path.cwd()
prompt=sys.stdin.read()
assert os.environ["DEVGRAPH_NODE"] in prompt
report=Path(os.environ["DEVGRAPH_REPORT"])
node=os.environ["DEVGRAPH_NODE"]
assert all(os.environ["DEV_TASK_"+k]==os.environ["DEVGRAPH_"+k] for k in ("NODE","REPORT","TARGET"))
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
    report.write_text("- A1: NOT_RUN — fixture blocked\\n- A2: NOT_RUN — fixture blocked\\n",encoding="utf-8");sys.exit(0)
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
report.write_text("\\n".join(lines)+"\\n",encoding="utf-8")
print("Worker exits normally")
"""

posix_only=unittest.skipUnless(os.name=="posix","foreground execution requires POSIX")

class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name)/"repo";self.repo.mkdir()
        git(self.repo,"init","-q");git(self.repo,"config","user.name","Fixture");git(self.repo,"config","user.email","fixture@example.invalid")
        self.root=self.repo/"project";self.root.mkdir()
        (self.root/"README.md").write_text("Fixture",encoding="utf-8")
        (self.root/"src").mkdir()
        (self.root/"src/config.py").write_text("VALUE=1\n",encoding="utf-8")
        (self.repo/"other").mkdir();(self.repo/"other/file.py").write_text("VALUE=1\n",encoding="utf-8")
        git(self.repo,"add",".");git(self.repo,"commit","-qm","baseline")
        with contextlib.redirect_stdout(io.StringIO()):cli.init(self.root,cli.load_json(PLAN))
        git(self.repo,"add",".");git(self.repo,"commit","-qm","tracking")
        self.agent=Path(self.tmp.name)/"agent.py";self.agent.write_text(AGENT,encoding="utf-8")
        self.counter=Path(self.tmp.name)/"counter"
        # These cases cover the supervisor loop; test_gate.py covers the test evidence.
        proof=patch.object(gate,"verify",return_value={"by":"tests"});proof.start();self.addCleanup(proof.stop)
    def invoke(self,mode,through="P02",**kw):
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
    @posix_only
    def test_early_exit_retries_and_continues_to_target(self):
        r=self.invoke("first_empty",max_rounds=5,max_attempts=3)
        self.assertTrue(r["ready"]);self.assertEqual(r["rounds"],3)
        self.assertEqual(r["pending"],[])
        self.assertEqual(self.counter.read_text(encoding="utf-8"),"3")
        self.assertTrue(task.clean(self.root))
        self.assertFalse(task.session_path(self.root).exists())
        self.assertEqual(self.command("delivery-check","--through","P02")[0],0)
        events=[json.loads(l)["event"] for l in Path(r["log"]).read_text(encoding="utf-8").splitlines()]
        self.assertIn("retry",events);self.assertEqual(events.count("outcome"),2)
    @posix_only
    def test_stops_at_requested_prefix(self):
        r=self.invoke("pass",through="P01",max_rounds=4)
        self.assertTrue(r["ready"]);self.assertEqual(r["rounds"],1)
        g,_,_=cli.load(self.root)
        self.assertEqual([n["status"] for n in g["nodes"]],["verified","open"])
        self.assertFalse((self.root/"src/service.py").exists())
    @posix_only
    def test_attempt_limit_and_resume(self):
        r=self.invoke("empty",max_rounds=8,max_attempts=2)
        self.assertFalse(r["ready"]);self.assertEqual(r["rounds"],2)
        self.assertEqual(r["reason"],"node_attempt_limit")
        with self.assertRaises(ValueError):self.invoke("pass",max_rounds=4)
        r=self.invoke("pass",max_rounds=4,resume=True)
        self.assertTrue(r["ready"])
    @posix_only
    def test_actual_failure_remains_failed(self):
        r=self.invoke("fail",through="P01",max_rounds=2,max_attempts=2)
        self.assertFalse(r["ready"])
        g,_,_=cli.load(self.root)
        self.assertEqual(g["nodes"][0]["status"],"failed")
        self.assertEqual(len(g["events"]),2)
        self.assertTrue(task.clean(self.root))
    @posix_only
    def test_blocker_stops(self):
        r=self.invoke("block",max_rounds=5)
        self.assertFalse(r["ready"]);self.assertEqual(r["reason"],"documented_blocker")
        self.assertEqual(r["rounds"],1)
        g,_,_=cli.load(self.root);self.assertEqual(g["nodes"][0]["status"],"blocked")
    @posix_only
    def test_scope_violation_preserves_changes(self):
        head=git(self.repo,"rev-parse","HEAD")
        with self.assertRaisesRegex(ValueError,"Out-of-scope"):
            self.invoke("outside")
        self.assertEqual(head,git(self.repo,"rev-parse","HEAD"))
        self.assertIn("UNAUTHORIZED",(self.repo/"other/file.py").read_text(encoding="utf-8"))
        self.assertTrue(task.session_path(self.root).exists())
        self.assertFalse(orch.git_path(self.root,orch.LOCK).exists())
    @posix_only
    def test_worker_cannot_commit(self):
        with self.assertRaisesRegex(ValueError,"supervisor owns Git writes"):
            self.invoke("commit")
        self.assertTrue(task.session_path(self.root).exists())
    @posix_only
    def test_timeout_preserves_active_task(self):
        r=self.invoke("sleep",timeout=1,max_rounds=5)
        self.assertEqual(r["reason"],"worker_timeout_preserved")
        self.assertEqual(r["rounds"],1)
        self.assertTrue(task.session_path(self.root).exists())
    @posix_only
    def test_invalid_report_never_advances(self):
        r=self.invoke("incomplete",max_rounds=2,max_attempts=2)
        self.assertFalse(r["ready"]);self.assertEqual(r["rounds"],2)
        self.assertTrue(task.session_path(self.root).exists())
        g,_,_=cli.load(self.root);self.assertEqual(g["nodes"][0]["status"],"open")
    @posix_only
    def test_contract_tamper_rejected(self):
        head=git(self.repo,"rev-parse","HEAD")
        with self.assertRaises(ValueError):self.invoke("tamper")
        self.assertEqual(head,git(self.repo,"rev-parse","HEAD"))
        self.assertTrue(task.session_path(self.root).exists())
    @posix_only
    def test_worker_error_preserves_task(self):
        r=self.invoke("error",max_rounds=5)
        self.assertFalse(r["ready"]);self.assertEqual(r["reason"],"worker_error_preserved")
        self.assertEqual(r["rounds"],1)
        self.assertTrue(task.session_path(self.root).exists())
    @posix_only
    def test_output_is_bounded(self):
        r=orch.worker(self.root,[sys.executable,"-c","import sys; sys.stdout.write('x'*300000)"],"",{},5)
        self.assertEqual(r["exit_code"],0)
        self.assertEqual(r["output_bytes"],300000)
        self.assertEqual(len(r["output_tail"]),orch.LOG_LIMIT)
    @posix_only
    def test_lock_rejects_manual_mutation(self):
        lock=orch.git_path(self.root,orch.LOCK);lock.mkdir()
        try:
            self.assertEqual(self.command("begin")[0],1)
            with self.assertRaises(FileExistsError):self.invoke("pass")
        finally:lock.rmdir()
    # The cases below replace only the worker process, so they also run on Windows.
    def simulate(self,actions,**kw):
        """Run the supervisor with one in-process action(report_path) per invocation."""
        prompts=[]
        def worker(root,argv,prompt,env,seconds):
            prompts.append(prompt);actions[len(prompts)-1](self.root/env["DEVGRAPH_REPORT"])
            return {"exit_code":0,"timed_out":False,"seconds":0,"output_bytes":0,"output_tail":""}
        with patch.object(orch,"POSIX",True),patch.object(orch,"worker",worker):
            return orch.run(self.root,"P01",["simulated"],**kw),prompts
    def implement(self,value,note):
        def action(report):
            (self.root/"src/config.py").write_text(value,encoding="utf-8")
            report.write_text(f"- A1: PASS — {note}\n- A2: PASS — {note}\n",encoding="utf-8")
        return action
    def test_whitespace_error_is_retried(self):
        r,prompts=self.simulate([self.implement("VALUE=2  \n","first"),self.implement("VALUE=2\n","second")])
        self.assertTrue(r["ready"]);self.assertEqual(r["rounds"],2)
        self.assertIn("src/config.py:1: trailing whitespace",prompts[1])
        self.assertTrue(task.clean(self.root))
    def test_whitespace_limit_can_be_resumed(self):
        r,_=self.simulate([self.implement("VALUE=2  \n","first")],max_attempts=1)
        self.assertEqual(r["reason"],"node_attempt_limit");self.assertFalse(orch.staged(self.root))
        self.assertEqual((self.root/"src/config.py").read_text(encoding="utf-8"),"VALUE=2  \n")
        r,_=self.simulate([self.implement("VALUE=2\n","second")],resume=True)
        self.assertTrue(r["ready"])
    def test_rejected_commit_is_unstaged_and_resumable(self):
        hook=orch.git_path(self.root,"hooks")/"pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n",encoding="utf-8",newline="\n");hook.chmod(0o755)
        with self.assertRaises(subprocess.CalledProcessError):self.simulate([self.implement("VALUE=2\n","first")])
        self.assertFalse(orch.staged(self.root));self.assertTrue(task.session_path(self.root).exists())
        hook.unlink()
        r,_=self.simulate([self.implement("VALUE=2\n","second")],resume=True)
        self.assertTrue(r["ready"])
    @unittest.skipIf(os.name=="posix","non-POSIX guard")
    def test_execution_is_refused_without_side_effects(self):
        with self.assertRaisesRegex(ValueError,"requires POSIX"):self.invoke("pass")
        self.assertFalse(task.session_path(self.root).exists())
        self.assertFalse(orch.git_path(self.root,orch.LOCK).exists())
