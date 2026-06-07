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
