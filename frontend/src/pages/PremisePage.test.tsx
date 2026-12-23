import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("../api/client", () => ({ api: { GET: (...a: unknown[]) => get(...a) } }));

import { en } from "../i18n/en";
import { PremisePage } from "./PremisePage";

const premise = {
  id: "p1",
  views: 0,
  contact_number: "87770000001",
  created_at: "2026-01-01T00:00:00Z",
  description: null,
  status: "available",
  premise_type: "apartments",
  address: { street: "Main", city: "Aktobe", district: "Center", house_number: 1 },
  landlord: { id: "u1", username: "owner", image_file: null },
  feature: { image: null, floor: 1, area: 40, rooms: 2, price: "100.00" },
};

function SignInStub() {
  return <p>sign-in {new URLSearchParams(useLocation().search).get("next")}</p>;
}

async function openPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/premises/p1"]}>
        <Routes>
          <Route path="premises/:id" element={<PremisePage />} />
          <Route path="sign-in" element={<SignInStub />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const button = await screen.findByRole("button", { name: en.premise.book });
  return {
    book: () => fireEvent.click(button),
    checkIn: screen.getByLabelText(en.dates.checkIn),
    checkOut: screen.getByLabelText(en.dates.checkOut),
  };
}

const setDate = (input: HTMLElement, value: string) =>
  fireEvent.change(input, { target: { value } });

describe("PremisePage booking dates", () => {
  beforeEach(() => {
    get.mockImplementation((path: string) =>
      Promise.resolve(
        path === "/api/users/me"
          ? { error: { detail: "no" }, response: new Response(null, { status: 401 }) }
          : { data: premise, response: new Response(null, { status: 200 }) },
      ),
    );
  });

  it("marks both dates when none is filled", async () => {
    const { book, checkIn, checkOut } = await openPage();
    book();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missingBoth);
    expect(checkIn).toBeInvalid();
    expect(checkOut).toBeInvalid();
  });

  it("keeps the other date marked after one is filled", async () => {
    const { book, checkIn, checkOut } = await openPage();
    book();
    setDate(checkIn, "2999-01-10");
    expect(checkIn).toBeValid();
    expect(checkOut).toBeInvalid();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_to);
  });

  it("continues to booking with both dates", async () => {
    const { book, checkIn, checkOut } = await openPage();
    setDate(checkIn, "2999-01-10");
    setDate(checkOut, "2999-01-12");
    book();
    expect(
      await screen.findByText("sign-in /book?premise=p1&from=2999-01-10&to=2999-01-12"),
    ).toBeInTheDocument();
  });
});
