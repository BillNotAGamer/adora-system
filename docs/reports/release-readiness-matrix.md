# ADORA V2 — Release Readiness Matrix

**Assessment Date:** 2026-12-01  
**Assessed Baseline:** ADORA V2-05 integrated checkpoint (`feature/adora-v2-commercial-product`)  
**Overall V2-05 Acceptance Verdict:** `ADORA V2 — INTEGRATED / MATERIAL ACCEPTANCE GAPS REMAIN`

---

## 1. Environment-by-Environment Readiness Summary

| Environment Tier | Status | Go / No-Go Decision | Primary Gatekeeper |
|---|---|---|---|
| **Tier 1: Internal Local Showcase & Owner Review** | **READY** | **GO** for local demonstrations, stakeholder walkthroughs, and academic/portfolio case-study review | Local runtime CLI (`scripts/v2_local_runtime.py`) |
| **Tier 2: Controlled External / Closed Pilot Trial** | **CONDITIONAL** | **HOLD** until 4 specific pilot blockers below are closed | Product Owner + Platform Engineering |
| **Tier 3: Public Commercial Production** | **NOT READY** | **NO-GO** — simulated commerce/transport/email boundaries must be replaced by contracted production infrastructure | Product, Security, Legal & Finance |

---

## 2. Detailed Gate Matrix

| Gate Category | Tier 1: Internal Showcase | Tier 2: Controlled External Trial | Tier 3: Public Commercial Production |
|---|---|---|---|
| **Core Full-Stack Functionality (Customer + Admin)** | **PASS** — All 64 routes, 538 backend tests, 82 web unit tests, 10 live recordings verified | **PASS** — Core flows verified end-to-end | **PASS (Application Layer)** — Requires production supply integrations |
| **Multi-Worker CMS Runtime Consistency** | **PASS** — Verified across 2 OS processes (`116.38 ms` publish / `62.10 ms` rollback) | **PASS** — Authoritative PostgreSQL watermark removes stale-worker risk | **CONDITIONAL** — Add Prometheus/OpenTelemetry cache hit-rate & DB watermark latency telemetry |
| **Live External AI (Gemini) Verification** | **PASS (Fallback Mode)** — Zero external spend, honest fallback verified | **BLOCKER** — Requires explicit V2-05 Owner live Gemini budget run & prompt-injection/grounding sign-off | **BLOCKER** — Requires live Gemini SLO monitoring, automated spend circuit-breakers, and quota fallback alerts |
| **Authentication, RBAC & Session Security** | **PASS** — `196/196` RBAC matrix, scope separation, Argon2id, HttpOnly cookies, fail-closed rate limit | **CONDITIONAL** — Requires HTTPS TLS termination (`Secure` cookies enforced) + KMS secret injection | **BLOCKER** — Requires MFA for `super_admin`/`operations_manager`, independent penetration test, and SIEM alerting |
| **Transactional Email Delivery** | **PASS** — V2-03 Local Email Sink verified (`verify-email`, `reset-password`) | **BLOCKER** — Replace Local Email Sink with verified transactional SMTP/API provider (SPF/DKIM/DMARC) | **BLOCKER** — Dedicated production domain, bounce/complaint handling, and delivery SLAs |
| **Commerce, Payments & Invoicing** | **PASS** — Isolated demo payment (`100,000 VND`) + immutable Travel Dossier PDF (`exact SHA-256`) | **CONDITIONAL** — Only acceptable if trial remains explicitly non-monetary / demo-labeled | **BLOCKER** — Replace `isolated-demo-payment-v1` with real payment gateway, webhook signing, refund/dispute workflows, and Vietnamese e-invoice compliance |
| **Travel Supply & Geographic Coverage** | **PASS** — Honest 34-unit / 170-discovery / 407-pilot scope (3 planning clusters) | **PASS (If Scope Disclosed)** — Clearly communicate 3-cluster planning coverage | **BLOCKER** — Live carrier/accommodation availability APIs or verified partner inventory contracts |
| **Frontend Performance & Visual Stability** | **PASS** — `30/30` responsive checks (`360–1920px`), `0` broken images, `LCP 32–404 ms` | **CONDITIONAL** — Eliminate client-hydration CLS on `/destinations/[slug]` (`1.1351`) & `/journey` (`0.8955`) via SSR data preloading | **CONDITIONAL** — CDN edge caching for static assets + Real User Monitoring (RUM) Core Web Vitals |
| **Database Operations & Disaster Recovery** | **PASS** — Bounded `pg_dump`/`pg_restore` verified (`exact_match: true`, 47 tables / 505 cols) | **BLOCKER** — Automated daily PITR backups on managed PostgreSQL + tested restore runbook | **BLOCKER** — Multi-AZ HA PostgreSQL + Redis, automated failover drills, RPO/RTO SLAs |

---

## 3. Recommended Immediate Next Actions

1. **Product Owner Showcase Review (Available Now):** Inspect the running clean local showcase at `http://127.0.0.1:3137` (Admin: `http://127.0.0.1:3137/admin/login`) and the 10 live H.264 recordings inside `ADORA_V2_05_FINAL_REVIEW_PACKAGE.zip`.
2. **Optional V2-05 Live Gemini Closure Pass:** Grant the bounded V2-05 Gemini budget (`gemini-3.5-flash-lite`, max `24` calls, `\$2.00` hard cap, `24h` window) to close the single remaining V2-05 live AI acceptance gate.
3. **Pre-Pilot Engineering Hardening (Post-V2):** Convert `/destinations/[slug]` and `/journey` initial data hydration to Server Components (fixing CLS), wire managed transactional email + TLS staging environment, and enable MFA for `super_admin`.
