import type { Experience, ExperienceCategory } from "./types.ts";

export const EXPERIENCE_CATEGORY_LABELS: Record<ExperienceCategory, string> = {
  nature: "Thiên nhiên",
  "food-coffee": "Ẩm thực & cà phê",
  culture: "Văn hóa",
  relaxation: "Thư giãn",
  activity: "Hoạt động nhẹ",
};

/**
 * Curated experience ideas for Đà Lạt. These are editorial descriptions, not commercial offers:
 * they carry no price, opening hours, duration, distance, or availability.
 */
export const EXPERIENCES: readonly Experience[] = [
  {
    slug: "rung-thong-binh-minh",
    name: "Đi bộ rừng thông lúc bình minh",
    destinationSlug: "da-lat",
    category: "nature",
    tagline: "Lối mòn yên tĩnh khi sương chưa tan.",
    summary: "Buổi sáng giữa hàng thông, hợp để mở đầu ngày bằng một quãng đi bộ.",
    description: [
      "Sáng sớm trong rừng thông Đà Lạt, nắng còn thấp, không khí mát và rất yên tĩnh.",
      "Gợi ý tham khảo, chưa gắn với địa điểm, đơn vị tổ chức hay lịch hoạt động cụ thể.",
    ],
    image: {
      src: "/images/home/dalat-pine-trail.webp",
      alt: "Lối mòn xuyên rừng thông nhìn về mặt hồ phủ sương",
      position: "center",
    },
    bestMoment: "Buổi sáng sớm",
    pace: "nhẹ",
    suitableFor: ["Người thích thong thả", "Nhiếp ảnh", "Cặp đôi"],
    tips: ["Mang thêm một lớp áo mỏng cho buổi sáng mát.", "Chọn giày bám tốt nếu đường còn ẩm."],
    provenance: "editorial",
  },
  {
    slug: "ca-phe-nho-giot-cao-nguyen",
    name: "Cà phê phin trên cao nguyên",
    destinationSlug: "da-lat",
    category: "food-coffee",
    tagline: "Chờ từng giọt cà phê, không cần vội.",
    summary: "Ngồi hiên gỗ uống cà phê phin, nhìn ra rừng thông.",
    description: [
      "Cà phê phin cần vài phút để nhỏ giọt. Đó là lúc hợp để ngồi lại, trò chuyện hoặc ngắm cảnh.",
      "Gợi ý tham khảo, không đại diện cho quán hay đối tác cụ thể.",
    ],
    image: {
      src: "/images/home/highland-coffee-ritual.webp",
      alt: "Pha cà phê thủ công bên rừng thông cao nguyên",
      position: "center",
    },
    bestMoment: "Sáng hoặc đầu giờ chiều",
    pace: "nhẹ",
    suitableFor: ["Người yêu cà phê", "Đi một mình", "Nghỉ giữa hành trình"],
    tips: ["Dành thời gian ngồi lại thay vì ghé nhanh.", "Hỏi cách pha nếu bạn muốn hiểu thêm về hạt cà phê."],
    provenance: "editorial",
  },
  {
    slug: "vuon-hoa-nha-kinh",
    name: "Buổi sáng ở nhà kính hoa",
    destinationSlug: "da-lat",
    category: "culture",
    tagline: "Nhìn gần nghề trồng hoa của vùng cao nguyên.",
    summary: "Xem những luống hoa dưới mái kính và công việc của người trồng hoa.",
    description: [
      "Trồng hoa là nghề quen thuộc ở Đà Lạt. Ghé nhà kính buổi sáng để thấy công việc phía sau những bó hoa.",
      "Gợi ý tham khảo. Hãy hỏi trước từng nhà vườn về giờ mở cửa và điều kiện tham quan.",
    ],
    image: {
      src: "/images/discover/dalat-flower-greenhouse.webp",
      alt: "Những luống hoa dưới mái nhà kính, lối đi hẹp hướng về đồi thông",
      position: "center",
    },
    bestMoment: "Buổi sáng",
    pace: "nhẹ",
    suitableFor: ["Gia đình", "Người quan tâm văn hóa địa phương"],
    tips: ["Giữ khoảng cách với cây trồng và xin phép trước khi chụp ảnh.", "Mang nước và mũ nhẹ nếu trời nắng."],
    provenance: "editorial",
  },
  {
    slug: "hoang-hon-ben-ho",
    name: "Hoàng hôn bên hồ",
    destinationSlug: "da-lat",
    category: "relaxation",
    tagline: "Mặt nước lặng và bầu trời đổi màu.",
    summary: "Nghỉ chân bên hồ trước khi thành phố lên đèn.",
    description: [
      "Cuối chiều, mặt hồ in bóng thông và trời chuyển từ màu đào sang xanh lam.",
      "Gợi ý tham khảo, không gắn với địa điểm hay dịch vụ cụ thể.",
    ],
    image: {
      src: "/images/discover/dalat-lake-dusk.webp",
      alt: "Mặt hồ lặng phản chiếu bóng thông lúc hoàng hôn, cầu gỗ trống ở tiền cảnh",
      position: "center",
    },
    bestMoment: "Cuối chiều",
    pace: "nhẹ",
    suitableFor: ["Cặp đôi", "Người cần nghỉ ngơi", "Nhiếp ảnh"],
    tips: ["Mang thêm áo ấm vì trời nhanh se lạnh.", "Đến sớm một chút để không phải vội."],
    provenance: "editorial",
  },
  {
    slug: "bua-toi-pho-dem",
    name: "Bữa tối ở phố đêm",
    destinationSlug: "da-lat",
    category: "food-coffee",
    tagline: "Than hồng, hơi nóng và những món ăn nhỏ trong tiết trời se lạnh.",
    summary: "Bữa tối giản dị với món nướng nóng giữa tiết trời se lạnh.",
    description: [
      "Trời se lạnh rất hợp để gọi vài món nóng nhỏ và ăn chung với nhau.",
      "Gợi ý tham khảo, chưa giới thiệu quầy hàng, nhà hàng hay giá cụ thể.",
    ],
    image: {
      src: "/images/discover/dalat-night-food.webp",
      alt: "Bếp than nhỏ với món nướng, bát gốm và hơi nóng giữa buổi tối cao nguyên",
      position: "center",
    },
    bestMoment: "Buổi tối",
    pace: "vừa",
    suitableFor: ["Nhóm bạn", "Người thích ẩm thực địa phương"],
    tips: ["Ưu tiên những món nóng và dùng chậm.", "Hỏi thành phần nếu bạn có nhu cầu ăn uống riêng."],
    provenance: "editorial",
  },
  {
    slug: "ngam-doi-trong-suong",
    name: "Lên điểm cao ngắm đồi trong sương",
    destinationSlug: "da-lat",
    category: "activity",
    tagline: "Đi bộ một quãng ngắn để ngắm đồi trong sương.",
    summary: "Vận động nhẹ lên điểm cao và ngắm toàn cảnh đồi thông.",
    description: [
      "Hợp với người muốn vận động nhẹ. Từ trên cao, những lớp đồi nối nhau trong sương.",
      "Gợi ý tham khảo. Hãy kiểm tra độ khó, thời lượng và điều kiện an toàn tại chỗ.",
    ],
    image: {
      src: "/images/home/adora-highlands-hero.webp",
      alt: "Những lớp đồi thông cao nguyên ẩn hiện trong sương sớm",
      position: "28% center",
    },
    bestMoment: "Buổi sáng, khi sương còn thấp",
    pace: "vừa",
    suitableFor: ["Người thích vận động nhẹ", "Nhiếp ảnh", "Nhóm bạn"],
    tips: ["Đi giày bám tốt vì đường dốc có thể trơn.", "Chuẩn bị áo mưa mỏng cho thời tiết thay đổi."],
    provenance: "editorial",
  },
];

export function getExperienceBySlug(slug: string): Experience | undefined {
  return EXPERIENCES.find((experience) => experience.slug === slug);
}

export function getExperiencesForDestination(destinationSlug: string): Experience[] {
  return EXPERIENCES.filter((experience) => experience.destinationSlug === destinationSlug);
}

/** Related experiences: same category first, then the rest of the destination, never the item itself. */
export function getRelatedExperiences(slug: string, limit = 3): Experience[] {
  const current = getExperienceBySlug(slug);
  if (!current) return [];
  const siblings = EXPERIENCES.filter(
    (experience) => experience.destinationSlug === current.destinationSlug && experience.slug !== slug,
  );
  const sameCategory = siblings.filter((experience) => experience.category === current.category);
  const others = siblings.filter((experience) => experience.category !== current.category);
  return [...sameCategory, ...others].slice(0, limit);
}
