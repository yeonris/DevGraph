# DevGraph

Reusable, local-first goal-constrained development workflow for any Git project.
The default manual workflow does not launch an LLM. It generates a bounded
directive, records outcomes, and audits tracked-file scope. Version 0.2.0
also provides an explicitly enabled foreground supervisor that invokes a
user-configured coding agent until the requested milestone or a bounded stop.

## Install (Python 3.10+ and Git)

From the source directory:

```sh
python3 -m pip install -e .
devgraph --version
```

For an isolated environment, use `python3 -m venv .venv` followed by
`.venv/bin/python -m pip install -e .`; invoke `.venv/bin/devgraph` by its
absolute path when working in another repository. Runtime dependencies are
standard library only. Building/installing requires setuptools. Alternatively,
without installation, set PYTHONPATH to this source directory and run
`python3 -m devgraph --project /absolute/project/path brief`.

All files and command output are UTF-8, regardless of the system locale. When
piping output in Windows PowerShell 5.1, first set
`[Console]::OutputEncoding = [Text.Encoding]::UTF8` so it decodes the text correctly.

### Upgrading from dev_task_graph

DevGraph was called `dev_task_graph` until December 2026. Remove the old package before
installing, because both contain the former names:

```sh
python3 -m pip uninstall dev-task-graph
python3 -m pip install -e .
```

Existing projects need no change. The `dev-task` command, `python -m dev_task_graph`,
the `DEV_TASK_*` variables and the project list in `~/.dev-task` still work, and
`tracking/` files keep their format. A task in progress continues, because files in Git
metadata keep their former names. `devgraph install-hooks` replaces hooks installed earlier.

## Bootstrap a new project

1. Use a Git repository with an existing baseline commit and a clean working tree.
   Initialization and manual mode do not initialize Git, stage, commit or push.
   Only the opt-in execution mode makes local scoped commits.
2. Copy [examples/plan.json](examples/plan.json) to a file outside the target
   repository (or commit the plan inside it). Replace the example mission, ordered
   root objectives, task titles, dependency IDs, exact allowed file paths, and
   acceptance criteria with the project's real requirements.
3. Run:

```sh
devgraph --project /absolute/project/path init --plan /absolute/project-plan.json
```

Review the generated graph, contracts, roadmap, and appended AGENTS.md
instructions. Commit only the intended tracking files. Existing tracking files
are not overwritten by init. If the project already has a tracking system,
do not run init over it; migration must preserve its real history.

Each task ID uses its root's stable ID and a numeric child path (P01.01,
P01.01.01, etc.). Dependencies may cross roots. A parent's own status describes
its own deliverable, not automatic completion of its children. Counts include
all tracked nodes and are not estimates of effort or production readiness.

## Agent workflow

Run the commands with --project when outside the project root:

```sh
devgraph status
devgraph next
devgraph brief
devgraph begin
# Write the contracted test files, then record that they fail.
devgraph red
# Implement the returned contract only; do not edit those tests again.
# Write docs/RUN_example.md with one actual result per acceptance ID.
devgraph check
# Commit scoped implementation and evidence with Git.
devgraph finish verified --report docs/RUN_example.md --note "Actual outcome"
# Review and commit the regenerated graph/views before another begin.
devgraph validate
```

Use the actual result: verified (all PASS), implemented (some NOT_RUN, no FAIL),
failed (at least one FAIL), blocked (NOT_RUN and no FAIL). A result requires a
changed, committed report. For implementation/verification a scoped feature or
test change is required unless the contract explicitly declares verification_only.
Report syntax: `- A1: PASS — command and actual observed result`.
Each criterion must appear exactly once.

### Proof for verified

A contract names its tests (see [examples/plan.json](examples/plan.json)):

```json
"tests": {"command": ["python", "-m", "pytest", "-q", "tests/test_config.py"],
          "files": ["tests/test_config.py"], "timeout": 300}
```

`finish verified` runs the command itself. A failure, a timeout or a syntax error
is rejected, and nobody can override it. Passing tests are enough only if

- `devgraph red` recorded their failure before any other file changed,
- the test files are unchanged since that record, and
- every test function in them checks something that comes from the project.

Otherwise, or when the contract has no tests, a person has to check the criteria
and run `finish verified ... --confirm` in an interactive terminal. The graph
records whether tests or a person verified each outcome.

The content check reads Python only and is a heuristic: it finds empty tests such as
`assert True`, not weak ones. For other languages a person confirms. Local records
can be forged by a program with full file access; this is not a sandbox.

### Claude Code hooks

```sh
devgraph install-hooks
```

This adds two hooks to `.claude/settings.local.json` and keeps other settings. The
current directive enters the context when a session starts and after compaction.
When a response ends, changes outside the active contract, or any change without an
active task, are reported to the agent once, with the instruction to tell the user.
The package must be installed for the Python that runs this command.

An unfinished or failed actionable task remains eligible; a dependency-ready
blocked highest-priority task or blocked explicit focus stops selection.
Tasks with unresolved prerequisites are not actionable. Explicit focus can
select an actionable node with a recorded reason, only as an authorized
planning decision outside an active session.

## Optional continuous execution

```sh
devgraph delivery-check --through P03
devgraph run --through P03
```

The first command checks the complete milestone, and the second is a plan-only
preview. To launch an actual trusted CLI worker and allow local scoped commits,
supply an explicit command and `--execute`:

```sh
devgraph run --through P03 --execute \
  --agent-command-json '["claude","-p","--permission-mode","acceptEdits","--max-budget-usd","2"]' \
  --max-rounds 12 --max-attempts 3 --timeout 900 --max-seconds 3600
```

The agent must already be installed, authorized and configured with the
required tools. The example's provider-specific budget is per invocation,
not a total cost guarantee. No live Claude or Codex request is made during
package tests. The controller retries premature exits, preserves failed and
blocked results, and stops at the requested objective, a documented blocker,
or a configured execution limit. Read [the supervisor guide](docs/ORCHESTRATOR.md)
before enabling execution.

## Optional: live graph and MCP

Both are off until you start them, and need no extra packages.

```sh
devgraph view                                # every project you initialized or opened
devgraph view /path/to/one /path/to/two      # several projects
devgraph view --scan /path/to/projects       # every tracked project below a folder
devgraph mcp --access work                   # for an MCP client, over stdio
```

`view` opens an Obsidian-style graph in the browser, or the same tasks as sequential
blocks, and updates it while tasks begin, files change and outcomes are recorded. `mcp` lets a compatible agent use the workflow
as typed tools; it is read-only unless `--access` allows more. See
[live graph and MCP](docs/INTEGRATIONS.md).

## Project settings

Each project keeps its own settings. Show them, or change them with a clean tree and
no active task:

```sh
devgraph settings
devgraph settings --reason "User request" --add-rule "Write reports in Korean" --add-doc docs/STYLE.md
devgraph settings --reason "User request" --mission "New mission" --rename-objective "P01=New title" --add-objective "Release"
```

Name, mission, objectives, rules and reference documents can change. Rules appear in
every directive, and reference documents are read before every task. A plan file can set
both with `rules` and `read`. Options repeat; `--remove-rule`, `--remove-doc` and
`--remove-objective` undo them, the last one only for an objective without tasks. The
reason is recorded. Review and commit the result. An agent should do this only when you
ask for it.

`docs/ROADMAP.md` is regenerated unless you edited it by hand; then you are told to
update it yourself.

## Expand the graph

Prepare a contract JSON file containing goal, steps, acceptance (A1, A2...),
paths, read, exclude, tests (without them a person must confirm verified), and
optional verification_only. Use a clean tree and
no active task:

```sh
devgraph add --parent P01.01 --title "Handle missing config" --note "Required to satisfy the original mission" --contract /tmp/child-contract.json --requires P01.01
devgraph focus P01.01.01 --reason "User-approved follow-up"
```

Review and commit after each planning change before issuing the next command.
After resolving a concrete blocker, use `devgraph retry P01.01 --reason "Observed blocker resolved"` and commit the recorded decision. An unused session can be released with `devgraph cancel` only if HEAD and the clean tree are unchanged.

The focus command is not a license for agents to change priorities. Do not
change root objectives or mission without explicit approval. Changing settings
keeps all tasks, outcomes and history; review whether open tasks still fit.

## Data and visualizations

```text
target-project/
  AGENTS.md
  tracking/
    project.json        project identity, mission, root order, settings history
    graph.json          tasks, dependency edges, outcomes and history
    contracts.json      bounded implementation instructions
    index.html          interactive tree with search/filter/dependencies
    tree.svg            full hierarchy diagram
  docs/
    ROADMAP.md
    DEVELOPMENT_GRAPH.md
    NEXT_TASK.md
    RUN_*.md            committed actual evidence
```

Open tracking/index.html in a browser; no local web server needed. This file is a
snapshot; use `devgraph view` for live updates. The
Mermaid view contains hierarchy and dependency edges. SVG shows hierarchy.
The engine is installed once, not copied into each consuming repository.

## Isolation and limitations

- One active session per Git worktree, stored at a worktree-specific Git path.
  Separate nested projects have separate graphs; use separate clean worktrees
  for parallel tasks. Begin refuses dirty worktrees.
- Session captures branch, baseline and graph/contract hashes. Check includes
  working tree, staged, untracked nonignored paths and committed path changes
  since the baseline. It rejects edits outside the selected project's scope.
- Exact relative file allowlists; no glob expansion. Planning/control paths
  are protected. The code does not enforce OS permissions or prevent changes
  before they happen, inspect ignored files or external tools, or authenticate
  user approvals. An agent with unrestricted filesystem access can bypass it.
- No persistent daemon, hosted service, automatic remote upload or Git push.
  The optional viewer listens on 127.0.0.1 only, and only while it runs.
  Manual mode is unchanged; optional foreground execution is bounded and
  requires an explicitly configured executable and local commit permission.
  History starts from initialization. Generated views remain deterministic.
- Existing game repositories still use their original local tracking engines.
  This standalone package is a reusable source, not a migration of those
  projects. Do not run two trackers concurrently in the same worktree.

## Developer tests

```sh
python3 -B -m unittest discover -s tests -v
```

Tests use disposable Git repositories, not actual game repositories. Cases that
launch a real worker process are skipped on Windows, where execution is unsupported.
GitHub Actions runs the suite on Linux and Windows.

## Future extensions

See [proposed extension backlog](docs/FUTURE_EXTENSIONS.md). These proposals are not active implementation tasks.
