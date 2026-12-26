"""Claude Code hooks. They put the directive back into context and report work
outside the current task. They report; they never undo or block a file change.
"""
import hashlib
import json
import subprocess
import sys

from . import gate
from . import orchestrator as orch
from . import task_directive as task

SETTINGS=".claude/settings.local.json"
LIMIT=9500  # Claude Code moves hook text above 10,000 characters out of the context.

def mark_path(root,data):
    name=hashlib.sha256(data.get("session_id","").encode("utf-8")).hexdigest()[:16]+".json"
    return orch.git_path(root,"dev_task_graph_hooks")/name

def save(path,mark):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(mark,ensure_ascii=False),encoding="utf-8")

def snapshot(root):
    """What was already changed when the conversation started."""
    head=task.git(root,"rev-parse","HEAD").strip()
    return {"head":head,"files":hashes(root,task.changed(root,head)),"told":[]}

def hashes(root,paths):
    outside="OUTSIDE_SCOPE:";repo=task.repo_root(root)
    found={}
    for p in paths:
        base,rel=(repo,p[len(outside):]) if p.startswith(outside) else (root,p)
        found[p]=gate.hashes(base,[rel])[rel]
    return found

def unowned(root,g,mark):
    """Changes since the snapshot that belong to no finished task."""
    from . import cli
    head=task.git(root,"rev-parse","HEAD").strip()
    commits=set(task.git(root,"rev-list",mark["head"]+"..HEAD").split())
    if commits:
        for e in g["events"]:
            if e.get("base") and e["evidence"]:
                commits-=set(task.git(root,"rev-list",e["base"]+".."+e["evidence"][-1]["commit"]).split())
    paths=task.changed(root,head)
    prefix=task.scope_prefix(root)
    for commit in commits:
        for p in task.git(root,"show","--format=","--name-only","--no-renames","-z",commit).split("\0"):
            p=p.strip("\n")
            if p:paths.add(p[len(prefix):] if p.startswith(prefix) else "OUTSIDE_SCOPE:"+p)
    paths-={*cli.CONTROL,"AGENTS.md"}
    now=hashes(root,paths)
    return sorted(p for p in paths if p not in mark["files"] or mark["files"][p]!=now[p])

def start_text(root):
    from . import cli
    try:
        g,c,_=cli.load(root)
        s=task.read_session(root) if task.session_path(root).exists() else None
        if s:task.assert_current(root,g,c,s)
        head="Active task: "+s["node"]+". Continue it within its contract." if s else \
             "No active task. Run `devgraph begin` before changing project files."
        text=head+"\n\n"+task.brief(g,c,s["node"] if s else None)
    except (ValueError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        text="DevGraph tracking is inconsistent. Tell the user before changing files: "+str(e)
    return text if len(text)<=LIMIT else text[:LIMIT]+"\n\n(cut; run `devgraph brief` for the full directive)"

def stop_reason(root,mark):
    from . import cli
    try:
        g,c,_=cli.load(root)
        if task.session_path(root).exists():
            task.check(root,g,c,task.read_session(root))
            return None
        paths=unowned(root,g,mark)
    except (ValueError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        return ("DevGraph check failed: "+str(e)+"\nTell the user what changed and why. Do not widen the contract "
                "or discard work on your own.")
    if not paths:return None
    return ("Files changed without an active task: "+", ".join(paths)+"\nTell the user, and ask whether this belongs to a "
            "new task (`devgraph add`) or should be undone. Do not discard work on your own.")

def handle(root,data):
    event=data["hook_event_name"];path=mark_path(root,data)
    if event=="SessionStart":
        if not path.exists() or data.get("source") in {"startup","clear"}:save(path,snapshot(root))
        return {"hookSpecificOutput":{"hookEventName":event,"additionalContext":start_text(root)}}
    if event!="Stop" or data.get("stop_hook_active") or orch.git_path(root,orch.LOCK).exists():return None
    if not path.exists():save(path,snapshot(root))   # installed in the middle of a conversation
    mark=json.loads(path.read_text(encoding="utf-8"))
    reason=stop_reason(root,mark)
    if not reason or reason in mark["told"]:return None
    mark["told"].append(reason);save(path,mark)
    return {"decision":"block","reason":reason}

def install(root):
    """Connect the hooks for this computer; other settings stay as they are."""
    path=root/SETTINGS
    try:settings=json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError as e:raise ValueError("Settings file is not valid JSON, nothing changed: "+str(path)) from e
    args=["-m","devgraph","--project",root.as_posix(),"hook"]
    former=["-m","dev_task_graph",*args[2:]]  # installed before the rename
    hooks=settings.setdefault("hooks",{})
    for event in ("SessionStart","Stop"):
        kept=[g for g in hooks.get(event,[]) if not any(h.get("args") in (args,former) for h in g.get("hooks",[]))]
        hooks[event]=kept+[{"hooks":[{"type":"command","command":sys.executable,"args":args,"timeout":60}]}]
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(settings,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    # The file holds paths of this computer. An untracked file would also make begin refuse.
    ignored=subprocess.run(["git","check-ignore","-q",SETTINGS],cwd=root).returncode==0
    if not ignored:
        exclude=orch.git_path(root,"info/exclude");exclude.parent.mkdir(exist_ok=True)
        old=exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        exclude.write_text(old+("" if not old or old.endswith("\n") else "\n")+"/"+task.scope_prefix(root)+SETTINGS+"\n",encoding="utf-8")
    return path
