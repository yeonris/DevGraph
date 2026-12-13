# Initial implementation — 0.1.0

The standalone engine was extracted from the existing locally developed
game_map tracker and generalized. Existing game repositories were not
modified. The CLI accepts any existing Git repository or a nested project
scope with an explicit plan. A plan is authored by the user/agent and
reviewed; the engine does not infer a mission or call an LLM.

## Module responsibilities
- development_graph.py: tree/DAG validation, dependency scheduling, state
  events, committed evidence audit and deterministic Markdown/HTML/SVG views.
- task_directive.py: task contracts, generated instructions, worktree-local
  active session, Git path scope audit, acceptance-result parsing and finish.
- cli.py: initialization, project configuration, status/brief, lifecycle,
  explicit planning decisions, recursive child creation and rendering.

The engine is packaged through pyproject.toml. The CLI uses a single selected
project context per process; concurrent consumers should use independent
processes and clean worktrees. It is not a multi-tenant server or a sandbox.

## Observed local validation (2026-12-13)
- Six unittest workflow cases passed using disposable Git repositories:
  deterministic views/SVG parse, dirty-tree/sibling-scope and contract
  tampering rejection, begin/resume/finish/next and NOT_RUN rejection,
  invalid initialization/overwrite rejection, recursive child and blocked
  task retry/cancel, and intermediate out-of-scope commit detection even
  when the committed file contents were later reverted.
- Installed 0.1.0 with an editable offline install into the new source
  directory's .venv (Python 3.12.8, system-site-packages for available build
  tooling, no downloaded runtime dependency). dev-task --version returned
  0.1.0.
- Executed the installed CLI in a disposable second Git repository:
  init, commit tracking baseline, begin P01.01, implement a small config
  loader, execute three actual Python tests (valid input, invalid input,
  preserved default), scope check, commit feature and report, finish
  verified, validate one committed evidence pair, select P02.01, commit
  graph outcome, begin P02.01, cancel the unused session. All commands
  succeeded; the temporary repository was removed.
- These are tracker and small example validation results, not new Roblox
  Play, AI training or game quality measurements. HTML generation was tested;
  interactive browser operations were not manually exercised.

## Limits
Existing per-game graph data has not been migrated. The init command refuses
existing tracking-file collisions. No external LLM API integration, automatic
task execution, Git push, tamper-proof authority, cryptographic authorization,
or independent verification of asserted evidence is included. Local users
remain responsible for task plan review, actual testing, and Git commits.
