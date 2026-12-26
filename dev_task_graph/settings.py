"""Project-wide settings: name, mission, objectives, rules and reference documents."""
import copy
import datetime

ROADMAP="docs/ROADMAP.md"

def roadmap(cfg):
    return ("# Fixed project roadmap\n\n"+cfg["mission"]+"\n\n"+"\n".join("- "+r["id"]+" — "+r["title"] for r in cfg["roots"])
        +"\n\nSee [current directive](NEXT_TASK.md), [graph](DEVELOPMENT_GRAPH.md), and [interactive tree](../tracking/index.html). Root order and mission may change only by explicit user decision.\n")

def document(root,path):
    """A reference document as a relative path inside the project."""
    full=(root/path.strip()).resolve()
    if not full.is_relative_to(root) or not full.is_file():raise ValueError("Reference document not found in this project: "+path)
    return full.relative_to(root).as_posix()

def line(text,what):
    text=" ".join(text.split())
    if not text:raise ValueError("Empty "+what)
    return text

def pick(items,wanted,what):
    """Items named by their 1-based position or exact text, positions counted before any removal."""
    found=[]
    for w in wanted:
        if w in items:found.append(w)
        elif w.isdecimal() and 0<int(w)<=len(items):found.append(items[int(w)-1])
        else:raise ValueError(f"Unknown {what}: {w}")
    return found

def change(root,g,c,cfg,reason,*,name=None,mission=None,add_objective=(),rename_objective=(),remove_objective=(),
           add_rule=(),remove_rule=(),add_doc=(),remove_doc=()):
    """Return updated copies of the graph, contracts and configuration with the recorded decision."""
    g,c,cfg=copy.deepcopy((g,c,cfg));done=[]
    if name is not None:cfg["name"]=line(name,"name");done.append("name")
    if mission is not None:
        if not mission.strip():raise ValueError("Empty mission")
        cfg["mission"]=c["mission"]=mission.strip();done.append("mission")
    roots=cfg["roots"];ids={r["id"]:r for r in roots}
    def objective(key):
        if key not in ids:raise ValueError("Unknown objective: "+key)
        return ids[key]
    for item in rename_objective:
        key,_,title=item.partition("=");objective(key)["title"]=line(title,"objective title");done.append("renamed "+key)
    last=max(int(k[1:]) for k in ids)
    for key in remove_objective:
        if any(n["parent"]==key for n in g["nodes"]):raise ValueError("Objective has tasks and cannot be removed: "+key)
        roots.remove(objective(key));del ids[key];done.append("removed "+key)
    for title in add_objective:
        last+=1;roots.append({"id":f"P{last:02}","title":line(title,"objective title")});done.append(f"added P{last:02}")
    if not roots:raise ValueError("Keep at least one objective")
    g["roots"]=copy.deepcopy(roots);g["priority"]=[r["id"] for r in roots]
    gone=pick(c["rules"],remove_rule,"rule");new=[line(r,"rule") for r in add_rule]
    c["rules"]=list(dict.fromkeys([r for r in c["rules"] if r not in gone]+new))
    if not c["rules"]:raise ValueError("Keep at least one rule")
    done+=["removed rule: "+r for r in gone]+["added rule: "+r for r in new]
    docs=c.get("read",[]);gone=pick(docs,remove_doc,"reference document");new=[document(root,p) for p in add_doc]
    c["read"]=list(dict.fromkeys([p for p in docs if p not in gone]+new))
    done+=["removed document: "+p for p in gone]+["added document: "+p for p in new]
    if not done:raise ValueError("Nothing to change")
    if not (reason or "").strip():raise ValueError("Changing settings requires --reason with the user's decision")
    cfg.setdefault("changes",[]).append({"at":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "reason":line(reason,"reason"),"changed":done})
    return g,c,cfg

def show(c,cfg):
    return "\n".join(["Name: "+cfg["name"],"Mission: "+cfg["mission"],"Objectives:",*[f"  {r['id']} {r['title']}" for r in cfg["roots"]],
        "Rules:",*[f"  {i}. {r}" for i,r in enumerate(c["rules"],1)],"Reference documents:",*["  "+p for p in c.get("read",[]) or ["none"]]])
