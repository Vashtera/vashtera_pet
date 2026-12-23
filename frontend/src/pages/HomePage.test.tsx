import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("../api/client", () => ({ api: { GET: (...a: unknown[]) => get(...a) } }));

import { en } from "../i18n/en";
import { HomePage } from "./HomePage";

const searchCalls = () => get.mock.calls.filter(([path]) => path === "/api/premises");

function renderAt(url: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[url]}>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("HomePage date range from the URL", () => {
  beforeEach(() => {
    get.mockReset();
    get.mockImplementation((path: string) =>
      Promise.resolve(
        path === "/api/premises"
          ? {
              data: { items: [], total: 0, limit: 12, offset: 0 },
              response: new Response(null, { status: 200 }),
            }
          : { error: { detail: "no" }, response: new Response(null, { status: 401 }) },
      ),
    );
  });

  it("does not search with a single date", async () => {
    renderAt("/?city=Aktobe&date_from=2999-01-10");
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_to);
    // The account request proves that queries ran, so the missing search is not a timing artefact.
    await waitFor(() => expect(get).toHaveBeenCalled());
    expect(searchCalls()).toHaveLength(0);
    expect(screen.queryByText(en.common.loading)).not.toBeInTheDocument();
  });

  it("sends an old link sorted by views as newest first", async () => {
    renderAt("/?sort=views&order=desc");
    expect(await screen.findByText(en.search.noResults)).toBeInTheDocument();
    expect(searchCalls()[0]?.[1]).toMatchObject({
      params: { query: { sort: "created_at", order: "desc" } },
    });
    expect(screen.getByLabelText(en.search.sort)).toHaveValue("created_at:desc");
  });

  it("searches with both dates", async () => {
    renderAt("/?date_from=2999-01-10&date_to=2999-01-12");
    expect(await screen.findByText(en.search.noResults)).toBeInTheDocument();
    expect(searchCalls()).toHaveLength(1);
  });
});
