"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AdminShell, StatusBadge, useAdminContext } from "@/components/admin/admin-shell";
import { ADMIN_PAGE_TITLES, adminFetch, formatAdminDate, hasPermission } from "@/lib/admin-client";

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

const PROFILE_MODE_LABELS: Record<string, string> = {
  free_operational: "Gói miễn phí",
  operational: "Trả phí theo ngân sách",
  disabled: "Đã tắt · Chế độ dự phòng",
  bounded_verification: "Kiểm thử giới hạn",
};

const OPERATIONAL_REASON_LABELS: Record<string, string> = {
  free_operational_authorized: "Đã cấp phép",
  operational_authorized: "Đã cấp phép",
  admin_calls_cap_reached: "Đã chạm trần lượt",
  admin_runtime_kill_switch_active: "Đang tắt khẩn cấp",
  gemini_profile_disabled: "Hồ sơ AI đang tắt",
  gemini_runtime_disabled_or_missing_api_key: "Chưa cấu hình AI",
  gemini_runtime_disabled_or_unconfigured: "Chưa cấu hình AI",
  operational_profile_not_enabled: "Chưa bật vận hành",
  owner_daily_and_monthly_budgets_required: "Chưa đặt ngân sách",
  unverified_free_tier_model: "Mô hình chưa xác minh",
  unverified_model_pricing: "Mô hình chưa xác minh",
};

const EVENT_KIND_LABELS: Record<string, string> = {
  "turn:completed": "Trả lời xong",
  "turn:fallback": "Trả lời dự phòng",
  "turn:cancelled": "Đã dừng",
};

const INVOCATION_OUTCOME_LABELS: Record<string, string> = {
  completed: "Hoàn tất",
  continuation: "Xử lý tiếp",
  cancelled_unknown: "Đã dừng",
  failed_unknown: "Thất bại",
};

const RESPONSE_MODE_LABELS: Record<string, string> = {
  "live-ai": "AI trực tiếp",
  fallback: "Dự phòng",
};

const PROVIDER_STATUS_LABELS: Record<string, string> = {
  "validated-provider-inference": "Đã xác thực",
  "live-gemini-verified": "Đã xác thực",
  "provider-failed-deterministic-fallback": "AI lỗi, dùng dự phòng",
  "source-transmission-not-approved": "Nguồn chưa cho phép",
  "insufficient-approved-candidates": "Thiếu dữ liệu đã duyệt",
  "saved-generation-no-new-inference": "Dùng bản đã lưu",
  "checked-data-answer": "Trả lời từ dữ liệu đã kiểm tra",
  "security-guard-blocked": "Bị chặn bảo mật",
  "stream-cancelled-or-disconnected": "Đã ngắt kết nối",
  "admin-kill-switch-active": "Đang tắt khẩn cấp",
  "admin-calls-cap-reached": "Đã chạm trần lượt",
  "budget-exhausted": "Đã hết ngân sách",
  "consent-not-given": "Khách chưa đồng ý dùng AI",
  "free-tier-pii-blocked": "Bị chặn để bảo vệ riêng tư",
  "privacy-guard-blocked": "Bị chặn để bảo vệ riêng tư",
  "provider-authorization-required": "Chưa được cấp phép",
  "provider-disabled": "AI đang tắt",
  "provider-unconfigured": "Chưa cấu hình AI",
  "unverified-free-tier-model": "Mô hình chưa xác minh",
  "provider-timeout": "AI phản hồi quá lâu",
  "provider-model-unavailable": "Mô hình không khả dụng",
  "provider-invalid-output": "Kết quả AI không hợp lệ",
  "provider-rate-limited": "Chạm giới hạn tần suất",
  "provider-pricing-unavailable": "Thiếu bảng giá mô hình",
};

/** Invocation rows carry "live-gemini:<outcome>:<usage basis>"; other rows carry a plain code. */
function providerStatusLabel(status: string): string {
  if (status.startsWith("live-gemini:")) {
    return INVOCATION_OUTCOME_LABELS[status.split(":")[1] ?? ""] ?? "Khác";
  }
  return PROVIDER_STATUS_LABELS[status] ?? "Khác";
}

function eventKindLabel(kind: string): string {
  if (kind.startsWith("provider_invocation:")) return "Gọi mô hình";
  return EVENT_KIND_LABELS[kind] ?? "Sự kiện khác";
}

function AiOpsWorkspace() {
  const { staff } = useAdminContext();
  const canManage = hasPermission(staff, "ai.manage");
  const [data, setData] = useState<AiOverviewPayload | null>(null);
  const [label, setLabel] = useState("Cấu hình an toàn");
  const [notes, setNotes] = useState("Chỉ đối chiếu dữ liệu nội bộ, không gọi AI bên ngoài.");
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
      setNotice("Đã tạo phiên bản cấu hình AI an toàn mới ở dạng bản nháp.");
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
        body: { reason: "Kích hoạt hồ sơ giới hạn AI từ trang quản trị" },
      });
      setNotice("Đã kích hoạt phiên bản cấu hình AI cho Trợ lý ADORA.");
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
            <span>Trang này chỉ siết giới hạn hoặc tắt AI. Không thể bật hay tăng chi tiêu AI từ đây.</span>
          </div>

          {data.policy.operational_profile && (
            <div className="ops-card" style={{ marginBottom: 16 }} data-admin-operational-ai-card>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <div>
                  <div className="ops-kpi-label">Hồ sơ vận hành AI</div>
                  <div style={{ fontSize: 15, fontWeight: 600, marginTop: 4 }}>
                    Chế độ hoạt động:{" "}
                    {PROFILE_MODE_LABELS[data.policy.operational_profile.profile_mode] ?? "Chưa rõ"}
                  </div>
                </div>
                <StatusBadge
                  status={data.policy.operational_profile.active_authorized ? "published" : "draft"}
                  label={data.policy.operational_profile.active_authorized ? "Đang chạy" : "Đang tắt"}
                />
              </div>
              <div className="ops-grid-4" style={{ marginTop: 12 }}>
                <div>
                  <div className="ops-kpi-label">Ngân sách ngày ({data.policy.operational_profile.operational.usage_day_vn})</div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? "$0.00 (miễn phí)"
                      : `$${data.policy.operational_profile.operational.daily_spend_usd.toFixed(4)} / $${data.policy.operational_profile.operational.daily_budget_usd.toFixed(2)}`}
                  </div>
                </div>
                <div>
                  <div className="ops-kpi-label">Ngân sách tháng ({data.policy.operational_profile.operational.usage_month_vn})</div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? "$0.00 (miễn phí)"
                      : `$${data.policy.operational_profile.operational.monthly_spend_usd.toFixed(4)} / $${data.policy.operational_profile.operational.monthly_budget_usd.toFixed(2)}`}
                  </div>
                </div>
                <div>
                  <div className="ops-kpi-label">Lượt gọi trong ngày</div>
                  <div style={{ fontSize: 15, fontWeight: 600 }}>
                    {data.policy.operational_profile.operational.daily_requests_used}
                    {data.policy.operational_profile.profile_mode === "free_operational"
                      ? " (gói miễn phí)"
                      : ` / ${data.policy.operational_profile.operational.max_requests_per_day}`}
                  </div>
                </div>
                <div>
                  <div className="ops-kpi-label">Cấp phép vận hành</div>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>
                    {OPERATIONAL_REASON_LABELS[data.policy.operational_profile.operational.reason] ??
                      (data.policy.operational_profile.operational.authorized ? "Đã cấp phép" : "Chưa được cấp phép")}
                  </div>
                </div>
              </div>
            </div>
          )}

          <div className="ops-grid-4">
            <div className="ops-card">
              <div className="ops-kpi-label">AI bên ngoài</div>
              <div className="ops-kpi-value" style={{ fontSize: 20 }}>
                {data.policy.external_ai_spend_authorized
                  ? "Đã cấp phép"
                  : data.policy.deployment_gemini_enabled
                    ? "Chờ xác thực"
                    : "Đang tắt"}
              </div>
              <div className="ops-kpi-meta">Mô hình: {data.policy.runtime_model}</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Tắt khẩn cấp</div>
              <div className="ops-kpi-value" style={{ fontSize: 20 }}>
                {data.policy.kill_switch_active ? "Đang bật" : "Không"}
              </div>
              <div className="ops-kpi-meta">Trần: {data.policy.effective_max_calls_cap} lượt</div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Sổ cái ngân sách</div>
              <div className="ops-kpi-value">
                {data.policy.historical_ledger.calls_used}
                {data.policy.historical_ledger.max_calls !== null
                  ? ` / ${data.policy.historical_ledger.max_calls}`
                  : ""}
              </div>
              <div className="ops-kpi-meta">
                Token vào: {data.policy.historical_ledger.cumulative_input_tokens.toLocaleString("vi-VN")} · ra:{" "}
                {data.policy.historical_ledger.cumulative_output_tokens.toLocaleString("vi-VN")} · $
                {data.policy.historical_ledger.estimated_cost_usd.toFixed(4)}
              </div>
            </div>
            <div className="ops-card">
              <div className="ops-kpi-label">Lượt gọi / lượt hội thoại</div>
              <div className="ops-kpi-value">
                {data.telemetry_aggregates
                  ? `${data.telemetry_aggregates.provider_invocations.total_count} / ${data.telemetry_aggregates.customer_turns.completed_live_turns + data.telemetry_aggregates.customer_turns.fallback_turns + data.telemetry_aggregates.customer_turns.cancelled_turns}`
                  : data.telemetry.length}
              </div>
              <div className="ops-kpi-meta">
                Lượt gọi mô hình thực tế và lượt hội thoại của khách, không lưu nội dung
              </div>
            </div>
          </div>

          {canManage && (
            <form onSubmit={handleCreateConfig} className="ops-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <h2 className="ops-card-title">Tạo cấu hình an toàn AI (chỉ siết giới hạn)</h2>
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
                    <span>Chỉ dùng chế độ dự phòng</span>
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
                      <td colSpan={6}>Chưa có phiên bản cấu hình AI.</td>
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
                            label={c.force_fallback_only ? "Dự phòng" : "Theo cấp phép"}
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
            <h2 className="ops-card-title" style={{ marginBottom: 12 }}>Nhật ký AI (không chứa nội dung trò chuyện)</h2>
            <div className="ops-table-wrap">
              <table className="ops-table">
                <thead>
                  <tr>
                    <th>Sự kiện</th>
                    <th>Chế độ</th>
                    <th>Mô hình &amp; Kết quả</th>
                    <th>Token (vào / ra)</th>
                    <th>Chi phí (USD)</th>
                    <th>Độ trễ</th>
                    <th>Thời điểm</th>
                  </tr>
                </thead>
                <tbody>
                  {data.telemetry.length === 0 ? (
                    <tr>
                      <td colSpan={7}>Chưa ghi nhận lượt trò chuyện nào với Trợ lý ADORA.</td>
                    </tr>
                  ) : (
                    data.telemetry.map((t) => (
                      <tr key={t.id}>
                        <td title={t.event_kind}>{eventKindLabel(t.event_kind)}</td>
                        <td>
                          <StatusBadge
                            status={t.mode === "live-ai" ? "active" : "info"}
                            label={RESPONSE_MODE_LABELS[t.mode] ?? "Khác"}
                          />
                        </td>
                        <td>
                          <div className="ops-mono">
                            {/^gemini/i.test(t.model_name) ? t.model_name : "Không gọi mô hình"}
                          </div>
                          <div className="ops-kpi-meta" title={t.provider_status}>
                            {providerStatusLabel(t.provider_status)}
                          </div>
                        </td>
                        <td className="ops-mono">
                          {(t.input_tokens ?? 0).toLocaleString("vi-VN")} / {(t.output_tokens ?? 0).toLocaleString("vi-VN")}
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
      title={ADMIN_PAGE_TITLES["/admin/ai"]}
      subtitle="Theo dõi lượt gọi và ngân sách AI mà không lưu nội dung trò chuyện, kèm công tắc tắt AI khẩn cấp."
      requiredPermissions={["ai.read"]}
    >
      <AiOpsWorkspace />
    </AdminShell>
  );
}
