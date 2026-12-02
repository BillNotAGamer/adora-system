# ADORA V2 — Deployment Prerequisites & Tier Promotion Gate (`v2.0.0-internal.1`)

**Current Authorized Tier:** **Tier 1 — Internal Local Product (`v2.0.0-internal.1`)**  
**Public Commercial Deployment Status:** **NOT AUTHORIZED**

This document defines the exact, non-negotiable engineering, security, legal, and operational prerequisites required before promoting ADORA V2 from **Tier 1 (Internal Local Product)** to **Tier 2 (Controlled Closed Pilot)** or **Tier 3 (Public Commercial Production)**.

---

## 1. Tier Summary Matrix

| Tier | Description | Current Status | Blocking Prerequisites |
|---|---|---|---|
| **Tier 1 — Internal Local Product** | Local Docker PostgreSQL/PostGIS + Redis + FastAPI + Next.js, simulated commerce (`100,000 VND`), Local Email Sink, external AI disabled by default | **READY & ACCEPTED (`v2.0.0-internal.1`)** | None (all V2-05C & Final Release Hard Gates A–D passed) |
| **Tier 2 — Controlled Closed Pilot** | Invite-only staging/pilot deployment for vetted testers on managed cloud infrastructure | **NOT YET AUTHORIZED** | TLS/reverse proxy, managed Postgres/Redis, transactional SMTP, shared object storage for CMS media & PDFs, centralized log/metrics, explicit pilot AI budget & authorization |
| **Tier 3 — Public Commercial Production** | Public consumer travel commerce & real payment settlement | **NOT AUTHORIZED** | Real licensed payment gateway & webhook settlement, real supplier/OTA booking integrations, legal/VAT invoicing, data-protection/GDPR/PDPA compliance, penetration test, WAF/DDoS, HA multi-AZ DR drills |

---

## 2. Mandatory Prerequisites for Tier 2 (Controlled Closed Pilot)

1. **Infrastructure & Transport Security:**
   - Terminate HTTPS/TLS 1.2+ at a managed reverse proxy/load balancer; set `COOKIE_SECURE=true`, strict `CORS_ORIGINS`, `PUBLIC_WEB_ORIGIN`, and HSTS headers.
   - Replace local Docker volumes with managed PostgreSQL 17 + PostGIS 3.5 (automated point-in-time recovery, encrypted backups, verified restore drills) and managed Redis 7.4+ (TLS + AUTH) for fail-closed rate limiting.
   - Provision high-entropy production `JWT_SIGNING_KEY` and HMAC quote secrets via a managed secrets vault (KMS / Secret Manager); rotate credentials and never commit secrets.

2. **Shared Binary Storage & Media Integrity:**
   - Replace local host directory `ADORA_ADMIN_MEDIA_DIR` and PDF document storage with shared object storage (e.g., S3 / GCS) or a replicated POSIX volume mounted across all FastAPI workers, with lifecycle synchronization and atomic withdrawal propagation.
   - Retain `Cache-Control: no-store` (or signed short-TTL URLs with immediate CDN purge) so withdrawn/archived media cannot persist in edge caches.

3. **Real Transactional Email Delivery:**
   - Replace `ADORA_EMAIL_DELIVERY_MODE=local_sink` with an authenticated transactional SMTP / email API provider configured with SPF, DKIM, DMARC, bounce monitoring, and rate controls.

4. **External AI Spend & Privacy Governance:**
   - Issue a fresh, time-bounded, explicitly budgeted external Gemini authorization contract outside Git (the V2-05C authorization expired `2026-12-02 13:24:29 +07:00`).
   - Move the cross-process budget ledger from local JSON file locking to a centralized durable store (PostgreSQL/Redis atomic reservation table) if running multiple API hosts behind a load balancer.
   - Preserve PII redaction, `17`-field outbound allowlist, conservative pre-call token reservation, and kill-switch overrides.

5. **Observability & Incident Operations:**
   - Forward structured JSON access/error logs and `AdminAiTelemetry` (`provider_invocation:*` and `turn:*`) to centralized monitoring with alerting on `5xx`, auth rate-limit spikes, AI budget ceilings, and DB lock contention.
   - Configure staff MFA / SSO for Operations Studio accounts before exposing `/admin/*` outside private VPN/Zero-Trust access.

---

## 3. Additional Mandatory Prerequisites for Tier 3 (Public Commercial Production)

1. **Real Payment Gateway & Financial Compliance:**
   - Completely replace `isolated-demo-payment-v1` with a licensed payment service provider (e.g., VNPay / Stripe / MoMo), cryptographic webhook signature verification, server-side settlement reconciliation, refund workflows, and Vietnam e-invoice / VAT compliance.
2. **Real Inventory & Partner Fulfillment:**
   - Replace simulated transport schedules/fares and editorial reference accommodation notes with contracted supplier APIs, real-time inventory locking, cancellation policies, and partner settlement agreements.
3. **Legal, Data Licensing & Security Assurance:**
   - Complete third-party license attribution review for all public-facing geospatial/editorial assets (OSM ODbL, GeoNames CC-BY-4.0, Overture CDLA-Permissive-2.0 — keeping `allow_public_redistribution=false` and `allow_external_ai_transmission=false` strictly enforced).
   - Conduct an independent external security penetration test, dependency vulnerability triage (`pnpm audit` / Python CVE scan), load testing at target multi-worker concurrency, and full disaster-recovery failover rehearsal.
