import { describe, expect, it } from "vitest";

import { filtersFromHistory, filtersFromParams, toSearchQuery } from "./search";

describe("search filters", () => {
  it("keeps only known non-empty params", () => {
    const params = new URLSearchParams("city=Aktobe&district=&evil=1&price_min=100");
    expect(filtersFromParams(params)).toEqual({ city: "Aktobe", price_min: "100" });
  });

  it("reads numbers and strings from a history entry", () => {
    expect(filtersFromHistory({ city: "aktobe", rooms_min: 2, junk: {} })).toEqual({
      city: "aktobe",
      rooms_min: "2",
    });
  });
});

describe("a sort that no longer exists", () => {
  const newest = { sort: "created_at", order: "desc" };

  it("falls back to newest in a saved search and keeps the other filters", () => {
    const saved = { city: "aktobe", sort: "views", order: "asc" };
    expect(filtersFromHistory(saved)).toEqual({ city: "aktobe", ...newest });
  });

  it("falls back to newest in an old link", () => {
    const filters = filtersFromParams(new URLSearchParams("sort=views&order=desc"));
    expect(filters).toEqual(newest);
    expect(toSearchQuery(filters, 12, 0)).toMatchObject(newest);
  });

  it("keeps a sort that exists", () => {
    const filters = { sort: "price", order: "asc" };
    expect(filtersFromParams(new URLSearchParams(filters))).toEqual(filters);
  });
});
