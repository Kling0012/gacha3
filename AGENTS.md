# Repository Guidelines

## 重要
    * 既存のデータと機能を損ねないこと
    * 日本語で会話
    * 作業開始前にコミットを確認
    * 1つのコミットに1つの変更を含める
    * テストを必ず追加する
    * Fallbackをしない
    * Raise報告を優先したテスト
    * Raiseの場合はコミットしない

## Project Structure & Module Organization

This is a full-stack file distribution gacha system. Backend code lives in `backend/app/`: `routers/` contains FastAPI endpoints, `services/` business logic, `models/` SQLAlchemy entities, `schemas/` Pydantic contracts, and `utils/` shared helpers. Backend tests are in `backend/tests/`; Alembic migrations are in `backend/alembic/`.

Frontend code lives in `frontend/src/`: `views/` for routed Vue pages, `components/` reusable UI, `api/` Axios clients, `stores/` Pinia state, `router/` routes, `types/` shared TypeScript interfaces, and `assets/` CSS. Uploaded/runtime files under `uploads/` are not source.

## Build, Test, and Development Commands

- `docker-compose up -d`: start PostgreSQL, backend, admin API, and frontend.
- `docker-compose exec backend alembic upgrade head`: apply database migrations.
- `docker-compose logs -f backend`: follow service logs.
- `cd backend && pytest`: run backend tests configured by `backend/pytest.ini`.
- `cd frontend && npm run dev`: start Vite on port `5173`.
- `cd frontend && npm run build`: run `vue-tsc` and create a production build.
- `cd frontend && npm run lint`: run ESLint with auto-fix.

## Coding Style & Naming Conventions

Python uses FastAPI/SQLAlchemy async patterns. Keep endpoints thin and place reusable rules in `backend/app/services/`. Name tests and modules in snake_case.

Vue components use PascalCase filenames such as `AdminFilesView.vue`; composables and stores use existing camelCase patterns. Keep payload types in `frontend/src/types/index.ts` and API calls in `frontend/src/api/`. Prefer Tailwind utilities; shared class shortcuts belong in `frontend/src/assets/main.css`.

## Testing Guidelines

Backend tests use `pytest` and `pytest-asyncio`; files must match `test_*.py`, classes `Test*`, and functions `test_*`. Add focused tests for service logic, authorization, and API behavior. Frontend verification is currently type/build based via `npm run build`; add component tests only after a framework is introduced.

## Commit & Pull Request Guidelines

Recent commits use Conventional Commit prefixes such as `feat:`. Keep messages imperative and scoped, for example `feat: add invitation registration view` or `fix: load Tailwind config explicitly`.

Pull requests should include a summary, test/build commands run, linked issues when applicable, migration notes for backend changes, and screenshots for visible UI changes.

## Security & Configuration Tips

Copy environment templates before local setup and do not commit secrets. Admin API credentials default to `admin/admin123` for development only; change them for any shared or production environment. Keep uploaded files and generated `frontend/dist/` artifacts out of normal source edits unless explicitly required.


<claude-mem-context>
# Memory Context

# [gatya] recent context, 2026-06-12 2:02am UTC

Legend: 🎯session 🔴bugfix 🟣feature 🔄refactor ✅change 🔵discovery ⚖️decision 🚨security_alert 🔐security_note
Format: ID TIME TYPE TITLE
Fetch details: get_observations([IDs]) | Search: mem-search skill

Stats: 50 obs (15,724t read) | 0t work

### May 2, 2026
18 7:49a 🔵 Full-Stack Gacha Application Architecture
19 7:54a 🔵 Tag Management and Probability System Architecture
20 7:55a 🔴 Tag List API Probability Field Missing
21 7:58a 🔵 Database Migration History Evolution
22 " 🔵 Probability System Database Schema Implementation
23 " 🔵 Existing Database Backup and Restore Infrastructure
24 " 🔵 Automatic Backup System Planning Initiated
26 8:05a 🟣 Automatic Backup System Implementation Started
27 8:06a 🟣 Automatic Backup Script Implementation Complete
25 8:07a ⚖️ Automatic Backup System Architecture Designed
28 8:11a 🟣 Automatic backup system executed with immediate backup
S15 Implement automatic backup system and execute without stopping services (May 2, 8:11 AM)
S16 Implement automatic backup system for gacha3 project and execute initial backup without stopping services (May 2, 8:14 AM)
S14 Implement and execute automatic backup system for gacha3 project (May 2, 8:14 AM)
S18 Implement automatic backup system for gacha3 project and execute initial backup without stopping services (May 2, 8:20 AM)
29 8:23a 🔵 Confirmed production containers running on server, backup runs from host using docker exec
S19 Implement automatic backup system for gacha3 project and execute initial backup without stopping services (May 2, 8:23 AM)
S17 Implement automatic backup system for gacha3 project without stopping services (May 2, 8:24 AM)
S20 Implement automatic backup system for gacha3 production database without service interruption (May 2, 8:25 AM)
30 8:27a 🔵 Production environment uses default PostgreSQL credentials
31 " 🔴 Enhanced backup script credential discovery logic
32 8:29a 🔴 Fixed tag list API missing probability field
34 8:37a 🟣 Automatic backup system successfully implemented and tested
33 8:38a 🔴 Added grep error suppression for bash strict mode compatibility
35 8:39a 🟣 Automatic daily backup cron job registered
36 8:41a 🔴 Fixed cron entry with absolute log path
37 " 🔵 Cron entry still uses relative log path despite attempted fix
39 " 🔴 Cron entry successfully updated with absolute log path
38 8:45a 🔴 Successfully updated cron entry with absolute log path
40 8:47a 🔴 Added automatic project directory navigation to backup script
41 " 🔄 Simplified project directory resolution after adding automatic cd
42 " 🟣 Automatic backup system fully operational with path fixes
S21 Production deployment method confirmation for gatya project (May 2, 8:48 AM)
### May 3, 2026
43 12:56p 🔵 Production deployment confirmation requested
44 " 🔵 Production deployment infrastructure identified
45 " 🔵 Production deployment uses Docker Compose with manage.sh orchestration
S22 Production deployment verification and restart (May 3, 12:56 PM)
46 " ✅ Production environment restart initiated via manage.sh
### Jun 12, 2026
53 1:46a 🔵 Claude Code installation initiated
S23 User requested "claude install" - Claude asked for clarification on what installation is needed (Jun 12, 1:46 AM)
54 1:49a 🔵 Reviewed recent commit history before starting work
58 " 🟣 Admin layout now supports inline project name editing
59 " 🔵 Git apply --cached failed with corrupt patch error
60 " 🔵 Git apply --cached succeeded after patch format correction
55 " 🔵 Current working tree contains 17 modified files and 1 new file
56 " 🟣 Admin project name editing and optional gacha prize naming
57 " 🟣 Gacha prize creation now auto-derives name from selected file
61 " 🔵 Successfully staged selective hunks from mixed files for commit
62 1:50a 🔵 Backend tests passed for gacha prize name features and project updates
63 " 🔵 Git status shows selective staging achieved with mixed file states
64 " 🟣 Committed feature implementation for editable project names and optional gacha prize names
66 1:53a 🔵 Post-commit working tree shows only unstaged changes remain
67 " 🟣 Implemented user-managed invitation system with auth hint cookie optimization
68 " 🟣 Frontend auth API client implements user invitation management methods
65 " ✅ Project name editing and optional prize names feature committed
69 1:54a 🟣 Implemented complete user invitation management UI in InvitationsView.vue
70 1:55a 🟣 Auth store implements hasAuthHint() function for client-side authentication optimization
71 " 🔵 Auth tests failed due to rate limiting middleware blocking repeated login attempts
72 " 🔵 Auth tests reveal test structure with InvitationToken import and _cookie_headers helper for cookie validation
73 2:01a 🔴 Backend test failures resolved - all 374 tests now passing
</claude-mem-context>