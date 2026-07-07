# Codebase Recon Report

> Generated: 2026-06-07
> Scope: local read-only reconnaissance for `ecom-latest-protected-agent`
> Git identity: `2EU55`

## Executive Summary

`ecom-latest-protected-agent` is the current mainline project on the desktop. It is a Jvlang kidswear ecommerce distribution system:

```text
Next.js frontend
  -> FastAPI /api/jvlang
  -> WebSocket Agent registry
  -> local Windows Agent
  -> Playwright browser automation
  -> ecommerce / content platforms
```

The product covers product crawling, AI selection, AI image/copy generation, multi-platform listing, content publishing, sales monitoring, and content heat monitoring.

The current reliable onboarding documents are:

- `README.md`
- `AGENTS.md`
- `CLAUDE.md`
- current source code
- recent Git history

`STATUS.md` appears to describe the older `ecom-image-optimizer` detail-page generator and should not be treated as authoritative for this repository. `CODE_MAP.md` is useful historical context but is behind the current route/model count.

## Repo Vitals

| Item | Value |
| --- | --- |
| First commit | 2026-04-09 |
| Latest local commit | 2026-06-07 |
| Commits | 860 |
| Branches | 48 |
| Analysis window | 1 year ago |
| Current branch state | `main...origin/main`, clean when checked |
| Remote | `https://github.com/2EU55/playwright-.git` |

## Runtime Snapshot

Observed during reconnaissance:

- Local backend `http://127.0.0.1:8000/api/health`: healthy, DB OK, 0 agents.
- Production `https://jvlangai.com/api/health`: healthy, DB OK, 2 agents.
- Production Agent version endpoint: EXE `2.0.72`, module `2.0.154`.
- Local version files: `VERSION=2.0.67`, `EXE_VERSION=2.0.72`, `MODULE_RELEASE.json` module `2.0.154`.

## Project Map

### Backend

Key entry points:

- `backend/main.py`: FastAPI app, startup DB init, scheduler jobs, health check, static frontend hosting.
- `backend/jvlang/router.py`: aggregates `/api/jvlang/*` routers.
- `backend/jvlang/database.py`: async SQLite engine and migrations.
- `backend/jvlang/models.py`: core SQLAlchemy models.
- `backend/jvlang/agent_registry.py`: WebSocket Agent connection pool and RPC dispatch.

Major directories:

- `backend/jvlang/routers/`: API endpoints.
- `backend/jvlang/services/`: server-side business orchestration.
- `backend/jvlang/agent_rpc/`: RPC handlers executed by local Agent.
- `backend/jvlang/login/`: platform login state workflows.
- `backend/jvlang/uploader/`: platform listing/content upload automation.
- `backend/jvlang/crawler/`: source/product/platform crawling automation.
- `backend/jvlang/ai/`: LLM/image/copywriting helpers.

Current model classes in `backend/jvlang/models.py`:

- `DevicePair`
- `Product`
- `Task`
- `TaskItem`
- `TaskFailure`
- `Platform`
- `ShopAccount`
- `LoginState`
- `LoginSession`
- `PricingRule`
- `PendingRegistration`
- `User`
- `Tenant`
- `TenantMember`
- `SelectionTask`
- `BatchImageTask`
- `SeedanceTask`
- `SalesSnapshot`
- `ProductListing`
- `ProductListingMonitorIgnore`
- `ImageTextContent`
- `ContentSnapshot`
- `XhsNoteMetric`
- `SchemaVersion`

### Frontend

Stack:

- Next.js `16.2.6`
- React `19.2.4`
- TypeScript
- Tailwind CSS 4
- TanStack Query/Table
- Radix UI
- lucide-react
- Vitest

Key paths:

- `frontend/src/app/jvlang/`: app pages.
- `frontend/src/components/jvlang/`: Jvlang-specific components.
- `frontend/src/lib/api/`: API client modules.
- `frontend/src/lib/api/client.ts`: shared auth/request behavior.

Project-specific frontend rule:

- `frontend/AGENTS.md` warns that this Next.js version may differ from older assumptions; read relevant `node_modules/next/dist/docs/` guidance before changing Next.js behavior.

## Code Hotspots

Most changed files in the analysis window:

| Rank | Changes | File |
| --- | ---: | --- |
| 1 | 107 | `backend/jvlang/agent_main.py` |
| 2 | 105 | `MODULE_RELEASE.json` |
| 3 | 98 | `VERSION` |
| 4 | 50 | `JOURNAL.md` |
| 5 | 46 | `backend/jvlang/utils/browser.py` |
| 6 | 43 | `frontend/src/lib/jvlang-api.ts` |
| 7 | 35 | `backend/jvlang/services/task_executor.py` |
| 8 | 35 | `backend/jvlang/agent_rpc/rpc_upload_batch.py` |
| 9 | 32 | `backend/jvlang/uploader/xiaohongshu_uploader.py` |
| 10 | 31 | `frontend/src/app/jvlang/notes/page.tsx` |
| 11 | 29 | `backend/jvlang/services/sales_monitor.py` |
| 12 | 28 | `backend/jvlang/VERSION` |
| 13 | 27 | `build_modules.py` |
| 14 | 27 | `backend/main.py` |
| 15 | 27 | `backend/jvlang/routers/notes.py` |
| 16 | 26 | `AGENTS.md` |
| 17 | 25 | `backend/jvlang/uploader/qianniu_uploader.py` |
| 18 | 24 | `backend/jvlang/services/selection/runner.py` |
| 19 | 24 | `backend/jvlang/login/shipinhao_login.py` |
| 20 | 24 | `backend/jvlang/database.py` |

`backend/jvlang/VERSION` appeared in history but was not present in the current working tree during this check.

## Bug Magnets

Files most associated with commits matching `fix|bug|broken`:

| Rank | Fix-linked changes | File |
| --- | ---: | --- |
| 1 | 82 | `backend/jvlang/agent_main.py` |
| 2 | 66 | `VERSION` |
| 3 | 56 | `MODULE_RELEASE.json` |
| 4 | 30 | `backend/jvlang/utils/browser.py` |
| 5 | 22 | `backend/jvlang/agent_rpc/rpc_upload_batch.py` |
| 6 | 21 | `backend/jvlang/login/shipinhao_login.py` |
| 7 | 20 | `backend/jvlang/uploader/xiaohongshu_uploader.py` |
| 8 | 18 | `backend/jvlang/uploader/pinduoduo_uploader.py` |
| 9 | 18 | `backend/jvlang/agent_scripts/txt33update.py` |
| 10 | 18 | `JOURNAL.md` |
| 11 | 17 | `frontend/src/app/jvlang/notes/page.tsx` |
| 12 | 17 | `build_modules.py` |
| 13 | 17 | `backend/jvlang/uploader/qianniu_uploader.py` |
| 14 | 16 | `backend/jvlang/uploader/doudian_uploader.py` |
| 15 | 14 | `backend/jvlang/services/task_executor.py` |
| 16 | 13 | `frontend/src/app/jvlang/accounts/page.tsx` |
| 17 | 13 | `backend/jvlang/VERSION` |
| 18 | 13 | `EXE_VERSION` |
| 19 | 12 | `frontend/src/lib/jvlang-api.ts` |
| 20 | 12 | `backend/jvlang/services/selection/runner.py` |

## High-Risk Files

Files appearing in both hotspots and bug magnets:

| File | Hotspot rank | Bug rank | Primary observed owner |
| --- | ---: | ---: | --- |
| `backend/jvlang/agent_main.py` | 1 | 1 | `2EU55` by commits, but project ownership says `jvlang0211` domain |
| `VERSION` | 3 | 2 | `2EU55` |
| `MODULE_RELEASE.json` | 2 | 3 | `2EU55` |
| `backend/jvlang/utils/browser.py` | 5 | 4 | `2EU55`; project rules mark it shared |
| `backend/jvlang/agent_rpc/rpc_upload_batch.py` | 8 | 5 | `2EU55` with `luffy0211` changes |
| `backend/jvlang/login/shipinhao_login.py` | 19 | 6 | `luffy0211` |
| `backend/jvlang/uploader/xiaohongshu_uploader.py` | 9 | 7 | `luffy0211` |
| `frontend/src/app/jvlang/notes/page.tsx` | 10 | 11 | `2EU55` |
| `backend/jvlang/services/task_executor.py` | 7 | 15 | `2EU55` |
| `frontend/src/lib/jvlang-api.ts` | 6 | 19 | likely `2EU55` area |

Practical interpretation:

- Agent runtime, browser state, upload dispatch, login state, and release manifest handling are the riskiest parts of the system.
- Several high-risk files overlap with protected, already-validated business flows in `AGENTS.md`.
- Avoid opportunistic changes to protected platform flows unless the user explicitly scopes the task to that flow.

## Bus Factor

All-time non-merge contributors:

| Commits | Contributor |
| ---: | --- |
| 616 | `2EU55` |
| 182 | `luffy0211` |

Active contributors in the last 3 months: `2` of `2`.

No active-contributor ratio warning, but knowledge is still strongly concentrated by ownership area:

- `2EU55`: frontend, API, services, database, scripts, docs, deployment support.
- `luffy0211`: crawler, uploader, login, local Agent automation.

## Team Momentum

Monthly commit counts:

| Month | Commits |
| --- | ---: |
| 2026-04 | 102 |
| 2026-05 | 575 |
| 2026-06 | 183 |

Trend: high velocity and erratic. June is a partial month as of 2026-06-07, so the absolute count understates current pace.

## Firefighting Frequency

Emergency/revert/rollback-like commits in the analysis window:

- `68af4df fix: make blue-green rollback dry-run side-effect free`
- `857e434 chore: bump module version 2.0.27 -> 2.0.28 (fix crash loop rollback)`
- `5de8c77 Revert: browser.py回退到5737bfa原始版本 去所有失败修复`

Rate: 3 emergency/revert/rollback-like commits out of 860 commits, about 0.35%.

## Recently Added Files

Most frequently appearing added files in history:

| Count | File |
| ---: | --- |
| 3 | `backend/jvlang/VERSION` |
| 2 | `skills/ecom-tunnel/SKILL.md` |
| 2 | `skills/ecom-status/SKILL.md` |
| 2 | `skills/ecom-deploy/SKILL.md` |
| 2 | `skills/ecom-debug/SKILL.md` |
| 2 | `frontend/src/types/index.ts` |
| 2 | `frontend/src/lib/use-theme.ts` |
| 2 | `frontend/src/lib/task-utils.tsx` |
| 2 | `frontend/src/lib/store.ts` |
| 2 | `frontend/src/lib/luffy-api.ts` |
| 2 | `frontend/src/lib/hooks.ts` |
| 2 | `frontend/src/lib/api.ts` |
| 2 | `frontend/src/components/ui/tabs.tsx` |
| 2 | `frontend/src/components/ui/sheet.tsx` |
| 2 | `frontend/src/components/ui/select.tsx` |
| 2 | `frontend/src/components/ui/progress.tsx` |
| 2 | `frontend/src/components/ui/label.tsx` |
| 2 | `frontend/src/components/ui/input.tsx` |
| 2 | `frontend/src/components/ui/dialog.tsx` |
| 2 | `frontend/src/components/ui/card.tsx` |

## Verification Surface

Configured CI:

- Backend:
  - install `backend/requirements.prod.txt`
  - install `ruff pytest pytest-asyncio pytest-timeout`
  - run `ruff check` over main backend API/service/model paths
  - run `python -m pytest jvlang/tests/ -x --timeout=30`
- Frontend:
  - `npm ci`
  - `npx tsc --noEmit`
  - `npm run build`

Observed test inventory:

- Backend tests: about 50 `test_*.py` files under `backend/jvlang/tests`.
- Frontend tests: about 10 `.test.ts` / `.test.tsx` files under `frontend/src`.

For local changes, use the narrower verification from `AGENTS.md` first:

- Python file change: `python -m py_compile <file>` and targeted pytest where available.
- Frontend core change: `cd frontend && npm run build`.
- API/frontend workflow change: browser/Playwright screenshot verification where practical.
- Deployment/Agent change: read `skills/ecom-deploy/SKILL.md`, fetch/prune first, then use deployment scripts only after GitHub state is aligned.

## Protected Flow Notes

`AGENTS.md` lists already-validated protected flows. Do not change these casually:

- 小红书 listing login/upload.
- 小红书 note publishing.
- 小红书 note heat monitoring.
- 3e3e collection.
- 抖音/抖店 listing.
- 拼多多 listing.
- 视频号 listing.
- 抖音/抖店 image-text publishing.
- 小红书/抖店 sales monitoring.

If a task must touch one of these flows:

1. State the reason.
2. State the impact range.
3. Identify rollback points.
4. Run the specific real-world regression listed in `AGENTS.md`.

## Recommended Reading Order

For future tasks, start here:

1. `AGENTS.md`
2. `CLAUDE.md`
3. `README.md`
4. The specific router/service/frontend page for the requested feature.
5. The corresponding tests.
6. Recent `git log --oneline -10 -- <path>` for any protected or high-risk file.

For cross-module work, the project rules mention Graphify, but no local `graphify` binary or `graphify-out/graph.json` was found during this reconnaissance. Use source search and Git history unless Graphify is installed later.

## Recommendations

- Start reading for runtime tasks: `backend/main.py`, `backend/jvlang/router.py`, `backend/jvlang/agent_registry.py`.
- Start reading for platform upload issues: `backend/jvlang/services/task_executor.py`, `backend/jvlang/agent_rpc/rpc_upload_batch.py`, then the specific login/uploader module.
- Start reading for frontend workflow issues: `frontend/src/app/jvlang/<page>/page.tsx`, `frontend/src/lib/api/<module>.ts`, then backend route.
- Talk to / respect ownership: `2EU55` for frontend/API/services/deploy/docs, `luffy0211` for crawler/uploader/login/Agent automation.
- Watch out for: document drift, protected flow regressions, shared-file ownership, local/production version skew, and build artifacts making filesystem scans noisy.
