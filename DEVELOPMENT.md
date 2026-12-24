# ADORA development guide

## Web application

Use Node.js 24.3 or later in the 24.x line and Corepack. Run from the repository root in PowerShell.

```powershell
corepack pnpm@12.16.1 install --frozen-lockfile
corepack pnpm@12.16.1 --filter @adora/api-client build
corepack pnpm@12.16.1 dev:web
```

Open `http://localhost:3000`. The frontend demonstration can run on its own. For API-backed development, set `NEXT_PUBLIC_API_BASE_URL` in the shell or in the ignored `apps/web/.env.local`. It defaults to `http://localhost:8000`. Keep credentials out of browser-visible variables.

## Local API and database

Use Python 3.12 or later, Docker Compose, PostgreSQL with PostGIS, and Redis. Create `.env` from the [environment template](.env.example) if you have no local file, then fill in development-only settings. Use a dedicated development database and keep `.env` outside version control. The Compose example uses database host port `55432`. Keep `POSTGRES_PORT` and `DATABASE_URL` consistent.

```powershell
python -m venv services/api/.venv
services/api/.venv/Scripts/python.exe -m pip install -r services/api/requirements.lock
docker compose up -d db redis
services/api/.venv/Scripts/python.exe -m alembic -c services/api/alembic.ini upgrade head
corepack pnpm@12.16.1 dev:api
```

Apply the baseline through Alembic. Review the [database documentation](docs/database/) before migrating an existing development database. The [local container notes](infrastructure/docker/README.md) describe Compose and storage requirements.

The [mobile workspace guide](apps/mobile/README.md) documents the Expo client. From the root, use `corepack pnpm@12.16.1 dev:mobile`. Configure `EXPO_PUBLIC_API_BASE_URL` in the mobile environment or ignored `apps/mobile/.env` as needed. An Android emulator can reach a local API at `http://10.0.2.2:8000`. A physical device requires an API address it can reach.

## Verification and API contracts

```powershell
corepack pnpm@12.16.1 --filter @adora/api-client typecheck
corepack pnpm@12.16.1 --filter @adora/api-client build
corepack pnpm@12.16.1 --filter @adora/web test
corepack pnpm@12.16.1 --filter @adora/web lint
corepack pnpm@12.16.1 --filter @adora/web typecheck
corepack pnpm@12.16.1 --filter @adora/web build
```

The root `test`, `lint`, and `typecheck` scripts also cover backend tooling. Database-backed checks require local PostgreSQL and Redis. Web builds can require network access to fetch fonts on a cold cache.

The browser regression scripts `verify_web_0_3.mjs`, `verify_homepage.mjs`, and `verify_web_0_4.mjs` use Windows Chrome by default and expect a local production-mode server on port `3100`. Set `ADORA_VERIFY_OUTPUT` to a directory outside the repository to preserve tracked files.

After an API contract change, run `corepack pnpm@12.16.1 api:generate`, review the generated contract, and rebuild the API client. [API client guide](packages/api-client/README.md) · [Workspace scripts](package.json)
