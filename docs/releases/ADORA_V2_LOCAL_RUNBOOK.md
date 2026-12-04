# ADORA V2 — Reproducible Local Operations Runbook (`v2.0.0-internal.1`)

This runbook provides exact, self-contained instructions to provision, start, verify, operate, back up, restore, and stop ADORA V2 on a local workstation using repository-owned tooling (`scripts/v2_local_runtime.py`). There is **zero dependency** on any AI agent scratch or brain directory.

---

## 1. Prerequisites

| Requirement | Verified Version | Purpose |
|---|---|---|
| Docker Engine / Docker Desktop | `29.0.1` | Isolated local PostgreSQL 17.5 + PostGIS 3.5.2 and Redis 7.4.12 containers |
| Python (`.venv` at `services/api/.venv`) | `3.12.3` | FastAPI modular monolith, Alembic migrations, verification scripts |
| Node.js + pnpm | Node `24.19.0`, pnpm workspace | Next.js `16.4.6` customer + admin web application, OpenAPI TypeScript client |
| External Data Workspace | `../adora-data-workspace` | Pinned immutable geospatial/discovery datasets (`export-manifest.json`, `batch-manifest.json`) |
| Google Chrome / Chromium | Installed locally | Travel Dossier PDF generation (and optional browser checks) |

> **Important:** All runtime state, secrets, PID files, logs, governed media uploads, and Local Email Sink envelopes MUST live in a dedicated directory **outside** the Git repository (e.g., `F:\Coding\Adora System Mega Project\adora-local-runtime`). `scripts/v2_local_runtime.py` rejects any path inside the repository.

---

## 2. Clean Build & First-Time Provisioning

1. **Install dependencies (only if starting from a fresh clone):**
   ```powershell
   pnpm install --frozen-lockfile
   pnpm api:generate
   pnpm --filter @adora/api-client build
   ```

2. **Build the Next.js production bundle (offline & proxy-safe via self-hosted fonts):**
   ```powershell
   $env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8136"
   pnpm --filter @adora/web build
   ```

3. **Provision fresh local PostgreSQL + Redis containers, run Alembic to `0007_admin_operations`, and generate isolated local runtime metadata:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py prepare `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
     --ports 15466 16386 8136 3141 `
     --use-existing-build
   ```
   *(Choose any four free loopback ports `PG REDIS API WEB` outside Windows Hyper-V excluded ranges.)*

4. **Start FastAPI and Next.js production servers:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py start `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
   ```

5. **Run automated health, migration, and safety verification:**
   ```powershell
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py check `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
   & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py status `
     --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
   ```
   Verify the JSON output shows `"ok": true`, `"alembic_current": "0007_admin_operations (head)"`, `"gemini_disabled_verified": true`, and `"admin_unauth_fail_closed_status": 401`.

---

## 3. Bootstrapping Local Staff Accounts (RBAC)

Staff accounts are never seeded with default credentials. Bootstrap accounts explicitly via CLI (passing passwords via environment variable or stdin, never CLI arguments):

```powershell
$env:ADORA_BOOT_PW = "ReplaceWithStrongLocalPass!2026"
& "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py bootstrap-admin `
  --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
  --email "superadmin@adora.example.com" `
  --display-name "ADORA Super Admin" `
  --role super_admin `
  --password-env ADORA_BOOT_PW
Remove-Item Env:ADORA_BOOT_PW
```

Available `--role` values:
- `super_admin` — Full platform governance, staff/role management, AI controls, audit logs.
- `operations_manager` — CMS publication/rollback, customer status management (`customers.manage`), orders, documents, AI kill-switch.
- `content_editor` — Editorial drafts, media upload, transport/accommodation proposals (cannot self-approve or publish).
- `customer_support` — Read-only customer/order/journey inspection (`customers.read`) and session-revocation assistance (`sessions.revoke`). **Cannot suspend or reactivate customers** (`customers.manage` excluded by release least-privilege policy).

---

## 4. Accessing the Local Application

- **Customer Storefront:** `http://127.0.0.1:3141`
- **Operations Studio (Admin):** `http://127.0.0.1:3141/admin/login`
- **FastAPI OpenAPI / Health:** `http://127.0.0.1:8136/api/v1/health`
- **Local Email Sink:** `<run-dir>/email-sink/*.json` (inspect verification and password-reset URLs locally; external SMTP is intentionally disabled)

---

## 5. Safe Stop, Restart & Data Persistence

- **Stop web + API processes (preserves PostgreSQL & Redis data):**
  ```powershell
  & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py stop `
    --run "F:\Coding\Adora System Mega Project\adora-local-runtime"
  ```
- **Stop containers as well (volumes preserved — NEVER delete Docker volumes automatically):**
  ```powershell
  & "services/api/.venv/Scripts/python.exe" scripts/v2_local_runtime.py stop `
    --run "F:\Coding\Adora System Mega Project\adora-local-runtime" `
    --stop-containers
  ```
- **Restart cleanly:** Re-run `v2_local_runtime.py start --run ...` and `check --run ...`. All registered accounts, conversations, saved journeys, published CMS revisions, and demo orders persist intact.

---

## 6. Database Backup & Verified Restore Procedure

Before any maintenance or migration work, back up the local PostgreSQL database inside the runtime's container (read container and DB names from `<run-dir>/v2-runtime.json`):

```powershell
$state = Get-Content "F:\Coding\Adora System Mega Project\adora-local-runtime\v2-runtime.json" -Raw | ConvertFrom-Json
$pg = $state.containers.postgres
$db = $state.database
docker exec $pg pg_dump -U adora -Fc $db > "F:\Coding\Adora System Mega Project\adora-local-runtime\backup.dump"
```

To verify restore into an isolated verification database:
```powershell
docker exec $pg psql -U adora -d postgres -c "CREATE DATABASE adora_restore_verify;"
Get-Content -Encoding Byte -Raw "F:\Coding\Adora System Mega Project\adora-local-runtime\backup.dump" |
  docker exec -i $pg pg_restore -U adora -d adora_restore_verify --no-owner --no-privileges
```

Also back up `<run-dir>/admin-media/` and `<run-dir>/documents/` alongside PostgreSQL dumps so governed media files and issued Travel Dossier PDFs remain consistent with DB records.

---

## 7. External AI Safety Boundary

- `v2_local_runtime.py start` explicitly pins `ADORA_GEMINI_ENABLED=false` and `ADORA_CONCIERGE_AI_ENABLED=false`.
- Concierge operates in honest grounded local planning mode (`Chế độ lập kế hoạch tham chiếu`) with **zero external API spend** unless an operator explicitly provisions an external authorization contract, active time window, budget caps, and ledger file outside Git.
- Admin AI Operations (`/admin/ai`) can only enforce stricter ceilings or activate the fallback kill-switch; it can never enable external Gemini spend or raise budget limits.
