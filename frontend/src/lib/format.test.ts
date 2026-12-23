import { describe, expect, it } from "vitest";

import { describeSearch, formatMoney, formatPrice } from "./format";

const plain = (text: string) => text.replaceAll("\u00a0", " ");

describe("money", () => {
  it("groups digits without losing cents", () => {
    expect(plain(formatMoney("1234567.50"))).toBe("1 234 567.50");
    expect(plain(formatPrice("15000.00"))).toBe("15 000");
  });
});

describe("describeSearch", () => {
  it("puts city, dates and price first and skips the default sort", () => {
    const parts = describeSearch({
      city: "Aktobe",
      date_from: "2027-01-12",
      date_to: "2027-01-15",
      price_max: "15000",
      rooms_min: "2",
      sort: "created_at",
      order: "desc",
    });
    expect(parts.map(plain)).toEqual(["Aktobe", "12–15 Jan", "up to 15 000", "2+ rooms"]);
  });

  it("is empty for an empty search", () => {
    expect(describeSearch({ sort: "created_at", order: "desc", price_min: "0" })).toEqual([]);
  });
});
