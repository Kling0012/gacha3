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

# [gatya] recent context, 2026-06-13 10:00am UTC

Legend: 🎯session 🔴bugfix 🟣feature 🔄refactor ✅change 🔵discovery ⚖️decision 🚨security_alert 🔐security_note
Format: ID TIME TYPE TITLE
Fetch details: get_observations([IDs]) | Search: mem-search skill

Stats: 50 obs (19,500t read) | 0t work

### Jun 12, 2026
S31 Security vulnerability review implementation completion - comprehensive security fixes across gacha application codebase (Jun 12, 4:28 AM)
S34 Security vulnerability review implementation with production architecture review (Jun 12, 4:29 AM)
S35 Docker security enhancement with volume ownership fix for non-root user (Jun 12, 4:49 AM)
S36 Production deployment considerations and security hardening completion (Jun 12, 4:50 AM)
S38 Production deployment security hardening and workflow standardization (Jun 12, 4:52 AM)
S39 Production deployment security hardening and workflow standardization (Jun 12, 4:53 AM)
S37 Standardize review and commit workflow for all development tasks (Jun 12, 4:53 AM)
S40 Establish mandatory review and commit workflow as project rule (Jun 12, 6:21 AM)
S41 URL-only invitation implementation - make email optional during invitation URL creation and require it during registration (Jun 12, 6:23 AM)
### Jun 13, 2026
204 7:45a ⚖️ Systematic debugging approach planned for white screen issue
205 " 🔵 Environment blocks all debugging commands with bubblewrap network permission error
207 " ⚖️ Debugging focus shifted to client-side JavaScript loading and execution errors
208 " 🔵 Frontend JavaScript loads successfully but white screen suggests router or auth initialization issue
209 7:46a 🔵 Frontend build succeeds and all Vite modules load correctly, narrowing issue to runtime rendering
210 " 🔵 Authentication flow depends on /api/auth/me endpoint which may be hanging or failing
212 " 🔵 Backend crashes with ModuleNotFoundError: No module named 'jwt' causing API timeout cascade
213 7:47a 🔵 PyJWT dependency exists in requirements.txt but not installed in container, requiring rebuild
211 " 🔵 Backend API timeout causes white screen by blocking authentication initialization
214 7:48a ⚖️ Container rebuild required to resolve PyJWT dependency gap causing white screen
215 " ✅ Docker container rebuild initiated to install missing PyJWT dependency
216 " ✅ Docker build progressed to critical Python dependency installation step
217 " ✅ Container rebuild completed successfully but supervisor permission failure prevents app startup
218 7:49a ✅ PyJWT dependency successfully resolved but new supervisor permission issue blocks application startup
219 " ✅ Debugging revealed deeper infrastructure issue: supervisor log permission bug prevents container startup
220 7:50a ✅ Investigation reveals supervisor configuration mismatch with non-root container setup
221 7:52a ✅ Dockerfile.dev permissions fix and regression test successfully written
223 7:53a ✅ Docker image rebuild completed successfully with supervisor permissions fix
224 " ✅ Supervisor PID file location also fixed for non-root container
225 " ✅ Both supervisor permission fixes implemented and regression tests passing
226 " ✅ Final Docker image build completed with both supervisor permission fixes
227 7:54a ✅ Existing supervisor_logs volume ownership repaired successfully
228 7:55a ✅ Container successfully recreated and started with permission-fixed image
229 " ✅ All services successfully restored and accessible
231 " 🔴 White screen debugging completed successfully - full system restoration achieved
237 7:57a ✅ Regression tests converted from failing pytest to proper Docker image tests
246 8:02a 🔴 Production container permission pattern analysis reveals existing sophisticated approach
251 8:04a ✅ Production-aligned permission handling successfully implemented
252 8:05a ✅ Regression tests enhanced with volume permission validation
271 8:11a 🔵 New login failure issue reported in gacha project
272 " 🔵 Login failure debugging session initiated
273 8:29a 🔵 Login failure investigation reveals active users with no account locks
274 " 🔴 Login failure caused by missing PyJWT dependency - backend crashing on import
275 " 🔵 Login failure root cause identified - missing PyJWT dependency causing backend crashes
276 " 🔴 Root cause identified - missing PyJWT dependency causes backend authentication system crashes
278 8:30a 🔵 New user report - login button stuck in loading state
279 " 🔵 Login loading issue investigation pivots to frontend/UI problem
280 " 🔵 Login loading issue confirmed as frontend problem, not backend authentication failure
277 8:33a 🔴 Login failure investigation complete - authentication system fully operational, no issues found
281 8:42a 🔵 Comprehensive login loading investigation finds no authentication failures - backend and frontend both operational
282 " 🔴 Login infinite loading fix implemented - request timeout added to prevent hanging authentication
285 8:43a 🔴 Login timeout error handling successfully implemented - complete fix for infinite loading
286 " 🔴 Login timeout fix fully implemented and tested - complete resolution of infinite loading issue
288 8:44a 🔴 Login timeout fix successfully resolved infinite loading issue - comprehensive solution deployed
296 8:56a 🔴 New loading issue reported - application cannot load at all
297 " 🔴 New application loading issue investigation started - unable to load at all
298 " 🔵 Frontend loading failure caused by Tailwind CSS compilation errors
299 " 🔵 Application loading failure root cause identified - Tailwind CSS compilation errors block entire frontend
300 " 🔵 Application loading failure root cause - Tailwind CSS compilation errors prevent frontend rendering
302 8:59a 🔵 CSS compilation errors resolved - application now builds successfully
S42 User reported localhost:5173 web screen is blank/white; attempted to activate Python venv in gatya backend project (Jun 13, 9:09 AM)
**Investigated**: User is working on a gatya project with backend at /home/kuf/app/gatya/backend/. The backend uses Python with virtual environment at .venv. Frontend appears to run on port 5173 (likely Vite dev server) but is showing blank white screen.

**Learned**: Bash tool execution denied in don't ask mode. Shell state (environment variables) is NOT maintained between Bash tool calls in this environment. Virtual environment activation via source does not persist across commands. Two workarounds exist: 1) Direct venv binary path (/home/kuf/app/gatya/backend/.venv/bin/python), 2) Chain activation and execution in single command.

**Completed**: None - work blocked by permission settings. No fixes, features, or debugging completed yet.

**Next Steps**: Awaiting user direction on how to proceed. Options: 1) Enable Bash permissions to allow backend work, 2) Specify what backend task to perform with direct venv paths, 3) User runs commands manually with ! prefix in their terminal. Frontend white screen issue remains uninvestigated.
</claude-mem-context>