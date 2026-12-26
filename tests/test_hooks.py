"""Claude Code hooks: restore the directive, report work outside the current task."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from devgraph import cli, hooks, orchestrator as orch, task_directive as task
from tests.test_workflow import Fixture, PLAN

class Hooks(Fixture):
    def setUp(self):
        super().setUp();self.initialize()
    def event(self,name,**kw):
        return hooks.handle(self.root,{"hook_event_name":name,"session_id":"s1",**kw})
    def start(self,source="startup"):
        return self.event("SessionStart",source=source)["hookSpecificOutput"]["additionalContext"]
    def stop(self,**kw):
        out=self.event("Stop",**kw)
        if out:self.assertEqual(out["decision"],"block")
        return out and out["reason"]
    def edit(self,path,text="VALUE=5\n"):
        p=self.root/path;p.parent.mkdir(exist_ok=True);p.write_text(text,encoding="utf-8")

    def test_directive_at_start_and_after_compaction(self):
        self.assertIn("No active task",self.start())
        self.call("begin")
        for source in ("compact","resume"):
            text=self.start(source)
            self.assertIn("Active task: P01.01",text)
            self.assertIn("## Acceptance criteria",text);self.assertIn("`src/config.py`",text)
    def test_long_directive_fits_the_hook_limit(self):
        with patch.object(task,"brief",return_value="x"*50000):text=self.start()
        self.assertLess(len(text),10000);self.assertIn("devgraph brief",text)
    def test_inconsistent_tracking_is_reported_at_start(self):
        self.call("begin")
        c=self.root/task.CONTRACTS;d=json.loads(c.read_text(encoding="utf-8"));d["tasks"]["P01.01"]["goal"]="other"
        c.write_text(json.dumps(d),encoding="utf-8")
        self.assertIn("Graph or contract changed",self.start("compact"))
        self.assertIn("Graph or contract changed",self.stop())
    def test_out_of_scope_change_is_reported_once(self):
        self.call("begin");self.start()
        self.edit("src/config.py");self.assertIsNone(self.stop())
        self.edit("src/extra.py");self.assertIn("src/extra.py",self.stop())
        self.assertIsNone(self.stop())
        self.edit("src/more.py");self.assertIn("src/more.py",self.stop())
    def test_change_without_a_task_is_reported(self):
        self.start();self.assertIsNone(self.stop())
        self.edit("src/config.py");self.assertIn("src/config.py",self.stop())
        self.assertIsNone(self.stop(stop_hook_active=True))
    def test_committed_change_without_a_task_is_reported(self):
        self.start();self.edit("src/config.py");self.commit("quiet change")
        self.assertIn("src/config.py",self.stop())
    def test_change_outside_the_project_folder_is_reported(self):
        self.start();(self.repo/"other/file.py").write_text("VALUE=3\n",encoding="utf-8")
        self.assertIn("other/file.py",self.stop())
    def test_earlier_changes_are_not_blamed(self):
        self.edit("src/config.py");self.start();self.assertIsNone(self.stop())
        self.edit("src/config.py","VALUE=6\n");self.assertIn("src/config.py",self.stop())
    def test_resume_keeps_the_first_snapshot(self):
        self.start();self.edit("src/config.py");self.start("compact")
        self.assertIn("src/config.py",self.stop())
    def test_finished_task_is_not_reported(self):
        self.start();self.call("begin");self.write_test();self.call("red")
        self.edit("src/config.py","VALUE=2\n");self.edit("docs/RUN_x.md","- A1: PASS — ok\n- A2: PASS — ok\n")
        self.commit("work");self.call("finish","verified","--report","docs/RUN_x.md","--note","ok")
        self.assertIsNone(self.stop());self.commit("outcome");self.assertIsNone(self.stop())
        self.edit("src/config.py","VALUE=9\n");self.assertIn("src/config.py",self.stop())
    def test_planning_changes_are_not_reported(self):
        self.start();self.call("focus","P01.01","--reason","chosen");self.assertIsNone(self.stop())
    def test_supervisor_run_is_left_alone(self):
        self.start();self.edit("src/config.py");lock=orch.git_path(self.root,orch.LOCK);lock.mkdir()
        try:self.assertIsNone(self.stop())
        finally:lock.rmdir()

    def settings(self):return json.loads((self.root/".claude/settings.local.json").read_text(encoding="utf-8"))
    def test_install_keeps_existing_settings(self):
        mine={"hooks":[{"type":"command","command":"echo mine"}]}
        self.edit(".claude/settings.local.json",json.dumps({"model":"x","hooks":{"Stop":[mine]}}))
        self.call("install-hooks");first=self.settings();self.call("install-hooks")
        self.assertEqual(first,self.settings())
        self.assertEqual(first["model"],"x");self.assertEqual(first["hooks"]["Stop"][0],mine)
        self.assertEqual([len(first["hooks"][k]) for k in ("SessionStart","Stop")],[1,2])
        self.assertTrue(task.clean(self.root))      # a local settings file must not block begin
        self.call("begin")
    def test_hooks_from_before_the_rename_are_replaced_and_still_run(self):
        self.call("install-hooks");now=self.settings()
        text=json.dumps(now).replace('"-m", "devgraph"','"-m", "dev_task_graph"');self.assertNotEqual(json.loads(text),now)
        self.edit(".claude/settings.local.json",text)
        hook=json.loads(text)["hooks"]["SessionStart"][0]["hooks"][0]
        r=subprocess.run([hook["command"],*hook["args"]],env={**os.environ,"PYTHONPATH":str(PLAN.parents[1])},cwd=self.tmp.name,
                         input=b'{"hook_event_name":"SessionStart","session_id":"s","source":"startup"}',capture_output=True)
        self.assertEqual(r.returncode,0,r.stderr);self.assertIn(b"P01.01",r.stdout)
        self.call("install-hooks");self.assertEqual(self.settings(),now)
    def test_install_refuses_broken_settings(self):
        self.edit(".claude/settings.local.json","{broken")
        self.call("install-hooks",success=False)
        self.assertEqual((self.root/".claude/settings.local.json").read_text(encoding="utf-8"),"{broken")
    def test_installed_command_runs_with_korean_text(self):
        self.call("install-hooks")
        hook=self.settings()["hooks"]["SessionStart"][0]["hooks"][0]
        env={**os.environ,"PYTHONPATH":str(PLAN.parents[1]),"PYTHONUTF8":"0","PYTHONIOENCODING":"cp949"}
        event=json.dumps({"hook_event_name":"SessionStart","session_id":"한글","source":"startup"},ensure_ascii=False)
        r=subprocess.run([hook["command"],*hook["args"]],env=env,input=event.encode("utf-8"),capture_output=True,cwd=self.tmp.name)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("P01.01 — ",json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"])
