import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router";

import { api } from "../api/client";
import { unwrap } from "../api/errors";
import type { Premise } from "../api/types";
import { ErrorText } from "../components/ErrorText";
import { PremiseCard } from "../components/PremiseCard";
import { SearchForm } from "../components/SearchForm";
import { en } from "../i18n/en";
import { useMe } from "../lib/auth";
import { halfEmptyDates } from "../lib/dates";
import {
  type Filters,
  PAGE_SIZE,
  filtersFromHistory,
  filtersFromParams,
  toSearchQuery,
} from "../lib/search";

const HISTORY_KEY = ["search-history"] as const;

/** Search form, previous searches, viewed history; results appear after a search. */
export function HomePage() {
  const [params, setParams] = useSearchParams();
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const t = en.search;

  const filters = filtersFromParams(params);
  // With only one date the form shows an error and nothing is requested.
  const searched =
    Object.keys(filters).length > 0 &&
    halfEmptyDates(filters.date_from, filters.date_to).length === 0;
  const offset = Math.max(0, Number(params.get("offset")) || 0);

  function runSearch(next: Filters, nextOffset = 0) {
    const query = new URLSearchParams(next);
    if (nextOffset > 0) query.set("offset", String(nextOffset));
    setParams(query);
  }

  const results = useQuery({
    queryKey: ["premises", filters, offset],
    enabled: searched,
    queryFn: async () => {
      const result = await api.GET("/api/premises", {
        params: { query: toSearchQuery(filters, PAGE_SIZE, offset) },
      });
      const page = unwrap(result);
      // The server records the search in the history; refresh the chips.
      if (me) void queryClient.invalidateQueries({ queryKey: HISTORY_KEY });
      return page;
    },
    placeholderData: (previous) => previous,
  });

  const history = useQuery({
    queryKey: HISTORY_KEY,
    enabled: !!me,
    queryFn: async () => unwrap(await api.GET("/api/users/me/search-history")),
  });

  const viewed = useQuery({
    queryKey: ["viewed"],
    enabled: !!me && !searched,
    queryFn: async () => unwrap(await api.GET("/api/users/me/viewed")),
  });

  const page = results.data;

  return (
    <>
      <h1>{t.title}</h1>
      <SearchForm key={params.toString()} initial={filters} onSearch={(f) => runSearch(f)} />

      {me && history.data && history.data.length > 0 && (
        <section aria-labelledby="prev-title">
          <h2 id="prev-title">{t.previous}</h2>
          <ul className="chips">
            {history.data.map((entry, index) => {
              const f = filtersFromHistory(entry);
              const label =
                Object.entries(f)
                  .filter(([key]) => key !== "sort" && key !== "order")
                  .map(([key, value]) => `${key.replace("_", " ")}: ${value}`)
                  .join(", ") || t.results;
              return (
                <li key={index}>
                  <button className="chip" onClick={() => runSearch(f)}>
                    {label}
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      {searched ? (
        <section aria-labelledby="results-title" aria-busy={results.isFetching}>
          <div className="section-head">
            <h2 id="results-title">
              {t.results}
              {page && (
                <span className="muted">
                  {" "}
                  — {page.total} {t.found}
                </span>
              )}
            </h2>
            <button className="link-button" onClick={() => setParams(new URLSearchParams())}>
              {t.clear}
            </button>
          </div>
          {results.isPending && <p className="muted">{en.common.loading}</p>}
          <ErrorText error={results.error} />
          {page && page.items.length === 0 && <p>{t.noResults}</p>}
          {page && page.items.length > 0 && (
            <>
              <div className="grid">
                {page.items.map((premise) => (
                  <PremiseCard key={premise.id} premise={premise} />
                ))}
              </div>
              <nav className="pager" aria-label={t.page}>
                <button
                  disabled={offset === 0}
                  onClick={() => runSearch(filters, Math.max(0, offset - PAGE_SIZE))}
                >
                  {t.prev}
                </button>
                <span>
                  {t.page} {Math.floor(offset / PAGE_SIZE) + 1}
                </span>
                <button
                  disabled={offset + PAGE_SIZE >= page.total}
                  onClick={() => runSearch(filters, offset + PAGE_SIZE)}
                >
                  {t.next}
                </button>
              </nav>
            </>
          )}
        </section>
      ) : (
        me &&
        viewed.data &&
        viewed.data.length > 0 && (
          <section aria-labelledby="viewed-title">
            <h2 id="viewed-title">{t.viewed}</h2>
            <div className="grid">
              {viewed.data.map((premise: Premise) => (
                <PremiseCard key={premise.id} premise={premise} />
              ))}
            </div>
          </section>
        )
      )}
    </>
  );
}
