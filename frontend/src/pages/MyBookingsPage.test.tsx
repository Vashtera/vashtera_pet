import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Booking } from "../api/types";
import { en } from "../i18n/en";
import { todayIso } from "../lib/dates";

const get = vi.fn();
const post = vi.fn();
vi.mock("../api/client", () => ({
  api: { GET: (...a: unknown[]) => get(...a), POST: (...a: unknown[]) => post(...a) },
}));

import { MyBookingsPage } from "./MyBookingsPage";

const base: Booking = {
  id: "b1",
  premise: {
    id: "p1",
    views: 0,
    created_at: "2026-01-01T00:00:00Z",
    status: "available",
    premise_type: "apartments",
    feature: { floor: 1, area: 40, rooms: 2, price: "100.00" },
    photos: [],
    address: { street: "Main", city: "Aktobe", district: "Center" },
  },
  renter_id: "u1",
  date_from: "2030-01-01",
  date_to: "2030-01-03",
  status: "pending",
  total_price: "200.00",
  payment_id: null,
  expires_at: "2030-01-01T00:15:00Z",
  seconds_left: 600,
  created_at: "2026-01-01T00:00:00Z",
};

/** Render the list with one booking, press Cancel, and return the dialog's text. */
async function cancelDialogFor(booking: Partial<Booking>): Promise<unknown> {
  get.mockResolvedValue({
    data: [{ ...base, ...booking }],
    response: new Response(null, { status: 200 }),
  });
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <MyBookingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.click(await screen.findByRole("button", { name: en.booking.cancel }));
  return confirm.mock.calls[0]?.[0];
}

beforeEach(() => vi.resetAllMocks());
afterEach(() => vi.restoreAllMocks());

describe("MyBookingsPage cancel confirmation", () => {
  it("says a paid booking is refunded in full before the check-in date", async () => {
    const message = await cancelDialogFor({ status: "confirmed" });
    expect(message).toBe(`${en.myBookings.confirmCancel}\n\n${en.myBookings.refundBefore}`);
    expect(post).not.toHaveBeenCalled();
  });

  it("says a paid booking is not refunded on the check-in date", async () => {
    const message = await cancelDialogFor({ status: "confirmed", date_from: todayIso() });
    expect(message).toBe(`${en.myBookings.confirmCancel}\n\n${en.myBookings.refundAfter}`);
  });

  it("says nothing about refunds for an unpaid hold", async () => {
    const message = await cancelDialogFor({ status: "pending", date_from: todayIso() });
    expect(message).toBe(en.myBookings.confirmCancel);
  });
});
