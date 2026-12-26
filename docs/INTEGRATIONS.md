# Live graph and MCP server

Two optional commands. Neither changes the default workflow, and both use the
standard library only.

## Live graph: `devgraph view`

```sh
devgraph view
devgraph view /path/to/one /path/to/two
devgraph view --scan /path/to/projects --port 8765 --no-open
```

A read-only page in the style of Obsidian's graph view. It is not an Obsidian
plugin and does not need Obsidian.

- **Projects:** each project has its own graph. Switch with the project name at the top.
  Without arguments, `view` shows every project you initialized or opened before, and
  picks up new ones while running. With paths or `--scan` it shows only those.
  `devgraph projects` prints the list and `--forget PATH` removes an entry. The list is
  `~/.devgraph/projects.json` (`DEVGRAPH_HOME` overrides the folder); projects in the
  system's temporary folder are not remembered.
  `--scan` looks three levels deep, skips hidden folders, and picks up new projects
  while running. A listed project without a graph appears after `init`.
- **Graph:** drag, zoom, and hover to highlight connections. Lines are hierarchy;
  arrows go from a prerequisite to the task that needs it. The purple ring marks the
  next task, the pulsing one the active task.
- **Flow (top left switch):** the same tasks as blocks in sequence. Columns are steps:
  a task sits one step after its last prerequisite. Rows are objectives. The number in a
  block is the order of work: finished tasks as they happened, then the order the engine
  picks if every task succeeds. Green links are satisfied prerequisites. Hovering
  highlights everything before and after a task. A long flow opens at the current task
  and follows it until you move the view.
- **Settings (top right):** search, status groups, a local graph around the
  selection, display and forces.
- **Task note (right):** contract, criteria with results, evidence, links and history.
- **Project settings (document icon, left):** name, mission, objectives, rules, reference
  documents and why they changed. The page only shows them; `devgraph settings` or the MCP
  tool `change_settings` changes them.
- **Quick switcher:** Ctrl+O. The page is Korean or English by browser language;
  `?lang=en` or `?lang=ko` overrides it.

What updates by itself: begin, finish, cancel, retry, focus and added tasks within
about a second; files changed in the active task within about three seconds, with files
outside the contract marked. If the graph files become invalid, the last valid graph
stays visible with the error.

The server listens on 127.0.0.1 only, accepts only reads, and rejects other host names.
Other programs and users on the same computer can read the page while it runs. It stops
with Ctrl+C. It never takes Git's index lock.

## MCP server: `devgraph mcp`

Serves one project over stdio. The client starts it. For Claude Code:

```sh
claude mcp add devgraph -- devgraph --project /path/to/project mcp --access work
```

Clients configured with JSON use:

```json
{"mcpServers": {"devgraph": {"command": "devgraph",
  "args": ["--project", "/path/to/project", "mcp", "--access", "work"]}}}
```

| `--access` | Tools |
|---|---|
| `read` (default) | overview, get_task, brief, check, delivery_check |
| `work` | also begin, red, finish, cancel |
| `plan` | also add_task, focus, retry, change_settings |

- Every change runs the same command, checks and supervisor lock as in a terminal.
  Tools above the chosen level are not offered. `plan` lets the agent change the plan,
  so grant it only if you want that; the server cannot verify that you approved a change.
- `finish` with verified runs the contracted tests, as in a terminal. When they do not prove
  the outcome, only a person can confirm it, with `finish verified ... --confirm` in a
  terminal; MCP has no way to do that.
- Tools take no project path. One server reaches one project.
- It never edits source files or commits. The agent needs its own way to do that, so in
  an app without file and Git access only the read tools are useful.
- Calls to `work` and `plan` tools are logged in the worktree's Git metadata as
  `dev_task_graph_mcp.jsonl`. The log is local and not committed.
- `run` (the supervisor) is not available through MCP.

Protocol: 2026-07-28, and clients that use `initialize` (2024-11-05 to 2025-11-25).

## Observed verification (2026-12-26)

- Windows 11, Python 3.14: 20 integration tests with real Git projects, a real
  stdio process and the live event stream.
- The official MCP Python SDK 2.4.1 client connected in both protocol modes and completed
  check, finish and begin on a disposable project while the open page followed along.
- The page was checked in a Chromium browser, in light and dark themes and at phone width.
- Not tested: Claude Code or another agent application as the client.
