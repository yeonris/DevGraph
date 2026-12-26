"""Opt-in foreground supervisor. The worker cannot declare the milestone done.
The controller owns session completion and local commits. Not a sandbox.
"""
import datetime
import json
import os
import selectors
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from . import development_graph as graph
from . import task_directive as task
from . import gate

LOG_LIMIT=65536
POSIX=os.name=="posix"
LOCK="dev_task_graph_orchestrator.lock"

def pending(g,through):
    nodes=graph.validate(g)
    if through not in graph.PRIORITY:raise ValueError("Unknown milestone: "+through)
    roots=graph.PRIORITY[:graph.PRIORITY.index(through)+1]
    result=[]
    for r in roots:
        group=[n for n in nodes.values() if n["id"].split(".")[0]==r]
        if not group:raise ValueError("Milestone contains an empty objective: "+r)
        result.extend(n for n in group if n["status"]!="verified" or graph.waiting(g,n))
    return result

def delivery_ready(root,g,through):
    return not pending(g,through) and task.clean(root) and not task.session_path(root).exists()

def git_path(root,name):
    p=Path(task.git(root,"rev-parse","--git-path",name).strip())
    return (root/p).resolve() if not p.is_absolute() else p

def command_from_json(raw):
    if not raw:raise ValueError("--agent-command-json is required with --execute")
    argv=json.loads(raw)
    if not isinstance(argv,list) or not argv or not all(isinstance(x,str) and x and "\x00" not in x for x in argv):
        raise ValueError("Agent command must be a nonempty JSON argv array")
    exe=shutil.which(argv[0])
    if not exe:raise ValueError("Agent executable unavailable: "+argv[0])
    return [str(Path(exe).resolve()),*argv[1:]]

def worker(root,argv,prompt,env,seconds):
    """Bound output memory and process time; terminate the foreground process group."""
    if not POSIX:raise ValueError("Foreground execution currently requires POSIX")
    tail=bytearray()
    size=0
    timed_out=False
    started=time.monotonic()
    with tempfile.TemporaryFile() as input_file:
        input_file.write(prompt.encode("utf-8"));input_file.seek(0)
        p=subprocess.Popen(argv,cwd=root,stdin=input_file,stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT,env={**os.environ,**env},start_new_session=True)
        try:
            fd=p.stdout.fileno()
            os.set_blocking(fd,False)
            with selectors.DefaultSelector() as sel:
                sel.register(fd,selectors.EVENT_READ)
                while p.poll() is None:
                    remaining=seconds-(time.monotonic()-started)
                    if remaining<=0:
                        timed_out=True
                        break
                    for key,_ in sel.select(min(.1,remaining)):
                        try:chunk=os.read(key.fd,8192)
                        except BlockingIOError:continue
                        if not chunk:sel.unregister(key.fd);continue
                        size+=len(chunk);tail.extend(chunk)
                        if len(tail)>LOG_LIMIT:del tail[:-LOG_LIMIT]
        finally:
            # Do not allow same-process-group background workers to outlive the call.
            # Detached processes/external services are not covered by this guard.
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait(timeout=5)
            try:
                for _ in range(128):
                    chunk=os.read(fd,8192)
                    if not chunk:break
                    size+=len(chunk);tail.extend(chunk)
                    if len(tail)>LOG_LIMIT:del tail[:-LOG_LIMIT]
            except BlockingIOError:pass
            p.stdout.close()
    return {"exit_code":p.returncode,"timed_out":timed_out,
            "seconds":round(time.monotonic()-started,3),"output_bytes":size,
            "output_tail":tail.decode("utf-8",errors="replace")}

def staged(root):
    return bool(task.git(task.repo_root(root),"diff","--cached","--name-only","-z"))

def write_log(path,data):
    with path.open("a",encoding="utf-8") as f:
        f.write(json.dumps(data,ensure_ascii=False)+"\n")

def report_path(s):
    return "docs/RUN_ORCH_"+s["base"][:12]+"_"+s["node"].replace(".","_")+".md"

def audit_worker(root,g,c,cfg,s,expected_report):
    # Reload from disk rather than trust a worker's summary or in-memory state.
    from . import cli
    fresh_g,fresh_c,fresh_cfg=cli.load(root)
    if any(task.digest(a)!=task.digest(b) for a,b in ((g,fresh_g),(c,fresh_c),(cfg,fresh_cfg))):
        raise ValueError("Worker changed graph, contracts or project configuration")
    if not task.session_path(root).exists() or task.read_session(root)!=s:
        raise ValueError("Worker changed or removed the active session")
    if task.git(root,"rev-parse","HEAD").strip()!=s["base"] or staged(root):
        raise ValueError("Worker committed/staged changes; supervisor owns Git writes")
    paths=task.check(root,fresh_g,fresh_c,s)
    unexpected=[p for p in paths if task.REPORT.fullmatch(p) and p!=expected_report]
    if unexpected:raise ValueError("Unexpected report paths: "+", ".join(sorted(unexpected)))
    for p in paths:
        path=root/p
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("Symlink or escaped path in worker changes: "+p)
    return paths

class WhitespaceError(ValueError):
    """git diff --check rejected the worker's text; the worker can correct it."""

def check_whitespace(root):
    r=subprocess.run(["git","diff","--cached","--check"],cwd=root,capture_output=True)
    if r.returncode==0:return
    found=[l for l in r.stdout.decode("utf-8",errors="replace").splitlines() if l and l[0] not in "+- "]
    if not found:r.check_returncode()
    raise WhitespaceError("; ".join(found[:10]))

def commit_paths(root,paths,message,check=False):
    """Commit exactly these paths. On failure, unstage them; file contents are never touched."""
    if not paths:raise ValueError("No changed files to commit")
    if staged(root):raise ValueError("Unexpected staged changes")
    paths=sorted(paths)
    try:
        subprocess.run(["git","add","--",*paths],cwd=root,check=True,capture_output=True)
        prefix=task.scope_prefix(root)
        actual=set(task.git(task.repo_root(root),"diff","--cached","--name-only","-z").split("\0"))-{""}
        if actual!={prefix+p for p in paths}:raise ValueError("Staged path set differs from approved changes")
        if check:check_whitespace(root)
        subprocess.run(["git","commit","-m",message],cwd=root,check=True,capture_output=True)
    except Exception:
        # Nothing was staged before this call, so this restores the index for --resume.
        subprocess.run(["git","reset","-q","--",*paths],cwd=root,capture_output=True)
        raise
    if not task.clean(root):raise ValueError("Commit left unexpected dirty worktree")

def classify(results):
    values={r["status"] for r in results.values()}
    return "failed" if "FAIL" in values else "blocked" if "NOT_RUN" in values else "verified"

def run(root,through,argv,*,max_rounds=12,max_attempts=3,timeout=900,max_seconds=3600,resume=False):
    """One foreground run, serial tasks; exit only at completion or explicit stop."""
    from . import cli
    root=Path(root).resolve()
    if any(type(x)!=int or x<=0 for x in (max_rounds,max_attempts,timeout,max_seconds)):
        raise ValueError("All execution limits must be positive integers")
    g,c,cfg=cli.load(root)
    pending(g,through);graph.audit(g,root)
    if not POSIX:raise ValueError("Foreground execution currently requires POSIX")
    lock=git_path(root,LOCK)
    log_dir=git_path(root,"dev_task_graph_runs")
    log_dir.mkdir(parents=True,exist_ok=True)
    log=log_dir/(datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:8]+".jsonl")
    # Cooperative lock; never automatically steal a stale lock.
    lock.mkdir()
    attempts={}
    started=time.monotonic()
    previous=""
    count=0
    def record(event,**details):
        write_log(log,{"event":event,"at":datetime.datetime.now(datetime.timezone.utc).isoformat(),**details})
    def result(reason):
        latest,_,_=cli.load(root)
        remaining=[n["id"] for n in pending(latest,through)]
        ready=delivery_ready(root,latest,through)
        record("stop",reason=reason,ready=ready,pending=remaining,rounds=count)
        return {"ready":ready,"reason":reason,"through":through,"pending":remaining,"rounds":count,"log":str(log)}
    try:
        (lock/"owner.json").write_text(json.dumps({"pid":os.getpid(),"scope":task.scope_prefix(root),"log":str(log)},indent=2),encoding="utf-8")
        record("start",through=through,max_rounds=max_rounds,max_attempts=max_attempts,timeout=timeout,max_seconds=max_seconds)
        if task.session_path(root).exists():
            if not resume:raise ValueError("Active task exists; use --resume only after reviewing its state")
            s=task.read_session(root)
            if s["node"].split(".")[0] not in graph.PRIORITY[:graph.PRIORITY.index(through)+1]:
                raise ValueError("Active task is outside the milestone")
            audit_worker(root,g,c,cfg,s,report_path(s))
        elif not task.clean(root):
            raise ValueError("Dirty worktree; reconcile before running")
        while count<max_rounds and time.monotonic()-started<max_seconds:
            g,c,cfg=cli.load(root)
            if delivery_ready(root,g,through):
                graph.audit(g,root)
                return result("milestone_verified")
            remaining=pending(g,through)
            if not remaining:return result("finalization_required")
            if task.session_path(root).exists():
                s=task.read_session(root)
            else:
                n=task.selected(g,c)
                if not n or n["id"] not in {x["id"] for x in remaining}:
                    return result("blocked_or_prerequisite_outside_target")
                if attempts.get(n["id"],0)>=max_attempts:
                    return result("node_attempt_limit")
                s=task.start(root,g,c)
            key=s["node"];report=report_path(s)
            if attempts.get(key,0)>=max_attempts:return result("node_attempt_limit")
            paths=audit_worker(root,g,c,cfg,s,report)
            # A resume may contain an old report. Require a fresh/updated result
            # after each invocation; never accept a stale PASS on changed code.
            report_file=root/report
            if report_file.exists() and (not report_file.is_file() or report_file.stat().st_size>1024*1024):
                raise ValueError("Existing report is not a bounded regular file")
            old_report=report_file.read_bytes() if report_file.is_file() else None
            attempts[key]=attempts.get(key,0)+1;count+=1
            remaining_time=max_seconds-(time.monotonic()-started)
            if remaining_time<=0:return result("time_limit")
            prompt=task.brief(g,c,key)+f"""
## Foreground supervisor invocation
Delivery target: through {through}. This invocation is ONLY for {key}.
Do the actual scoped implementation and tests. Write/update exactly {report}
with the acceptance lines specified above and fresh concrete observations.
If the directive lists contracted tests, write them first and run `devgraph red`
before implementing; it is the only devgraph command you may run here.
Do NOT stage, commit, call finish/begin/cancel, alter graph/contracts/project
configuration, or start background agents. The supervisor will audit and commit.
Do not change external systems, publish or push. Keep failures disabled.
If unable to finish, use honest FAIL / NOT_RUN; preserve working changes.
Do not claim all criteria pass without actual evidence.
Previous invocation finding: {previous or "none"}
Existing scoped changes: {", ".join(sorted(paths)) or "none"}
"""
            record("invoke",node=key,attempt=attempts[key],report=report)
            invocation=worker(root,argv,prompt,{prefix+name:value for prefix in ("DEVGRAPH_","DEV_TASK_")
                for name,value in (("NODE",key),("REPORT",report),("TARGET",through))},min(timeout,remaining_time))
            # Logs may contain sensitive agent output. Local Git metadata only.
            record("worker_exit",node=key,attempt=attempts[key],**invocation)
            paths=audit_worker(root,g,c,cfg,s,report)
            if invocation["timed_out"]:return result("worker_timeout_preserved")
            if invocation["exit_code"]!=0:return result("worker_error_preserved")
            p=root/report
            if not p.is_file() or p.stat().st_size>1024*1024:
                previous="Worker exited without a usable new acceptance report. Resume the active node."
                record("retry",node=key,reason=previous)
                continue
            data=p.read_bytes()
            if data==old_report or report not in paths:
                previous="No fresh report or scoped result. Resume the same node with actual evidence."
                record("retry",node=key,reason=previous)
                continue
            try:
                results=task.parse_report(data.decode("utf-8"),c["tasks"][key])
                status=classify(results)
                task.assess(status,results)
                if status=="verified" and not paths.intersection(c["tasks"][key]["paths"]) and not c["tasks"][key].get("verification_only",False):
                    raise ValueError("No feature/test change for claimed completion")
            except (ValueError,UnicodeError) as e:
                previous="Incomplete outcome: "+str(e)
                record("retry",node=key,reason=previous)
                continue
            verification=None
            if status=="verified":
                try:verification=gate.verify(root,s,c["tasks"][key])
                except gate.TestsFailed as e:
                    previous=str(e)
                    record("retry",node=key,reason=previous)
                    continue
                except gate.NeedsPerson as e:
                    record("person_required",node=key,reason=str(e))
                    return result("person_confirmation_required")
                if audit_worker(root,g,c,cfg,s,report)!=paths:raise ValueError("The tests changed or created tracked files")
            try:commit_paths(root,paths,"task "+key+": "+status+" implementation evidence",check=True)
            except WhitespaceError as e:
                previous="Whitespace errors or conflict markers; fix them and update the report: "+str(e)
                record("retry",node=key,reason=previous)
                continue
            task.finish(root,g,c,s,status,report,"Supervisor recorded worker acceptance outcomes",verification=verification)
            expected={task.GRAPH,*cli.VIEWS}
            changed=task.changed(root,task.git(root,"rev-parse","HEAD").strip())
            if not changed or not changed<=expected:raise ValueError("Unexpected graph finalization changes")
            commit_paths(root,changed,"tracking: record "+key+" "+status)
            record("outcome",node=key,status=status,report=report,head=task.git(root,"rev-parse","HEAD").strip())
            previous="Previous scoped outcome: "+status+"; read its committed report "+report
            if status=="blocked":return result("documented_blocker")
        # Last allowed round may have completed the target.
        return result("milestone_verified" if delivery_ready(root,cli.load(root)[0],through) else "execution_budget")
    except BaseException as e:
        record("error",kind=type(e).__name__,message=str(e))
        raise
    finally:
        owner=lock/"owner.json"
        if owner.exists():owner.unlink()
        lock.rmdir()
