"use client";

import { ArrowLeft } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import type { ReactNode } from "react";

import "@/components/account/v2-account.css";

interface AuthStageProps {
  eyebrow: string;
  headline: string;
  subtitle: string;
  imageSrc: string;
  imageCaption: string;
  children: ReactNode;
}

export function AuthStage({
  eyebrow,
  headline,
  subtitle,
  imageSrc,
  imageCaption,
  children,
}: Readonly<AuthStageProps>) {
  return (
    <div className="v2a-auth-root" data-v2a-auth-stage>
      <aside className="v2a-auth-visual" aria-label="Giới thiệu tài khoản ADORA">
        <Image
          src={imageSrc}
          alt={imageCaption}
          fill
          priority
          sizes="(max-width: 1023px) 100vw, 52vw"
          style={{ objectFit: "cover" }}
        />
        <div className="v2a-auth-visual-scrim" aria-hidden="true" />

        <div className="v2a-auth-visual-inner flex items-center justify-between gap-4">
          <Link href="/" className="v2a-auth-brand" aria-label="ADORA — về trang chủ">
            ADORA
          </Link>
          <Link
            href="/"
            className="inline-flex min-h-10 items-center gap-1.5 border border-white/25 bg-black/25 px-3.5 text-xs font-semibold tracking-[0.06em] text-[#f4efe6] transition-colors hover:bg-white hover:text-[#0d1411]"
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            Trang chủ
          </Link>
        </div>

        <div className="v2a-auth-visual-inner mt-8 max-w-lg lg:mt-0">
          <p className="v2a-eyebrow">{eyebrow}</p>
          <h1 className="v2a-serif mt-2.5 text-[clamp(1.85rem,3.4vw,3.1rem)] leading-[1.06] text-[#f6f2ea]">
            {headline}
          </h1>
          <p className="mt-3 text-sm leading-6 text-[#e4ddd0]">{subtitle}</p>

          <div className="v2a-auth-pillars">
            <div className="v2a-auth-pillar">
              <span className="v2a-auth-pillar-dot" aria-hidden="true" />
              <span>
                Lưu lại cuộc trò chuyện với Trợ lý ADORA, bản nháp và lịch trình đã chọn.
              </span>
            </div>
            <div className="v2a-auth-pillar">
              <span className="v2a-auth-pillar-dot" aria-hidden="true" />
              <span>
                Xem đơn hàng, tải lại hồ sơ hành trình và biên nhận bất cứ lúc nào.
              </span>
            </div>
            <div className="v2a-auth-pillar">
              <span className="v2a-auth-pillar-dot" aria-hidden="true" />
              <span>
                Đăng nhập an toàn, dễ kiểm soát các thiết bị đang dùng.
              </span>
            </div>
          </div>

          <p className="mt-6 text-[0.72rem] tracking-[0.06em] text-white/65">{imageCaption}</p>
        </div>
      </aside>

      <main id="main-content" className="v2a-auth-panel">
        <div className="v2a-auth-card v2a-enter">{children}</div>
      </main>
    </div>
  );
}
