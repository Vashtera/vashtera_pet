import { describe, expect, it } from "vitest";

import { filtersFromHistory, filtersFromParams } from "./search";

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
