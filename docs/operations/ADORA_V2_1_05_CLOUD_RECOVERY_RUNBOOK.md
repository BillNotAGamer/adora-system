# ADORA V2.1-05 — Cloud Operations & Incident Recovery Runbook

**Scope:** Hosted ADORA Fullstack Cloud (`Vercel` + `Render Free (adora-api)` + `Supabase PostgreSQL/PostGIS` + `Upstash Redis` + `Cloudflare R2` + `Brevo` + `Google Gemini Free Tier`).  
**Schema revision:** `0013_commercial_payment` (56 tables).  
**Last updated:** 2026-12-20.

---

## 1. Gemini Free Tier Unavailability / Quota Exhaustion / Kill-Switch

- **Automatic behavior:** HTTP `429 RESOURCE_EXHAUSTED`, provider timeouts, or invalid structured responses trigger bounded backoff and fall back cleanly to deterministic PostgreSQL/PostGIS recommendations and itinerary composition without losing customer survey/journey state.
- **Operator kill-switch (immediate, zero redeploy):** Toggle `AI Runtime Kill Switch` in **Operations Studio → AI Operations** (`admin_ai_configs`), or set `ADORA_GEMINI_ENABLED=false` in Render Dashboard → `adora-api` → Environment.
- **Recovery verification:** Confirm `GET /api/customer/concierge?action=status` returns `live_ai_authorized: false` and survey/discovery flows remain HTTP 200.

## 2. Brevo Transactional Email Delivery Interruption

- **Render Free limitation:** Background in-process outbox polling (`EMAIL_INPROCESS_WORKER_ENABLED=true`, 5s interval) pauses while the Render Free instance sleeps after ~15 minutes of inactivity. Do **not** claim always-on delivery SLAs on Free tier; emails drain automatically upon wake-up via `SELECT ... FOR UPDATE SKIP LOCKED` with lease recovery.
- **Incident response:**
  1. Inspect `adora.email_outbox_messages` (or **Operations Studio → Email Operations**) for `retry_scheduled`, `uncertain_delivery`, or `failed` (`401 unauthorized IP` indicates Render's shared Singapore outbound CIDR is not allowlisted in Brevo Security → Authorized IPs).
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

- **Expected behavior:** Render Free instances sleep after ~15 minutes idle and cold-boot in ~2.5–30 seconds (`adora-api` Docker image boots in ~2.4s once scheduled). Next.js BFF timeout is bounded (`CLOUD_BACKEND_TIMEOUT_MS = 50000`, `maxDuration = 60`).
- **Graceful shutdown:** `SIGTERM` stops the in-process email outbox worker cleanly and closes pooled Redis clients with exit code `0`. Unfinished outbox leases expire automatically after `EMAIL_WORKER_LEASE_SECONDS=45` and are safely reclaimed on next wake-up.
- **No synthetic keep-alive abuse:** Do not configure aggressive synthetic pingers designed to evade free-tier sleep policies.

## 6. Application Rollback & Database Compatibility

- **Render rollback:** In Render Dashboard → `adora-api` → **Events**, click **Rollback to this deploy** on the deploy that was live before the faulty one. On 2026-12-20 the live commit was `a5b50ac`. Do not go back past `f4284d6`: earlier code does not know schema `0013`.
- **Vercel rollback.** In Vercel Dashboard → `adora-system` → **Deployments**, select the last verified production deployment for `https://adora-system-five.vercel.app`. Preserve the frozen `main` branch.
- **Database compatibility:** Rolling back code does not need a schema change. Never downgrade the schema or rerun an applied migration; correct a problem with a new migration. Backups taken before `0011` are kept outside Git in `adora-cloud-backups`.
- **Deploy order:** Release the website before, or together with, an API that enforces limits per visitor. Until the website sends the visitor address, every visitor counts as one and shares a single allowance.

## 7. Payments

- **Stop new payments:** set `ADORA_COMMERCIAL_PAYMENT_ENABLED=false` on Render. Keep `ADORA_SEPAY_WEBHOOK_ENABLED=true`, so a transfer already on its way is still recorded.
- **Who can pay:** only the account in `ADORA_CONTROLLED_PAYMENT_CUSTOMER_ID`. Leave it empty and nobody can start a real payment. The value lives only in the Render Dashboard.
- **A transfer needs reconciliation:** open **Operations Studio → Payments**, compare it with the bank statement, then confirm or refund it there. Never edit payment rows in the database.

## 8. Backup and Restore

Supabase Free keeps no downloadable backup, so take one before every release and at least weekly. Docker must be running. From `services/api`:

1. In a private shell, put the Supabase **session** connection string in `SUPABASE_MIGRATION_DATABASE_URL`. It is never printed.
2. `python scripts/backup_restore_check.py backup --env-var SUPABASE_MIGRATION_DATABASE_URL --output-dir <folder outside the repository>`. This only reads the database. It writes a `.dump` file and a manifest with the row count and fingerprint of every table.
3. `python scripts/backup_restore_check.py verify --dump <that .dump file>`. This restores into a temporary local container, compares every table, then deletes the container. Trust a backup only after it prints `RESTORE VERIFIED`.

The files hold customer data. Keep them on an encrypted disk, never in Git or a shared drive, and delete copies you no longer need. Files in R2 are not part of this backup; purchased PDFs are, because PostgreSQL holds them.

**After data loss:** set `ADORA_COMMERCIAL_PAYMENT_ENABLED=false`, verify the newest backup as above, then restore it with `pg_restore` into a **new** Supabase project with PostGIS enabled. Point `DATABASE_URL` at the new project, check `/api/v1/ready`, compare recent bank transfers with the statement, and only then accept payments again.

## 9. Monitoring

`.github/workflows/monitor.yml` runs three times a day and fails, which makes GitHub send an email, when:

- the API or the website does not answer;
- PostgreSQL or Redis is not ready;
- a bank transfer from the last 7 days is not confirmed;
- an email from the last 7 days failed or has an uncertain outcome.

It needs the repository secret `ADORA_ORIGIN_AUTH_SECRET`, with the same value as on Render; without it only the first check runs. GitHub runs schedules only from the default branch. An item keeps alerting until it is resolved or is 7 days old.

## 10. Sign-in Limits and Guest Data

- **Limits are per visitor.** Vercel supplies the visitor address and the website passes it on together with the origin token; the API ignores an address from anyone else. One address gets 60 sign-in attempts a minute, 240 planning requests a minute and 150 account emails a day, which suits a classroom on one connection. To raise them, set `ADORA_AUTH_IP_RATE_LIMIT`, `ADORA_ANONYMOUS_COMPUTE_RATE_LIMIT` or `ADORA_IDENTITY_EMAIL_DAILY_PER_IP`.
- **Administrator sign-ins.** Failed and refused attempts stay in the audit log with a request id. There is no second factor yet, so use a long, unique password.
- **Expired guest data.** `python scripts/cleanup_guest_data.py` only counts it. With `ADORA_GUEST_RETENTION_ENABLED=true` the API removes it every six hours, one day after it expires, at most 200 rows per table each time. Rows with an owner, an order or a saved revision are never selected. Take a verified backup before turning this on.
