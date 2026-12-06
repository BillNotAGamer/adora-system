"use client";

import { Lock, ShieldCheck } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";

function safeNext(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return "/";
  if (raw.startsWith("/demo-access") || raw.startsWith("/api/")) return "/";
  return raw;
}

function DemoAccessForm() {
  const router = useRouter();
  const params = useSearchParams();
  const nextPath = safeNext(params.get("next"));

  const [passcode, setPasscode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const resp = await fetch("/api/demo-access", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passcode }),
      });
      if (!resp.ok) {
        const data = (await resp.json().catch(() => ({}))) as { message?: string };
        setError(data.message ?? "Mã truy cập không hợp lệ.");
        return;
      }
      router.replace(nextPath);
      router.refresh();
    } catch {
      setError("Không thể kết nối máy chủ xác thực cổng trình diễn.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#0f1c18] px-4 py-12 text-[#f6f1e7]">
      <section className="w-full max-w-md border border-[#d4b678]/25 bg-[#152520] p-8 shadow-2xl">
        <div className="flex items-center gap-2 text-xs font-semibold tracking-[0.18em] uppercase text-[#d4b678]">
          <ShieldCheck className="size-4" aria-hidden="true" />
          ADORA · Academic Demonstration Gate
        </div>
        <h1 className="mt-3 font-serif text-3xl leading-tight text-[#fbf8f2]">
          Cổng truy cập trình diễn giảng viên
        </h1>
        <p className="mt-2.5 text-sm leading-6 text-[#cfc6b6]">
          Môi trường trình diễn tạm thời được bảo vệ bằng mã truy cập phiên 6 giờ và dữ liệu mô
          phỏng (DEMO — NOT VALID FOR TRAVEL). Vui lòng nhập mã do nhóm thực hiện cung cấp.
        </p>

        <form onSubmit={onSubmit} className="mt-6 grid gap-4">
          <label className="grid gap-1.5 text-xs font-medium tracking-wide text-[#dfd6c6]">
            Mã truy cập trình diễn (Demo Access Passcode)
            <div className="relative">
              <Lock
                className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-[#b7aa94]"
                aria-hidden="true"
              />
              <input
                type="password"
                required
                autoFocus
                autoComplete="current-password"
                value={passcode}
                onChange={(e) => setPasscode(e.target.value)}
                placeholder="Nhập mã truy cập..."
                className="w-full border border-white/15 bg-[#0d1714] py-2.5 pr-3 pl-9 text-sm text-white placeholder:text-[#7c766b] focus:border-[#d4b678] focus:outline-none"
              />
            </div>
          </label>

          {error ? (
            <p
              role="alert"
              className="border border-red-400/35 bg-red-950/50 px-3 py-2 text-xs text-red-200"
            >
              {error}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={submitting || !passcode.trim()}
            className="mt-1 inline-flex min-h-11 items-center justify-center bg-[#c9a55a] px-4 py-2.5 text-sm font-semibold text-[#111e1a] transition-colors hover:bg-[#d8b873] disabled:opacity-50"
          >
            {submitting ? "Đang xác thực..." : "Mở môi trường trình diễn ADORA"}
          </button>
        </form>
      </section>
    </main>
  );
}

export default function DemoAccessPage() {
  return (
    <Suspense
      fallback={
        <main className="flex min-h-screen items-center justify-center bg-[#0f1c18] text-sm text-[#cfc6b6]">
          Đang tải cổng truy cập trình diễn...
        </main>
      }
    >
      <DemoAccessForm />
    </Suspense>
  );
}
