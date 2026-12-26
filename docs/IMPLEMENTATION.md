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

## v0.2.0 optional foreground supervisor

Added orchestrator.py, explicit run --execute mode and delivery-check
--through. Manual mode is unchanged. The supervisor owns scoped local Git
commits, checks the real graph and contract/session state after each worker
exit, retries absent/invalid evidence within bounded budgets, and stops at
the requested milestone or a specific incomplete reason. It never infers
success from a worker's normal exit or natural-language summary.

Observed local verification:
- 20/20 Python unittest cases passed (6 original workflow cases and 14
  supervisor cases). Coverage includes premature exit, multi-node
  completion, target boundary, retry/resume, failed and blocked outcomes,
  invalid evidence, timeout, nonzero worker exit, bounded output,
  scope/contract violations, unauthorized worker commit and lock.
- Editable offline installation upgraded the package to 0.2.0.
- Installed CLI smoke test in a disposable Git project: plan-only did not
  invoke the worker, initial delivery-check returned 1, first worker
  invocation returned 0 without evidence, and supervisor retried.
  Two actual toy feature implementations then ran 5/5 local unit tests.
  Three worker invocations, two verified nodes, two audited evidence pairs,
  successful final delivery-check and clean working tree. The temporary
  repository was removed. The worker was deterministic Python, not an LLM.
- Local Claude Code executable and help flags were inspected only. No
  authenticated Claude or Codex development request was made, no credentials
  were modified, and no live billing or Studio access was tested.
- No existing game repository was modified or migrated in this release.

See ORCHESTRATOR.md for opt-in usage, local commit authorization,
POSIX process cleanup limitations, budget semantics and recovery.

## Unreleased: locale, atomicity and recovery fixes (2026-12-26)

- Files, Git output and CLI output are always UTF-8. Previously, on a cp949
  Windows locale, brief and begin exited with an error and finish always
  rejected the report.
- init, planning changes, render and finish prepare all content before
  writing, and restore already replaced files if a later write fails.
- The supervisor retries whitespace errors and unstages a rejected commit,
  so --resume keeps working.

Observed on Windows 11 with a cp949 locale, Python 3.14 and 3.15: 28 tests,
15 passed and 13 skipped (they launch a real worker and require POSIX).
The 13 real-worker cases passed on Linux in GitHub Actions (Python 3.10 and 3.14).

## Unreleased: test evidence and Claude Code hooks (2026-12-26)

- gate.py: finish verified runs the contracted tests and requires a recorded earlier
  failure, unchanged test files and tests with content. Otherwise a person confirms.
  Before this, a report claiming PASS on code with a syntax error was accepted.
- Behavior change: contracts without tests can no longer be verified by an agent alone.
- hooks.py: directive at session start and after compaction; report of changes outside
  the active contract or without an active task. Events now store the task's base commit.

Observed on Windows 11 with a cp949 locale: tests/test_gate.py and tests/test_hooks.py
pass. The cases that launch a real supervisor worker need POSIX and were not run here.
