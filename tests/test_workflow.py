import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from dev_task_graph import cli, development_graph as graph, task_directive as task

PLAN=Path(__file__).resolve().parents[1]/"examples/plan.json"

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,text=True).strip()

class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name)/"repo";self.repo.mkdir()
        git(self.repo,"init","-q");git(self.repo,"config","user.name","Fixture");git(self.repo,"config","user.email","fixture@example.invalid")
        self.root=self.repo/"project";self.root.mkdir()
        (self.root/"README.md").write_text("Example test project")
        (self.root/"AGENTS.md").write_text("# Existing instructions\nPreserve me.\n")
        (self.root/"src").mkdir();(self.root/"src/config.py").write_text("VALUE=1\n")
        (self.repo/"other").mkdir();(self.repo/"other/file.py").write_text("VALUE=1\n")
        git(self.repo,"add",".");git(self.repo,"commit","-qm","baseline")
    def call(self,*args,success=True):
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()) as err:
            rc=cli.main(["--project",str(self.root),*args])
        self.assertEqual(rc,0 if success else 1,out.getvalue()+err.getvalue())
        return out.getvalue()+err.getvalue()
    def commit(self,message):
        git(self.repo,"add",".");git(self.repo,"commit","-qm",message)
    def initialize(self):
        self.call("init","--plan",str(PLAN))
        self.assertIn("Preserve me.",(self.root/"AGENTS.md").read_text())
        self.commit("tracking init")
    def test_end_to_end_and_resume(self):
        self.initialize()
        self.assertIn("P01.01",self.call("next"))
        self.assertIn("P01.01",self.call("begin"))
        first=task.read_session(self.root)
        self.call("begin");self.assertEqual(first,task.read_session(self.root))
        self.call("render",success=False)
        (self.root/"src/config.py").write_text("VALUE=2\n")
        report="docs/RUN_config.md"
        (self.root/report).write_text("- A1: PASS — fixture valid/invalid\n- A2: NOT_RUN — fixture only\n")
        self.call("check");self.commit("fixture implementation")
        self.call("finish","verified","--report",report,"--note","fixture",success=False)
        (self.root/report).write_text("- A1: PASS — fixture valid/invalid\n- A2: PASS — fixture startup\n")
        self.commit("fixture evidence")
        self.call("finish","verified","--report",report,"--note","fixture")
        self.assertFalse(task.session_path(self.root).exists())
        self.assertIn("P02.01",self.call("next"))
        self.assertIn("1 committed evidence pairs",self.call("validate"))
        self.call("begin",success=False) # graph not yet committed
        self.commit("outcome")
        self.call("begin")
    def test_dirty_scope_and_tampering(self):
        self.initialize()
        p=self.repo/"other/file.py"
        p.write_text("VALUE=2\n");self.call("begin",success=False)
        p.write_text("VALUE=1\n");self.call("begin")
        p.write_text("VALUE=2\n");self.assertIn("OUTSIDE_SCOPE",self.call("check",success=False))
        p.write_text("VALUE=1\n")
        c=self.root/task.CONTRACTS
        old=c.read_text();d=json.loads(old);d["tasks"]["P01.01"]["goal"]="changed"
        c.write_text(json.dumps(d));self.call("check",success=False)
        c.write_text(old);self.call("check")
    def test_reverted_commit_still_detected(self):
        self.initialize();self.call("begin")
        p=self.repo/"other/file.py"
        p.write_text("VALUE=2\n");self.commit("out of scope")
        p.write_text("VALUE=1\n");self.commit("revert contents")
        self.assertIn("OUTSIDE_SCOPE",self.call("check",success=False))
    def test_recursive_add_and_blocking(self):
        self.initialize()
        plan=json.loads(PLAN.read_text())
        contract=Path(self.tmp.name)/"contract.json"
        contract.write_text(json.dumps(plan["tasks"][0]["contract"]))
        self.call("add","--parent","P01.01","--title","Followup","--note","Required","--contract",str(contract),"--requires","P01.01")
        self.commit("add task")
        self.assertIn("P01.01.01",(self.root/"tracking/tree.svg").read_text())
        self.call("focus","P01.01.01","--reason","not ready",success=False)
        self.call("begin")
        report="docs/RUN_blocked.md"
        (self.root/report).write_text("- A1: NOT_RUN — fixture unavailable\n- A2: NOT_RUN — fixture unavailable\n")
        self.commit("blocker evidence")
        self.call("finish","blocked","--report",report,"--note","fixture blocked")
        self.assertIn("No actionable",self.call("next"))
        self.commit("blocked outcome")
        self.call("retry","P01.01","--reason","Fixture available again")
        self.commit("retry decision")
        self.call("begin")
        self.call("cancel")
        self.assertFalse(task.session_path(self.root).exists())
    def test_invalid_plan_and_existing_files(self):
        data=json.loads(PLAN.read_text())
        data["tasks"][0]["contract"]["paths"].append("tracking/project.json")
        bad=Path(self.tmp.name)/"bad.json";bad.write_text(json.dumps(data))
        self.call("init","--plan",str(bad),success=False)
        self.assertFalse((self.root/"tracking").exists())
        self.initialize()
        self.call("init","--plan",str(PLAN),success=False)
    def test_deterministic_views(self):
        self.initialize()
        before={p:(self.root/p).read_bytes() for p in cli.VIEWS}
        self.call("render")
        self.assertEqual(before,{p:(self.root/p).read_bytes() for p in cli.VIEWS})
        import xml.etree.ElementTree as ET
        ET.parse(self.root/"tracking/tree.svg")
