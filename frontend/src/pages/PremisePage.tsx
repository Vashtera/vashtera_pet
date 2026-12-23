import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { api } from "../api/client";
import { ApiError, unwrap } from "../api/errors";
import { DateRangeField } from "../components/DateRangeField";
import { ErrorText } from "../components/ErrorText";
import { en } from "../i18n/en";
import { useMe } from "../lib/auth";
import { type DateKey, emptyDates, nightsBetween, todayIso } from "../lib/dates";
import { focusField } from "../lib/forms";

export function PremisePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data: me, isPending: mePending } = useMe();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [missing, setMissing] = useState<DateKey[]>([]);
  const t = en.premise;

  const premise = useQuery({
    // Each request can count as a view, so send exactly one per open: wait until we know
    // who is signed in, and do not refetch when the window gets focus.
    queryKey: ["premise", id, !!me],
    enabled: !mePending,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    queryFn: async () =>
      unwrap(await api.GET("/api/premises/{premise_id}", { params: { path: { premise_id: id } } })),
  });

  if (premise.isPending) return <p className="muted">{en.common.loading}</p>;
  if (premise.error instanceof ApiError && premise.error.status === 404) return <p>{t.notFound}</p>;
  if (!premise.data) return <ErrorText error={premise.error} />;

  const p = premise.data;
  const nights = nightsBetween(from, to);
  const validDates = nights > 0 && from >= todayIso();
  const type = en.premiseTypes[p.premise_type as keyof typeof en.premiseTypes] ?? p.premise_type;
  const hasImage = !!p.feature.image && /^https?:\/\//.test(p.feature.image);

  function changeDate(key: DateKey, value: string) {
    if (key === "date_from") setFrom(value);
    else setTo(value);
    if (value) setMissing(missing.filter((k) => k !== key));
  }

  function book() {
    const target = `/book?premise=${encodeURIComponent(id)}&from=${from}&to=${to}`;
    // Guests are sent to sign-in and come back to the booking step afterwards.
    void navigate(me ? target : `/sign-in?next=${encodeURIComponent(target)}`);
  }

  return (
    <article>
      <h1>
        {type}, {p.address.city}
      </h1>
      <div className="two-col">
        <div>
          {hasImage && <img className="photo" src={p.feature.image ?? ""} alt="" />}
          <p>
            {p.address.district}, {p.address.street} {p.address.house_number ?? ""}
          </p>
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
              {p.views} {t.views}
            </li>
          </ul>
          {p.description && <p>{p.description}</p>}
          <p className="muted">
            {t.landlord}: {p.landlord.username} · {t.contact}: {p.contact_number}
          </p>
        </div>
        <form
          className="card"
          onSubmit={(e) => {
            e.preventDefault();
            const empty = emptyDates(from, to);
            setMissing(empty);
            if (empty[0]) focusField(e.currentTarget, empty[0]);
            else if (validDates) book();
          }}
        >
          <p className="price">
            {p.feature.price} {en.common.currency}{" "}
            <span className="muted">{en.common.perNight}</span>
          </p>
          <DateRangeField from={from} to={to} missing={missing} onChange={changeDate} />
          {nights > 0 && (
            <p className="muted">
              {nights} {nights === 1 ? en.common.night : en.common.nights}
            </p>
          )}
          <button type="submit">{t.book}</button>
          {!me && (
            <p className="muted">
              <Link to={`/sign-in?next=${encodeURIComponent(`/premises/${id}`)}`}>
                {en.nav.signIn}
              </Link>
            </p>
          )}
          <p className="muted">{t.bookHint}</p>
        </form>
      </div>
    </article>
  );
}
