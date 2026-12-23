import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const post = vi.fn();
const patch = vi.fn();
vi.mock("../api/client", () => ({
  api: { POST: (...a: unknown[]) => post(...a), PATCH: (...a: unknown[]) => patch(...a) },
}));

import { en } from "../i18n/en";
import { ChangePasswordPage, ForgotPasswordPage, ResetPasswordPage } from "./PasswordPages";

const t = en.password;
const ok = (status = 200) => ({ data: null, response: new Response(null, { status }) });
const fail = (status: number, detail = "server text") => ({
  error: { detail },
  response: new Response(null, { status }),
});

function Address() {
  const { pathname, search } = useLocation();
  return <span data-testid="address">{pathname + search}</span>;
}

function renderAt(url: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <Address />
        <Routes>
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
          <Route path="reset-password" element={<ResetPasswordPage />} />
          <Route path="profile/password" element={<ChangePasswordPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  post.mockReset();
  patch.mockReset();
});

describe("ForgotPasswordPage", () => {
  it("confirms without saying whether the account exists", async () => {
    post.mockResolvedValue(ok(202));
    renderAt("/forgot-password");
    type(en.auth.email, "a@example.com");
    click(t.send);
    expect(await screen.findByRole("status")).toHaveTextContent(t.sentText("a@example.com"));
    expect(post).toHaveBeenCalledWith("/api/users/forgot-password", {
      body: { email: "a@example.com" },
    });
  });
});

describe("ResetPasswordPage", () => {
  function fill(password = "newpass123", repeat = password) {
    type(t.new, password);
    type(t.repeat, repeat);
    click(t.save);
  }

  it("removes the token from the address but still sends it", async () => {
    post.mockResolvedValue(ok());
    renderAt("/reset-password?token=secret-token");
    await waitFor(() =>
      expect(screen.getByTestId("address")).toHaveTextContent(/^\/reset-password$/),
    );
    fill();
    expect(await screen.findByText(t.resetDoneText)).toBeInTheDocument();
    expect(post).toHaveBeenCalledWith("/api/users/reset-password", {
      body: { token: "secret-token", new_password: "newpass123" },
    });
  });

  it("does not send passwords that differ", () => {
    renderAt("/reset-password?token=secret-token");
    fill("newpass123", "newpass124");
    expect(screen.getByRole("alert")).toHaveTextContent(t.mismatch);
    expect(screen.getByLabelText(t.repeat)).toHaveFocus();
    expect(post).not.toHaveBeenCalled();
  });

  it("offers a new link when the token is rejected", async () => {
    post.mockResolvedValue(fail(400));
    renderAt("/reset-password?token=old");
    fill();
    expect(await screen.findByRole("alert")).toHaveTextContent(t.badLinkText);
    expect(screen.getByRole("link", { name: t.requestNew })).toHaveAttribute(
      "href",
      "/forgot-password",
    );
  });

  it("keeps the form after a server failure, so the user can retry", async () => {
    post.mockResolvedValue(fail(500, ""));
    renderAt("/reset-password?token=secret-token");
    fill();
    expect(await screen.findByRole("alert")).toHaveTextContent(en.common.error);
    expect(screen.getByRole("button", { name: t.save })).toBeEnabled();
  });

  it("shows the bad link page when there is no token", () => {
    renderAt("/reset-password");
    expect(screen.getByRole("alert")).toHaveTextContent(t.badLinkText);
  });

  it("sends one request on a double submit", async () => {
    post.mockReturnValue(new Promise(() => {}));
    renderAt("/reset-password?token=secret-token");
    fill();
    await waitFor(() => expect(screen.getByRole("button", { name: t.save })).toBeDisabled());
    click(t.save);
    expect(post).toHaveBeenCalledOnce();
  });
});

describe("ChangePasswordPage", () => {
  function fill() {
    type(t.current, "oldpass123");
    type(t.new, "newpass123");
    type(t.repeat, "newpass123");
    click(t.save);
  }

  it("sends the current and the new password", async () => {
    patch.mockResolvedValue(ok());
    renderAt("/profile/password");
    fill();
    expect(await screen.findByRole("status")).toHaveTextContent(t.changeDoneText);
    expect(patch).toHaveBeenCalledWith("/api/users/me/password", {
      body: { current_password: "oldpass123", new_password: "newpass123" },
    });
  });

  it("marks the current password when it is wrong, until it is edited", async () => {
    patch.mockResolvedValue(fail(400));
    renderAt("/profile/password");
    fill();
    expect(await screen.findByRole("alert")).toHaveTextContent(t.wrongCurrent);
    expect(screen.getByLabelText(t.current)).toBeInvalid();
    type(t.current, "another123");
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  });
});
