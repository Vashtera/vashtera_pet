import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { flushSync } from "react-dom";
import { Link, useNavigate, useParams } from "react-router";

import { api } from "../api/client";
import { ApiError, unwrap } from "../api/errors";
import { ArchivedLabel } from "../components/ArchivedLabel";
import { DateRangeField } from "../components/DateRangeField";
import { ErrorText } from "../components/ErrorText";
import { Gallery } from "../components/Gallery";
import { ReviewLabel } from "../components/ReviewLabel";
import { Loading } from "../components/States";
import { en } from "../i18n/en";
import { useMe } from "../lib/auth";
import { type DateKey, emptyDates, nightsBetween, todayIso } from "../lib/dates";
import { focusField } from "../lib/forms";
import { formatPrice, premiseTitle } from "../lib/format";

export function PremisePage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data: me, isPending: mePending } = useMe();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [missing, setMissing] = useState<DateKey[]>([]);
  // Small screens show the booking box as a bottom bar; this opens its date fields.
  const [open, setOpen] = useState(false);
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

  if (premise.isPending) return <Loading />;
  if (premise.error instanceof ApiError && premise.error.status === 404) return <p>{t.notFound}</p>;
  if (!premise.data) return <ErrorText error={premise.error} />;

  const p = premise.data;
  const nights = nightsBetween(from, to);
  const validDates = nights > 0 && from >= todayIso();

  function changeDates(nextFrom: string, nextTo: string) {
    setFrom(nextFrom);
    setTo(nextTo);
    setMissing(missing.filter((key) => !(key === "date_from" ? nextFrom : nextTo)));
  }

  function book() {
    const target = `/book?premise=${encodeURIComponent(id)}&from=${from}&to=${to}`;
    // Guests are sent to sign-in and come back to the booking step afterwards.
    void navigate(me ? target : `/sign-in?next=${encodeURIComponent(target)}`);
  }

  return (
    <article className="premise">
      <h1>
        {premiseTitle(p)} <ArchivedLabel status={p.status} />
        {me?.id === p.landlord.id && <ReviewLabel status={p.status} />}
      </h1>
      <p className="muted">
        {p.address.district}, {p.address.street} {p.address.house_number ?? ""}, {p.address.city}
      </p>
      <Gallery photos={p.photos} />
      <div className="premise-body">
        <div>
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
          {p.description && <p className="description">{p.description}</p>}
          <p className="muted">
            {t.landlord}: {p.landlord.username} · {t.contact}: {p.contact_number}
          </p>
        </div>
        <form
          className={`booking-box${open ? " open" : ""}`}
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const empty = emptyDates(from, to);
            setMissing(empty);
            if (empty[0]) {
              // The fields must be on screen before one of them can take focus.
              flushSync(() => setOpen(true));
              focusField(form, "dates");
            } else if (validDates) book();
          }}
        >
          <p className="booking-price">
            <span className="price">
              {formatPrice(p.feature.price)} {en.common.currency}
            </span>{" "}
            <span className="muted">{en.common.perNight}</span>
          </p>
          <div className="booking-fields">
            <DateRangeField from={from} to={to} missing={missing} onChange={changeDates} />
            {nights > 0 && (
              <p className="muted">
                {nights} {nights === 1 ? en.common.night : en.common.nights}
              </p>
            )}
            {!me && (
              <p>
                <Link to={`/sign-in?next=${encodeURIComponent(`/premises/${id}`)}`}>
                  {en.nav.signIn}
                </Link>
              </p>
            )}
            <p className="muted">{t.bookHint}</p>
          </div>
          <button
            type="button"
            className="secondary booking-toggle"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
          >
            {open ? t.hideDates : t.chooseDates}
          </button>
          <button type="submit" className="booking-submit">
            {t.book}
          </button>
        </form>
      </div>
    </article>
  );
}
