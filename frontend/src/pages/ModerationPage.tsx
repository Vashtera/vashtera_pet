import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import { check, unwrap } from "../api/errors";
import type { Premise } from "../api/types";
import { ErrorText } from "../components/ErrorText";
import { Gallery } from "../components/Gallery";
import { Empty, Loading } from "../components/States";
import { en } from "../i18n/en";
import { isAdmin, isModerator, useMe } from "../lib/auth";
import { formatPrice, premiseTitle } from "../lib/format";

const PAGE_SIZE = 20;

interface Decision {
  id: string;
  action: "approve" | "reject";
}

/** Premises awaiting approval, for moderators and admins. The server checks the role as well. */
export function ModerationPage() {
  const { data: me } = useMe();
  const allowed = isModerator(me) || isAdmin(me);
  const queryClient = useQueryClient();
  const [offset, setOffset] = useState(0);
  const t = en.moderation;

  const pending = useQuery({
    queryKey: ["pending-premises", offset],
    enabled: allowed,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/premises/pending", {
          params: { query: { limit: PAGE_SIZE, offset } },
        }),
      ),
  });

  const decide = useMutation({
    mutationFn: async ({ id, action }: Decision) => {
      const options = { params: { path: { premise_id: id } } };
      check(
        action === "approve"
          ? await api.PATCH("/api/premises/moderator/premises/{premise_id}/approve", options)
          : await api.PATCH("/api/premises/moderator/premises/{premise_id}/reject", options),
      );
    },
    // Also after an error: a 409 means that the list is out of date.
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["pending-premises"] }),
  });

  if (!allowed) return <p>{en.notFound}</p>;

  const page = pending.data;
  // The last premise of the last page was handled: go to the page that is last now.
  if (page && page.items.length === 0 && offset > 0) {
    setOffset(Math.max(0, Math.ceil(page.total / PAGE_SIZE) - 1) * PAGE_SIZE);
  }

  return (
    <>
      <h1>
        {t.title} {page && <span className="muted">{page.total}</span>}
      </h1>
      <div className="moderation-error">
        <ErrorText error={decide.error} />
      </div>
      {pending.isLoading && <Loading />}
      <ErrorText error={pending.error} />
      {page?.total === 0 && <Empty>{t.empty}</Empty>}
      <ul className="list">
        {page?.items.map((premise) => (
          <li key={premise.id} className="card">
            <PendingPremise premise={premise} />
            <div className="actions">
              <button
                type="button"
                disabled={decide.isPending}
                onClick={() => decide.mutate({ id: premise.id, action: "approve" })}
              >
                {t.approve}
              </button>
              <button
                type="button"
                className="secondary"
                disabled={decide.isPending}
                onClick={() => {
                  if (window.confirm(t.confirmReject)) {
                    decide.mutate({ id: premise.id, action: "reject" });
                  }
                }}
              >
                {t.reject}
              </button>
            </div>
          </li>
        ))}
      </ul>
      {page && page.total > PAGE_SIZE && (
        <nav className="pager" aria-label={en.search.page}>
          <button disabled={offset === 0} onClick={() => setOffset(offset - PAGE_SIZE)}>
            {en.search.prev}
          </button>
          <span>
            {en.search.page} {offset / PAGE_SIZE + 1}
          </span>
          <button
            disabled={offset + PAGE_SIZE >= page.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            {en.search.next}
          </button>
        </nav>
      )}
    </>
  );
}

/** Everything a moderator needs, so the premise page (which counts views) stays closed. */
function PendingPremise({ premise: p }: { premise: Premise }) {
  const t = en.premise;
  return (
    <>
      <h2 className="moderation-title">{premiseTitle(p)}</h2>
      <p className="muted">
        {p.address.district}, {p.address.street} {p.address.house_number ?? ""}, {p.address.city}
      </p>
      <Gallery photos={p.photos} />
      <ul className="facts">
        <li>
          {t.area}: {p.feature.area} m²
        </li>
        <li>
          {t.rooms}: {p.feature.rooms}
        </li>
        {p.feature.floor !== null && (
          <li>
            {t.floor}: {p.feature.floor}
          </li>
        )}
        <li>
          {formatPrice(p.feature.price)} {en.common.currency} {en.common.perNight}
        </li>
      </ul>
      {p.description && <p className="description">{p.description}</p>}
      <p className="muted">
        {t.landlord}: {p.landlord.username} · {t.contact}: {p.contact_number}
      </p>
    </>
  );
}
