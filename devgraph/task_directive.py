"""Generate a bounded implementation directive from the task graph and audit its scope.

This is a local workflow guard, not a sandbox or a verifier of reported engine results.
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from . import development_graph as graph

ROOT=graph.ROOT
# Files in Git metadata keep the package's former name so a task in progress is not lost.
SESSION="dev_task_graph_active.json"
CONTRACTS="tracking/contracts.json"
GRAPH="tracking/graph.json"
NEXT="docs/NEXT_TASK.md"
OUTCOMES={"PASS","FAIL","NOT_RUN"}
REPORT=re.compile(r"docs/RUN_[A-Za-z0-9_-]+\.md")

def read(root,rel):
    return json.loads((root/rel).read_text(encoding="utf-8"))

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,encoding="utf-8")

def repo_root(root):
    return Path(git(root,"rev-parse","--show-toplevel").strip()).resolve()

def scope_prefix(root):
    return git(root,"rev-parse","--show-prefix").strip()

def session_path(root):
    # Per Git worktree, shared by all scopes in that worktree.
    p=Path(git(root,"rev-parse","--git-path",SESSION).strip())
    return (root/p).resolve() if not p.is_absolute() else p

def read_session(root):
    return json.loads(session_path(root).read_text(encoding="utf-8"))

def clean(root):
    return not git(repo_root(root),"status","--porcelain","--untracked-files=all").strip()

def validate_contracts(g,c):
    from . import gate
    nodes=graph.validate(g)
    if c.get("schema")!=1 or not c["mission"].strip() or not c["rules"]:
        raise ValueError("Invalid mission contract")
    if not isinstance(c.get("read",[]),list) or not all(isinstance(p,str) and p for p in c.get("read",[])):
        raise ValueError("Invalid reference documents")
    for key,t in c["tasks"].items():
        if key not in nodes:raise ValueError("Unknown contracted node "+key)
        if not all(t.get(k) for k in ("goal","steps","acceptance","paths","read","exclude")):
            raise ValueError("Incomplete contract "+key)
        if [a["id"] for a in t["acceptance"]]!=[f"A{i}" for i in range(1,len(t["acceptance"])+1)]:
            raise ValueError("Invalid acceptance IDs "+key)
        if any(not a["text"].strip() for a in t["acceptance"]):
            raise ValueError("Empty acceptance criterion")
        if len(set(t["paths"]))!=len(t["paths"]):
            raise ValueError("Duplicate paths "+key)
        for path in t["paths"]:
            if path in {"AGENTS.md","docs/ROADMAP.md","docs/NEXT_TASK.md","docs/DEVELOPMENT_GRAPH.md"} or path.startswith(("tracking/",".git/")) or path==".git" or any(part in {".",".."} for part in path.split("/")) or not re.fullmatch(r"(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+",path):
                raise ValueError("Unsafe scope path "+path)
        gate.validate(key,t)
    return nodes

def selected(g,c):
    validate_contracts(g,c)
    ready=graph.next_tasks(g)
    if not ready:return None
    # Do not skip the highest-priority node just because its contract is missing.
    return ready[0]

def test_lines(t):
    spec=t.get("tests")
    if not spec:
        return ["## Contracted tests","None. A verified outcome needs confirmation by a person in a terminal (finish --confirm)."]
    return ["## Contracted tests","Command: `"+" ".join(spec["command"])+"`","Test files: "+", ".join("`"+p+"`" for p in spec["files"]),
            "1. Write the test files first and run `devgraph red` before any implementation. It must record a failure.",
            "2. Implement without editing the test files. finish verified runs the command itself and rejects a failure.",
            "3. If a test turns out to be wrong, stop and tell the user. Do not work around this check."]

def brief(g,c,key=None):
    nodes=validate_contracts(g,c)
    n=nodes[key] if key else selected(g,c)
    lines=["# Next development directive (generated)","","## Fixed mission",c["mission"],"",
           "Priority: "+" → ".join(graph.PRIORITY)+".",""]
    if g.get("focus"):lines += ["Recorded continuation focus: "+g["focus"]["node"]+" — "+g["focus"]["reason"],""]
    if not n:
        return "\n".join(lines+["No actionable work. Report blockers; do not invent a new goal."])+"\n"
    key=n["id"]; t=c["tasks"].get(key)
    lines += ["## Assigned node",f"**{key} — {n['title']}**",f"Current status: {n['status']}",
              "Current finding: "+n["summary"],"Prerequisites: "+(", ".join(n["requires"]) or "none"),""]
    if not t:
        return "\n".join(lines+["STOP: No scoped contract. Define a goal-aligned contract before implementation; do not choose another task."])+"\n"
    lines += ["## Single objective",t["goal"],"","## Read first",
              *["- "+p for p in dict.fromkeys(["AGENTS.md","docs/ROADMAP.md",*c.get("read",[]),*t["read"]])],"",
              "## Implementation steps",*[f"{i}. {s}" for i,s in enumerate(t["steps"],1)],"",
              "## Acceptance criteria (all required for verified)",
              *[f"- {a['id']}: {a['text']}" for a in t["acceptance"]],"",
              *test_lines(t),"",
              "## Allowed tracked feature files",*["- `"+p+"`" for p in t["paths"]],
              "- A new or updated docs/RUN_*.md evidence report. Ignored local outputs are outside this audit.","",
              "## Explicit exclusions",*["- "+s for s in t["exclude"]+c["rules"]],"",
              "## Stop and report",
              "Implement this node only. Run focused tests and actual integration or runtime tests where required.",
              "Write a committed RUN report with exactly one line per acceptance criterion:",
              *[f"- {a['id']}: PASS / FAIL / NOT_RUN — concrete observed evidence" for a in t["acceptance"]],"",
              "The checklist above is a format template, not test results. Replace each status with exactly one real outcome.",
              "Run the scope check before committing the feature. After committing, finish with the actual status and report.",
              "Do not start the next node until the current node has a recorded outcome. If blocked, document the concrete blocker; do not silently expand scope."]
    return "\n".join(lines)+"\n"

def start(root,g,c):
    p=session_path(root)
    if p.exists():
        session=read_session(root)
        assert_current(root,g,c,session)
        return session
    if not clean(root):raise ValueError("Start requires a clean working tree")
    # Do not run parallel legacy and new controllers in the same worktree.
    legacy=Path(git(root,"rev-parse","--git-path","dev_tracking_active.json").strip())
    if (root/legacy).exists():raise ValueError("Legacy tracker session active")
    n=selected(g,c)
    if not n:raise ValueError("No actionable node (complete, blocked, or waiting for prerequisites)")
    if n["id"] not in c["tasks"]:raise ValueError("Missing contract for "+n["id"])
    session={"scope":scope_prefix(root),"node":n["id"],"base":git(root,"rev-parse","HEAD").strip(),
             "branch":git(root,"symbolic-ref","--short","HEAD").strip(),
             "graph_digest":digest(g),"contracts_digest":digest(c)}
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x",encoding="utf-8") as f:json.dump(session,f,indent=2);f.write("\n")
    return session

def assert_current(root,g,c,s):
    if s.get("scope")!=scope_prefix(root):
        raise ValueError("Another project scope is active in this worktree")
    if s["graph_digest"]!=digest(g) or s["contracts_digest"]!=digest(c):
        raise ValueError("Graph or contract changed during active task; stop for reconciliation")
    if s["branch"]!=git(root,"symbolic-ref","--short","HEAD").strip():
        raise ValueError("Active task belongs to a different branch")
    subprocess.run(["git","merge-base","--is-ancestor",s["base"],"HEAD"],cwd=root,check=True,capture_output=True)
    if s["node"] not in c["tasks"]:raise ValueError("Active contract missing")

def changed(root,base):
    repo=repo_root(root); prefix=scope_prefix(root)
    tracked=git(repo,"diff","--no-renames","--name-only","-z",base,"--").split("\0")
    untracked=git(repo,"ls-files","--others","--exclude-standard","-z").split("\0")
    staged=git(repo,"diff","--cached","--no-renames","--name-only","-z","--").split("\0")
    # Include paths touched by intermediate commits, even if subsequently reverted.
    history=git(repo,"log","--format=","--name-only","--no-renames","-z",base+"..HEAD","--").split("\0")
    paths={p.strip("\n") for p in tracked+untracked+staged+history if p.strip("\n")}
    return {p[len(prefix):] if p.startswith(prefix) else "OUTSIDE_SCOPE:"+p for p in paths}

def outside(paths,t):
    return sorted(p for p in paths if p not in t["paths"] and not REPORT.fullmatch(p))

def check(root,g,c,s):
    assert_current(root,g,c,s)
    paths=changed(root,s["base"])
    bad=outside(paths,c["tasks"][s["node"]])
    if bad:raise ValueError("Out-of-scope tracked changes: "+", ".join(bad))
    return paths

def parse_report(text,t):
    found={}
    for m in re.finditer(r"^- (A\d+): (PASS|FAIL|NOT_RUN) — (.+)$",text,re.M):
        key,status,detail=m.groups()
        if key in found:raise ValueError("Duplicate result "+key)
        if not detail.strip():raise ValueError("Empty evidence")
        found[key]={"status":status,"evidence":detail.strip()}
    if set(found)!={a["id"] for a in t["acceptance"]}:
        raise ValueError("Report must contain exactly the contracted acceptance IDs")
    return found

def assess(status,results):
    values={r["status"] for r in results.values()}
    if status=="verified" and values!={"PASS"}:
        raise ValueError("Verified requires every acceptance criterion to PASS")
    if status=="failed" and "FAIL" not in values:
        raise ValueError("Failed requires a recorded FAIL")
    if status=="blocked" and ("NOT_RUN" not in values or "FAIL" in values):
        raise ValueError("Blocked requires a recorded NOT_RUN criterion and no failed criterion")
    if status=="implemented" and "NOT_RUN" not in values:
        raise ValueError("Implemented requires a remaining NOT_RUN criterion")
    if status=="implemented" and "FAIL" in values:
        raise ValueError("Failed acceptance must not be hidden as implemented")

def finish(root,g,c,s,status,report,note,confirm=None,verification=None):
    from . import gate
    paths=check(root,g,c,s)
    if not clean(root):raise ValueError("Commit scoped implementation and report before finish")
    if not REPORT.fullmatch(report) or report not in paths:
        raise ValueError("A new or changed committed RUN report is required")
    t=c["tasks"][s["node"]]
    head=git(root,"rev-parse","HEAD").strip()
    if head==s["base"]:raise ValueError("No implementation/evidence commit")
    results=parse_report(git(root,"show",head+":"+scope_prefix(root)+report),t)
    assess(status,results)
    net=set(git(root,"diff","--no-renames","--name-only","-z",s["base"],"HEAD","--",".").split("\0"))-{""}
    prefix=scope_prefix(root)
    net={p[len(prefix):] for p in net if p.startswith(prefix)}
    if status in {"verified","implemented"} and not net.intersection(t["paths"]) and not t.get("verification_only",False):
        raise ValueError("No scoped feature or test file changed")
    if not note.strip():raise ValueError("Outcome note required")
    if status=="verified":
        verification=verification or gate.verify(root,s,t,confirm)
        if not clean(root):raise ValueError("The tests changed or created tracked files; ignore or remove them before finish")
    summary=note+" | "+", ".join(k+"="+v["status"] for k,v in sorted(results.items()))
    graph.change(g,s["node"],status,summary,[{"commit":head,"report":report}])
    g["events"][-1]["acceptance"]=results;g["events"][-1]["base"]=s["base"]
    if status=="verified":g["events"][-1]["verification"]=verification
    graph.audit(g,root)
    # Render first: a failure must leave the graph and active session unchanged.
    graph.write_all(root,{GRAPH:graph.dumps(g),**graph.views(g,c)})
    session_path(root).unlink();gate.red_path(root).unlink(missing_ok=True)
    return s["node"]
