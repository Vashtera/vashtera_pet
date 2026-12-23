import type { ShortPremise } from "../api/types";
import { en } from "../i18n/en";
import type { Filters } from "./search";

/** "15000.50" -> "15 000.50". Works on the text, so money is never turned into a float. */
export function formatMoney(value: string): string {
  const [whole = "", cents] = value.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+$)/g, "\u00a0");
  return cents === undefined ? grouped : `${grouped}.${cents}`;
}

/** Same, for cards and chips: whole amounts lose the ".00". */
export function formatPrice(value: string): string {
  return formatMoney(value.replace(/\.0+$/, ""));
}

function dateParts(iso: string, options: Intl.DateTimeFormatOptions): string {
  const date = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-GB", { ...options, timeZone: "UTC" });
}

/** "12 Jan 2027" */
export function formatDate(iso: string): string {
  return dateParts(iso, { day: "numeric", month: "short", year: "numeric" });
}

/** "12 Jan" */
export function formatShortDate(iso: string): string {
  return dateParts(iso, { day: "numeric", month: "short" });
}

/** "12–15 Jan", or "30 Jan–2 Feb" across months. */
function shortRange(from: string, to: string): string {
  const end = formatShortDate(to);
  const sameMonth = from.slice(0, 7) === to.slice(0, 7);
  return `${sameMonth ? dateParts(from, { day: "numeric" }) : formatShortDate(from)}–${end}`;
}

/** A title built from the data: premises have no title of their own. */
export function premiseTitle(premise: Pick<ShortPremise, "premise_type" | "feature">): string {
  const { rooms, area } = premise.feature;
  const titles = en.premise.titles;
  switch (premise.premise_type) {
    case "apartments":
    case "house":
    case "country_house":
      return rooms > 0
        ? titles[premise.premise_type](rooms)
        : en.premiseTypes[premise.premise_type];
    case "commercial":
    case "warehouse":
      return titles[premise.premise_type](area);
    default:
      return premise.premise_type;
  }
}

/**
 * The filters of a saved search in words, main ones first. Empty values and the
 * default sort are left out.
 */
export function describeSearch(filters: Filters): string[] {
  const t = en.search;
  const { city, district, premise_type, price_min, price_max, rooms_min, area_min } = filters;
  const { date_from, date_to, sort, order } = filters;
  const parts: string[] = [];

  if (city) parts.push(city);

  if (date_from && date_to) parts.push(shortRange(date_from, date_to));
  else if (date_from) parts.push(t.fromDate(formatShortDate(date_from)));
  else if (date_to) parts.push(t.untilDate(formatShortDate(date_to)));

  const min = price_min && Number(price_min) !== 0 ? formatPrice(price_min) : "";
  const max = price_max ? formatPrice(price_max) : "";
  if (min && max) parts.push(`${min}–${max}`);
  else if (max) parts.push(t.upTo(max));
  else if (min) parts.push(t.from(min));

  if (district) parts.push(district);
  if (premise_type) {
    parts.push(en.premiseTypes[premise_type as keyof typeof en.premiseTypes] ?? premise_type);
  }
  if (rooms_min && Number(rooms_min) !== 0) parts.push(t.rooms(rooms_min));
  if (area_min && Number(area_min) !== 0) parts.push(t.area(area_min));
  if (sort === "price") {
    parts.push(order === "asc" ? t.sortPriceAsc : t.sortPriceDesc);
  }
  return parts;
}
