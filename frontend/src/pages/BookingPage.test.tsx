import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Booking } from "../api/types";
import { en } from "../i18n/en";
import { todayIso } from "../lib/dates";

const get = vi.fn();
const post = vi.fn();
vi.mock("../api/client", () => ({
  api: { GET: (...a: unknown[]) => get(...a), POST: (...a: unknown[]) => post(...a) },
}));

import { BookingPage } from "./BookingPage";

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

function respond(booking: Partial<Booking>) {
  get.mockResolvedValue({
    data: { ...base, ...booking },
    response: new Response(null, { status: 200 }),
  });
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/bookings/b1"]}>
        <Routes>
          <Route path="/bookings/:id" element={<BookingPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.resetAllMocks());

describe("BookingPage", () => {
  it("shows the server price, the countdown and Pay/Cancel for a live hold", async () => {
    respond({ seconds_left: 600 });
    renderPage();
    expect(await screen.findByText(/200\.00/)).toBeInTheDocument();
    expect(screen.getByRole("timer")).toHaveTextContent("10:00");
    expect(screen.getByRole("button", { name: /pay now/i })).toBeEnabled();
    expect(screen.getByRole("button", { name: /cancel booking/i })).toBeEnabled();
  });

  it("shows the expired state without a Pay button when no time is left", async () => {
    respond({ seconds_left: 0 });
    renderPage();
    expect(await screen.findByText(/hold has expired/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /pay now/i })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /back to the premise/i })).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });

  it("shows the confirmation for a paid booking", async () => {
    respond({ status: "confirmed", seconds_left: 0 });
    renderPage();
    expect(await screen.findByText(/booking confirmed/i)).toBeInTheDocument();
  });

  it("promises a full refund for a paid booking before the check-in date", async () => {
    respond({ status: "confirmed", seconds_left: 0 });
    renderPage();
    expect(await screen.findByText(en.myBookings.refundBefore)).toBeInTheDocument();
  });

  it("promises no refund for a paid booking on the check-in date", async () => {
    respond({ status: "confirmed", seconds_left: 0, date_from: todayIso() });
    renderPage();
    expect(await screen.findByText(en.myBookings.refundAfter)).toBeInTheDocument();
    expect(screen.queryByText(/full refund/i)).not.toBeInTheDocument();
  });

  it("warns before payment that a check-in today cannot be refunded", async () => {
    respond({ date_from: todayIso() });
    renderPage();
    expect(await screen.findByText(en.booking.noRefundToday)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /pay now/i })).toBeEnabled();
  });

  it("shows no refund warning for a hold with a later check-in", async () => {
    respond({});
    renderPage();
    await screen.findByRole("button", { name: /pay now/i });
    expect(screen.queryByText(en.booking.noRefundToday)).not.toBeInTheDocument();
  });
});
