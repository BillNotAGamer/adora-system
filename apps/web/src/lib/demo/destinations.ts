import type { Destination } from "./types.ts";

const DA_LAT_DESCRIPTION = [
  "Đà Lạt là thành phố cao nguyên mát mẻ, có sương sớm, những con dốc thông và nhiều góc cà phê yên tĩnh.",
  "Nội dung do ADORA biên soạn để tham khảo, chưa gồm giá bán hay chỗ trống thực tế.",
  "Bạn có thể xem các trải nghiệm gợi ý hoặc một lịch trình mẫu ba ngày.",
];

/**
 * Curated destination records. Only Đà Lạt has full editorial content; the others are explicitly
 * inspiration placeholders with no detail page, no imagery, and no experiences.
 */
export const DESTINATIONS: readonly Destination[] = [
  {
    slug: "da-lat",
    name: "Đà Lạt",
    region: "cao-nguyen",
    regionLabel: "Cao nguyên",
    tagline: "Thành phố của sương sớm và rừng thông.",
    summary: "Rừng thông, cà phê cao nguyên và những buổi chiều bên hồ.",
    description: DA_LAT_DESCRIPTION,
    image: {
      src: "/images/home/dalat-pine-trail.webp",
      alt: "Lối mòn xuyên rừng thông nhìn về mặt hồ phủ sương",
      position: "center",
    },
    status: "available",
    highlights: [
      { title: "Rừng thông và lối mòn", note: "Sáng sớm sương mỏng, hợp để đi bộ thong thả." },
      { title: "Cà phê cao nguyên", note: "Một ly cà phê để mở đầu hoặc khép lại ngày." },
      { title: "Hồ và hoàng hôn", note: "Nghỉ chân yên tĩnh trước khi thành phố lên đèn." },
      { title: "Vườn hoa và nhà kính", note: "Nhìn gần hơn nghề trồng hoa của vùng cao nguyên." },
    ],
    bestFor: ["Thong thả", "Thiên nhiên", "Cà phê", "Cuối tuần ngắn"],
    experienceSlugs: [
      "rung-thong-binh-minh",
      "ca-phe-nho-giot-cao-nguyen",
      "vuon-hoa-nha-kinh",
      "hoang-hon-ben-ho",
      "bua-toi-pho-dem",
      "ngam-doi-trong-suong",
    ],
    tripSlug: "da-lat-3-ngay",
    provenance: "editorial",
  },
  {
    slug: "hoi-an",
    name: "Hội An",
    region: "ven-bien",
    regionLabel: "Ven biển",
    tagline: "Phố cổ bên sông và những buổi chiều yên ả.",
    summary: "Điểm đến ven biển miền Trung. Nội dung chi tiết sẽ được bổ sung sau.",
    description: [],
    image: null,
    status: "coming-soon",
    highlights: [],
    bestFor: ["Văn hóa", "Ẩm thực"],
    experienceSlugs: [],
    tripSlug: null,
    provenance: "editorial",
  },
  {
    slug: "sa-pa",
    name: "Sa Pa",
    region: "mien-nui-phia-bac",
    regionLabel: "Miền núi phía Bắc",
    tagline: "Ruộng bậc thang, mây thấp và những con đường đèo.",
    summary: "Điểm đến miền núi phía Bắc. Nội dung chi tiết sẽ được bổ sung sau.",
    description: [],
    image: null,
    status: "coming-soon",
    highlights: [],
    bestFor: ["Thiên nhiên", "Đi bộ đường dài"],
    experienceSlugs: [],
    tripSlug: null,
    provenance: "editorial",
  },
  {
    slug: "phu-quoc",
    name: "Phú Quốc",
    region: "ven-bien",
    regionLabel: "Ven biển",
    tagline: "Biển lặng, rừng nhiệt đới và chiều muộn bên bờ cát.",
    summary: "Đảo phía Nam. Nội dung chi tiết sẽ được bổ sung sau.",
    description: [],
    image: null,
    status: "coming-soon",
    highlights: [],
    bestFor: ["Thư giãn", "Biển"],
    experienceSlugs: [],
    tripSlug: null,
    provenance: "editorial",
  },
];

export const REGION_LABELS: Record<string, string> = {
  "cao-nguyen": "Cao nguyên",
  "ven-bien": "Ven biển",
  "mien-nui-phia-bac": "Miền núi phía Bắc",
};

export function getDestinationBySlug(slug: string): Destination | undefined {
  return DESTINATIONS.find((destination) => destination.slug === slug);
}

/** Destinations with a full detail page. Coming-soon records are intentionally excluded. */
export function getAvailableDestinations(): Destination[] {
  return DESTINATIONS.filter((destination) => destination.status === "available");
}
