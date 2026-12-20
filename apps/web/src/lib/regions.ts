import { AREA_NAMES, TRAVEL_REGIONS, type TravelRegion } from "./travel-regions.ts";

export type { TravelRegion } from "./travel-regions.ts";

const BY_KEY = new Map(TRAVEL_REGIONS.map((region) => [region.key, region]));

/** Regions with a day-by-day itinerary, in the order they are listed to customers. */
export const PLANNED_REGIONS: readonly TravelRegion[] = TRAVEL_REGIONS.filter((region) => region.maxDays > 0);

export const REGION_PARTS = [
  { key: "north", name: "Miền Bắc" },
  { key: "central", name: "Miền Trung" },
  { key: "highlands", name: "Tây Nguyên" },
  { key: "south", name: "Miền Nam" },
] as const;

export function regionOf(cluster: string | null | undefined): TravelRegion | null {
  return (cluster && BY_KEY.get(cluster)) || null;
}

export function plannedRegion(cluster: string | null | undefined): TravelRegion | null {
  const region = regionOf(cluster);
  return region && region.maxDays > 0 ? region : null;
}

/** Name of an area or a region; undefined for keys this version of the site does not know. */
export function placeLabel(key: string): string | undefined {
  return AREA_NAMES[key] ?? BY_KEY.get(key)?.name;
}
