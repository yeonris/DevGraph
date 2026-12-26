"""Optional MCP server over stdio for one project. Standard library only.

Serves the stateless protocol (2026-07-28) and clients that still use initialize.
Every change goes through the same CLI commands, checks and locks as a terminal user.
"""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
from pathlib import Path

from . import __version__
from . import live
from . import orchestrator as orch

MODERN="2026-07-28"
LEGACY=("2025-11-25","2025-06-18","2025-03-26","2024-11-05")
META="io.modelcontextprotocol/"
SERVER={"name":"dev-task-graph","version":__version__}
ACCESS=("read","work","plan")
AUDIT="dev_task_graph_mcp.jsonl"
INSTRUCTIONS="""Goal-constrained development tasks for one Git project.
Call brief for the assigned task and work only on it, inside its allowed files.
begin; if the directive lists contracted tests, write only those and call red before
implementing; then implement, call check, commit with Git yourself, then finish with the
actual outcome, then commit the regenerated tracking files. This server never edits
source files or commits. finish verified runs the contracted tests; if it asks for a
person, tell the user to confirm in a terminal. Your report is still yours: record FAIL and
NOT_RUN honestly. Use add_task, focus, retry and change_settings only when the user
approved it."""

TEXT={"type":"string","minLength":1}
IDS={"type":"array","items":TEXT}

class RpcError(Exception):
    def __init__(self,code,message,data=None):
        super().__init__(message);self.error={"code":code,"message":message,**({"data":data} if data else {})}

class ToolError(Exception):
    """Reported to the model as a failed tool result."""

def command(root,*argv):
    """Run one CLI command in this process and return its output."""
    from . import cli
    out,err=io.StringIO(),io.StringIO()
    try:
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            cli.main(["--project",str(root),*argv])
    except SystemExit:pass  # argparse reports to stderr
    if err.getvalue():raise ToolError(err.getvalue().strip())
    return out.getvalue().strip()

def overview(root,a):
    s=live.snapshot(root)
    s["tasks"]=[{k:t[k] for k in ("id","title","status","requires","waiting")} for t in s["tasks"]]
    s["recent_events"]=s.pop("events")[-10:]
    return s

def get_task(root,a):
    s=live.snapshot(root)
    for t in s["tasks"]:
        if t["id"]==a["id"]:
            return {**t,"required_by":[x["id"] for x in s["tasks"] if t["id"] in x["requires"]],
                    "history":[e for e in s["events"] if e["node"]==t["id"]]}
    raise ToolError("Unknown task: "+a["id"])

def add_task(root,a):
    fd,name=tempfile.mkstemp(suffix=".json")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(a["contract"],f)
        requires=["--requires",*a["requires"]] if a.get("requires") else []
        return command(root,"add","--parent="+a["parent"],"--title="+a["title"],"--note="+a["note"],"--contract="+name,*requires)
    finally:Path(name).unlink(missing_ok=True)

SETTINGS={"name":"--name","mission":"--mission","add_objectives":"--add-objective","rename_objectives":"--rename-objective",
    "remove_objectives":"--remove-objective","add_rules":"--add-rule","remove_rules":"--remove-rule",
    "add_documents":"--add-doc","remove_documents":"--remove-doc"}

def change_settings(root,a):
    argv=["--reason="+a["reason"]]
    for key,option in SETTINGS.items():
        if key in a:argv+=[option+"="+v for v in ([a[key]] if isinstance(a[key],str) else a[key])]
    return command(root,"settings",*argv)

CONTRACT={"type":"object","description":"Bounded contract; acceptance IDs are A1, A2, ... and paths are exact relative files",
    "properties":{"goal":TEXT,"steps":IDS,"paths":IDS,"read":IDS,"exclude":IDS,"verification_only":{"type":"boolean"},
        "tests":{"type":"object","description":"Command that must fail before and pass after the implementation; files are among paths. Without tests a person must confirm verified",
            "properties":{"command":IDS,"files":IDS,"timeout":{"type":"integer"}},"required":["command","files"]},
        "acceptance":{"type":"array","items":{"type":"object","properties":{"id":TEXT,"text":TEXT},"required":["id","text"]}}},
    "required":["goal","steps","acceptance","paths","read","exclude"]}

def tool(access,title,description,run,properties=None,required=()):
    return {"access":access,"run":run,"spec":{"title":title,"description":description,
        "inputSchema":{"type":"object","properties":properties or {},"required":list(required),"additionalProperties":False},
        "annotations":{"readOnlyHint":access=="read","destructiveHint":False,"openWorldHint":False}}}

TOOLS={
    "overview":tool("read","Project overview","Mission, objectives, all task states, the active task and the next task.",overview),
    "get_task":tool("read","Task details","Contract, dependencies, evidence, latest results and history of one task.",get_task,{"id":TEXT},["id"]),
    "brief":tool("read","Current directive","The full directive for the active task, or for the next one.",lambda r,a:command(r,"brief")),
    "check":tool("read","Scope check","Verify that all changes since begin stay inside the active task's allowed files.",lambda r,a:command(r,"check")),
    "delivery_check":tool("read","Milestone check","Whether every task through an objective such as P02 is verified.",
        lambda r,a:command(r,"delivery-check","--through="+a["through"]),{"through":TEXT},["through"]),
    "begin":tool("work","Begin task","Start the next task, or return the active one. Needs a clean worktree.",lambda r,a:command(r,"begin")),
    "red":tool("work","Record failing tests","Run the contracted tests after writing only their files, and record that they fail before the implementation.",
        lambda r,a:command(r,"red")),
    "finish":tool("work","Finish task","Record the actual outcome from a committed docs/RUN_*.md report. verified runs the contracted tests first, which can take minutes.",
        lambda r,a:command(r,"finish","--report="+a["report"],"--note="+a["note"],a["status"]),
        {"status":{"type":"string","enum":["verified","implemented","failed","blocked"]},"report":TEXT,"note":TEXT},["status","report","note"]),
    "cancel":tool("work","Cancel unused task","Release an active task that has no changes or commits.",lambda r,a:command(r,"cancel")),
    "add_task":tool("plan","Add task","Add a user-approved task below an objective or task.",add_task,
        {"parent":TEXT,"title":TEXT,"note":TEXT,"requires":IDS,"contract":CONTRACT},["parent","title","note","contract"]),
    "focus":tool("plan","Focus task","Record a user-approved decision to continue with one actionable task.",
        lambda r,a:command(r,"focus","--reason="+a["reason"],"--",a["id"]),{"id":TEXT,"reason":TEXT},["id","reason"]),
    "retry":tool("plan","Retry task","Reopen a blocked, failed or partial task after its cause was resolved.",
        lambda r,a:command(r,"retry","--reason="+a["reason"],"--",a["id"]),{"id":TEXT,"reason":TEXT},["id","reason"]),
    "change_settings":tool("plan","Change project settings","Change the name, mission, objectives, rules or the documents to read before every task, "
        "when the user asked for it. overview shows the current values. rename_objectives items look like P01=New title; rules and documents "
        "are removed by exact text; only objectives without tasks can be removed.",change_settings,
        {"reason":TEXT,**{k:TEXT if k in ("name","mission") else IDS for k in SETTINGS}},["reason"]),
}

def problem(schema,value,where="arguments"):
    """First violation of the small JSON Schema subset used above, or None."""
    kind={"string":str,"array":list,"object":dict,"boolean":bool,"integer":int}[schema["type"]]
    if not isinstance(value,kind):return where+" must be of type "+schema["type"]
    if "enum" in schema and value not in schema["enum"]:return where+" must be one of "+", ".join(schema["enum"])
    if kind is str and len(value.strip())<schema.get("minLength",0):return where+" must not be empty"
    if kind is list:
        return next(filter(None,(problem(schema["items"],x,f"{where}[{i}]") for i,x in enumerate(value))),None)
    if kind is dict:
        for k in schema.get("required",()):
            if k not in value:return where+"."+k+" is required"
        for k,v in value.items():
            if k in schema["properties"]:
                found=problem(schema["properties"][k],v,where+"."+k)
                if found:return found
            elif schema.get("additionalProperties") is False:return "Unknown argument: "+k
    return None

class Server:
    def __init__(self,root,access="read"):
        self.root=root;self.legacy=False
        self.tools={k:t for k,t in TOOLS.items() if ACCESS.index(t["access"])<=ACCESS.index(access)}

    def audit(self,name,arguments,ok,text):
        record={"at":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                "tool":name,"arguments":arguments,"ok":ok,"result":text[:500]}
        with orch.git_path(self.root,AUDIT).open("a",encoding="utf-8") as f:f.write(json.dumps(record,ensure_ascii=False)+"\n")

    def call(self,params):
        name,arguments=params.get("name"),params.get("arguments",{})
        if name not in self.tools:
            hint=" (start the server with --access "+TOOLS[name]["access"]+")" if name in TOOLS else ""
            raise RpcError(-32602,f"Unknown tool: {name}{hint}")
        t=self.tools[name];ok=False
        try:
            found=problem(t["spec"]["inputSchema"],arguments)
            if found:raise ToolError(found)
            value=t["run"](self.root,arguments)
            text=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=1);ok=True
        except Exception as e:text=str(e) or type(e).__name__
        if t["access"]!="read":self.audit(name,arguments,ok,text)
        return {"content":[{"type":"text","text":text}],"isError":not ok}

    def request(self,method,params):
        meta=params.get("_meta") or {};version=meta.get(META+"protocolVersion")
        if method=="initialize":
            self.legacy=True;asked=params.get("protocolVersion")
            return {"protocolVersion":asked if asked in LEGACY else LEGACY[0],"capabilities":{"tools":{}},
                    "serverInfo":SERVER,"instructions":INSTRUCTIONS}
        modern=version is not None or not self.legacy
        if modern:
            if version is None:raise RpcError(-32602,"Missing _meta "+META+"protocolVersion")
            if version!=MODERN:raise RpcError(-32022,"Unsupported protocol version",{"supported":[MODERN],"requested":version})
            if not isinstance(meta.get(META+"clientCapabilities"),dict):raise RpcError(-32602,"Missing _meta "+META+"clientCapabilities")
        fixed={"ttlMs":3600000,"cacheScope":"private"} if modern else {}
        if method=="server/discover" and modern:
            result={"supportedVersions":[MODERN],"capabilities":{"tools":{}},"instructions":INSTRUCTIONS,**fixed}
        elif method=="tools/list":result={"tools":[{"name":k,**t["spec"]} for k,t in self.tools.items()],**fixed}
        elif method=="tools/call":result=self.call(params)
        elif method=="ping" and not modern:result={}
        else:raise RpcError(-32601,"Method not found: "+str(method))
        return {"resultType":"complete",**result,"_meta":{META+"serverInfo":SERVER}} if modern else result

    def handle(self,line):
        """Return the response for one line, or None for notifications."""
        try:message=json.loads(line)
        except ValueError:return {"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Parse error"}}
        if not isinstance(message,dict) or not isinstance(message.get("method"),str) or not isinstance(message.get("params",{}),dict):
            key=message.get("id") if isinstance(message,dict) else None
            return {"jsonrpc":"2.0","id":key,"error":{"code":-32600,"message":"Invalid request"}}
        if "id" not in message:return None
        try:body={"result":self.request(message["method"],message.get("params",{}))}
        except RpcError as e:body={"error":e.error}
        except Exception as e:
            print("Internal error:",repr(e),file=sys.stderr);body={"error":{"code":-32603,"message":"Internal error"}}
        return {"jsonrpc":"2.0","id":message["id"],**body}

def serve(root,access):
    # Keep the protocol pipes private: child processes and stray prints must not touch them.
    source,sink=os.fdopen(os.dup(0),"rb"),os.fdopen(os.dup(1),"wb")
    null=os.open(os.devnull,os.O_RDONLY);os.dup2(null,0);os.close(null);os.dup2(2,1)
    server=Server(root,access)
    for line in source:
        if not line.strip():continue
        response=server.handle(line)
        if response is not None:
            sink.write(json.dumps(response,ensure_ascii=False).encode("utf-8")+b"\n");sink.flush()
    return 0
