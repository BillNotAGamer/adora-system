# ADORA V2.1-05 — Cloud Operations & Incident Recovery Runbook

**Scope:** Hosted ADORA Fullstack Cloud (`Vercel` + `Render Free (adora-api)` + `Supabase PostgreSQL/PostGIS` + `Upstash Redis` + `Cloudflare R2` + `Brevo` + `Google Gemini Free Tier`).  
**Target Schema Revision:** `0011_survey_discovery_ai` (`55` tables, `662` columns).

---

## 1. Gemini Free Tier Unavailability / Quota Exhaustion / Kill-Switch

- **Automatic behavior:** HTTP `429 RESOURCE_EXHAUSTED`, provider timeouts, or invalid structured responses trigger bounded backoff and fall back cleanly to deterministic PostgreSQL/PostGIS recommendations and itinerary composition without losing customer survey/journey state.
- **Operator kill-switch (immediate, zero redeploy):** Toggle `AI Runtime Kill Switch` in **Operations Studio → AI Operations** (`admin_ai_configs`), or set `ADORA_GEMINI_ENABLED=false` in Render Dashboard → `adora-api` → Environment.
- **Recovery verification:** Confirm `GET /api/customer/concierge?action=status` returns `live_ai_authorized: false` and survey/discovery flows remain HTTP 200.

## 2. Brevo Transactional Email Delivery Interruption

- **Render Free limitation:** Background in-process outbox polling (`EMAIL_INPROCESS_WORKER_ENABLED=true`, 5s interval) pauses while the Render Free instance sleeps after ~15 minutes of inactivity. Do **not** claim always-on delivery SLAs on Free tier; emails drain automatically upon wake-up via `SELECT ... FOR UPDATE SKIP LOCKED` with lease recovery.
- **Incident response:**
  1. Inspect `adora.email_outbox_messages` (or **Operations Studio → Email Operations**) for `retry_scheduled`, `uncertain_delivery`, or `permanent_failure` (`401 unauthorized IP` indicates Render's shared Singapore outbound CIDR is not allowlisted in Brevo Security → Authorized IPs).
  2. To halt external sends during a provider outage without losing pending customer emails, set **`EMAIL_DELIVERY_MODE=disabled`** on Render. This pauses the in-process worker while retaining all `queued` / `retry_scheduled` events durably in PostgreSQL. **Never** route genuine customer email into `local_sink` during an outage (doing so would mark messages `provider_accepted` by `local_sink` even though no external email was sent).
  3. Once Brevo recovers (or outbound IP authorization is verified), restore `EMAIL_DELIVERY_MODE=brevo` so durable pending rows resume cleanly. **Never** blindly replay `uncertain_delivery` or historical `local_sink` rows without reconciling provider logs first.

## 3. Cloudflare R2 Storage Unavailability

- **Guarantees:** Media backend never silently falls back from R2 to local disk after an R2 write failure. Travel Dossier PDFs are persisted in PostgreSQL (`adora.service_order_journeys.pdf_bytes`) prior to optional R2 archival (`DOCUMENT_STORAGE_PROVIDER=r2` + `R2_ENABLED=true`).
- **Incident response:**
  1. Verify `R2_ENDPOINT_URL` is account-level HTTPS without bucket suffix (`https://<account_id>.r2.cloudflarestorage.com`) and bucket `adora-system` remains private (`R2_PUBLIC_ACCESS=false`).
  2. For temporary read-only/degraded preview operation without R2 writes, set `R2_ENABLED=false`, `MEDIA_STORAGE_PROVIDER=local`, `DOCUMENT_STORAGE_PROVIDER=local`, `ADORA_ADMIN_MEDIA_DIR=/tmp/adora-runtime/admin-media`.
  3. **Important:** Container `/tmp/adora-runtime/` is ephemeral on Render restarts; durable media/document persistence requires R2 once live R2 acceptance is approved.

## 4. Upstash Redis Failure

- **Fail-closed posture:** Authentication and checkout rate limiters fail closed (HTTP `503`) when Redis is unreachable; `/api/v1/ready` reports `checks.redis.status = "unavailable"` (HTTP `503`), while `/api/v1/health` remains HTTP `200`.
- **Recovery steps:**
  1. Check Upstash Console (Singapore region) for quota/health status.
  2. Confirm `REDIS_URL` on Render is **unquoted** `rediss://...` (TLS `ssl_cert_reqs="required"` in `app/infrastructure/cache.py`).
  3. Re-verify authorized `GET /api/v1/ready` returns `{"status":"ready","checks":{"database":{"status":"ok"},"redis":{"status":"ok"}}}`.

## 5. Render Cold Start & Process Restart

- **Expected behavior:** Render Free instances sleep after ~15 minutes idle and cold-boot in ~2.5–30 seconds (`adora-api` Docker image boots in ~2.4s once scheduled). Next.js BFF timeout is bounded (`CLOUD_BACKEND_TIMEOUT_MS = 25000`, `maxDuration = 60`).
- **Graceful shutdown:** `SIGTERM` stops the in-process email outbox worker cleanly and closes pooled Redis clients with exit code `0`. Unfinished outbox leases expire automatically after `EMAIL_WORKER_LEASE_SECONDS=45` and are safely reclaimed on next wake-up.
- **No synthetic keep-alive abuse:** Do not configure aggressive synthetic pingers designed to evade free-tier sleep policies.

## 6. Application Rollback & Database Compatibility

- **Render rollback:** In Render Dashboard → `adora-api` → **Events**, click **Rollback to this deploy** on the last known-good commit (e.g., `ee8518679f8bb3f4ec9de05cc1b94dfc196b074c`).
- **Vercel Preview rollback:** In Vercel Dashboard → `adora-system` → **Deployments**, promote/re-alias the prior verified Preview deployment. Never touch frozen `main` (`e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`) or Production `adora.name.vn` without separate owner approval.
- **Database compatibility:** Migrations through `0011_survey_discovery_ai` are strictly additive. Verified pre-0011 backup archives are preserved outside Git at `F:\Coding\Adora System Mega Project\adora-cloud-backups\20261209-pre-0011\`. Never run `alembic downgrade` against live Supabase without taking a fresh `pg_dump -Fc` backup first.
