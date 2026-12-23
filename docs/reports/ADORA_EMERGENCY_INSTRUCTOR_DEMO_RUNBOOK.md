# ADORA — Emergency Instructor Demonstration Deployment Runbook

**Status:** Verified Locally & Ready for Manual Push + Vercel Activation  
**Temporary Demo Branch:** `demo/adora-instructor-20261206`  
**Base Commit:** `f0c0ee8ba6228e2e0998f4063e21b001fccf25c9` (`feature/adora-v2.1-commercial-integrations`)  
**Frozen Main (Untouched):** `e8bbe07d4470bc3af1d2957f05b5b45eb004f3d9`  
**Immutable Release Tag (Untouched):** `v2.0.0-internal.1` (`f4fea87ffca5741065a96dc85773375871c9db56`)  
**Schema Revision:** `0010_cloud_media_assets` (`53` tables, `622` columns)

---

## 1. Deployment Architecture & Security Boundaries

```mermaid
flowchart LR
  B["Instructor Browser"] -->|HTTPS| V["Vercel Next.js 16 + BFF<br/>(adora-system-five.vercel.app)<br/>Demo Access Gate (HttpOnly HMAC)"]
  V -->|"HTTPS + SSE (text/event-stream)<br/>X-Adora-Origin-Token<br/>X-Adora-Local-Attestation"| T["SSE-Compatible HTTPS Tunnel<br/>(Named Cloudflare Tunnel OR ngrok)"]
  T -->|"127.0.0.1:8160"| API["Local FastAPI Backend<br/>OriginAuthMiddleware (/docs 404)"]
  API --> PG["Private Docker PostgreSQL<br/>(127.0.0.1:15490)"]
  API --> RD["Private Docker Redis<br/>(127.0.0.1:16410)"]
  API -->|"Bounded Live AI (<=24 calls, <=$1.50)"| GEM["Google Gemini API<br/>(gemini-3.5-flash-lite)"]
  API -->|"Default: local_sink & local media"| FS["External Demo Runtime Dir<br/>(adora-instructor-demo-runtime)"]
```

### Mandatory Security & Protocol Invariants
- **Do NOT use Cloudflare Quick Tunnels (`*.trycloudflare.com`):** ADORA Concierge streams via Server-Sent Events (`POST /api/customer/concierge?action=stream` -> `text/event-stream`), which Quick Tunnels do not support. Use a **Named Cloudflare Tunnel** (with a Cloudflare DNS zone) or **ngrok** (no domain required).
- **Private Data Stores Only:** Never tunnel or publicly bind PostgreSQL (`127.0.0.1:15490`), Redis (`127.0.0.1:16410`), or local filesystem paths.
- **Server-to-Server Origin Authentication:** Every non-loopback request to FastAPI requires `X-Adora-Origin-Token` (constant-time HMAC check; unauthenticated requests and proxied `/api/v1/health` probes return `403`).
- **Hidden API Schema Surfaces:** `/docs`, `/redoc`, and `/openapi.json` return `404` during the demo.
- **Server-Only Secrets:** All tunnel/origin/attestation/passcode variables on Vercel are server-only (`ADORA_*`). Never expose them as `NEXT_PUBLIC_*` variables or commit them to Git.
- **Preserved Governance Policies:** Dataset manifest (`coverage-20261126-final-v2`, SHA-256 `fa7551ff...`), field-level Gemini outbound allowlist, commercial demo disclaimers (`ADORA-PLANNING-DEMO`, `100,000 VND`), and offline email/media defaults remain strictly enforced.

---

## 2. Dedicated Local Demo Runtime Paths (Outside Git)

| Purpose | Local Path (Workstation Only — Never Commit) |
| :--- | :--- |
| Demo Runtime & Data | `F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime` |
| Authoritative Dataset Workspace | `F:\Coding\Adora System Mega Project\adora-data-workspace` |
| Origin Auth Secret Env | `F:\Coding\Adora System Mega Project\adora-local-secrets\demo-origin-auth.env` |
| Synthetic Demo Accounts & Passcode | `F:\Coding\Adora System Mega Project\adora-local-secrets\demo-accounts.local.json` |
| Active Gemini Authorization & Ledger | `F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime\gemini-demo-auth\` |
| Local-Sink Transactional Emails (OTPs / Resets) | `F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime\email-sink\` |
| Pre-Migration SQL Backups | `F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime\backups\` |

### Synthetic Demo Accounts (Already Provisioned)
- **Super Admin (Operations Studio `/admin/login`):** `admin.demo@adora-demo.dev`
- **Verified Traveler (Customer Platform `/login`):** `traveler.demo@adora-demo.dev`
- Passwords and the Demo Access Gate passcode are stored solely in `F:\Coding\Adora System Mega Project\adora-local-secrets\demo-accounts.local.json` (never committed to Git).

---

## 3. Exact Vercel Environment Variables (Server-Side Only)

Configure these in **Vercel → Project Settings → Environment Variables** (Production & Preview as needed; do **not** prefix with `NEXT_PUBLIC_`):

| Variable Name | Required? | Value / Source |
| :--- | :--- | :--- |
| `ADORA_BACKEND_BASE_URL` | **Required** | Your active HTTPS tunnel origin, e.g. `https://api-demo.yourdomain.com` or `https://<id>.ngrok-free.app` (**no trailing slash**) |
| `ADORA_ORIGIN_AUTH_SECRET` | **Required** | Exact secret from `F:\Coding\Adora System Mega Project\adora-local-secrets\demo-origin-auth.env` (`>= 32` chars) |
| `ADORA_CUSTOMER_LOCAL_ATTESTATION` | **Required** | Exact value of `environment.ADORA_CUSTOMER_LOCAL_ATTESTATION` inside `F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime\v2-runtime.json` |
| `ADORA_DEMO_ACCESS_GATE_ENABLED` | **Recommended** | `true` (protects the public Vercel URL with a private instructor passcode gate) |
| `ADORA_DEMO_ACCESS_PASSCODE` | **Required if gate enabled** | Exact value of `demo_access_passcode` from `F:\Coding\Adora System Mega Project\adora-local-secrets\demo-accounts.local.json` (or any `>= 12`-char passcode) |
| `ADORA_DEMO_ACCESS_COOKIE_SECRET` | Optional | Dedicated `>= 32`-char secret for HMAC gate cookies (defaults to `ADORA_ORIGIN_AUTH_SECRET` if omitted) |

### Safe One-Line Clipboard Helpers (No Secret Printed to Terminal)
Run these in Windows PowerShell to copy each secret directly to your clipboard when pasting into the Vercel dashboard:

```powershell
# 1) Copy ADORA_ORIGIN_AUTH_SECRET to clipboard
((Get-Content "F:\Coding\Adora System Mega Project\adora-local-secrets\demo-origin-auth.env" | Where-Object { $_ -like "ADORA_ORIGIN_AUTH_SECRET=*" }) -replace "^ADORA_ORIGIN_AUTH_SECRET=", "").Trim() | Set-Clipboard

# 2) Copy ADORA_CUSTOMER_LOCAL_ATTESTATION to clipboard
(Get-Content "F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime\v2-runtime.json" -Raw | ConvertFrom-Json).environment.ADORA_CUSTOMER_LOCAL_ATTESTATION | Set-Clipboard

# 3) Copy ADORA_DEMO_ACCESS_PASSCODE to clipboard
(Get-Content "F:\Coding\Adora System Mega Project\adora-local-secrets\demo-accounts.local.json" -Raw | ConvertFrom-Json).demo_access_passcode | Set-Clipboard
```

---

## 4. Step-by-Step Launch Procedure (Day of Demonstration)

### Step A — Push the Temporary Demo Branch & Deploy on Vercel (Manual Owner Action)
```powershell
cd "F:\Coding\Adora System Mega Project\adora-system"
git status -sb
git push -u origin demo/adora-instructor-20261206
```

Confirm Vercel Project Settings match:
- **Root Directory:** `apps/web`
- **Include files outside the root directory in the Build Step:** Enabled
- **Build Command:** `pnpm --filter @adora/api-client build && pnpm run build`

Choose one deployment surface:
- **Option 1 — Serve directly at `https://adora-system-five.vercel.app` (cleanest URL for instructor):**
  Temporarily set **Vercel → Project Settings → Git → Production Branch** to `demo/adora-instructor-20261206`, add the Vercel env vars from Section 3, and click **Redeploy**. *(Restore Production Branch to `main` after the demo.)*
- **Option 2 — Keep `main` as Production Branch & use Vercel Branch Preview URL:**
  Add the env vars for **Preview**, open the generated preview URL (`https://adora-system-git-demo-adora-instructor-20261206-....vercel.app`), and pass `-ExtraTrustedOrigins "https://<your-preview-url>.vercel.app"` to `start-demo.ps1` in Step C.

### Step B — Start Docker Desktop & Verify Migrations (If Needed)
```powershell
cd "F:\Coding\Adora System Mega Project\adora-system"
docker desktop start
# Wait until `docker info` succeeds, then optionally verify DB head + backup:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\demo\migrate-demo.ps1
```
*(If the 6-hour Gemini window has expired before your demo, refresh it cleanly with:)*
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\demo\prepare-demo.ps1 -UseExistingBuild -ForceNewGeminiAuth
```

### Step C — Start the Local Backend (with Bounded Live Gemini) & Verify Health
```powershell
cd "F:\Coding\Adora System Mega Project\adora-system"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\demo\start-demo.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\demo\check-demo.ps1
```
- **Using a Vercel Preview URL?** Add `-ExtraTrustedOrigins "https://<preview-host>.vercel.app"` to `start-demo.ps1`.
- **Want zero external AI calls (honest local fallback mode)?** Pass `-OfflineOnly` to `start-demo.ps1`.
- **Expected `check-demo.ps1` output:** `"ok": true`, `"origin_auth_active": true`, `"origin_unauth_rejected_403": true`, `"api_docs_hidden_404": true`, `"gemini_live_ai_authorized": true`, `"gemini_runtime_model": "gemini-3.5-flash-lite"`.

### Step D — Start the SSE-Compatible HTTPS Tunnel (Keep Terminal Open)

#### Option 1 (Recommended if you have a Cloudflare DNS zone): Named Cloudflare Tunnel
Create a Named Tunnel in Cloudflare Zero Trust Dashboard with public hostname `https://api-demo.<yourdomain>` routed to `http://host.docker.internal:8160` (Docker) or `http://127.0.0.1:8160` (native), then run:
```powershell
# Using Docker (already installed on this workstation):
$env:CF_TUNNEL_TOKEN = "<paste-your-cloudflare-tunnel-token>"
docker run --rm --add-host=host.docker.internal:host-gateway cloudflare/cloudflared:latest tunnel --no-autoupdate run --token $env:CF_TUNNEL_TOKEN

# OR native CLI (after `winget install Cloudflare.cloudflared`):
cloudflared tunnel --no-autoupdate run --token $env:CF_TUNNEL_TOKEN
```

#### Option 2 (Immediate No-Domain Alternative): ngrok HTTPS + SSE Tunnel
ADORA's Next.js BFF automatically sends `ngrok-skip-browser-warning: 1` for `.ngrok*` hostnames:
```powershell
# Using Docker (already installed on this workstation):
$env:NGROK_AUTHTOKEN = "<paste-your-ngrok-authtoken>"
docker run --rm --add-host=host.docker.internal:host-gateway -e NGROK_AUTHTOKEN=$env:NGROK_AUTHTOKEN ngrok/ngrok:latest http host.docker.internal:8160

# OR native CLI (after `winget install Ngrok.Ngrok`):
ngrok config add-authtoken $env:NGROK_AUTHTOKEN
ngrok http 127.0.0.1:8160
```
Copy the resulting `https://...` forwarding URL into Vercel's `ADORA_BACKEND_BASE_URL` (no trailing slash) and redeploy Vercel if the hostname changed.

### Step E — Optional Integrations (Off by Default)
- **Email (`local_sink` default):** OTP codes, welcome emails, and password-reset links (pointing to `https://adora-system-five.vercel.app/reset-password?token=...`) are written as JSON/HTML files to `F:\Coding\Adora System Mega Project\adora-instructor-demo-runtime\email-sink\`. Closed Brevo live-test campaigns are never automatically re-enabled.
- **Media (`local` default):** Governed admin media uploads, WebP variant optimization, publication, and customer delivery run cleanly on local disk (`adora-instructor-demo-runtime\admin-media\`). To enable read-only Cloudflare R2 serving using the external `r2.env` (without initiating a live R2 write campaign or altering historical objects), pass `-EnableR2ReadOnly` to `start-demo.ps1`.

---

## 5. Pre-Demo Live Verification Checklist (2 Minutes Before Presenting)

1. Open `https://adora-system-five.vercel.app/` in an incognito browser:
   - Confirm redirect to `/demo-access` (when `ADORA_DEMO_ACCESS_GATE_ENABLED=true`), enter the passcode, and verify landing page loads cleanly.
2. Verify direct tunnel origin protection:
   - Opening `https://<tunnel-host>/api/v1/concierge/status` directly in the browser MUST return `403`.
   - Opening `https://<tunnel-host>/docs` or `/openapi.json` MUST return `404`.
3. Sign in at `/login` with `traveler.demo@adora-demo.dev` (password from `demo-accounts.local.json`).
4. Open ADORA Concierge, grant AI consent, and send one Vietnamese planning prompt (e.g., *"Lập lịch trình Đà Lạt 3 ngày cho 2 người từ TP.HCM ngày 20/12/2026"*):
   - Confirm live streaming tokens (`gemini-3.5-flash-lite`) and structured day-by-day Journey Workspace update.
5. Save Journey → Checkout (`ADORA-PLANNING-DEMO`, `100,000 VND`, demo simulation) → Download Receipt PDF & Travel Pack Dossier PDF.
6. Open `/admin/login`, sign in with `admin.demo@adora-demo.dev`, and inspect Overview, AI Telemetry (live token/cost ledger counters), and Media Library.

---

## 6. Post-Demonstration Shutdown & Rollback

1. Press `Ctrl+C` in the tunnel terminal to close external HTTPS ingress immediately.
2. Stop the local backend, worker, and containers cleanly (preserving all data on disk):
   ```powershell
   cd "F:\Coding\Adora System Mega Project\adora-system"
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\demo\stop-demo.ps1 -StopContainers
   ```
3. In Vercel Dashboard:
   - Restore **Production Branch** back to `main` (if swapped in Step A) and trigger a redeploy of `main`.
   - Remove or rotate `ADORA_BACKEND_BASE_URL`, `ADORA_ORIGIN_AUTH_SECRET`, `ADORA_CUSTOMER_LOCAL_ATTESTATION`, and `ADORA_DEMO_ACCESS_PASSCODE`.
4. To restart later in strictly offline mode (zero Gemini calls):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\demo\start-demo.ps1 -OfflineOnly
   ```
