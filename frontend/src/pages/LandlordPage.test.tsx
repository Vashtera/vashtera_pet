import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
const post = vi.fn();
vi.mock("../api/client", () => ({
  api: { GET: (...a: unknown[]) => get(...a), POST: (...a: unknown[]) => post(...a) },
}));

import { en } from "../i18n/en";
import { LandlordPage } from "./LandlordPage";

describe("LandlordPage create form", () => {
  beforeEach(() => {
    get.mockReset().mockResolvedValue({ data: [], response: new Response(null, { status: 200 }) });
    post.mockReset().mockResolvedValue({ data: {}, response: new Response(null, { status: 201 }) });
  });

  it("is not sent until the house number is filled in", async () => {
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <LandlordPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await user.type(screen.getByLabelText(en.search.city), "Aktobe");
    await user.type(screen.getByLabelText(en.search.district), "Center");
    await user.type(screen.getByLabelText(en.landlord.street), "Main");
    await user.type(screen.getByLabelText(en.search.areaMin.replace(" from", "")), "40");
    await user.type(screen.getByLabelText(en.landlord.pricePerNight), "100");
    await user.type(screen.getByLabelText(en.landlord.contact), "87770000001");

    const houseNumber = screen.getByLabelText(en.landlord.houseNumber);
    const submit = screen.getByRole("button", { name: en.landlord.create });
    await user.click(submit);
    expect(houseNumber).toBeInvalid();
    expect(post).not.toHaveBeenCalled();

    await user.type(houseNumber, "12");
    await user.click(submit);
    await waitFor(() => expect(post).toHaveBeenCalledOnce());
    expect(post.mock.calls[0]![1].body.address.house_number).toBe(12);
  });
});
