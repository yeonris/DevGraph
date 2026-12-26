"""Projects this user has initialized or opened, so the viewer can list them all.

Kept in the home directory: Windows may redirect AppData for packaged desktop apps,
and then a terminal and an app would each see a different list.
"""
import json
import os
import tempfile
from pathlib import Path

from . import development_graph as graph

def path():
    return Path(os.environ.get("DEVGRAPH_HOME") or Path.home()/".devgraph")/"projects.json"

def former():
    """List saved before the rename; read until the first save under the new name."""
    return Path(os.environ.get("DEV_TASK_HOME") or Path.home()/".dev-task")/"projects.json"

def projects():
    source=path()
    if not source.exists() and not os.environ.get("DEVGRAPH_HOME"):source=former()
    try:return [Path(p) for p in json.loads(source.read_text(encoding="utf-8"))["projects"]]
    except FileNotFoundError:return []
    except (ValueError,KeyError,TypeError) as e:raise ValueError(f"Unreadable project list: {source}") from e

def save(roots):
    path().parent.mkdir(parents=True,exist_ok=True)
    graph.write(path(),graph.dumps({"projects":[str(r) for r in roots]}))

def disposable(root):
    return root.is_relative_to(Path(tempfile.gettempdir()).resolve())

def remember(roots):
    """Add projects to the list. The list is a convenience, so a failure only prints a note."""
    try:
        known=projects();new=[r for r in dict.fromkeys(roots) if r not in known and not disposable(r)]
        if new:save(known+new)
    except (OSError,ValueError) as e:print("Note: project list not updated:",e)

def forget(root):
    known=projects()
    if root not in known:raise ValueError("Not in the project list: "+str(root))
    save([p for p in known if p!=root])
