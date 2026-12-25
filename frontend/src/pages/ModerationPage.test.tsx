import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

const get = vi.fn();
const patch = vi.fn();
vi.mock("../api/client", () => ({
  api: { GET: (...a: unknown[]) => get(...a), PATCH: (...a: unknown[]) => patch(...a) },
}));

import { App } from "../App";
import { en } from "../i18n/en";

const t = en.moderation;
const ok = (data: unknown) => ({ data, response: new Response(null, { status: 200 }) });
const premise = (id: string) => ({
  id,
  views: 0,
  contact_number: "8777",
  created_at: "2026-01-01T00:00:00Z",
  description: `Premise ${id}`,
  status: "pending",
  premise_type: "apartments",
  address: { street: "Main", city: "Aktobe", district: "Center", house_number: 1 },
  landlord: { id: "u1", username: "owner", image_file: null },
  feature: { floor: 1, area: 40, rooms: 2, price: "100.00" },
  photos: [],
});

let role: string;
let ids: string[];

function openPage() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={["/moderation"]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  role = "moderator";
  ids = ["a", "b"];
  patch.mockReset();
  get
    .mockReset()
    .mockImplementation((path: string) =>
      Promise.resolve(
        path === "/api/users/me"
          ? ok({ id: "u9", username: "mod", balance: "0.00", role })
          : ok({ items: ids.map(premise), total: ids.length, limit: 20, offset: 0 }),
      ),
    );
});

it.each([
  ["approve", t.approve],
  ["reject", t.reject],
])("%s sends the request and reloads the list", async (action, label) => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
  patch.mockImplementation(() => {
    ids = ["b"];
    return Promise.resolve(ok(null));
  });
  openPage();
  await screen.findByText("Premise a");
  fireEvent.click(screen.getAllByRole("button", { name: label })[0]!);
  await waitFor(() => expect(screen.queryByText("Premise a")).not.toBeInTheDocument());
  expect(screen.getByText("Premise b")).toBeInTheDocument();
  expect(patch).toHaveBeenCalledExactlyOnceWith(
    `/api/premises/moderator/premises/{premise_id}/${action}`,
    { params: { path: { premise_id: "a" } } },
  );
  confirm.mockRestore();
});

it("does not reject without a confirmation", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  openPage();
  fireEvent.click((await screen.findAllByRole("button", { name: t.reject }))[0]!);
  expect(patch).not.toHaveBeenCalled();
  confirm.mockRestore();
});

it("shows the server's message for a 409 and reloads the list", async () => {
  patch.mockImplementation(() => {
    ids = ["b"]; // another moderator was faster
    return Promise.resolve({
      error: { detail: "No longer awaiting" },
      response: new Response(null, { status: 409 }),
    });
  });
  openPage();
  fireEvent.click((await screen.findAllByRole("button", { name: t.approve }))[0]!);
  expect(await screen.findByRole("alert")).toHaveTextContent("No longer awaiting");
  await waitFor(() => expect(screen.queryByText("Premise a")).not.toBeInTheDocument());
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

it.each(["user", "landlord", "admin"])("is hidden from the role %s", async (other) => {
  role = other;
  openPage();
  expect(await screen.findByText(en.notFound)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: en.nav.moderation })).not.toBeInTheDocument();
  expect(get.mock.calls.some(([path]) => path === "/api/premises/pending")).toBe(false);
});

it("has a link in the header for moderators", async () => {
  openPage();
  expect(await screen.findByRole("link", { name: en.nav.moderation })).toBeInTheDocument();
});
