# Optional foreground orchestration — v0.2.0

Manual tracking remains the default. The supervisor is an opt-in execution
mode for an already initialized and committed project. It does not install
a model client, create an account, select credentials, or run any agent
merely because this package is installed.

## Plan, inspect, then execute

```sh
dev-task --project /path/to/project delivery-check --through P03
dev-task --project /path/to/project run --through P03
```

The first command returns 0 only if every tracked node from the first
objective through P03 is verified, its dependencies are verified, its
evidence references are valid, and the worktree is clean with no active task.
The second command is plan-only: no subprocess or Git writes.

To execute, explicitly supply a trusted foreground coding-agent command.
The supervisor passes the scoped directive on stdin, uses the selected
project as the working directory, and sets DEV_TASK_NODE, DEV_TASK_REPORT,
and DEV_TASK_TARGET in the child environment. The executable must actually
support this input convention, filesystem editing and the needed test tools.

Example for an independently installed and authenticated Claude Code CLI:

```sh
dev-task --project /path/to/project run --through P03 \
  --execute \
  --agent-command-json '["claude","-p","--permission-mode","acceptEdits","--max-budget-usd","2"]' \
  --max-rounds 12 --max-attempts 3 --timeout 900 --max-seconds 3600
```

The example is not an instruction to grant broad tool access. Configure
the agent's actual permissions, credentials, and allowed tools separately.
Do not use background mode or permission-bypass flags. The Claude budget
flag is provider-specific and per invocation, not a controller-enforced
total cost cap. Provider authentication, availability, subscription
eligibility, tool authorization, and live billing are not verified here.
Other agents can be used via an explicit argv wrapper that reads stdin;
no specific Codex adapter or API is required or claimed tested.

**--execute authorizes local source edits and automatic scoped Git commits**
in the selected project. Do not invoke it for unreviewed or untrusted
commands. Nothing in the package automatically publishes or pushes, but a
worker with unrestricted permissions could take external actions.

## Supervisor loop

1. Read the fixed graph, contracts, and selected delivery prefix.
2. Select one actionable node inside the target; acquire the worktree-local
   cooperative lock and a normal task session.
3. Send the task directive plus the explicit report path to a worker.
   Worker edits only allowed files and writes its acceptance report. It
   must not stage, commit, update the graph or finish its own session.
4. On worker exit, re-read graph, contracts, project config and session.
   Audit actual Git changes against the pre-invocation baseline.
5. If a successful process exit lacks a fresh, usable acceptance report,
   retry the same task, bounded by the configured attempt limits.
   Whitespace errors or conflict markers (`git diff --check`) are also
   returned to the worker as a bounded retry.
6. A valid outcome is committed locally by the supervisor, then the
   existing finish function records acceptance evidence and regenerates
   the graph and views. Commit these graph changes separately.
7. A failed task remains failed and is eligible for a bounded retry.
   NOT_RUN without FAIL is recorded as blocked in automatic mode, and the
   run stops. Manual mode still supports implemented.
8. Independently check the delivery prefix. Do not select nodes beyond it.
   Only return a successful milestone result when all required nodes are
   verified and there are no uncommitted or active changes.

The worker's final text, normal exit code or assertion of completion does
not control the delivery decision. Its report is still self-reported
evidence; the supervisor validates structure, scope, and Git references,
not factual correctness of claimed test results.

## Limits and stop reasons

| Option | Default | Meaning |
|---|---:|---|
| --max-rounds | 12 | Maximum worker invocations per run |
| --max-attempts | 3 | Maximum invocations per node per run |
| --timeout | 900 | Maximum seconds per foreground invocation |
| --max-seconds | 3600 | Overall invocation-loop budget, including elapsed overhead |

The controller may spend a small additional amount of time on Git
validation, process cleanup and result recording. This is not a hard
billing or infrastructure timeout. On POSIX, the worker runs in a separate
process group with bounded output-tail capture (64 KiB) and process-group
cleanup when it exits or times out. Detached processes and remote services
are not controlled. Automatic foreground execution is currently supported
on POSIX; Windows manual mode remains independent.

CLI exit codes for run: 0 for plan-only or verified milestone, 2 for a
normal incomplete stop, 1 for rejected/failed validation or execution
setup. Typical incomplete reasons: node_attempt_limit, execution_budget,
worker_timeout_preserved, worker_error_preserved, documented_blocker,
blocked_or_prerequisite_outside_target, finalization_required. A task
outside the selected milestone is not automatically added to the scope.

## Resume and recovery

An early exit without evidence preserves the active task and scoped edits.
Inspect the files and local run log, then repeat the command with --resume
to continue an active, uncommitted task. The supervisor refuses resumed
sessions if HEAD changed, staging is nonempty, or changes are out of scope.
It never stashes, deletes or rolls back file contents. If its own commit is
rejected (for example by a Git hook), it unstages only the files it had just
staged, so the task can be resumed after the cause is fixed. If an
interrupted commit, unexpected scope change or partial finalization leaves
an ambiguous state, reconcile it manually before another execution.

Attempts are bounded per run, not across all future user-initiated resumes.
After a documented blocker has actually been resolved, use the existing
manual retry command, commit the planning decision, and start a new run.

Local JSONL run records (including the bounded worker output tail) are
stored under the worktree's Git metadata path dev_task_graph_runs.
The cooperative lock lives at dev_task_graph_orchestrator.lock in the
same worktree metadata. Do not remove a stale lock until confirming the
controller and worker processes have stopped and reconciling the session.
Logs can contain sensitive worker output; keep them local and review
before sharing. They are not automatically committed or uploaded.

## Scope of this release

This is a serial foreground supervisor, not a persistent service or a
parallel scheduler. It cannot force a ChatGPT chat session to continue,
and it cannot authenticate everything a worker reports. It runs the contracted
tests before accepting verified: a failure is returned to the worker, and it stops
with person_confirmation_required when the tests do not prove the outcome (see
"Proof for verified" in the README). It does not enforce OS sandboxing, inspect ignored assets,
or prevent a hostile agent from tampering with files before detection.
Use trusted agents and separate clean worktrees.

No migration of existing game repositories is performed. Existing
project-local trackers do not gain this feature automatically. The
portable package can use projects initialized with its own project.json
configuration; importing another tracker requires separate migration.
