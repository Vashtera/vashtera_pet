import type { paths } from "../api/schema";
import { PREMISE_TYPES } from "../api/types";

/** Search filters exactly as the API names them; every value is kept as text. */
export const FILTER_KEYS = [
  "city",
  "district",
  "premise_type",
  "price_min",
  "price_max",
  "rooms_min",
  "area_min",
  "date_from",
  "date_to",
  "sort",
  "order",
] as const;

export type FilterKey = (typeof FILTER_KEYS)[number];
export type Filters = Partial<Record<FilterKey, string>>;

export const PAGE_SIZE = 12;

const SORTS = ["price", "created_at"] as const;

/** Old links and saved searches may hold a sort that no longer exists. Those show the newest first. */
function withKnownSort(filters: Filters): Filters {
  if (!filters.sort || SORTS.some((sort) => sort === filters.sort)) return filters;
  return { ...filters, sort: "created_at", order: "desc" };
}

/** Keep only known, non-empty filters from a URL query string. */
export function filtersFromParams(params: URLSearchParams): Filters {
  const filters: Filters = {};
  for (const key of FILTER_KEYS) {
    const value = params.get(key)?.trim();
    if (value) filters[key] = value;
  }
  return withKnownSort(filters);
}

/** Same, for an entry of the search history (a JSON object of unknown shape). */
export function filtersFromHistory(entry: Record<string, unknown>): Filters {
  const filters: Filters = {};
  for (const key of FILTER_KEYS) {
    const value = entry[key];
    if (typeof value === "string" || typeof value === "number") filters[key] = String(value);
  }
  return withKnownSort(filters);
}

type SearchQuery = NonNullable<paths["/api/premises"]["get"]["parameters"]["query"]>;

/** Build the typed query for GET /api/premises. Prices stay text; unknown enum values are dropped. */
export function toSearchQuery(filters: Filters, limit: number, offset: number): SearchQuery {
  const type = PREMISE_TYPES.find((t) => t === filters.premise_type);
  const sort = SORTS.find((v) => v === filters.sort);
  const order = (["asc", "desc"] as const).find((v) => v === filters.order);
  const rooms = Number(filters.rooms_min);
  return {
    city: filters.city,
    district: filters.district,
    premise_type: type,
    price_min: filters.price_min,
    price_max: filters.price_max,
    rooms_min: filters.rooms_min && Number.isInteger(rooms) ? rooms : undefined,
    area_min: filters.area_min,
    date_from: filters.date_from,
    date_to: filters.date_to,
    sort,
    order,
    limit,
    offset,
  };
}
