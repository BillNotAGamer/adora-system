# ADORA V2-04 — Administration & Operations Platform Acceptance Report

- **Phase:** ADORA V2-04 — Administration & Operations Platform (`Operations Studio · RBAC · Travel Knowledge CMS · AI Operations · Commerce Governance`)
- **Branch:** `feature/adora-v2-commercial-product`
- **Authoritative V2-03 Baseline:** `dd5af5c43271c8c73388e19e07002754fc0c99ad` (`feat(v2): deliver premium customer identity and personal account`)
- **Schema Revision:** `0007_admin_operations` (additive on `0006_customer_account_lifecycle`, 47 tables, 505 columns, 0 drift)
- **External AI Spend:** `0` new external Gemini API calls (`ADORA_GEMINI_ENABLED=false`, `ADORA_CONCIERGE_AI_ENABLED=false`; historical V2-01C/V2-02C ledgers untouched)
- **Email Delivery Boundary:** Preserved V2-03 Local Email Sink (`ADORA_EMAIL_DELIVERY_MODE=local_sink`; zero external SMTP configured)
- **Protected Archive:** `docs/reports/assets/unrestricted-creative.zip` verified unmodified (`SHA-256: ab9bcd436ee8e65b314927da3d822519279fda9b2d5a69220881731efe00408b`)

---

## 1. Executive Summary

ADORA V2-04 delivers a complete, PostgreSQL- and FastAPI-backed **Administration & Operations Platform** (**ADORA Operations Studio**) under `/admin` with strictly separated staff authentication, live database-enforced RBAC across 4 canonical least-privilege roles and 25 granular permissions, a versioned **Travel Knowledge CMS** wired live into customer Discovery, Destination Detail, Recommendation, and Grounded Concierge runtime without server restarts or fixture edits, governed media uploads, source governance hard locks, simulated commerce & reconciliation consoles, immutable Travel Dossier inspection/audited downloads, append-only redacted audit logs, and allowlisted system controls.

All accepted V1, V2-01C, V2-02C, and V2-03 customer surfaces, pinned datasets (`data/demo05/*.json`), historical migrations (`0001`–`0006`), demo commerce boundaries (`100,000 VND` `ADORA-PLANNING-DEMO`), and immutable Travel Dossier bytes are preserved untouched.

---

## 2. Database & Permission Architecture (`0007_admin_operations`)

### 2.1 Additive Schema Migration
- **SQL Artifact:** `infrastructure/db/sql/0007_admin_operations_platform.sql`
- **Alembic Revision:** `services/api/alembic/versions/0007_admin_operations_platform.py` (`down_revision = "0006_customer_account_lifecycle"`)
- **ORM Registry:** `services/api/app/domain/models/admin_ops.py` exported through `app.domain.models`
- **Schema Audit:** Updated `services/api/app/infrastructure/schema_audit.py` (`47` tables, `505` columns, `9` critical composite foreign keys, `16` critical indexes)

| Table / Change | Purpose |
| --- | --- |
| `adora.refresh_sessions.session_scope` | Strict session scope isolation (`CHECK IN ('customer', 'admin')`) |
| `adora.admin_roles` | 4 canonical least-privilege roles (`super_admin`, `operations_manager`, `content_editor`, `customer_support`) |
| `adora.staff_role_assignments` | Audited role assignments with partial unique active index `uq_staff_active_role` |
| `adora.cms_catalog_publications` | Immutable versioned live CMS snapshots (`uq_cms_single_published`, SHA-256 digest, rollback provenance) |
| `adora.cms_editorial_entries` | Versioned Draft → In Review → Approved → Published / Rejected / Superseded editorial revisions |
| `adora.cms_media_assets` | Magic-byte verified media metadata, rights attribution, scope (`customer_presentation` / `internal_only`), workflow status |
| `adora.cms_source_governance` | 4 independent source flags with hard-blocked external AI transmission & public redistribution |
| `adora.cms_transport_templates` | Versioned simulated transport route templates (`origin_code`, `destination_cluster`, `illustrative_fare_vnd`) |
| `adora.cms_accommodation_areas` | Versioned editorial accommodation area guidance (no fabricated hotels, prices, or availability) |
| `adora.admin_ai_configs` | Versioned AI safety configs (restrictive caps `1..40` & `force_fallback_only` kill-switch only) |
| `adora.admin_ai_telemetry` | Privacy-preserving Concierge turn telemetry (zero raw transcripts or PII) |
| `adora.admin_service_catalog_versions` | Versioned demo service catalog definitions preserving canonical `100,000 VND` fee protection |
| `adora.admin_system_settings` | Categorized settings (`editable`, `readonly_deployment`, `security_critical`) |

### 2.2 Staff Authentication & Live RBAC Hard Gates
- **Dedicated Admin Auth:** `/api/v1/admin/auth/login`, `/refresh`, `/logout`, `/me` issuing JWTs pinned to `scope="admin"` and refresh sessions pinned to `session_scope="admin"`.
- **Dedicated Admin BFF:** `apps/web/src/app/api/admin/auth/route.ts` and `apps/web/src/app/api/admin/route.ts` storing isolated HttpOnly cookies (`adora_admin_access`, `adora_admin_refresh`) scoped strictly to `path: "/api/admin"` with `SameSite=Strict`, Origin CSRF validation, and `Cache-Control: no-store`.
- **Live Server-Side Enforcement:** Every request resolves `user.status == "active"`, `tokens_valid_after`, `admin` base role, and active `staff_role_assignments` live from PostgreSQL (`services/api/app/modules/admin/dependencies.py`). Customer tokens are rejected with `403` even if the account holds staff roles.
- **Anti-Lockout & Privilege Guards:** `super_admin` permissions are immutable, reserved permissions (`staff.manage`, `roles.manage`, `settings.manage`) cannot be granted to non-super-admin roles, self-escalation is rejected, and the last active `super_admin` cannot be demoted or suspended (`409 Conflict`).

---

## 3. Flagship Travel Knowledge CMS → Live Customer Runtime Integration

- **Runtime Overlay Bridge:** `services/api/app/modules/admin/runtime_catalog.py` loads ONLY `status = 'published'` snapshots, `published` + `customer_presentation` media assets, `published` transport templates, `published` accommodation area guidance, and active AI kill-switch settings, invalidating its in-process cache immediately on publish/rollback/config activation.
- **Customer Runtime Consumers:**
  - `services/api/app/modules/concierge/editorial_catalog.py` (`GET /api/v1/concierge/destinations` and `GET /api/v1/concierge/destinations/{slug}`)
  - `services/api/app/modules/concierge/tools.py` & `orchestrator.py` (grounded Concierge tools `search_destinations`, `compare_destinations`, `get_destination_details`, `find_transport_options`, `compose_itinerary` and live `admin_runtime_kill_switch_active` fallback enforcement)
  - `services/api/app/modules/concierge/router.py` (`GET /api/v1/concierge/media/{asset_id}` serving published customer media with `X-Content-Type-Options: nosniff` and path-traversal protection)
- **Editorial Safety:** Distinct-reviewer separation (`author_id != reviewer_id` enforced on approval), stored-XSS and prompt-injection payload rejection (`422`), unpublished draft/in-review isolation, and versioned rollback creating a new publication revision.

---

## 4. ADORA Operations Studio UI (`/admin/*`)

All **19 routes** built under `apps/web/src/app/admin/` with shared permission-aware `AdminShell` (`apps/web/src/components/admin/admin-shell.tsx`), responsive mobile drawer, breadcrumbs, role badge, and `403 Forbidden` permission boundary:

- `/admin/login` · `/admin` · `/admin/customers` · `/admin/staff` · `/admin/roles`
- `/admin/knowledge` · `/admin/content` · `/admin/media` · `/admin/sources` · `/admin/transport` · `/admin/accommodation`
- `/admin/ai` · `/admin/journeys` · `/admin/services` · `/admin/orders` · `/admin/payments` · `/admin/documents` · `/admin/audit` · `/admin/settings`

---

## 5. Automated Verification & Regression Summary

All sanitized raw logs are archived in `docs/reports/evidence/V2-04/logs/`:

| Check | Result | Raw Log |
| --- | --- | --- |
| Alembic Migration Round-Trip (`0007 → 0006 → 0007`) + `alembic check` + `audit_schema.py` | **PASS** (`47 tables, 505 columns, 0 drift`) | `logs/migration-roundtrip.log` |
| Full Backend `pytest` Suite (`services/api/tests`, incl. `test_v2_04_admin_operations.py`) | **PASS** (`533 passed, 15 cloud-bootstrap skipped, 0 failed`) | `logs/backend-pytest.log` |
| Backend Static Quality (`ruff check` + `mypy services/api/app`) | **PASS** (`0 lint issues`, `0 mypy issues across 114 files`) | `logs/backend-lint-typecheck.log` |
| Web `typecheck` + `eslint` + `node --test` + `next build` | **PASS** (`82/82` tests passed, `64` routes built cleanly) | `logs/web-checks.log` |
| Customer Legacy Surface Regression (`verify_v2_01c_legacy_regression.mjs` on V2-04 runtime) | **PASS** (`31/31` assertions passed) | `logs/customer-regression.log` |
| V2-04 Browser Acceptance (`Scenarios A–J`, 5-Width Matrix, Restart Persistence, 11 Recordings) | **PASS** (`0` uncaught exceptions, `11/11` H.264 MP4s verified) | `logs/browser-acceptance.log` |

---

## 6. Browser Acceptance Scenarios (A–J), Visual Matrix & 11 Live Recordings

Executed against fresh reproducible runtime `F:\Coding\Adora System Mega Project\v2-04-runtime-20261201` (`API :8130`, `Web :3135`, `PG :55460`, `Redis :56407`), using 4 bootstrapped staff accounts (`super_admin`, `operations_manager`, `content_editor`, `customer_support`) provisioned via `scripts/v2_local_runtime.py bootstrap-admin` (zero committed default passwords) plus a seeded customer with Saved Journey, `paid_demo` order + immutable Travel Dossier PDF, and `pending_payment` order.

| # | Live H.264 MP4 Recording (`docs/reports/evidence/V2-04/recordings/`) | Scenario Coverage | Status |
| --- | --- | --- | --- |
| 01 | `01-admin-login-and-operations-overview.mp4` | Unauth redirect → Staff login (credential capture paused) → Live PostgreSQL Overview KPIs | **PASS** |
| 02 | `02-customer-management-and-session-revocation.mp4` | Search customer → Inspect detail (transcript excluded) → Suspend (403 immediate JWT reject) → Reactivate (old token stays 401) | **PASS** |
| 03 | `03-staff-rbac-and-permission-enforcement.mp4` | Staff directory & locked Super Admin role matrix → Customer Support sidebar filtering & `403 Forbidden` on `/admin/staff` | **PASS** |
| 04 | `04-travel-knowledge-editorial-workflow.mp4` | Content Editor browses baseline catalog → creates Dalat draft → submits to `in_review` (cannot self-approve/publish) | **PASS** |
| 05 | `05-cms-publication-to-customer-runtime.mp4` | **CRITICAL:** Verifies draft absent on `/destinations/da-lat` → distinct Ops Manager approves & publishes → live update appears immediately on `/destinations/da-lat` & `/destinations` without restart | **PASS** |
| 06 | `06-content-media-and-source-governance.mp4` | Editorial Content workbench, verified PNG upload & publication workflow, Source Governance 4 flags & hard-locked AI/Redistribution | **PASS** |
| 07 | `07-transport-and-accommodation-management.mp4` | Simulated Transport template & Accommodation Area guidance creation and publication | **PASS** |
| 08 | `08-ai-operations-and-system-controls.mp4` | Zero-spend AI policy, safety profile activation, PII-free telemetry, live `ai.runtime_kill_switch` toggle verified on `/concierge/status`, locked protected settings | **PASS** |
| 09 | `09-orders-payments-and-documents.mp4` | Journeys, protected `100,000 ₫` Services, audited `pending_payment` cancel, balanced Payment Reconciliation, audited Travel Dossier PDF download matching exact SHA-256 | **PASS** |
| 10 | `10-audit-log-and-administrative-workflow.mp4` | Append-only redacted Audit Log Explorer filtered across `admin.*` and `cms.catalog_published` events | **PASS** |
| 11 | `11-responsive-admin-experience.mp4` | 5-width matrix (`390px`, `768px`, `1024px`, `1440px`, `1920px`), mobile drawer navigation, `0` horizontal overflow | **PASS** |

- **Restart Persistence:** Verified `v2_local_runtime.py stop → start → check` cleanly preserved the live published Dalat CMS editorial marker across full API and Web restarts.
- **Visual Inspection:** Reviewed screenshots (`01`–`25`) directly across desktop (`1440px`, `1920px`), tablet (`768px`), and mobile (`390px`), confirming typography, contrast, table density, RBAC `403` state, live customer CMS reflection, and publication history rendering.

---

## 7. Reproducible Local Runtime Commands

```powershell
# Prepare a fresh disposable V2-04 runtime outside Git
services\api\.venv\Scripts\python.exe scripts\v2_local_runtime.py prepare --run "F:\Coding\Adora System Mega Project\v2-04-runtime-20261201" --ports 55460 56407 8130 3135

# Bootstrap a local Super Admin (password read strictly from env var or stdin — never argv)
$env:ADORA_ADMIN_PW = "<strong-12+-char-password>"
services\api\.venv\Scripts\python.exe scripts\v2_local_runtime.py bootstrap-admin --run "F:\Coding\Adora System Mega Project\v2-04-runtime-20261201" --email admin@adora.example.com --display-name "ADORA Super Admin" --role super_admin --password-env ADORA_ADMIN_PW

# Start & health-check
services\api\.venv\Scripts\python.exe scripts\v2_local_runtime.py start --run "F:\Coding\Adora System Mega Project\v2-04-runtime-20261201"
services\api\.venv\Scripts\python.exe scripts\v2_local_runtime.py check --run "F:\Coding\Adora System Mega Project\v2-04-runtime-20261201"
```

---

## 8. Final Verdict

**ADORA V2-04 — ADMINISTRATION & OPERATIONS READY FOR OWNER ACCEPTANCE**
