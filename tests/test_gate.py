"""finish verified runs the contracted tests itself and needs proof that they failed first."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from dev_task_graph import cli, orchestrator as orch, task_directive as task, gate
from tests.test_workflow import Fixture, PLAN

GOOD="""import unittest
from src.config import load

class ConfigTest(unittest.TestCase):
    def test_load(self):
        self.assertEqual(load("3"), 3)
"""
HOLLOW="""import unittest
import src.settings

class ConfigTest(unittest.TestCase):
    def test_load(self):
        assert True
"""
REPORT="docs/RUN_x.md"

class Gate(Fixture):
    def initialize(self,**tests):
        data=json.loads(PLAN.read_text(encoding="utf-8"))
        spec={"command":["python","-m","unittest","tests.test_config"],"files":["tests/test_config.py"],**tests}
        contract=data["tasks"][0]["contract"]
        contract["paths"]=["src/config.py","src/settings.py","tests/test_config.py"]
        contract["tests"]=spec
        if tests.get("command",0) is None:del contract["tests"]
        plan=Path(self.tmp.name)/"plan.json";plan.write_text(json.dumps(data),encoding="utf-8")
        self.call("init","--plan",str(plan));self.commit("init");self.call("begin")
    def put(self,path,text):
        p=self.root/path;p.parent.mkdir(exist_ok=True);p.write_text(text,encoding="utf-8")
    def implement(self,code="def load(text):\n    return int(text)\n"):
        self.put("src/config.py",code)
        self.put(REPORT,"- A1: PASS — claimed\n- A2: PASS — claimed\n")
        self.commit("work")
    def finish(self,*extra,**kw):
        return self.call("finish","verified","--report",REPORT,"--note","done",*extra,**kw)
    def status(self):return cli.load(self.root)[0]["nodes"][0]["status"]

    def test_red_then_green_is_verified_by_tests(self):
        self.initialize();self.put("tests/test_config.py",GOOD)
        self.assertIn("Recorded failing tests",self.call("red"))
        self.implement();self.finish()
        self.assertEqual(self.status(),"verified")
        record=cli.load(self.root)[0]["events"][-1]["verification"]
        self.assertEqual(record["by"],"tests")
        self.assertFalse(gate.red_path(self.root).exists())
    def test_false_pass_on_broken_code_is_rejected(self):
        self.initialize();self.put("tests/test_config.py",GOOD);self.call("red")
        self.implement("def load(text:\n")
        self.assertIn("did not pass",self.finish(success=False))
        self.assertEqual(self.status(),"open");self.assertTrue(task.session_path(self.root).exists())
    def test_person_cannot_override_failing_tests(self):
        self.initialize();self.put("tests/test_config.py",GOOD);self.call("red")
        self.implement("def load(text):\n    return 0\n")
        with patch.object(cli,"ask_person",return_value=True) as ask:
            self.assertIn("did not pass",self.finish("--confirm",success=False))
        ask.assert_not_called()
    def test_missing_red_is_not_verified(self):
        self.initialize();self.put("tests/test_config.py",GOOD);self.implement()
        self.assertIn("no recorded failure",self.finish(success=False))
        self.assertEqual(self.status(),"open")
    def test_test_changed_after_red_is_not_verified(self):
        self.initialize();self.put("tests/test_config.py",GOOD);self.call("red")
        self.put("tests/test_config.py",GOOD.replace(', 3)',', int(3))'));self.implement()
        self.assertIn("changed after",self.finish(success=False))
    def test_hollow_test_is_not_verified(self):
        self.initialize();self.put("tests/test_config.py",HOLLOW);self.call("red")
        self.put("src/settings.py","");self.implement()
        self.assertIn("test_load",self.finish(success=False))
        self.assertEqual(self.status(),"open")
    def test_contract_without_tests_needs_a_person(self):
        self.initialize(command=None);self.implement()
        self.assertIn("contract has no tests",self.finish(success=False))
        with patch.object(cli,"ask_person",return_value=False):self.finish("--confirm",success=False)
        self.assertEqual(self.status(),"open")
        with patch.object(cli,"ask_person",return_value=True):self.finish("--confirm")
        record=cli.load(self.root)[0]["events"][-1]["verification"]
        self.assertEqual((self.status(),record["by"]),("verified","person"))
        self.assertTrue(record["missing"])
    def test_confirm_requires_a_terminal(self):
        self.initialize(command=None);self.implement()
        with patch.object(sys,"stdin",open(__file__,encoding="utf-8")) as f:
            self.addCleanup(f.close);self.assertIn("terminal",self.finish("--confirm",success=False))
    def test_red_requires_failing_tests_before_implementation(self):
        self.initialize()
        self.assertIn("tests/test_config.py",self.call("red",success=False))   # not written yet
        self.put("tests/test_config.py","import unittest\nclass T(unittest.TestCase):\n    def test_a(self):self.assertEqual(len('a'),1)\n")
        self.assertIn("already pass",self.call("red",success=False))
        self.put("tests/test_config.py",GOOD);self.put("src/config.py","VALUE=2\n")
        self.assertIn("src/config.py",self.call("red",success=False))
        self.assertFalse(gate.red_path(self.root).exists())
    def test_red_from_another_session_does_not_count(self):
        self.initialize();self.put("tests/test_config.py",GOOD);self.call("red")
        p=gate.red_path(self.root);old=json.loads(p.read_text(encoding="utf-8"))
        p.write_text(json.dumps({**old,"base":"0"*40}),encoding="utf-8")
        self.implement();self.assertIn("no recorded failure",self.finish(success=False))
    def test_timeout_and_no_tests_are_not_a_failure_record(self):
        self.initialize(command=["python","-c","import time;time.sleep(30)"],timeout=1)
        self.put("tests/test_config.py",GOOD)
        self.assertIn("timed out",self.call("red",success=False))
    def test_unverified_outcomes_do_not_run_tests(self):
        self.initialize();self.put("src/config.py","broken(")
        self.put(REPORT,"- A1: FAIL — broken\n- A2: PASS — x\n");self.commit("work")
        with patch.object(gate,"run_tests",side_effect=AssertionError):
            self.call("finish","failed","--report",REPORT,"--note","broken")
        self.assertEqual(self.status(),"failed")
    def test_invalid_test_contract_is_rejected(self):
        for bad in ({"command":[]},{"command":"pytest"},{"files":[]},{"files":["other.py"]},{"timeout":0}):
            with self.subTest(bad):
                with self.assertRaises(AssertionError):self.initialize(**bad)
                self.assertFalse((self.root/"tracking").exists())
    def test_brief_explains_the_order(self):
        self.initialize();text=self.call("brief")
        self.assertIn("dev-task red",text);self.assertIn("python -m unittest tests.test_config",text)

    def supervise(self,action):
        def worker(root,argv,prompt,env,seconds):
            action(env);return {"exit_code":0,"timed_out":False,"seconds":0,"output_bytes":0,"output_tail":""}
        with patch.object(orch,"POSIX",True),patch.object(orch,"worker",worker):
            return orch.run(self.root,"P01",["simulated"],max_attempts=1,resume=True)
    def write_result(self,env,code):
        self.put("src/config.py",code)
        self.put(env["DEV_TASK_REPORT"],"- A1: PASS — claimed\n- A2: PASS — claimed\n")
    def test_supervisor_accepts_red_then_green(self):
        self.initialize()
        def action(env):
            self.put("tests/test_config.py",GOOD);self.call("red")
            self.write_result(env,"def load(text):\n    return int(text)\n")
        self.assertTrue(self.supervise(action)["ready"])
    def test_supervisor_retries_failing_tests(self):
        self.initialize()
        def action(env):
            self.put("tests/test_config.py",GOOD);self.call("red");self.write_result(env,"def load(text):\n    return 0\n")
        r=self.supervise(action)
        self.assertEqual(r["reason"],"node_attempt_limit");self.assertEqual(self.status(),"open")
    def test_supervisor_stops_for_a_person_without_red(self):
        self.initialize()
        def action(env):
            self.put("tests/test_config.py",GOOD);self.write_result(env,"def load(text):\n    return int(text)\n")
        r=self.supervise(action)
        self.assertEqual(r["reason"],"person_confirmation_required")
        self.assertEqual(self.status(),"open");self.assertTrue(task.session_path(self.root).exists())

class Hollow(unittest.TestCase):
    def hollow(self,body,head="from src.config import load, LIMIT\nimport src.config as config\nimport pytest\n"):
        text=head+"def test_x(self=None):\n"+"".join("    "+l+"\n" for l in body.split("\n"))
        return bool(gate.hollow_tests(text))
    def test_hollow(self):
        for body in ("assert True","pass","assert 1 == 1","x = 1\nassert x == 1","assert config","assert load is not None",
                     "assert load(1) == load(1)","self.assertTrue(True)","self.assertEqual(1, 1)","load(1)",
                     "try:\n    pass\nfinally:\n    pass"):
            with self.subTest(body):self.assertTrue(self.hollow(body))
    def test_meaningful(self):
        for body in ("assert load(1) == 1","assert LIMIT == 3","assert config.LIMIT","x = load(1)\nassert x == 1",
                     "self.assertEqual(load(1), 1)","with pytest.raises(ValueError):\n    load('x')",
                     "with self.assertRaises(ValueError):\n    load('x')","for v in (1, 2):\n    assert load(v) == v",
                     "a, b = load(1)\nassert a","assert not load(0)","self.assertRaises(ValueError, load, 'x')"):
            with self.subTest(body):self.assertFalse(self.hollow(body))
    def test_helper_with_a_real_check_counts(self):
        head="from src.config import load\ndef check(v):\n    assert load(v) == v\n"
        self.assertFalse(self.hollow("check(1)",head))
    def test_fixture_argument_counts(self):
        self.assertFalse(gate.hollow_tests("def test_x(client):\n    assert client.ok\n"))
    def test_no_test_functions(self):
        self.assertTrue(gate.hollow_tests("import src.config\n"))
