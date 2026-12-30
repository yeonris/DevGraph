"""Persistent task graph. Standard library only; no network or automatic Git writes."""
import datetime
import html
import json
import re
import subprocess
from pathlib import Path
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
STATUSES=("open","implemented","verified","failed","blocked","in_progress")
PRIORITY=[]
PROJECT="Development"
LABEL={"open":"Open","implemented":"Implemented / not verified","verified":"Verified scope","failed":"Failed trial / retry","blocked":"Blocked","in_progress":"In progress"}

def validate(g):
    if g.get("schema")!=1 or g["priority"]!=PRIORITY:
        raise ValueError("Fixed priority changed")
    if [r["id"] for r in g["roots"]]!=PRIORITY:
        raise ValueError("Root order changed")
    nodes={n["id"]:n for n in g["nodes"]}
    if len(nodes)!=len(g["nodes"]): raise ValueError("Duplicate node")
    for k,n in nodes.items():
        if not re.fullmatch(r"P[0-9]{2,}(?:\.\d{2,})+",k) or n["parent"]!=k.rsplit(".",1)[0]:
            raise ValueError("Invalid tree ID "+k)
        if n["parent"] not in PRIORITY and n["parent"] not in nodes:
            raise ValueError("Missing parent "+k)
        if n["status"] not in STATUSES or not n["title"].strip() or not n["summary"].strip():
            raise ValueError("Invalid task "+k)
        if any(d not in nodes for d in n["requires"]) or len(set(n["requires"]))!=len(n["requires"]):
            raise ValueError("Invalid dependency "+k)
        if n["status"] in {"verified","failed","implemented"} and not n["evidence"]:
            raise ValueError("Missing evidence "+k)
        for e in n["evidence"]:
            if not re.fullmatch(r"(?:[0-9a-f]{7,40}|[0-9a-f]{64})",e["commit"]) or not re.fullmatch(r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.md",e["report"]):
                raise ValueError("Invalid evidence "+k)
    visiting=set(); done=set()
    def visit(k):
        if k in visiting: raise ValueError("Dependency cycle "+k)
        if k in done:return
        visiting.add(k)
        for d in nodes[k]["requires"]:visit(d)
        visiting.remove(k);done.add(k)
    for k in nodes: visit(k)
    for i,e in enumerate(g["events"],1):
        if e["seq"]!=i or e["node"] not in nodes or e["to"] not in STATUSES:
            raise ValueError("Invalid history")
    if g.get("focus") and (g["focus"]["node"] not in nodes or not g["focus"]["reason"].strip()):
        raise ValueError("Invalid focus")
    return nodes

def next_tasks(g):
    nodes=validate(g)
    focus=g.get("focus")
    if focus and nodes[focus["node"]]["status"]!="verified":
        n=nodes[focus["node"]]
        return [n] if n["status"]!="blocked" and all(nodes[d]["status"]=="verified" for d in n["requires"]) else []
    ordered=[n for n in sorted(nodes.values(),key=lambda n:(PRIORITY.index(n["id"].split(".")[0]),tuple(int(x) for x in n["id"].split(".")[1:])))
            if n["status"]!="verified" and all(nodes[d]["status"]=="verified" for d in n["requires"])]
    return [] if ordered and ordered[0]["status"]=="blocked" else [n for n in ordered if n["status"]!="blocked"]

def waiting(g,n):
    nodes={x["id"]:x for x in g["nodes"]}
    return [d for d in n["requires"] if nodes[d]["status"]!="verified"]

def audit(g,root):
    validate(g)
    checked=set()
    prefix=subprocess.check_output(["git","rev-parse","--show-prefix"],cwd=root,encoding="utf-8").strip()
    for n in g["nodes"]:
        for e in n["evidence"]:
            k=(e["commit"],e["report"])
            if k in checked:continue
            subprocess.run(["git","cat-file","-e",e["commit"]+"^{commit}"],cwd=root,check=True,capture_output=True)
            subprocess.run(["git","cat-file","-e",e["commit"]+":"+prefix+e["report"]],cwd=root,check=True,capture_output=True)
            checked.add(k)
    return len(checked)

def evidence(commit,report):
    if bool(commit)!=bool(report):raise ValueError("Commit and report must be supplied together")
    return [{"commit":commit,"report":report}] if commit else []

def event(g,n,old,note,ev):
    g["events"].append({"seq":len(g["events"])+1,"at":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "node":n["id"],"from":old,"to":n["status"],"note":note,"evidence":ev})

def change(g,key,status,note,ev):
    n=validate(g)[key]
    if not note.strip():raise ValueError("Reason required")
    if status in {"verified","implemented","failed"} and not ev:
        raise ValueError("New implementation/verification/failure requires a committed report")
    if status=="verified" and waiting(g,n):
        raise ValueError("Unverified prerequisites")
    old=n["status"]
    n["status"]=status;n["summary"]=note;n["evidence"]+=ev
    event(g,n,old,note,ev);validate(g)

def add(g,parent,title,note,requires):
    nodes=validate(g)
    if parent not in PRIORITY and parent not in nodes:raise ValueError("Unknown parent")
    used=[int(n["id"].rsplit(".",1)[1]) for n in nodes.values() if n["parent"]==parent]
    key=f"{parent}.{max(used,default=0)+1:02}"
    n={"id":key,"parent":parent,"title":title,"summary":note,"status":"open","requires":requires,"evidence":[]}
    g["nodes"].append(n);event(g,n,None,note,[]);validate(g)
    return key

def stats(nodes):
    return {s:sum(n["status"]==s for n in nodes) for s in STATUSES}

def render_md(g):
    validate(g)
    esc=lambda s:s.replace("|","\\|").replace("\n"," ")
    lines=["# Development graph (generated)","","Fixed priority order: "+" → ".join(PRIORITY)+". Counts are tracked tasks, not effort or production readiness.",
           "Evidence is imported from historical committed reports; no historical transitions are invented.",""]
    ready=next_tasks(g)
    if g.get("focus"):lines += ["**Recorded focus:** "+g["focus"]["node"]+" — "+g["focus"]["reason"],""]
    lines+=["**Next actionable task:** "+(ready[0]["id"]+" "+ready[0]["title"] if ready else "None"),""]
    label=lambda s: html.escape(s.replace("\n"," "),quote=True).replace("&quot;","#quot;")
    lines+=["```mermaid","flowchart LR",f'  ROOT["{label(PROJECT)}"]']
    for r in g["roots"]:lines+=[f'  {r["id"]}["{r["id"]} {label(r["title"])}"]',f'  ROOT --> {r["id"]}']
    for n in g["nodes"]:
        k=n["id"].replace(".","_"); p=n["parent"].replace(".","_")
        title=label(n["title"])
        lines += [f'  {k}["{n["id"]} {title}<br/>{LABEL[n["status"]]}"]',f'  {p} --> {k}']
    for n in g["nodes"]:
        for d in n["requires"]:lines.append(f'  {d.replace(".","_")} -.-> {n["id"].replace(".","_")}')
    lines+=["```","","Solid edges = task hierarchy; dotted edges = prerequisite.",""]
    for r in g["roots"]:
        group=[n for n in g["nodes"] if n["id"].startswith(r["id"]+".")]
        lines += ["## "+r["id"]+" "+r["title"],f'{stats(group)["verified"]}/{len(group)} verified scoped tasks.',"",
                  "| Node | Status | Dependencies | Evidence / scope |","|---|---|---|---|"]
        for n in group:
            ev="; ".join(f'[{e["commit"]}]({__import__("os").path.relpath(e["report"],"docs")})' for e in n["evidence"])
            lines.append(f'| {n["id"]} {esc(n["title"])} | {LABEL[n["status"]]} | {", ".join(n["requires"]) or "—"} | {esc(n["summary"])} {ev} |')
        lines.append("")
    lines+=["## Recorded changes since baseline",""]
    for e in g["events"]:lines.append(f'- #{e["seq"]} {e["at"]} {e["node"]}: {e["from"] or "new"} → {e["to"]}: {e["note"]}')
    if not g["events"]:lines.append("Baseline snapshot only. Future updates append explicit events.")
    return "\n".join(lines)+"\n"

def render_html(g):
    validate(g)
    h=html.escape
    counts=stats(g["nodes"]); ready=next_tasks(g)
    next_node=ready[0] if ready else None
    parts=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Development graph</title><style>',
    """*{box-sizing:border-box}body{font:15px/1.55 system-ui,sans-serif;background:#f4f6f9;color:#172333;margin:0}main{max-width:1100px;margin:auto;padding:28px 18px}h1{font-size:30px;margin:0}h2{font-size:18px}p{margin:.5em 0}.muted{color:#536376}.summary{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}.chip,.badge{display:inline-block;border-radius:6px;padding:3px 8px;font-size:12px;font-weight:650}.chip{background:white;border:1px solid #d6e0eb}.verified{background:#d9f1e3;color:#165737}.open{background:#e7edf4;color:#384b62}.failed{background:#ffe2dc;color:#9b3528}.implemented{background:#fff1cd;color:#73520a}.blocked{background:#e4e1eb;color:#514467}.in_progress{background:#dbeaff;color:#174c91}.next{padding:14px;background:#e7eefb;border-left:4px solid #355b91;border-radius:6px}.tree{border-left:2px solid #a4b4c8;padding-left:20px;margin:20px 0}.branch{position:relative;margin:12px 0;background:white;border:1px solid #d6e0eb;border-radius:9px;padding:12px}.branch:before{content:'';position:absolute;left:-22px;top:22px;width:21px;border-top:2px solid #a4b4c8}summary{cursor:pointer;font-weight:650;overflow-wrap:anywhere}.children{border-left:2px solid #d3ddea;margin:10px 0 0 7px;padding-left:16px}.node{position:relative;border-bottom:1px solid #e8edf2;padding:9px 0}.node:before{content:'';position:absolute;left:-16px;top:21px;width:14px;border-top:2px solid #d3ddea}.node:last-child{border-bottom:0}.node p{font-size:13px}.deps{font-size:12px}a{color:#245a99}button,select,input{font:inherit;padding:8px;border:1px solid #a4b4c8;border-radius:6px;background:white;color:#172333}button{cursor:pointer}.controls{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.controls input{flex:1;min-width:160px}details:target{outline:2px solid #355b91;outline-offset:3px}code{overflow-wrap:anywhere}[hidden]{display:none!important}@media(max-width:500px){main{padding:18px 12px}.tree{padding-left:13px}.branch:before{left:-15px;width:14px}.children{padding-left:10px}.node:before{left:-10px;width:8px}}""",
    '</style><main><h1>Development graph</h1><p class="muted">Fixed project priorities · <a href="../docs/NEXT_TASK.md">Next directive</a> · <a href="tree.svg">Full tree diagram</a> · Expand any node for evidence and prerequisites. Verified means the stated slice only, not production approval.</p><div class="summary">']
    for s,c in counts.items():parts.append(f'<span class="chip {s}">{h(LABEL[s])}: {c}</span>')
    parts.append('</div>')
    if g.get("focus"):
        parts.append('<p class="muted">Recorded continuation focus: '+h(g["focus"]["node"])+' — '+h(g["focus"]["reason"])+'</p>')
    if next_node:parts.append(f'<div class="next"><strong>Next actionable:</strong> <a href="#{next_node["id"]}">{next_node["id"]} {h(next_node["title"])}</a><p>{h(next_node["summary"])}</p></div>')
    parts+=['<div class="controls"><input id="search" aria-label="Find task" placeholder="Find task ID or text"><select id="filter" aria-label="Filter status"><option value="">All statuses</option>']
    for s in STATUSES:parts.append(f'<option value="{s}">{h(LABEL[s])}</option>')
    parts+=['</select><button id="expand" type="button">Expand all</button><button id="collapse" type="button">Collapse details</button></div><div class="tree">']
    def draw(n):
        k=n["id"]; status=n["status"]
        parts.append(f'<details class="node" id="{k}" data-status="{status}"><summary>{k} {h(n["title"])} <span class="badge {status}">{h(LABEL[status])}</span></summary><p>{h(n["summary"])}</p>')
        parts.append('<p class="deps">Requires: '+(', '.join(f'<a href="#{d}">{d}</a>' for d in n["requires"]) or "none")+'</p>')
        w=waiting(g,n)
        if w:parts.append('<p class="deps">Waiting for: '+h(", ".join(w))+'</p>')
        for e in n["evidence"]:parts.append(f'<p class="deps">Evidence: <a href="../{h(e["report"],quote=True)}">{h(e["report"])}</a> · <code>{e["commit"]}</code></p>')
        child=[x for x in g["nodes"] if x["parent"]==k]
        if child:
            parts.append('<div class="children">')
            for x in child:draw(x)
            parts.append('</div>')
        parts.append('</details>')
    for r in g["roots"]:
        group=[n for n in g["nodes"] if n["id"].startswith(r["id"]+".")]
        parts.append(f'<details class="branch" open id="{r["id"]}"><summary>{r["id"]} {h(r["title"])} <span class="badge open">{stats(group)["verified"]}/{len(group)} verified</span></summary><div class="children">')
        for n in g["nodes"]:
            if n["parent"]==r["id"]:draw(n)
        parts.append('</div></details>')
    parts+=['</div><h2>Change history</h2><p class="muted">Baseline: '+h(g["baseline"]["commit"])+' — '+h(g["baseline"]["note"])+'</p>']
    if not g["events"]:parts.append('<p>No post-baseline status events yet.</p>')
    for e in reversed(g["events"]):
        parts.append(f'<p>#{e["seq"]} {h(e["at"])} · <a href="#{e["node"]}">{e["node"]}</a> · {h(e["from"] or "new")} → {h(e["to"])} · {h(e["note"])}</p>')
    parts.append("""</main><script>const nodes=[...document.querySelectorAll('.node')], branches=[...document.querySelectorAll('.branch')];const search=document.querySelector('#search'),filter=document.querySelector('#filter');function apply(){const q=search.value.trim().toLowerCase(),s=filter.value;for(const n of [...nodes].reverse()){const match=(!s||n.dataset.status===s)&&(!q||n.textContent.toLowerCase().includes(q));const child=[...n.querySelectorAll('.node')].some(x=>!x.hidden);n.hidden=!match&&!child;if(q||s){if(!n.hidden)n.open=true}}for(const b of branches){b.hidden=![...b.querySelectorAll('.node')].some(n=>!n.hidden);if(!b.hidden&&(q||s))b.open=true}}search.addEventListener('input',apply);filter.addEventListener('change',apply);document.querySelector('#expand').onclick=()=>[...branches,...nodes].forEach(n=>n.open=true);document.querySelector('#collapse').onclick=()=>nodes.forEach(n=>n.open=false);function reveal(){const id=decodeURIComponent(location.hash.slice(1));let n=document.getElementById(id);if(!n)return;search.value='';filter.value='';apply();for(let p=n;p;p=p.parentElement){if(p.tagName==='DETAILS')p.open=true}n.scrollIntoView({block:'nearest'})}window.addEventListener('hashchange',reveal);if(location.hash)reveal();</script></html>""")
    return "\n".join(parts).replace("<h1>Development graph</h1>","<h1>"+h(PROJECT)+" · Development graph</h1>")


def render_svg(g):
    """Whole-tree overview; cross-branch dependencies stay in the interactive view."""
    validate(g)
    h=html.escape
    nodes=g["nodes"]
    labels={"ROOT":PROJECT,**{r["id"]:r["title"] for r in g["roots"]},
            **{n["id"]:n["title"] for n in nodes}}
    children={"ROOT":PRIORITY}
    for n in nodes:children.setdefault(n["parent"],[]).append(n["id"])
    statuses={n["id"]:n["status"] for n in nodes}
    palette={"verified":("#e1f3e8","#23714a"),"open":("#eef2f7","#52677d"),
             "failed":("#ffe5e2","#a53c2a"),"implemented":("#fff1ce","#89631b"),
             "blocked":("#e7e1ed","#695579"),"in_progress":("#deebff","#2c5c9c")}
    pos={}; row=0
    def place(k,depth):
        nonlocal row
        kids=children.get(k,[])
        if kids:
            ys=[place(c,depth+1) for c in kids]
            y=(ys[0]+ys[-1])/2
        else:
            y=120+row*56;row+=1
        pos[k]=(25+depth*445,y,depth)
        return y
    place("ROOT",0)
    width=50+445*(1+max(d for _,_,d in pos.values()))
    height=max(240,120+row*56)
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Development hierarchy">',
        '<rect width="100%" height="100%" fill="#f5f7fb"/><g font-family="system-ui, sans-serif" fill="#172333">',
        '<text x="25" y="35" font-size="24" font-weight="700">Fixed development tree</text>',
        '<text x="25" y="60" font-size="14">Status labels describe scoped tasks, not production readiness. Dependency edges and evidence: index.html</text>']
    for parent,kids in children.items():
        x,y,_=pos[parent]
        for k in kids:
            a,b,_=pos[k]; mid=(x+400+a)/2
            svg.append(f'<path d="M{x+400} {y} H{mid} V{b} H{a}" fill="none" stroke="#9aafc5" stroke-width="1.6"/>')
    import textwrap
    for k,(x,y,d) in pos.items():
        state=statuses.get(k)
        fill,stroke=palette.get(state,("#dce7f5","#34577e"))
        label=(k+" "+labels[k]) if k!="ROOT" else labels[k]
        lines=textwrap.wrap(label,width=49,break_long_words=False)
        if len(lines)>2:lines=lines[:2];lines[-1]=lines[-1][:46]+"…"
        sub=LABEL[state] if state else ("Fixed priority "+str(PRIORITY.index(k)+1) if k in PRIORITY else "Project mission")
        svg.append(f'<rect x="{x}" y="{y-24}" width="400" height="48" rx="7" fill="{fill}" stroke="{stroke}"/>')
        for i,line in enumerate(lines):
            svg.append(f'<text x="{x+10}" y="{y-9+i*13}" font-size="12" font-weight="650">{h(line)}</text>')
        svg.append(f'<text x="{x+10}" y="{y+19}" font-size="10.5" fill="{stroke}">{h(sub)}</text>')
    svg.append("</g></svg>")
    return "\n".join(svg)+"\n"

def dumps(value):
    return json.dumps(value,indent=2,ensure_ascii=False)+"\n"

def replace(source,path):
    """Windows refuses to replace a file while another process, such as the live viewer, reads it."""
    for wait in (.02,.05,.1,.2,None):
        try:return source.replace(path)
        except PermissionError:
            if wait is None:raise
            time.sleep(wait)

def write(path,text):
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
            name=f.name;f.write(text)
        replace(Path(name),path)
    except BaseException:
        if name:Path(name).unlink(missing_ok=True)
        raise

def write_all(root,files):
    """Write related files; restore the ones already replaced if a later write fails."""
    old={p:(root/p).read_bytes() if (root/p).exists() else None for p in files}
    done=[]
    try:
        for p,text in files.items():
            write(root/p,text);done.append(p)
    except BaseException:
        for p in done:
            if old[p] is None:(root/p).unlink(missing_ok=True)
            else:(root/p).write_bytes(old[p])
        raise

def views(g,c):
    """Render every generated view in memory, before any file is touched."""
    from .task_directive import NEXT,brief
    return {"docs/DEVELOPMENT_GRAPH.md":render_md(g),NEXT:brief(g,c),
            "tracking/index.html":render_html(g),"tracking/tree.svg":render_svg(g)}
