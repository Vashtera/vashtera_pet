import { describe, expect, it } from "vitest";

import { formatClock, nightsBetween, remainingSeconds, toIsoDate } from "./dates";

describe("dates", () => {
  it("formats local dates with zero padding", () => {
    expect(toIsoDate(new Date(2026, 0, 5))).toBe("2026-01-05");
  });

  it("counts nights and rejects reversed ranges", () => {
    expect(nightsBetween("2026-03-01", "2026-03-04")).toBe(3);
    expect(nightsBetween("2026-03-04", "2026-03-01")).toBe(0);
    expect(nightsBetween("", "2026-03-01")).toBe(0);
  });

  it("counts down from the moment the server answered", () => {
    expect(remainingSeconds(900, 1_000, 1_000)).toBe(900);
    expect(remainingSeconds(900, 1_000, 11_000)).toBe(890);
    expect(remainingSeconds(10, 0, 60_000)).toBe(0);
  });

  it("formats the clock", () => {
    expect(formatClock(905)).toBe("15:05");
    expect(formatClock(0)).toBe("00:00");
  });
});
