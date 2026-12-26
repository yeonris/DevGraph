"""Portable CLI. Manual mode is default; agent execution is explicit opt-in."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from . import development_graph as graph
from . import task_directive as task
from . import __version__
from . import orchestrator as orch
from . import gate
from . import hooks

CONFIG="tracking/project.json"
VIEWS=("docs/DEVELOPMENT_GRAPH.md","docs/NEXT_TASK.md","tracking/index.html","tracking/tree.svg")
CONTROL=(CONFIG,task.GRAPH,task.CONTRACTS,"docs/ROADMAP.md",*VIEWS)
DEFAULT_RULES=[
    "Implement exactly the assigned goal and acceptance criteria. Do not broaden the project mission, change root order or work on unrelated features.",
    "Reuse working code and existing technology. Avoid speculative refactors, metadata-only loops and unrelated features.",
    "Record actual results, including FAIL and NOT_RUN. Do not treat test counts or task counts as product completeness.",
    "Do not modify other projects, external services or publish without authorization."
]

def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def configure(root,config):
    graph.ROOT=task.ROOT=root
    graph.PRIORITY=[r["id"] for r in config["roots"]]
    graph.PROJECT=config["name"]

def project_root(path):
    root=Path(path).expanduser().resolve()
    if not root.is_dir():raise ValueError("Project directory does not exist")
    task.repo_root(root)
    return root

def validate(root,g,c,config):
    if config["schema"]!=1 or g["roots"]!=config["roots"] or c["mission"]!=config["mission"]:
        raise ValueError("Project mission or fixed roots differ from project configuration")
    configure(root,config)
    nodes=task.validate_contracts(g,c)
    missing=[n["id"] for n in nodes.values() if n["status"] not in {"verified","blocked"} and n["id"] not in c["tasks"]]
    if missing:raise ValueError("Missing contracts: "+", ".join(missing))
    return nodes

def load(root):
    config=load_json(root/CONFIG);g=load_json(root/task.GRAPH);c=load_json(root/task.CONTRACTS)
    validate(root,g,c,config)
    return g,c,config

def instruction(root):
    prefix=task.scope_prefix(root).rstrip("/")
    project=prefix or "."
    return f"""## Goal-directed development (dev_task_graph)

Read this project's original requirements, docs/ROADMAP.md and docs/NEXT_TASK.md.
Use the installed dev-task command from the Git repository root:

    dev-task --project {project!r} begin
    dev-task --project {project!r} check

Follow the selected task contract only. Do not edit the graph, contracts,
mission, priority order or permitted paths during an active task. New tasks or
changes in scope require a recorded decision outside an active task. Never
skip a failed/blocked focus without explicit authorization.

Implement the actual feature and run the required tests. Write a committed
docs/RUN_*.md report with exactly one line per criterion:
`- A1: PASS — observed evidence` (or FAIL / NOT_RUN).
Run check before committing only the allowed feature files and report.
If the directive lists contracted tests, write them first and run
`dev-task --project {project!r} red` before implementing; do not edit them later.
After that commit, run:

    dev-task --project {project!r} finish verified --report docs/RUN_example.md --note "actual outcome"

Use the actual outcome, not the example blindly. Commit the regenerated graph
and views before starting another task. If installation or tools are unavailable,
report the blocker rather than fabricate results. Dirty worktrees must be
reconciled by their owner; never discard unrelated changes. This is a local
Git scope and evidence guard, not a sandbox or permission to change external
systems. finish verified runs the contracted tests. Without that proof it needs
finish --confirm, which only a person may run in a terminal; ask the user.

The optional foreground supervisor is enabled only by a user-authorized
run --execute invocation. An individual task outcome is not a milestone
completion. Read the package supervisor guide before using that mode.
"""

def init(root,plan):
    if not task.clean(root):raise ValueError("Initialization requires a clean Git worktree; preserve existing work")
    if task.session_path(root).exists():raise ValueError("Active worktree task")
    # Require an existing baseline commit and refuse all tracking-file collisions.
    head=task.git(root,"rev-parse","HEAD").strip()
    conflicts=[p for p in CONTROL if (root/p).exists()]
    if conflicts:raise ValueError("Existing tracking files: "+", ".join(conflicts))
    name=plan["name"].strip();mission=plan["mission"].strip()
    if not name or not mission:raise ValueError("Provide a project name and actual mission")
    titles=plan["roots"]
    if not titles or not all(isinstance(x,str) and x.strip() for x in titles):raise ValueError("Provide ordered root objectives")
    roots=[{"id":f"P{i:02}","title":title} for i,title in enumerate(titles,1)]
    cfg={"schema":1,"name":name,"mission":mission,"roots":roots}
    g={"schema":1,"priority":[r["id"] for r in roots],"roots":roots,"nodes":[],"events":[],
       "baseline":{"commit":head,"note":"New project tracking baseline. No historical tests claimed."}}
    c={"schema":1,"mission":mission,"rules":DEFAULT_RULES+plan.get("rules",[]),"tasks":{}}
    for item in plan["tasks"]:
        key=item["id"]
        g["nodes"].append({"id":key,"parent":key.rsplit(".",1)[0],"title":item["title"],"summary":item["summary"],
                           "status":"open","requires":item.get("requires",[]),"evidence":[]})
        c["tasks"][key]=item["contract"]
    if not g["nodes"]:raise ValueError("Provide at least one scoped task")
    if plan.get("focus"):g["focus"]=plan["focus"]
    validate(root,g,c,cfg)
    # Prepare all content, including the existing AGENTS.md, before writing any project files.
    files={CONFIG:graph.dumps(cfg),task.GRAPH:graph.dumps(g),task.CONTRACTS:graph.dumps(c),**graph.views(g,c)}
    roadmap="# Fixed project roadmap\n\n"+mission+"\n\n"+"\n".join("- "+r["id"]+" — "+r["title"] for r in roots)
    roadmap+="\n\nSee [current directive](NEXT_TASK.md), [graph](DEVELOPMENT_GRAPH.md), and [interactive tree](../tracking/index.html). Root order and mission may change only by explicit user decision.\n"
    files["docs/ROADMAP.md"]=roadmap
    agents=root/"AGENTS.md"
    old=agents.read_text(encoding="utf-8") if agents.exists() else "# Agent instructions\n"
    files["AGENTS.md"]=old.rstrip()+"\n\n"+instruction(root)
    for path in ("docs","tracking"):(root/path).mkdir(exist_ok=True)
    graph.write_all(root,files)
    print("Initialized",name,"with",len(roots),"objectives and",len(g["nodes"]),"tasks. Review and commit these tracking files before begin.")

def idle(root):
    if task.session_path(root).exists():raise ValueError("Active task: planning changes prohibited")
    if not task.clean(root):raise ValueError("Planning changes require a clean working tree")

def update_plan(root,g,c,cfg):
    validate(root,g,c,cfg);graph.audit(g,root)
    graph.write_all(root,{task.GRAPH:graph.dumps(g),task.CONTRACTS:graph.dumps(c),**graph.views(g,c)})

def ask_person(node,reasons):
    if not sys.stdin.isatty():raise ValueError("--confirm needs a person at an interactive terminal")
    print("Tests do not prove",node+":");print("\n".join("- "+r for r in reasons))
    return input("Check the acceptance criteria yourself, then type the task ID to confirm: ").strip()==node

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version",action="version",version=__version__)
    p.add_argument("--project",default=".",help="Git project or subdirectory (default: current directory)")
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("init");a.add_argument("--plan",required=True,type=Path)
    for cmd in ("status","next","brief","begin","check","validate","render"):sub.add_parser(cmd)
    a=sub.add_parser("add");a.add_argument("--parent",required=True);a.add_argument("--title",required=True);a.add_argument("--note",required=True);a.add_argument("--requires",nargs="*",default=[]);a.add_argument("--contract",required=True,type=Path)
    a=sub.add_parser("focus");a.add_argument("id");a.add_argument("--reason",required=True)
    a=sub.add_parser("retry");a.add_argument("id");a.add_argument("--reason",required=True)
    sub.add_parser("cancel")
    sub.add_parser("red",help="Record that the contracted tests fail before implementation")
    d=sub.add_parser("delivery-check",help="Check an explicit milestone without running an agent")
    d.add_argument("--through",required=True)
    r=sub.add_parser("run",help="Plan or explicitly execute a bounded foreground agent loop")
    r.add_argument("--through",required=True)
    r.add_argument("--execute",action="store_true",help="Opt in to launching the agent and making local scoped commits")
    r.add_argument("--agent-command-json",help="Trusted executable argv JSON; prompt is supplied on stdin")
    r.add_argument("--max-rounds",type=int,default=12)
    r.add_argument("--max-attempts",type=int,default=3)
    r.add_argument("--timeout",type=int,default=900,help="Maximum seconds per invocation")
    r.add_argument("--max-seconds",type=int,default=3600,help="Total foreground execution budget in seconds")
    r.add_argument("--resume",action="store_true",help="Resume an inspected active, uncommitted task")
    sub.add_parser("install-hooks",help="Connect Claude Code hooks for this project on this computer")
    sub.add_parser("hook",help="Called by Claude Code with an event on stdin")
    f=sub.add_parser("finish");f.add_argument("status",choices=["verified","implemented","failed","blocked"]);f.add_argument("--report",required=True);f.add_argument("--note",required=True)
    f.add_argument("--confirm",action="store_true",help="A person confirms missing test proof in a terminal")
    return p

def utf8_output():
    """Directives contain non-ASCII text; do not depend on the locale code page (e.g. cp949)."""
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")

def main(argv=None):
    utf8_output()
    args=parser().parse_args(argv)
    try:
        root=project_root(args.project)
        if args.cmd in {"init","begin","check","finish","add","focus","retry","cancel","render"} and orch.git_path(root,orch.LOCK).exists():
            raise ValueError("Foreground supervisor active; manual mutations/checks are locked")
        if args.cmd=="init":init(root,load_json(args.plan));return 0
        if args.cmd=="hook":
            if not (root/CONFIG).exists():return 0
            answer=hooks.handle(root,json.loads(sys.stdin.buffer.read().decode("utf-8")))
            if answer:print(json.dumps(answer,ensure_ascii=False))
            return 0
        g,c,cfg=load(root)
        cmd=args.cmd
        if cmd in {"delivery-check","run"}:
            remaining=orch.pending(g,args.through)
            ready=orch.delivery_ready(root,g,args.through)
            if cmd=="delivery-check":
                if ready:graph.audit(g,root)
                print(json.dumps({"through":args.through,"ready":ready,"pending":[{"id":n["id"],"status":n["status"]} for n in remaining]},indent=2))
                return 0 if ready else 1
            if not args.execute:
                print(json.dumps({"mode":"plan_only","through":args.through,"ready":ready,"pending":[n["id"] for n in remaining],"selected":(task.selected(g,c) or {}).get("id"),"message":"No agent launched and no commits made. --execute explicitly enables both."},indent=2))
                return 0
            argv=orch.command_from_json(args.agent_command_json)
            result=orch.run(root,args.through,argv,max_rounds=args.max_rounds,max_attempts=args.max_attempts,timeout=args.timeout,max_seconds=args.max_seconds,resume=args.resume)
            print(json.dumps(result,indent=2))
            return 0 if result["ready"] else 2
        if cmd=="validate":print("Validated",len(g["nodes"]),"nodes,",len(c["tasks"]),"contracts,",graph.audit(g,root),"committed evidence pairs")
        elif cmd=="status":
            for r in g["roots"]:
                ns=[n for n in g["nodes"] if n["id"].startswith(r["id"]+".")]
                print(r["id"],r["title"],graph.stats(ns))
        elif cmd=="next":
            ready=graph.next_tasks(g)
            print(ready[0]["id"],ready[0]["title"]) if ready else print("No actionable task; inspect blocked or waiting nodes.")
        elif cmd=="brief":
            s=task.read_session(root) if task.session_path(root).exists() else None
            if s:task.assert_current(root,g,c,s)
            print(task.brief(g,c,s["node"] if s else None))
        elif cmd=="render":
            if task.session_path(root).exists():raise ValueError("Do not regenerate planning views during an active task")
            graph.write_all(root,graph.views(g,c));print("Rendered Markdown, HTML and SVG")
        elif cmd=="begin":
            s=task.start(root,g,c)
            print("Active:",s["node"],"base:",s["base"]);print(task.brief(g,c,s["node"]))
        elif cmd=="check":
            s=task.read_session(root);paths=task.check(root,g,c,s)
            # Configuration is covered by the protected tracked-file audit too.
            print("Scope PASS:",s["node"]);print("\n".join(sorted(paths)))
        elif cmd=="finish":
            s=task.read_session(root)
            print("Recorded",task.finish(root,g,c,s,args.status,args.report,args.note,ask_person if args.confirm else None),args.status,"; review and commit updated graph/views.")
        elif cmd=="install-hooks":
            print("Connected Claude Code hooks in",hooks.install(root),"; start a new Claude Code session to use them.")
        elif cmd=="red":
            s=task.read_session(root);record,tail=gate.record_red(root,g,c,s)
            print("Recorded failing tests:",s["node"],"exit",record["exit_code"]);print(tail)
            for reason in gate.weak(root,c["tasks"][s["node"]]["tests"]):print("Warning, not enough for verified:",reason)
        elif cmd=="add":
            idle(root);key=graph.add(g,args.parent,args.title,args.note,args.requires)
            c["tasks"][key]=load_json(args.contract);update_plan(root,g,c,cfg)
            print("Added",key,"; review and commit graph/contract/views.")
        elif cmd=="cancel":
            s=task.read_session(root);task.assert_current(root,g,c,s)
            if not task.clean(root) or task.git(root,"rev-parse","HEAD").strip()!=s["base"]:
                raise ValueError("Cancel only an unused session; preserve real work and finish with evidence")
            task.session_path(root).unlink();gate.red_path(root).unlink(missing_ok=True);print("Unused session cancelled; no work or history changed.")
        elif cmd=="retry":
            idle(root)
            n=graph.validate(g)[args.id]
            if n["status"] not in {"blocked","failed","implemented"} or not args.reason.strip():
                raise ValueError("Retry requires a blocked, failed or partially implemented task and a reason")
            if n["id"] not in c["tasks"]:raise ValueError("Missing contract; requires explicit planning reconciliation")
            graph.change(g,n["id"],"open","Retry decision: "+args.reason,[])
            update_plan(root,g,c,cfg);print("Reopened",n["id"],"; review and commit.")
        elif cmd=="focus":
            idle(root)
            nodes=graph.validate(g);n=nodes[args.id]
            if not args.reason.strip() or n["status"] in {"verified","blocked"} or graph.waiting(g,n):raise ValueError("Focus must be actionable with a recorded reason")
            # A separate planning event records the authorized focus decision.
            g["focus"]={"node":n["id"],"reason":args.reason}
            graph.event(g,n,n["status"],"Focus decision: "+args.reason,[])
            update_plan(root,g,c,cfg);print("Recorded focus",n["id"],"; review and commit.")
        return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.CalledProcessError) as e:
        print("Rejected:",e,file=sys.stderr)
        return 1

if __name__=="__main__":raise SystemExit(main())
