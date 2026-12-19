import type { Quote } from "@/lib/commerce-contract";
import { formatVnd } from "@/lib/concierge-v2";

/**
 * A code drawn from server data that no bank accepts: placeholder beneficiary, invalid checksum.
 * The overlay and the text say so; nothing here can start a payment.
 */
export function VietqrPreview({ preview }: { preview: NonNullable<Quote["vietqr_preview"]> }) {
  const edge = preview.size + 8;
  return (
    <figure className="mt-5 grid gap-5 sm:grid-cols-[14rem_minmax(0,1fr)]" data-vietqr-preview>
      <div className="relative size-56 max-w-full overflow-hidden rounded-lg bg-white">
        <svg viewBox={`-4 -4 ${edge} ${edge}`} className="size-full opacity-35" shapeRendering="crispEdges" role="img" aria-label="Bản xem trước mã VietQR, không thanh toán được">
          <path d={preview.path} fill="#182d26" />
        </svg>
        <span aria-hidden="true" className="absolute inset-x-0 top-1/2 -translate-y-1/2 -rotate-12 bg-[#8c2f28] py-2 text-center text-xs font-bold uppercase leading-5 tracking-[0.08em] text-white">
          Bản xem trước<br />Không thanh toán được
        </span>
      </div>
      <figcaption className="min-w-0 text-sm leading-6">
        <strong className="block text-base">Bản xem trước, không thanh toán được, không phát sinh dịch vụ.</strong>
        <span className="mt-2 block">Mã này cho thấy bước thanh toán {formatVnd(preview.amount_vnd)} sẽ trông thế nào. Mã không chứa tài khoản nhận tiền, nên ứng dụng ngân hàng sẽ từ chối.</span>
        <span className="mt-2 block">ADORA chưa tạo đơn hàng nào cho bạn.</span>
      </figcaption>
    </figure>
  );
}
