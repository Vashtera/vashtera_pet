import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";

const post = vi.fn();
vi.mock("../api/client", () => ({ api: { POST: (...a: unknown[]) => post(...a) } }));

import { en } from "../i18n/en";
import { SignInPage } from "./AuthPages";

it("says that the email or password is wrong after a 401", async () => {
  post.mockResolvedValue({
    error: { detail: "User or password not exist" },
    response: new Response(null, { status: 401 }),
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SignInPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText(en.auth.email), { target: { value: "a@example.com" } });
  fireEvent.change(screen.getByLabelText(en.auth.password), { target: { value: "wrongpass" } });
  fireEvent.click(screen.getByRole("button", { name: en.auth.signInSubmit }));
  expect(await screen.findByRole("alert")).toHaveTextContent(en.auth.badCredentials);
});
