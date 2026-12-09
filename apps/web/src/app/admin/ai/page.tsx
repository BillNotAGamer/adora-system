"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import { adminFetch, formatAdminDate, hasPermission } from "@/lib/admin-client";

interface AiOverviewPayload {
  policy: {
    external_ai_spend_authorized: boolean;
    deployment_gemini_enabled: boolean;
    deployment_concierge_ai_enabled: boolean;
    runtime_model: string;
    authorization_status: string;
    kill_switch_active: boolean;
    effective_max_calls_cap: number;
    operational_profile?: {
      profile_mode: "disabled" | "operational" | "free_operational" | "bounded_verification";
      active_authorized: boolean;
      active_reason: string;
      runtime_model: string;
      model_pricing_verified: boolean;
      free_tier_model_verified?: boolean;
      max_concurrent_requests?: number;
      operational: {
        enabled: boolean;
        configured: boolean;
        authorized: boolean;
        reason: string;
        daily_budget_usd: number;
        monthly_budget_usd: number;
        daily_spend_usd: number;
        monthly_spend_usd: number;
        daily_requests_used: number;
        max_requests_per_day: number;
        max_tokens_per_request: number;
        customer_rpm_limit: number;
        app_rpm_limit: number;
        usage_day_vn: string;
        usage_month_vn: string;
      };
    };
    historical_ledger: {
      calls_used: number;
      max_calls: number | null;
      remaining_calls?: number | null;
      cumulative_input_tokens: number;
      max_cumulative_input_tokens?: number | null;
      cumulative_output_tokens: number;
      max_cumulative_output_tokens?: number | null;
      estimated_cost_usd: number;
      max_cost_usd: number | null;
      expires_unix?: number | null;
    };
    governance_note: string;
  };
  telemetry_aggregates?: {
    provider_invocations: {
      scope: string;
      total_count: number;
      completed_count: number;
      continuation_count: number;
      cancelled_count: number;
      failed_count: number;
      measured_input_tokens: number;
      measured_output_tokens: number;
      conservative_reserved_input_tokens: number;
      conservative_reserved_output_tokens: number;
      total_input_tokens: number;
      total_output_tokens: number;
      total_estimated_cost_usd: number;
    };
    customer_turns: {
      scope: string;
      completed_live_turns: number;
      cancelled_turns: number;
      fallback_turns: number;
      legacy_turn_rows_preserved: number;
      legacy_turn_input_tokens: number;
      legacy_turn_output_tokens: number;
    };
    reconciliation_policy: string;
  };
  configs: Array<{
    id: string;
    version_no: number;
    status: string;
    prompt_label: string;
    system_prompt_notes: string;
    force_fallback_only: boolean;
    max_calls_cap: number;
    max_input_tokens_cap: number;
    max_output_tokens_cap: number;
    activated_at: string | null;
    created_at: string;
  }>;
  telemetry: Array<{
    id: string;
    event_kind: string;
    mode: string;
    provider_status: string;
    model_name: string;
    latency_ms: number;
    input_tokens?: number;
    output_tokens?: number;
    estimated_cost_microusd?: number;
    fallback_reason: string | null;
    occurred_at: string;
  }>;
}

function AiOpsWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "ai.manage");
  const [data, setData] = useState<AiOverviewPayload | null>(null);
  const [label, setLabel] = useState("V2-04 Grounded Safety Profile");
  const [notes, setNotes] = useState("Duy trì chế độ đối chiếu dữ liệu nội bộ nghiêm ngặt, không gọi AI bên ngoài.");
  const [forceFallback, setForceFallback] = useState(true);
  const [callsCap, setCallsCap] = useState(20);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await adminFetch<AiOverviewPayload>("ai/overview");
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tải dữ liệu vận hành AI.");
    }
  }, []);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void load();
    }, 0);
    return () => window.clearTimeout(t);
  }, [load]);

  const handleCreateConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await adminFetch("ai/configs", {
        method: "POST",
        body: {
          prompt_label: label.trim(),
          system_prompt_notes: notes.trim(),
          force_fallback_only: forceFallback,
          max_calls_cap: Number(callsCap),
          max_input_tokens_cap: 3000,
          max_output_tokens_cap: 800,
        },
      });
      setNotice("Đã tạo phiên bản cấu hình AI an toàn mới (Draft).");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo cấu hình AI.");
    } finally {
      setBusy(false);
    }
  };

  const handleActivate = async (id: string) => {
    setBusy(true);
    setError(null);
    try {
      await adminFetch(`ai/configs/${id}/activate`, {
        method: "POST",
        body: { reason: "Kích hoạt hồ sơ giới hạn AI từ Operations Studio" },
      });
      setNotice("Đã kích hoạt phiên bản cấu hình AI và cập nhật ngay runtime Concierge.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể kích hoạt cấu hình AI.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {error && (
        <div className="ops-banner" data-tone="danger" role="alert">
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="ops-banner" data-tone="success">
          <span>{notice}</span>
        </div>
      )}

      {data && (
        <>
          <div className="ops-banner" data-tone="info">
            <span>{data.policy.governance_note}</span>
          </div>

          {data.policy.operational_profile && (
            <div className="ops-card" style={{ marginBottom: 16 }} data-admin-operational-ai-card>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <div className="ops-kpi-label">Hồ sơ Gemini Vận hành (Operational Profile · V2.1-05)</div>
                  <div style={{ fontSize: 15, fontWeight: 600, marginTop: 4 }}>
                    Chế độ hoạt động:{" "}
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? "Gemini Free Operational Mode (Free Tier · Không ngân sách trả phí)"
                      : data.policy.operational_profile.profile_mode === "operational"
                        ? "Vận hành trả phí (PostgreSQL Budget Ledger)"
                        : data.policy.operational_profile.profile_mode === "disabled"
                          ? "Đã tắt (Disabled · Deterministic Fallback)"
                          : "Kiểm thử giới hạn (Bounded Verification Profile)"}
                  </div>
                </div>
                <StatusBadge
                  status={data.policy.operational_profile.active_authorized ? "published" : "draft"}
                />
              </div>
              <div className="ops-grid-4" style={{ marginTop: 12 }}>
                <div>
                  <div className="ops-kpi-label">Ngân sách ngày ({data.policy.operational_profile.operational.usage_day_vn})</div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? "$0.00 (Free Tier)"
                      : `$${data.policy.operational_profile.operational.daily_spend_usd.toFixed(4)} / $${data.policy.operational_profile.operational.daily_budget_usd.toFixed(2)}`}
                  </div>
                </div>
                <div>
                  <div className="ops-kpi-label">Ngân sách tháng ({data.policy.operational_profile.operational.usage_month_vn})</div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? "$0.00 (Free Tier)"
                      : `$${data.policy.operational_profile.operational.monthly_spend_usd.toFixed(4)} / $${data.policy.operational_profile.operational.monthly_budget_usd.toFixed(2)}`}
                  </div>
                </div>
                <div>
                  <div className="ops-kpi-label">Lượt gọi trong ngày</div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    {data.policy.operational_profile.operational.daily_requests_used}
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? " (Hạn mức Gemini Free)"
                      : ` / ${data.policy.operational_profile.operational.max_requests_per_day}`}
                  </div>
                </div>
                <div>
                  <div className="ops-kpi-label">Trạng thái cấp phép vận hành</div>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>
                    {data.policy.operational_profile.operational.reason}
                  </div>
                </div>
              </div>
            </div>
          )}

          <div className="ops-grid-4">
            <div className="ops-card">
              <div className="ops-kpi-label">Trạng thái AI ngoài</div>
              <div className="ops-kpi-value" style={{ fontSize: 20 }}>
                {data.policy.external_ai_spend_authorized
                  ? "Đã cấp phép live"
                  : data.policy.deployment_gemini_enabled
                    ? "Chờ xác thực / Ngắt"
                    : "Đã khoá (0 spend)"}
              </div>
              <div className="ops-kpi-meta">Model: {data.policy.runtime_model}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Kill-Switch vận hành</div>
              <div className="ops-kpi-value" style={{ fontSize: 20 }}>
                {data.policy.kill_switch_active ? "ĐANG BẬT" : "Tắt"}
              </div>
              <div className="ops-kpi-meta">Giới hạn tối đa: {data.policy.effective_max_calls_cap} lượt</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Sổ cái ngân sách (Authoritative Ledger)</div>
              <div className="ops-kpi-value">
                {data.policy.historical_ledger.calls_used}
                {data.policy.historical_ledger.max_calls !== null
                  ? ` / ${data.policy.historical_ledger.max_calls}`
                  : ""}
              </div>
              <div className="ops-kpi-meta">
                Token sổ cái: {data.policy.historical_ledger.cumulative_input_tokens.toLocaleString("en-US")} in ·{" "}
                {data.policy.historical_ledger.cumulative_output_tokens.toLocaleString("en-US")} out · $
                {data.policy.historical_ledger.estimated_cost_usd.toFixed(4)}
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Telemetry vận hành (Tách phạm vi)</div>
              <div className="ops-kpi-value">
                {data.telemetry_aggregates
                  ? `${data.telemetry_aggregates.provider_invocations.total_count} gọi / ${data.telemetry_aggregates.customer_turns.completed_live_turns + data.telemetry_aggregates.customer_turns.fallback_turns + data.telemetry_aggregates.customer_turns.cancelled_turns} lượt`
                  : data.telemetry.length}
              </div>
              <div className="ops-kpi-meta">
                Tách riêng Provider Invocations (đo thực tế vs giữ chỗ) &amp; Customer Turns · PII-free
              </div>
            </div>
          </div>

          {canManage && (
            <form onSubmit={handleCreateConfig} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <h2 className="ops-card-title">Tạo phiên bản kiểm soát an toàn AI (chỉ siết giới hạn, không mở chi tiêu)</h2>
              <div className="ops-grid-3">
                <div className="ops-field">
                  <label className="ops-label" htmlFor="ai-label">Nhãn phiên bản</label>
                  <input id="ai-label" className="ops-input" required value={label} onChange={(e) => setLabel(e.target.value)} />
                </div>
                <div className="ops-field">
                  <label className="ops-label" htmlFor="ai-cap">Trần số lượt gọi (1–40)</label>
                  <input id="ai-cap" type="number" min={1} max={40} className="ops-input" value={callsCap} onChange={(e) => setCallsCap(Number(e.target.value))} />
                </div>
                <div className="ops-field" style={{ justifyContent: "center" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13.5, marginTop: 18 }}>
                    <input type="checkbox" checked={forceFallback} onChange={(e) => setForceFallback(e.target.checked)} />
                    <span>Ép chế độ an toàn cục bộ (Force Fallback Only)</span>
                  </label>
                </div>
              </div>
              <div className="ops-field">
                <label className="ops-label" htmlFor="ai-notes">Ghi chú kiểm soát hệ thống</label>
                <textarea id="ai-notes" className="ops-textarea" rows={2} required value={notes} onChange={(e) => setNotes(e.target.value)} />
              </div>
              <div>
                <button type="submit" disabled={busy} className="ops-btn ops-btn-primary">
                  {busy ? "Đang tạo…" : "Lưu phiên bản cấu hình AI"}
                </button>
              </div>
            </form>
          )}

          <div className="ops-card">
            <h2 className="ops-card-title" style={{ marginBottom: 12 }}>Phiên bản cấu hình AI ({data.configs.length})</h2>
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Phiên bản</th>
                    <th>Nhãn &amp; Ghi chú</th>
                    <th>Chế độ an toàn</th>
                    <th>Trần lượt</th>
                    <th>Trạng thái</th>
                    <th>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {data.configs.length === 0 ? (
                    <tr>
                      <td colSpan={6}>Chưa có phiên bản cấu hình AI tuỳ biến.</td>
                    </tr>
                  ) : (
                    data.configs.map((c) => (
                      <tr key={c.id}>
                        <td style={{ fontWeight: 700 }}>v{c.version_no}</td>
                        <td>
                          <div style={{ fontWeight: 600 }}>{c.prompt_label}</div>
                          <div className="ops-kpi-meta">{c.system_prompt_notes}</div>
                        </td>
                        <td>
                          <StatusBadge
                            status={c.force_fallback_only ? "warn" : "info"}
                            label={c.force_fallback_only ? "Force Fallback" : "Theo cấp phép triển khai"}
                          />
                        </td>
                        <td>{c.max_calls_cap}</td>
                        <td>
                          <StatusBadge status={c.status} />
                        </td>
                        <td>
                          {canManage && c.status !== "active" && (
                            <button type="button" disabled={busy} className="ops-btn ops-btn-primary ops-btn-sm" onClick={() => void handleActivate(c.id)}>
                              Kích hoạt
                            </button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="ops-card">
            <h2 className="ops-card-title" style={{ marginBottom: 12 }}>Nhật ký vận hành AI (Không chứa nội dung trò chuyện)</h2>
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Sự kiện</th>
                    <th>Chế độ</th>
                    <th>Model &amp; Trạng thái</th>
                    <th>Tokens (in / out)</th>
                    <th>Chi phí (USD)</th>
                    <th>Độ trễ</th>
                    <th>Thời điểm</th>
                  </tr>
                </thead>
                <tbody>
                  {data.telemetry.length === 0 ? (
                    <tr>
                      <td colSpan={7}>Chưa có lượt Concierge mới ghi nhận.</td>
                    </tr>
                  ) : (
                    data.telemetry.map((t) => (
                      <tr key={t.id}>
                        <td className="ops-mono">{t.event_kind}</td>
                        <td>
                          <StatusBadge status={t.mode === "live-ai" ? "active" : "info"} label={t.mode} />
                        </td>
                        <td className="ops-mono">
                          <div>{t.model_name}</div>
                          <div className="ops-kpi-meta">{t.provider_status}</div>
                        </td>
                        <td className="ops-mono">
                          {(t.input_tokens ?? 0).toLocaleString("en-US")} / {(t.output_tokens ?? 0).toLocaleString("en-US")}
                        </td>
                        <td className="ops-mono">
                          ${((t.estimated_cost_microusd ?? 0) / 1_000_000).toFixed(5)}
                        </td>
                        <td>{t.latency_ms} ms</td>
                        <td>{formatAdminDate(t.occurred_at)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </>
  );
}

export default function AdminAiPage() {
  return (
    <AdminShell
      title="Vận hành AI & Giới hạn an toàn"
      subtitle="Giám sát telemetry không chứa PII, sổ cái lịch sử bất biến và công tắc ngắt khẩn cấp ép chế độ cục bộ."
      requiredPermissions={["ai.read"]}
    >
      <AiOpsWorkspace />
    </AdminShell>
  );
}
