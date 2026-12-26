"""Evidence for a verified outcome: contracted tests that failed before the
implementation and pass now, unchanged. Anything less needs a person.
Not a sandbox: an agent with full file access can still forge local records.
"""
import ast
import datetime
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from . import task_directive as task

RED="dev_task_graph_red.json"
TAIL=2000
NO_TESTS_RAN=5  # exit status of pytest, and of unittest since Python 3.12

class TestsFailed(ValueError):
    """The contracted tests do not pass now. Nobody can override this."""

class NeedsPerson(ValueError):
    """Tests pass or do not exist, but they do not prove the outcome."""

def validate(key,t):
    spec=t.get("tests")
    if spec is None:return
    command,files=spec.get("command"),spec.get("files")
    if not isinstance(command,list) or not command or not all(isinstance(x,str) and x and "\0" not in x for x in command):
        raise ValueError("Test command must be a nonempty argv list "+key)
    if not isinstance(files,list) or not files or not set(files)<=set(t["paths"]):
        raise ValueError("Test files must be listed in the allowed paths "+key)
    if type(spec.get("timeout",300))!=int or spec.get("timeout",300)<=0:
        raise ValueError("Test timeout must be positive seconds "+key)

def red_path(root):
    return task.session_path(root).with_name(RED)

def executable(name):
    if name in {"python","python3"}:return shutil.which("python") or shutil.which("python3") or sys.executable
    found=shutil.which(name)
    if not found:raise ValueError("Test command unavailable: "+name)
    return found

def stop(p):
    """End the test process together with anything it started."""
    if os.name=="posix":
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
    else:subprocess.run(["taskkill","/T","/F","/PID",str(p.pid)],capture_output=True)
    p.wait()

def run_tests(root,spec):
    """Return (exit code or None on timeout, end of the output)."""
    env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"};env.setdefault("PYTHONIOENCODING","utf-8")
    # A file, not a pipe: a leftover child process cannot keep this call waiting.
    with tempfile.TemporaryFile() as out:
        p=subprocess.Popen([executable(spec["command"][0]),*spec["command"][1:]],cwd=root,env=env,
                           stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
        try:code=p.wait(spec.get("timeout",300))
        except BaseException as e:
            stop(p)
            if not isinstance(e,subprocess.TimeoutExpired):raise
            code=None
        out.seek(max(0,out.seek(0,os.SEEK_END)-TAIL))
        return code,out.read().decode("utf-8",errors="replace").strip()

def hashes(root,files):
    return {p:hashlib.sha256((root/p).read_bytes().replace(b"\r\n",b"\n")).hexdigest() if (root/p).is_file() else None for p in files}

def record_red(root,g,c,s):
    """Record that the contracted tests fail while nothing but tests has changed."""
    paths=task.check(root,g,c,s);spec=c["tasks"][s["node"]].get("tests")
    if not spec:raise ValueError("The contract has no tests to record")
    early=sorted(p for p in paths if p not in spec["files"] and not task.REPORT.fullmatch(p))
    if early:raise ValueError("Record the failure before implementation; already changed: "+", ".join(early))
    current=hashes(root,spec["files"])
    absent=[p for p,h in current.items() if h is None]
    if absent:raise ValueError("Write the contracted test files first: "+", ".join(absent))
    code,tail=run_tests(root,spec)
    if code is None:raise ValueError("Tests timed out; no failure recorded\n"+tail)
    if code==0:raise ValueError("Tests already pass, so they do not check the missing work")
    if code==NO_TESTS_RAN:raise ValueError("No tests ran\n"+tail)
    record={"node":s["node"],"base":s["base"],"files":current,"exit_code":code,
            "at":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    red_path(root).write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8")
    return record,tail

def read_red(root,s):
    try:r=json.loads(red_path(root).read_text(encoding="utf-8"))
    except (OSError,ValueError):return None
    return r if (r.get("node"),r.get("base"))==(s["node"],s["base"]) else None

def missing(root,s,t):
    """Reasons why passing tests alone do not prove this outcome."""
    spec=t.get("tests")
    if not spec:return ["the contract has no tests"]
    reasons=[];red=read_red(root,s)
    if not red:reasons.append("no recorded failure before implementation")
    else:
        current=hashes(root,spec["files"])
        changed=[p for p in current if current[p]!=red["files"].get(p)]
        if changed:reasons.append("test files changed after the recorded failure: "+", ".join(changed))
    return reasons+weak(root,spec)

def weak(root,spec):
    names,hollow=[],[]
    for p in spec["files"]:
        if p.endswith(".py") and (root/p).is_file():
            try:n,h=inspect_tests((root/p).read_text(encoding="utf-8"))
            except (SyntaxError,UnicodeError):return ["cannot read the tests in "+p]
            names+=n;hollow+=[p+"::"+x for x in h]
    if not names:return ["no Python test functions whose content can be checked"]
    return ["tests that check nothing about the project: "+", ".join(hollow)] if hollow else []

def verify(root,s,t,confirm=None):
    """Return the verification record, or raise. A person may confirm missing proof, never a failure."""
    spec=t.get("tests")
    if spec:
        code,tail=run_tests(root,spec)
        if code!=0:
            raise TestsFailed("Contracted tests did not pass ("+("timed out" if code is None else "exit "+str(code))+"):\n"+tail)
    reasons=missing(root,s,t)
    if not reasons:return {"by":"tests","command":spec["command"],"failed_first_at":read_red(root,s)["at"]}
    if confirm and confirm(s["node"],reasons):
        return {"by":"person","missing":reasons,**({"command":spec["command"]} if spec else {})}
    raise NeedsPerson("Not proven by tests: "+"; ".join(reasons)+". A person can confirm it in a terminal with --confirm.")

# --- Do the tests look at the project at all? A heuristic, Python only. ---

FRAMEWORKS={"pytest","unittest"}
ONE_VALUE={"assertTrue","assertFalse","assertIsNone","assertIsNotNone"}
EXPECT={"raises","warns","assertRaises","assertRaisesRegex","assertWarns","assertWarnsRegex","assertLogs"}
FUNCTIONS=(ast.FunctionDef,ast.AsyncFunctionDef)

def names_in(node):
    return {n.id for n in ast.walk(node) if isinstance(n,ast.Name)}

def parameters(f):
    a=f.args
    return {x.arg for x in [*a.posonlyargs,*a.args,*a.kwonlyargs,a.vararg,a.kwarg] if x}-{"self","cls"}

def bindings(tree):
    """(target names, value) for each statement that gives a name a value."""
    for n in ast.walk(tree):
        if isinstance(n,ast.Assign):yield set().union(*map(names_in,n.targets)),n.value
        elif isinstance(n,(ast.AnnAssign,ast.AugAssign,ast.NamedExpr)) and n.value:yield names_in(n.target),n.value
        elif isinstance(n,(ast.For,ast.AsyncFor,ast.comprehension)):yield names_in(n.target),n.iter
        elif isinstance(n,ast.withitem) and n.optional_vars:yield names_in(n.optional_vars),n.context_expr
        elif isinstance(n,(*FUNCTIONS,ast.ClassDef)):yield {n.name},n

class Scope:
    """Names that lead to something outside the test file."""
    def __init__(self,tree,parent=None,extra=()):
        self.bare=set(parent.bare) if parent else set()     # imported, not used yet
        self.live=(set(parent.live) if parent else {"self"})|set(extra)
        for n in ast.walk(tree):
            if isinstance(n,(ast.Import,ast.ImportFrom)):
                for a in n.names:
                    source=n.module or "" if isinstance(n,ast.ImportFrom) else a.name
                    if source not in FRAMEWORKS:self.bare.add(a.asname or a.name.split(".")[0])
        self.live|=self.bare
        pairs=list(bindings(tree));size=-1
        while size!=len(self.live)+len(self.bare):
            size=len(self.live)+len(self.bare)
            for targets,value in pairs:
                if self.uses(value):
                    self.live|=targets
                    if self.only_imported(value):self.bare|=targets
    def uses(self,e):return bool(names_in(e)&self.live)
    def only_imported(self,e):
        """`assert module` or `x is not None`: true as soon as the import works."""
        if isinstance(e,ast.Name):return e.id in self.bare
        if isinstance(e,ast.UnaryOp):return self.only_imported(e.operand)
        if isinstance(e,ast.BoolOp):return all(map(self.only_imported,e.values))
        if isinstance(e,ast.Compare):
            sides=[e.left,*e.comparators]
            return len({ast.dump(x) for x in sides})==1 or (
                any(isinstance(x,ast.Constant) and x.value is None for x in sides) and self.only_imported(e.left))
        return False
    def checks(self,e):return self.uses(e) and not self.only_imported(e)

def called(node):
    f=node.func if isinstance(node,ast.Call) else None
    return f.attr if isinstance(f,ast.Attribute) else f.id if isinstance(f,ast.Name) else ""

def has_check(f,module,helpers,with_parameters=True,seen=()):
    scope=Scope(f,module,parameters(f) if with_parameters else ())
    for n in ast.walk(f):
        if isinstance(n,ast.Assert) and scope.checks(n.test):return True
        if isinstance(n,(ast.With,ast.AsyncWith)) and any(called(i.context_expr) in EXPECT for i in n.items) and any(map(scope.uses,n.body)):return True
        if not isinstance(n,ast.Call):continue
        name=called(n);on_self=isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=="self"
        if name in EXPECT and len(n.args)>1 and any(map(scope.uses,n.args[1:])):return True
        if name.startswith("assert") and name not in EXPECT:
            if not on_self and isinstance(n.func,ast.Attribute):
                if scope.uses(n.func.value):return True          # mock.assert_called_once()
            elif name in ONE_VALUE:
                if n.args and scope.checks(n.args[0]):return True
            elif any(map(scope.uses,n.args)) and len({ast.dump(a) for a in n.args[:2]})>1:return True
        if name in helpers and name not in seen and name!=f.name:
            given=any(map(scope.uses,[*n.args,*(k.value for k in n.keywords)]))
            if has_check(helpers[name],module,helpers,given,(*seen,f.name)):return True
    return False

def inspect_tests(text):
    """Return all test function names and those without a check that involves the project."""
    tree=ast.parse(text)
    # Names bound inside one function must not make another function look meaningful.
    top=ast.Module([n for n in tree.body if not isinstance(n,(*FUNCTIONS,ast.ClassDef))],[])
    module=Scope(top)
    owned=[n for b in [tree,*(x for x in tree.body if isinstance(x,ast.ClassDef))] for n in b.body if isinstance(n,FUNCTIONS)]
    for n in tree.body:
        if isinstance(n,(*FUNCTIONS,ast.ClassDef)) and module.uses(n):module.live.add(n.name)
    helpers={n.name:n for n in owned if not n.name.startswith("test")}
    tests=[n for n in owned if n.name.startswith("test")]
    return [n.name for n in tests],[n.name for n in tests if not has_check(n,module,helpers)]

def hollow_tests(text):
    names,hollow=inspect_tests(text)
    return hollow if names else ["no test functions"]
