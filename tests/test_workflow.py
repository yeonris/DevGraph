import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from devgraph import cli, development_graph as graph, task_directive as task

PLAN=Path(__file__).resolve().parents[1]/"examples/plan.json"

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,text=True).strip()

CONFIG_TEST="""import unittest
from src.config import VALUE

class ConfigTest(unittest.TestCase):
    def test_value(self):
        self.assertEqual(VALUE, 2)
"""

class Fixture(unittest.TestCase):
    init_options=()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name)/"repo";self.repo.mkdir()
        git(self.repo,"init","-q",*self.init_options);git(self.repo,"config","user.name","Fixture");git(self.repo,"config","user.email","fixture@example.invalid")
        self.root=self.repo/"project";self.root.mkdir()
        (self.root/"README.md").write_text("Example test project",encoding="utf-8")
        (self.root/"AGENTS.md").write_text("# Existing instructions\nPreserve me.\n",encoding="utf-8")
        (self.root/"src").mkdir();(self.root/"src/config.py").write_text("VALUE=1\n",encoding="utf-8")
        (self.repo/"other").mkdir();(self.repo/"other/file.py").write_text("VALUE=1\n",encoding="utf-8")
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
        self.assertIn("Preserve me.",(self.root/"AGENTS.md").read_text(encoding="utf-8"))
        self.commit("tracking init")
    def write_test(self):
        (self.root/"tests").mkdir();(self.root/"tests/test_config.py").write_text(CONFIG_TEST,encoding="utf-8")

    def check_workflow(self):
        self.initialize()
        self.assertIn("P01.01",self.call("next"))
        self.assertIn("P01.01",self.call("begin"))
        first=task.read_session(self.root)
        self.call("begin");self.assertEqual(first,task.read_session(self.root))
        self.call("render",success=False)
        self.write_test();self.call("red")
        (self.root/"src/config.py").write_text("VALUE=2\n",encoding="utf-8")
        report="docs/RUN_config.md"
        (self.root/report).write_text("- A1: PASS — fixture valid/invalid\n- A2: NOT_RUN — fixture only\n",encoding="utf-8")
        self.call("check");self.commit("fixture implementation")
        self.call("finish","verified","--report",report,"--note","fixture",success=False)
        (self.root/report).write_text("- A1: PASS — fixture valid/invalid\n- A2: PASS — fixture startup\n",encoding="utf-8")
        self.commit("fixture evidence")
        self.call("finish","verified","--report",report,"--note","fixture")
        self.assertFalse(task.session_path(self.root).exists())
        self.assertIn("P02.01",self.call("next"))
        self.assertIn("1 committed evidence pairs",self.call("validate"))
        self.call("begin",success=False) # graph not yet committed
        self.commit("outcome")
        self.call("begin")

class Workflow(Fixture):
    def test_end_to_end_and_resume(self):
        self.check_workflow()
    def test_evidence_commit_format(self):
        self.initialize()
        data=json.loads((self.root/"tracking/graph.json").read_text(encoding="utf-8"))
        with patch.object(graph,"PRIORITY",data["priority"]):
            for commit in ("a"*7,"a"*40,"a"*64):
                data["nodes"][0]["evidence"]=[{"commit":commit,"report":"docs/RUN_test.md"}]
                graph.validate(data)
            for commit in ("a"*6,"a"*41,"a"*63,"a"*65,"z"*64):
                data["nodes"][0]["evidence"]=[{"commit":commit,"report":"docs/RUN_test.md"}]
                with self.assertRaisesRegex(ValueError,"Invalid evidence"):
                    graph.validate(data)
    def test_dirty_scope_and_tampering(self):
        self.initialize()
        p=self.repo/"other/file.py"
        p.write_text("VALUE=2\n",encoding="utf-8");self.call("begin",success=False)
        p.write_text("VALUE=1\n",encoding="utf-8");self.call("begin")
        p.write_text("VALUE=2\n",encoding="utf-8");self.assertIn("OUTSIDE_SCOPE",self.call("check",success=False))
        p.write_text("VALUE=1\n",encoding="utf-8")
        c=self.root/task.CONTRACTS
        old=c.read_text(encoding="utf-8");d=json.loads(old);d["tasks"]["P01.01"]["goal"]="changed"
        c.write_text(json.dumps(d),encoding="utf-8");self.call("check",success=False)
        c.write_text(old,encoding="utf-8");self.call("check")
    def test_reverted_commit_still_detected(self):
        self.initialize();self.call("begin")
        p=self.repo/"other/file.py"
        p.write_text("VALUE=2\n",encoding="utf-8");self.commit("out of scope")
        p.write_text("VALUE=1\n",encoding="utf-8");self.commit("revert contents")
        self.assertIn("OUTSIDE_SCOPE",self.call("check",success=False))
    def test_recursive_add_and_blocking(self):
        self.initialize()
        plan=json.loads(PLAN.read_text(encoding="utf-8"))
        contract=Path(self.tmp.name)/"contract.json"
        contract.write_text(json.dumps(plan["tasks"][0]["contract"]),encoding="utf-8")
        self.call("add","--parent","P01.01","--title","Followup","--note","Required","--contract",str(contract),"--requires","P01.01")
        self.commit("add task")
        self.assertIn("P01.01.01",(self.root/"tracking/tree.svg").read_text(encoding="utf-8"))
        self.call("focus","P01.01.01","--reason","not ready",success=False)
        self.call("begin")
        report="docs/RUN_blocked.md"
        (self.root/report).write_text("- A1: NOT_RUN — fixture unavailable\n- A2: NOT_RUN — fixture unavailable\n",encoding="utf-8")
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
        data=json.loads(PLAN.read_text(encoding="utf-8"))
        data["tasks"][0]["contract"]["paths"].append("tracking/project.json")
        bad=Path(self.tmp.name)/"bad.json";bad.write_text(json.dumps(data),encoding="utf-8")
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

class Atomicity(Fixture):
    """A failed finish must leave the graph, views and session as they were."""
    def ready_to_finish(self):
        self.initialize();self.call("begin");self.write_test();self.call("red")
        (self.root/"src/config.py").write_text("VALUE=2\n",encoding="utf-8")
        (self.root/"docs/RUN_x.md").write_text("- A1: PASS — fixture\n- A2: PASS — fixture\n",encoding="utf-8")
        self.commit("work")
        return ("finish","verified","--report","docs/RUN_x.md","--note","fixture")
    def assert_recoverable(self,finish):
        self.assertTrue(task.clean(self.root))
        self.call("check")
        self.call(*finish)
        self.assertFalse(task.session_path(self.root).exists())
    def test_render_failure(self):
        finish=self.ready_to_finish()
        with patch.object(graph,"render_svg",side_effect=ValueError("render")):self.call(*finish,success=False)
        self.assert_recoverable(finish)
    def test_write_failure_restores_earlier_files(self):
        finish=self.ready_to_finish()
        real=graph.write
        def fail(path,text):
            if path.name=="tree.svg":raise PermissionError("locked")
            real(path,text)
        with patch.object(graph,"write",fail):self.call(*finish,success=False)
        self.assert_recoverable(finish)
    def test_failed_replace_leaves_no_temporary_file(self):
        self.initialize()
        with patch.object(Path,"replace",side_effect=PermissionError("locked")):self.call("render",success=False)
        self.assertTrue(task.clean(self.root))

class LocaleIndependence(Fixture):
    """Real CLI processes under a non-UTF-8 locale, as on Korean Windows (cp949)."""
    def cli(self,*args):
        env={**os.environ,"PYTHONPATH":str(PLAN.parents[1]),"PYTHONDONTWRITEBYTECODE":"1",
             "PYTHONUTF8":"0","PYTHONCOERCECLOCALE":"0","LC_ALL":"C","PYTHONIOENCODING":"cp949"}
        r=subprocess.run([sys.executable,"-m","devgraph","--project",str(self.root),*args],env=env,capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr)
        return r.stdout.decode("utf-8")
    def test_full_cycle_with_korean_plan(self):
        data=json.loads(PLAN.read_text(encoding="utf-8"))
        data["mission"]="설정을 검증하는 서비스를 만든다."
        plan=Path(self.tmp.name)/"plan.json";plan.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        self.cli("init","--plan",str(plan));self.commit("init")
        self.assertIn(data["mission"],self.cli("brief"))
        self.assertIn("P01.01 — ",self.cli("begin"))
        self.write_test();self.cli("red")
        (self.root/"src/config.py").write_text("VALUE=2\n",encoding="utf-8")
        (self.root/"docs/RUN_x.md").write_text("- A1: PASS — 확인\n- A2: PASS — 확인\n",encoding="utf-8")
        self.cli("check");self.commit("work")
        # Windows passes arguments as Unicode. POSIX decodes them with the locale, and this
        # test disables the UTF-8 mode that Python normally enables for the C locale.
        note="완료" if os.name=="nt" else "done"
        self.cli("finish","verified","--report","docs/RUN_x.md","--note",note)
        saved=(self.root/task.GRAPH).read_text(encoding="utf-8")
        self.assertIn(note,saved);self.assertIn("확인",saved)
        self.assertIn(data["mission"],(self.root/task.NEXT).read_text(encoding="utf-8"))

class Sha256Workflow(Fixture):
    init_options=("--object-format=sha256",)
    def test_full_sha256_evidence(self):
        self.check_workflow()
        data=json.loads((self.root/"tracking/graph.json").read_text(encoding="utf-8"))
        self.assertEqual(data["nodes"][0]["evidence"][0]["commit"],git(self.repo,"rev-parse","HEAD^"))
