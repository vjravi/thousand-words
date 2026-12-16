# Multi-agent workflow

Agents are defined in `.claude/agents/`. The main session acts as **orchestrator**: it reads the backlog,
dispatches tasks to the right agent (in parallel when independent), and reports results to the owner.
Only the owner approves phase gates and ADRs marked "Accepted".

## Roles & ownership (who may write where)
| Agent | Purpose | May write | Read-only / never |
|---|---|---|---|
| architect | System design, ADRs, specs, stack & model decisions | `docs/architecture/`, `docs/adr/` | code dirs |
| ui-designer | Single-page UX, style grid, print layout | `docs/design/`, `spikes/ui-*` | engine/backend |
| ml-engineer | Deterministic diffusion pipeline, styles, goldens | `engine/`, `spikes/model-*`, `tests/golden/` | frontend/backend |
| backend-engineer | Local server, CLI, Dockerfile/compose, CI, Pages deploy | `backend/`, `infra/` | engine internals |
| frontend-engineer | Single page, in-browser hashing | `frontend/` | backend/engine |
| tester | Test strategy & test code, runs suites | `tests/` (except goldens), `docs/reviews/test-*` | product code |
| reviewer | Reviews diffs/docs against guardrails & requirements | `docs/reviews/` only | everything else |
| project-manager | Backlog, roadmap, cost model, status | `docs/project/` | code dirs |

## Task lifecycle
```
todo ─► doing (owner agent) ─► review (reviewer [+ tester]) ─► done
                                  │
                                  └─ findings → new task back to owner agent
```
1. Orchestrator picks `todo` tasks whose dependencies are `done`.
2. Owner agent sets `doing`, does the work in its area, writes a short hand-off note at the bottom of the
   task's referenced doc or in `docs/reviews/<task-id>-handoff.md` (what changed, how to verify, open issues).
3. Reviewer writes `docs/reviews/<task-id>-review.md` with verdict: APPROVE / CHANGES-REQUESTED, each finding
   tagged to a guardrail (G1–G9) or requirement (FR/NFR).
4. Tester adds/updates tests where applicable and records results.
5. Owner agent addresses findings; reviewer re-checks; task → `done`.

## Parallelism rules
- Agents with disjoint write areas can run in parallel (e.g. ui-designer T-06 ∥ ml-engineer T-01 ∥ architect T-04).
- Two agents never edit the same file concurrently; use isolated worktrees for parallel code work.
- Shared contracts (hashing-spec, API schema, engine manifest) change only through the architect.

## Phase gates
Owner approval required to: leave Design phase, accept an ADR, release an ENGINE_VERSION, publish images or
sites, create anything with a recurring cost.
