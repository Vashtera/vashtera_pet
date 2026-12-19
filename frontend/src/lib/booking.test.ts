import { describe, expect, it } from "vitest";

import { bookingView, refundsInFull } from "./booking";

describe("bookingView", () => {
  it("holds while time is left and times out at zero", () => {
    expect(bookingView("pending", 5)).toBe("holding");
    expect(bookingView("pending", 0)).toBe("timed-out");
  });

  it("maps the other server statuses", () => {
    expect(bookingView("confirmed", 0)).toBe("confirmed");
    expect(bookingView("expired", 100)).toBe("expired");
    expect(bookingView("cancelled", 100)).toBe("cancelled");
    expect(bookingView("completed", 0)).toBe("completed");
  });
});

describe("refundsInFull", () => {
  it("refunds only before the check-in date", () => {
    expect(refundsInFull("2026-06-10", "2026-06-09")).toBe(true);
    expect(refundsInFull("2026-06-10", "2026-06-10")).toBe(false);
  });
});
