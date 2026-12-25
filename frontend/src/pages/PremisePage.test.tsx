import { QueryClient, QueryClientProvider, focusManager, useQuery } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("../api/client", () => ({ api: { GET: (...a: unknown[]) => get(...a) } }));

import { en } from "../i18n/en";
import { dateField, pickDays } from "../test-calendar";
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
  feature: { floor: 1, area: 40, rooms: 2, price: "100.00" },
  photos: [],
};

function SignInStub() {
  return <p>sign-in {new URLSearchParams(useLocation().search).get("next")}</p>;
}

async function openPage(extra: ReactNode = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      {extra}
      <MemoryRouter initialEntries={["/premises/p1"]}>
        <Routes>
          <Route path="premises/:id" element={<PremisePage />} />
          <Route path="sign-in" element={<SignInStub />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const button = await screen.findByRole("button", { name: en.premise.book });
  return { book: () => fireEvent.click(button) };
}

describe("PremisePage views", () => {
  afterEach(() => focusManager.setFocused(undefined));

  const premiseCalls = () =>
    get.mock.calls.filter(([path]) => path === "/api/premises/{premise_id}").length;

  it("sends one request per open for a signed-in user, also after a window focus", async () => {
    get.mockReset();
    get.mockImplementation((path: string) =>
      Promise.resolve({
        data: path === "/api/users/me" ? { id: "u2", username: "ann", balance: "0.00" } : premise,
        response: new Response(null, { status: 200 }),
      }),
    );
    // A control query with default options: it shows that the focus event really arrived.
    const probe = vi.fn(() => Promise.resolve(1));
    function Probe() {
      useQuery({ queryKey: ["probe"], queryFn: probe });
      return null;
    }
    await openPage(<Probe />);
    act(() => focusManager.setFocused(false));
    act(() => focusManager.setFocused(true));
    await waitFor(() => expect(probe).toHaveBeenCalledTimes(2));
    expect(premiseCalls()).toBe(1);
  });
});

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

  afterEach(() => {
    vi.useRealTimers();
  });

  // Only Date is faked, after the page has loaded, so async queries still run.
  async function openInJanuary() {
    const page = await openPage();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2999, 0, 5));
    return page;
  }

  it("marks the field when no date is picked", async () => {
    const { book } = await openInJanuary();
    book();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missingBoth);
    expect(dateField()).toBeInvalid();
    expect(dateField()).toHaveFocus();
  });

  it("keeps the field marked after one date is picked", async () => {
    const { book } = await openInJanuary();
    book();
    pickDays("2999-01-10");
    expect(dateField()).toBeInvalid();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_to);
  });

  it("continues to booking with both dates", async () => {
    const { book } = await openInJanuary();
    pickDays("2999-01-10", "2999-01-12");
    book();
    vi.useRealTimers();
    expect(
      await screen.findByText("sign-in /book?premise=p1&from=2999-01-10&to=2999-01-12"),
    ).toBeInTheDocument();
  });
});

describe("PremisePage approval label", () => {
  it.each([
    ["u1", true],
    ["u2", false],
  ])("user %s sees it: %s (only the owner does)", async (id, shown) => {
    get.mockImplementation((path: string) =>
      Promise.resolve({
        data:
          path === "/api/users/me"
            ? { id, username: "ann", balance: "0.00", role: "user" }
            : { ...premise, status: "pending" },
        response: new Response(null, { status: 200 }),
      }),
    );
    await openPage();
    expect(screen.queryAllByText(en.premise.awaitingApproval)).toHaveLength(shown ? 1 : 0);
  });
});
