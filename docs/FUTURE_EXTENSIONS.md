# Future extensions (proposal backlog)

The local graph/contract workflow remains the baseline. Version 0.2.0 adds
the opt-in serial foreground supervisor described in ORCHESTRATOR.md.
All remaining items below are proposals, not authorization to expand scope.
Resume game development first. Revisit this backlog only on explicit request.

| ID | Extension | Purpose | Bounded deliverable and acceptance |
|---|---|---|---|
| E01 | Goal decomposition | Turn explicit requirements into a reviewable task tree | Produce a proposed plan with stable IDs, dependencies, scope and criteria; require human approval before initialization; never invent requirements or evidence. |
| E02 | GraphRAG | Retrieve relevant task, code, report and failed-attempt context | Index project-local authorized sources, retrieve by active node with source paths and commit IDs, compare retrieval relevance against a simple baseline. No unrelated context injection. |
| E03 | Agent orchestration (serial foundation implemented; parallel extension pending) | Allocate independent tasks without overlapping changes | Dependency-ready tasks assigned to isolated worktrees with explicit contracts and conflict detection; preserve serial fallback. No unattended external actions. |
| E04 | Supervisor review | Check actual deliverables against the mission | Separate reviewer compares diff, tests and acceptance evidence; report uncertain or failed criteria, do not equate model judgment with proof. |
| E05 | MCP server (implemented over stdio, see INTEGRATIONS.md) | Expose the common engine to compatible agents | Typed read/plan/session tools, explicit mutation boundaries, project isolation and audited calls; test with a local client. |
| E06 | CI integration | Catch scope or evidence violations before merging | Reproducible check against pinned task baseline and reviewed contract; fail on missing evidence or unauthorized paths. No automatic policy promotion. |

## Preconditions and design constraints
- Keep the existing package usable without an LLM, database, daemon or network.
- Review each extension's actual need and acceptance criteria before coding.
- Preserve fixed mission, explicit scope, stable graph IDs, history and Git evidence.
- Distinguish a proposed plan, self-reported test result, actual observed test,
  and independently validated result.
- Avoid an orchestration framework or vector database unless a demonstrated
  workflow bottleneck warrants it.
- A migration of existing per-project trackers is a separate authorized task;
  preserve their original history and never run overlapping active sessions.
- Do not reorder a consuming project's task graph to implement this backlog.

## Dependency sketch
E01 and E02 may be explored independently. E03 requires reliable scope/session
isolation; E04 requires evidence contracts. E05 and E06 should expose or enforce
stable interfaces rather than duplicate the core engine. This is a dependency
sketch, not a new approved implementation order.
