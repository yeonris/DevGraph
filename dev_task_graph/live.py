"""Read-only state of one project: graph, contracts and the active session."""
import json

from . import development_graph as graph
from . import orchestrator as orch
from . import task_directive as task

def active(root):
    """The session in this worktree if it belongs to this project, else None."""
    p=task.session_path(root)
    if not p.exists():return None
    s=json.loads(p.read_text(encoding="utf-8"))
    return s if s.get("scope")==task.scope_prefix(root) else None

def snapshot(root):
    """Everything a reader needs, with derived scheduling state. Raises if the project is invalid."""
    from . import cli
    g,c,cfg=cli.load(root)
    s=active(root);ready=graph.next_tasks(g)
    results={}
    for e in g["events"]:
        if e.get("acceptance"):results[e["node"]]=e["acceptance"]
    tasks=[{**{k:n[k] for k in ("id","parent","title","summary","status","requires","evidence")},
            "waiting":graph.waiting(g,n),"contract":c["tasks"].get(n["id"]),"results":results.get(n["id"])}
           for n in g["nodes"]]
    return {"name":cfg["name"],"mission":cfg["mission"],"objectives":cfg["roots"],"tasks":tasks,
            "rules":c["rules"],"documents":c.get("read",[]),"changes":cfg.get("changes",[]),
            "events":[{k:e[k] for k in ("seq","at","node","from","to","note")} for e in g["events"]],
            "focus":g.get("focus"),"next":ready[0]["id"] if ready else None,
            "active":{"node":s["node"],"branch":s["branch"],"base":s["base"]} if s else None,
            "supervised":orch.git_path(root,orch.LOCK).exists()}
