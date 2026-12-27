import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
const patch = vi.fn();
vi.mock("../api/client", () => ({
  api: { GET: (...a: unknown[]) => get(...a), PATCH: (...a: unknown[]) => patch(...a) },
}));

import { App } from "../App";
import { en } from "../i18n/en";

const t = en.staff;
const OWN_ID = "11111111-1111-4111-8111-111111111111";
const OTHER_ID = "22222222-2222-4222-8222-222222222222";
const ok = (data: unknown) => ({ data, response: new Response(null, { status: 200 }) });
const fail = (status: number, detail: string) => ({
  error: { detail },
  response: new Response(null, { status }),
});

let role: string | null;

function openPage(path: string) {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const requested = (path: string) => get.mock.calls.some(([p]) => p === path);

beforeEach(() => {
  role = "admin";
  patch.mockReset().mockResolvedValue(ok(null));
  get.mockReset().mockImplementation((path: string) => {
    if (path === "/api/users/me") {
      return Promise.resolve(
        role
          ? ok({ id: OWN_ID, username: "staff", balance: "0.00", role })
          : fail(401, "Not authenticated"),
      );
    }
    if (path === "/api/premises/pending") {
      return Promise.resolve(ok({ items: [], total: 0, limit: 20, offset: 0 }));
    }
    return Promise.resolve(ok({ id: OWN_ID, username: "staff", email: "s@example.com", role }));
  });
});

describe.each([
  { own: "admin", path: "/admin", api: "/api/users/admin", title: t.adminTitle, nav: en.nav.admin },
  {
    own: "moderator",
    path: "/moderator",
    api: "/api/users/moderator",
    title: t.moderatorTitle,
    nav: en.nav.moderator,
  },
] as const)("the $own page", ({ own, path, api, title, nav }) => {
  it("is shown to its role, with a header link", async () => {
    role = own;
    openPage(path);
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(await screen.findByText(/s@example\.com/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: nav })).toHaveAttribute("href", path);
  });

  it("leads to the premises awaiting approval", async () => {
    role = own;
    openPage(path);
    fireEvent.click(await screen.findByRole("link", { name: t.viewPending }));
    expect(await screen.findByText(en.moderation.empty)).toBeInTheDocument();
  });

  it.each(["user", "landlord", "moderator", "admin"].filter((r) => r !== own))(
    "is hidden from the role %s",
    async (other) => {
      role = other;
      openPage(path);
      expect(await screen.findByText(en.notFound)).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: nav })).not.toBeInTheDocument();
      expect(requested(api)).toBe(false);
    },
  );

  it("sends guests to sign-in", async () => {
    role = null;
    openPage(path);
    expect(await screen.findByRole("heading", { name: en.auth.signInTitle })).toBeInTheDocument();
    expect(requested(api)).toBe(false);
  });
});

it("shows an admin the server's refusal of the pending list", async () => {
  // The backend currently lets only moderators read the list.
  get.mockImplementation((path: string) =>
    Promise.resolve(
      path === "/api/users/me"
        ? ok({ id: OWN_ID, username: "boss", balance: "0.00", role: "admin" })
        : fail(403, "User have no rights"),
    ),
  );
  openPage("/moderation");
  expect(await screen.findByRole("alert")).toHaveTextContent("User have no rights");
});

describe("granting the moderator role", () => {
  async function submit(id: string) {
    openPage("/admin");
    fireEvent.change(await screen.findByLabelText(t.userId), { target: { value: id } });
    fireEvent.click(screen.getByRole("button", { name: t.grant }));
  }

  it("sends the user ID after a confirmation", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    await submit(OTHER_ID);
    expect(await screen.findByRole("status")).toHaveTextContent(t.granted);
    expect(patch).toHaveBeenCalledExactlyOnceWith("/api/users/admin/update-role", {
      params: { query: { user_id: OTHER_ID } },
    });
    expect(screen.getByLabelText(t.userId)).toHaveValue("");
    confirm.mockRestore();
  });

  it("does nothing without a confirmation", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await submit(OTHER_ID);
    expect(confirm).toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
    confirm.mockRestore();
  });

  it("shows the server's message", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    patch.mockResolvedValue(fail(404, "User doesn't exist"));
    await submit(OTHER_ID);
    expect(await screen.findByRole("alert")).toHaveTextContent("User doesn't exist");
    confirm.mockRestore();
  });

  it.each(["not-an-id", OWN_ID])("does not send %s", async (id) => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    await submit(id);
    await waitFor(() => expect(confirm).not.toHaveBeenCalled());
    expect(patch).not.toHaveBeenCalled();
    confirm.mockRestore();
  });
});
