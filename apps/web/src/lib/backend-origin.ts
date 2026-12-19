const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "[::1]", "::1"]);

export interface ResolvedBackendConfig {
  origin: string;
  isRemoteHttps: boolean;
  originAuthToken: string | null;
  /** Visitor address for the API's rate limits; only ever sent together with the origin token. */
  clientIp?: string | null;
}

/**
 * The visitor address as observed by Vercel's edge, or null when nothing trustworthy set it.
 *
 * Vercel replaces `x-vercel-forwarded-for` and `x-real-ip` on every request, so a browser cannot
 * choose them. Outside Vercel they are ordinary client input and are ignored.
 */
export function trustedClientIp(
  request: Request,
  env: Record<string, string | undefined> = process.env,
): string | null {
  if (env.VERCEL !== "1") return null;
  const raw =
    request.headers.get("x-vercel-forwarded-for")?.split(",")[0] ?? request.headers.get("x-real-ip");
  const value = raw?.trim() ?? "";
  return /^[0-9a-fA-F.:]{3,45}$/.test(value) ? value : null;
}

/**
 * Timeout tuned for Render Free cold starts (~25–45s after 15 min idle) while staying
 * safely below Vercel's 60s function maxDuration ceiling. Never auto-retries mutations.
 */
export const CLOUD_BACKEND_TIMEOUT_MS = 50000;

export function isLoopbackHostname(hostname: string): boolean {
  return LOOPBACK_HOSTS.has(hostname.toLowerCase());
}

/**
 * Resolve the single server-side backend origin for all Next.js BFF routes and SSR fetches.
 *
 * Precedence:
 * 1. ADORA_BACKEND_BASE_URL (authoritative Vercel / Render cloud variable)
 * 2. ADORA_DEMO_API_BASE_URL (backward-compatible local runtime variable)
 *
 * Security invariants:
 * - Remote non-loopback targets MUST use HTTPS and MUST have ADORA_ORIGIN_AUTH_SECRET (>=32 chars).
 * - Credentials, query strings, fragments, and non-root paths are rejected.
 * - Never reads NEXT_PUBLIC_* variables.
 */
export function resolveBackendConfig(
  env: Record<string, string | undefined> = process.env,
): ResolvedBackendConfig {
  const rawBase = (env.ADORA_BACKEND_BASE_URL || env.ADORA_DEMO_API_BASE_URL || "").trim();
  if (!rawBase) {
    throw new Error("ADORA_BACKEND_BASE_URL is not configured");
  }
  const normalizedInput = rawBase.endsWith("/") ? rawBase : `${rawBase}/`;
  const url = new URL(normalizedInput);
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/") {
    throw new Error("Backend URL must be a clean origin without credentials, path, or query");
  }

  const loopback = isLoopbackHostname(url.hostname);
  if (loopback) {
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      throw new Error("Loopback backend URL must use http or https");
    }
  } else if (url.protocol !== "https:") {
    throw new Error("Remote backend URL must use HTTPS");
  }

  const rawSecret = (env.ADORA_ORIGIN_AUTH_SECRET || "").trim();
  if (!loopback && rawSecret.length < 32) {
    throw new Error(
      "ADORA_ORIGIN_AUTH_SECRET (>=32 chars) is required for remote HTTPS backend connectivity",
    );
  }
  if (rawSecret.length > 0 && rawSecret.length < 32) {
    throw new Error("ADORA_ORIGIN_AUTH_SECRET must be at least 32 characters");
  }

  return {
    origin: url.origin,
    isRemoteHttps: !loopback && url.protocol === "https:",
    originAuthToken: rawSecret || null,
  };
}

/** Backend configuration for one incoming request, carrying the visitor address with it. */
export function resolveRequestBackend(
  request: Request,
  env: Record<string, string | undefined> = process.env,
): ResolvedBackendConfig {
  return { ...resolveBackendConfig(env), clientIp: trustedClientIp(request, env) };
}

export function resolveBackendOrigin(
  env: Record<string, string | undefined> = process.env,
): string {
  return resolveBackendConfig(env).origin;
}

export function buildBackendHeaders(
  config: ResolvedBackendConfig,
  extra?: Record<string, string>,
): Record<string, string> {
  const headers: Record<string, string> = { ...(extra ?? {}) };
  if (config.originAuthToken) {
    headers["X-Adora-Origin-Token"] = config.originAuthToken;
    if (config.clientIp) headers["X-Adora-Client-IP"] = config.clientIp;
  }
  return headers;
}

/**
 * Determine the public browser origin for CSRF / Origin header checks behind Vercel's TLS edge.
 */
export function resolveRequestOrigin(request: Request): string {
  const url = new URL(request.url);
  const forwardedHost = request.headers.get("x-forwarded-host")?.split(",")[0]?.trim();
  const host = forwardedHost || request.headers.get("host")?.trim() || url.host;
  const forwardedProto = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim();
  const proto =
    forwardedProto === "https" || forwardedProto === "http"
      ? `${forwardedProto}:`
      : url.protocol;
  return `${proto}//${host}`;
}

export function isSecureOrigin(origin: string): boolean {
  const parsed = new URL(origin);
  return parsed.protocol === "https:" || !isLoopbackHostname(parsed.hostname);
}

/**
 * Verify backend runtime channel for customer BFF requests.
 *
 * - Managed cloud HTTPS mode (`config.isRemoteHttps === true` with strong `ADORA_ORIGIN_AUTH_SECRET`
 *   and no local disposable attestation token): uses the authenticated server-to-server origin
 *   channel directly without requiring a local Windows/loopback disposable token.
 * - Local loopback mode (or explicit `ADORA_CUSTOMER_LOCAL_ATTESTATION`): verifies the PE-01
 *   disposable runtime proof via `/api/v1/demo-planning/runtime`.
 */
export async function verifyAttestedBackend(
  request: Request,
  env: Record<string, string | undefined> = process.env,
): Promise<{ config: ResolvedBackendConfig; target: string; origin: string }> {
  const config = resolveRequestBackend(request, env);
  const token = (env.ADORA_CUSTOMER_LOCAL_ATTESTATION || "").trim();

  if (config.isRemoteHttps && !token) {
    return {
      config,
      target: config.origin,
      origin: resolveRequestOrigin(request),
    };
  }

  if (!token) {
    throw new Error("ADORA_CUSTOMER_LOCAL_ATTESTATION is not configured");
  }
  const proof = await fetch(`${config.origin}/api/v1/demo-planning/runtime`, {
    cache: "no-store",
    redirect: "error",
    headers: buildBackendHeaders(config, {
      "X-Adora-Local-Attestation": token,
    }),
    signal: AbortSignal.timeout(10000),
  });
  if (!proof.ok) {
    throw new Error(`Backend runtime attestation failed (${proof.status})`);
  }
  const payload = (await proof.json()) as { local_disposable?: unknown };
  if (payload.local_disposable !== true) {
    throw new Error("Backend runtime attestation rejected");
  }
  return {
    config,
    target: config.origin,
    origin: resolveRequestOrigin(request),
  };
}
