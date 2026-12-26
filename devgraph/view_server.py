"""Optional live viewer: a read-only web page for one or more projects, on this computer only."""
import hashlib
import json
import os
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import cli
from . import live
from . import orchestrator as orch
from . import registry
from . import task_directive as task

ASSETS=Path(__file__).resolve().parent/"viewer"
FILES={"/":("index.html","text/html"),"/app.css":("app.css","text/css"),"/app.js":("app.js","text/javascript")}
POLL=.4         # seconds between checks for changed files
CHANGES=2       # seconds between Git scans while a task is active
RESCAN=5        # seconds between searches for new projects
HEARTBEAT=15
DEPTH=3
SKIP={"node_modules","venv","build","dist","__pycache__"}

def discover(base):
    """Project directories (with tracking/project.json) at most DEPTH levels below base."""
    found=[]
    for path,dirs,_ in os.walk(base):
        here=Path(path)
        if (here/cli.CONFIG).is_file():found.append(here)
        deep=len(here.relative_to(base).parts)>=DEPTH
        dirs[:]=[] if deep else sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
    return found

def identity(root):
    return hashlib.sha256(str(root).encode()).hexdigest()[:12]

def stamp(path):
    try:s=path.stat()
    except OSError:return None
    return s.st_mtime_ns,s.st_size

class Project:
    def __init__(self,root):
        self.root=root;self.id=identity(root)
        self.data=None;self.error=None;self.version=time.time_ns()//1000000
        self.seen=self.loaded=();self.scanned=0
        self.watched=[root/p for p in (cli.CONFIG,task.GRAPH,task.CONTRACTS)]+[task.session_path(root),orch.git_path(root,orch.LOCK)]

    def refresh(self,now):
        """Reload when files changed and settled. Return True if readers need an update."""
        current=tuple(map(stamp,self.watched));settled=current==self.seen or not self.loaded;self.seen=current
        changed=False
        # A finish replaces several files; wait for one quiet interval before reading them.
        if settled and current!=self.loaded:
            self.loaded=current;self.scanned=0;changed=True
            try:self.data=live.snapshot(self.root);self.error=None
            except FileNotFoundError:self.data=None;self.error="not_initialized"
            except Exception as e:self.error=str(e) or type(e).__name__  # keep the last valid graph
        running=self.data and self.data["active"]
        if running and not self.error and now-self.scanned>=CHANGES:
            self.scanned=now
            try:files=sorted(task.changed(self.root,running["base"]))
            except Exception:files=running.get("files",[])
            if files!=running.get("files"):running["files"]=files;changed=True
        if changed:self.version+=1
        return changed

    def summary(self):
        d=self.data;tasks=d["tasks"] if d else []
        return {"id":self.id,"name":d["name"] if d else self.root.name,"path":str(self.root),"version":self.version,"error":self.error,
                "total":len(tasks),"verified":sum(t["status"]=="verified" for t in tasks),"active":bool(d and d["active"])}

class Watcher:
    """The only thread that reads projects; request threads serve its published results."""
    def __init__(self,roots,scan=(),remembered=False):
        self.explicit=list(roots);self.remembered=remembered;self.scan=list(scan);self.projects={};self.searched=0
        self.changed=threading.Condition();self.published={"projects":[]};self.payloads={};self.serial=0
        self.stopped=threading.Event()

    def known(self):
        """Remembered projects that exist now; init adds new ones while the viewer runs."""
        try:return [p for p in registry.projects() if (p/cli.CONFIG).is_file()] if self.remembered else []
        except (OSError,ValueError):return [r for r in self.projects if r not in self.explicit]

    def search(self):
        roots=dict.fromkeys([*self.explicit,*self.known(),*(p for base in self.scan for p in discover(base))])
        for root in roots:
            if root not in self.projects:
                try:self.projects[root]=Project(root)
                except Exception:pass  # not a Git repository (yet)
        gone=[r for r in self.projects if r not in roots]
        for r in gone:del self.projects[r]
        return bool(gone)

    def step(self):
        now=time.monotonic();dirty=False
        if not self.searched or now-self.searched>=RESCAN:
            dirty=self.search();self.searched=now
        for p in list(self.projects.values()):dirty=p.refresh(now) or dirty
        if dirty or not self.serial:
            payloads={p.id:json.dumps({"id":p.id,"version":p.version,"error":p.error,"data":p.data},ensure_ascii=False).encode() for p in self.projects.values()}
            with self.changed:
                self.published={"projects":[p.summary() for p in self.projects.values()]}
                self.payloads=payloads;self.serial+=1;self.changed.notify_all()

    def run(self):
        while not self.stopped.wait(POLL):
            try:self.step()
            except Exception as e:print("Viewer refresh failed:",e,flush=True)

    def stop(self):
        self.stopped.set()
        with self.changed:self.changed.notify_all()

class Handler(BaseHTTPRequestHandler):
    server_version="devgraph-view"
    def log_message(self,*a):pass

    def head(self,kind,length=None,status=200):
        self.send_response(status)
        self.send_header("Content-Type",kind+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        if length is not None:self.send_header("Content-Length",str(length))
        self.end_headers()

    def reply(self,body,kind="application/json",status=200):
        self.head(kind,len(body),status);self.wfile.write(body)

    def do_GET(self):
        # Reject other host names, so a website cannot reach this server through DNS rebinding.
        port=self.server.server_address[1];w=self.server.watcher
        if self.headers.get("Host") not in {f"127.0.0.1:{port}",f"localhost:{port}"}:
            return self.reply(b"Forbidden","text/plain",403)
        path=self.path.split("?",1)[0]
        try:
            if path in FILES:
                name,kind=FILES[path];self.reply((ASSETS/name).read_bytes(),kind)
            elif path=="/api/events":self.events(w)
            elif path.startswith("/api/project/") and path.rsplit("/",1)[1] in w.payloads:
                self.reply(w.payloads[path.rsplit("/",1)[1]])
            else:self.reply(b"Not found","text/plain",404)
        except (ConnectionError,TimeoutError):self.close_connection=True

    def events(self,w):
        self.head("text/event-stream");serial=0
        while not w.stopped.is_set():
            with w.changed:
                w.changed.wait_for(lambda:w.serial!=serial or w.stopped.is_set(),HEARTBEAT)
                fresh=w.serial!=serial;serial=w.serial;data=w.published
            self.wfile.write(("data: "+json.dumps(data,ensure_ascii=False)+"\n\n" if fresh else ": alive\n\n").encode())
            self.wfile.flush()

class HttpServer(ThreadingHTTPServer):
    daemon_threads=True
    # On Windows this option would let two viewers silently share one port.
    allow_reuse_address=os.name=="posix"

def create(roots,scan=(),port=0,remembered=False):
    watcher=Watcher(roots,scan,remembered)
    server=HttpServer(("127.0.0.1",port),Handler);server.watcher=watcher
    return server

def serve(roots,scan,port,open_browser,remembered=False):
    # Never take the index lock: the user or an agent may be committing right now.
    os.environ["GIT_OPTIONAL_LOCKS"]="0"
    try:server=create(roots,scan,port,remembered)
    except OSError as e:raise ValueError(f"Cannot use port {port} ({e.strerror}). A viewer may already be running; try --port 0") from e
    url=f"http://127.0.0.1:{server.server_address[1]}/"
    threading.Thread(target=server.watcher.run,daemon=True).start()
    print("Live graph:",url,"(read-only, this computer only). Press Ctrl+C to stop.",flush=True)
    if open_browser:webbrowser.open(url+("#"+identity(roots[0]) if roots else ""))
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.watcher.stop();server.server_close()
    return 0
