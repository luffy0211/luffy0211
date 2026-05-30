# Codex Collaboration Workflow

This project can run multiple Codex sessions in parallel, but each session must
be isolated by branch, worktree, and GitHub issue ownership. The goal is to keep
feature work moving while preventing accidental ECS deploys, Agent restarts, or
overlapping edits to the same subsystem.

## Core Rules

1. One Codex task equals one GitHub issue.
2. One Codex task equals one branch and one worktree.
3. Never share the same local working directory between active Codex sessions.
4. Use GitHub labels as locks before touching sensitive areas.
5. Only the release Codex can deploy ECS or restart production services.
6. All feature Codex sessions stop at PR + CI unless the issue explicitly has
   `deploy:allowed`.

## Recommended Local Layout

Keep the main checkout for status and release work:

```text
C:\Users\Administrator\Desktop\ecom-image-optimizer
```

Create separate task worktrees under:

```text
C:\Users\Administrator\Desktop\ecom-worktrees\
```

Example:

```text
C:\Users\Administrator\Desktop\ecom-worktrees\frontend-task-monitor
C:\Users\Administrator\Desktop\ecom-worktrees\agent-reconnect
C:\Users\Administrator\Desktop\ecom-worktrees\deploy-bluegreen
```

## Roles

| Role | Allowed scope | Deployment |
| --- | --- | --- |
| Frontend Codex | `frontend/src/**` | No ECS deploy |
| Backend API Codex | `backend/jvlang/routers/**`, `backend/jvlang/services/**` | No ECS deploy |
| Agent Codex | `backend/jvlang/agent_main.py`, `backend/jvlang/agent_rpc/**`, Agent reconnect logic | No ECS deploy unless issue says so |
| Deploy Codex | `scripts/deploy-*`, ECS/Nginx/systemd docs and scripts | Only dry-run unless issue says so |
| Release Codex | Merge verification, deploy, smoke tests | Only one active release Codex |

## GitHub Labels

Lock labels:

- `lock:ecs`
- `lock:deploy`
- `lock:agent-ws`
- `lock:frontend`
- `lock:backend-api`

State labels:

- `codex:active`
- `codex:done`
- `deploy:blocked`
- `deploy:allowed`

Only one open issue may hold the same `lock:*` label. If another issue already
holds the lock, do not touch that area.

## New Task Flow

1. Create or pick a GitHub issue.
2. Add the required lock labels with `scripts/codex-lock.ps1`.
3. Create a worktree with `scripts/codex-new-task.ps1`.
4. Work only inside that worktree.
5. Open a PR and wait for CI.
6. Mark the issue `codex:done` and release locks with `scripts/codex-unlock.ps1`.

Example:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-status.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\codex-lock.ps1 -Issue 123 -Lock frontend
powershell -ExecutionPolicy Bypass -File .\scripts\codex-new-task.ps1 -Name frontend-task-monitor -Issue 123
```

## Persistent Lane Flow

For day-to-day multi-Codex work, keep six persistent lane issues and worktrees:

| Lane | Issue | Worktree | Responsibility |
| --- | --- | --- | --- |
| 1 | `#33` | `lane-1-frontend` | Frontend |
| 2 | `#34` | `lane-2-bugfix` | Bugfix |
| 3 | `#35` | `lane-3-feature` | Feature |
| 4 | `#36` | `lane-4-planning` | Planning |
| 5 | `#37` | `lane-5-chores` | Chores, scripts, CI |
| 6 | `#38` | `lane-6-manager` | Coordination and release gate |

The human should normally talk only to Lane 6. Lane 6 dispatches work through
GitHub issue comments, and each lane reads its own inbox.

Dispatch from Lane 6 to several lanes:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-dispatch.ps1 -Lane 1,2,3,5 -Message "Run codex-status and report risks only. Do not edit code."
```

Read the current lane inbox from any lane worktree:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-inbox.ps1
```

Report back from any lane worktree:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-report.ps1 -Message "Status: clean. No locks. No PRs."
```

Use lane issues as communication channels, not as permanent locks. When a lane
starts a concrete edit, acquire the appropriate `lock:*` label for that task.

## Local Worker Flow

The lane issue flow is useful for traceability, but the operator should not have
to paste prompts into several interactive Codex windows. For routine work, use
local background workers from the manager lane instead.

Start one or more background workers:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-worker-run.ps1 -Lane 1,2,3,5 -Mode ReadOnly -Message "Run codex-status and report risks only. Do not edit code."
```

Modes:

- `ReadOnly`: instructs the lane to inspect and report only.
- `Edit`: allows scoped repo edits in that lane worktree.
- `Full`: allows exceptional maintenance only.

On Windows, the worker runner starts Codex with `danger-full-access` by default
for process reliability. Codex `read-only` / `workspace-write` sandboxes can fail
inside hidden background workers with `CreateProcessWithLogonW` 1326/1909. The
`Mode` is still the lane's behavioral contract and is written into the prompt
and metadata. Use `-UseCodexSandbox` only when explicitly testing Codex's native
sandbox behavior. Workers are also launched with Codex approval policy `never`
so non-interactive runs fail or report directly instead of waiting for approval.

The run records are written outside the repo under:

```text
C:\Users\Administrator\Desktop\ecom-codex-runs\
```

Check all active and recent workers:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-worker-status.ps1
```

Show one worker's details and log tail:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-worker-status.ps1 -RunId lane-1 -Tail 40
```

Stop a worker:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\codex-worker-stop.ps1 -RunId lane-1
```

Use `-Foreground` only when the work needs a visible terminal for human
monitoring. Browser automation that must be watched should also be explicitly
requested in the worker prompt as headed/foreground execution.

## Deployment Rule

Feature Codex sessions must not deploy. A release Codex can deploy only when all
of these are true:

- `main == origin/main`
- no open issue has `deploy:blocked`
- no open issue holds `lock:ecs`, `lock:deploy`, or `lock:agent-ws` unless it is
  the release issue
- CI is green on latest `main`
- `scripts/check-secrets.ps1 -All` passes
- ECS health is already good before deployment

For the current ECS setup, do not perform real blue-green cutover until Agent
WebSocket migration is explicitly supported and verified.

## Sensitive Areas

Do not edit these unless your issue owns the matching lock:

- `scripts/deploy-ecs-bluegreen.ps1` -> `lock:deploy`
- ECS/Nginx/systemd deployment behavior -> `lock:ecs` and `lock:deploy`
- `backend/jvlang/agent_registry.py` -> `lock:agent-ws`
- `backend/jvlang/agent_main.py` -> `lock:agent-ws`
- Agent WebSocket reconnect/cutover logic -> `lock:agent-ws`

Protected files remain protected by project policy:

- `.env`
- `frontend/.env.local`
- `*.db`
- `backend/jvlang/state/*.json`
- token and secret files
