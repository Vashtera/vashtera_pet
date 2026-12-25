import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";

import { api } from "../api/client";
import { ApiError, unwrap } from "../api/errors";
import type { Booking } from "../api/types";
import { ArchivedLabel } from "../components/ArchivedLabel";
import { ErrorText } from "../components/ErrorText";
import { Photo } from "../components/Photo";
import { Loading } from "../components/States";
import { en } from "../i18n/en";
import { ME_KEY } from "../lib/auth";
import { bookingView, cancelRefundNote, refundsInFull } from "../lib/booking";
import { formatClock, nightsBetween, remainingSeconds, todayIso } from "../lib/dates";
import { formatDate, formatMoney, premiseTitle } from "../lib/format";

/** Re-render every second while mounted. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

export function BookingPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const now = useNow();
  const t = en.booking;

  const key = ["booking", id] as const;
  const query = useQuery({
    queryKey: key,
    queryFn: async () =>
      unwrap(await api.GET("/api/bookings/{booking_id}", { params: { path: { booking_id: id } } })),
    // Re-sync with the server's clock when the tab regains focus or the network returns.
    refetchOnWindowFocus: "always",
    refetchOnReconnect: "always",
  });
  const booking = query.data;

  const remaining = booking ? remainingSeconds(booking.seconds_left, query.dataUpdatedAt, now) : 0;
  const view = booking ? bookingView(booking.status, remaining) : undefined;

  // When the countdown ends, ask the server once for the final status.
  const timedOut = view === "timed-out";
  const { refetch } = query;
  useEffect(() => {
    if (timedOut) void refetch();
  }, [timedOut, refetch]);

  function onSettled(updated?: Booking) {
    if (updated) queryClient.setQueryData(key, updated);
    void queryClient.invalidateQueries({ queryKey: ME_KEY });
    void queryClient.invalidateQueries({ queryKey: ["my-bookings"] });
  }

  const pay = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/bookings/{booking_id}/pay", { params: { path: { booking_id: id } } }),
      ),
    onSuccess: onSettled,
    // A 409 means the hold expired or changed: show the server's current state.
    onError: () => void queryClient.invalidateQueries({ queryKey: key }),
  });
  const cancel = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/bookings/{booking_id}/cancel", {
          params: { path: { booking_id: id } },
        }),
      ),
    onSuccess: onSettled,
  });
  const busy = pay.isPending || cancel.isPending;

  if (query.isPending) return <Loading />;
  if (!booking || !view) return <ErrorText error={query.error} />;

  const premiseLink = (
    <Link to={`/premises/${booking.premise.id}`} className="button">
      {t.backToPremise}
    </Link>
  );
  const insufficient = pay.error instanceof ApiError && pay.error.status === 400;

  return (
    <section className="card booking">
      <h1>{t.title}</h1>
      <div className="booking-premise">
        <Photo url={booking.premise.photos?.[0]?.url} alt="" />
        <div>
          <Link to={`/premises/${booking.premise.id}`}>{premiseTitle(booking.premise)}</Link>{" "}
          <ArchivedLabel status={booking.premise.status} />
          <p className="muted">
            {booking.premise.address.city}, {booking.premise.address.street}
          </p>
        </div>
      </div>
      <dl className="summary">
        <dt>{en.dates.checkIn}</dt>
        <dd>{formatDate(booking.date_from)}</dd>
        <dt>{en.dates.checkOut}</dt>
        <dd>{formatDate(booking.date_to)}</dd>
        <dt>{t.nights}</dt>
        <dd>{nightsBetween(booking.date_from, booking.date_to)}</dd>
        <dt>{t.total}</dt>
        <dd className="price total">
          {formatMoney(booking.total_price)} {en.common.currency}
        </dd>
      </dl>

      {view === "holding" && (
        <>
          <p className="timer" role="timer" aria-live="off">
            {t.timeLeft}: <strong>{formatClock(remaining)}</strong>
          </p>
          <p className="muted">{t.holdInfo}</p>
          {!refundsInFull(booking.date_from, todayIso()) && (
            <p className="error">{t.noRefundToday}</p>
          )}
          {insufficient ? (
            <p className="error" role="alert">
              {t.insufficient} <Link to="/top-up">{t.topUpLink}</Link>
            </p>
          ) : (
            <ErrorText error={pay.error ?? cancel.error} />
          )}
          <div className="actions">
            <button onClick={() => pay.mutate()} disabled={busy}>
              {pay.isPending ? t.paying : t.pay}
            </button>
            <button className="secondary" onClick={() => cancel.mutate()} disabled={busy}>
              {cancel.isPending ? t.cancelling : t.cancel}
            </button>
          </div>
        </>
      )}

      {(view === "timed-out" || view === "expired") && (
        <div role="alert">
          <h2>{t.expiredTitle}</h2>
          <p>{t.expiredText}</p>
          {premiseLink}
        </div>
      )}

      {view === "confirmed" && (
        <div role="status">
          <h2>{t.paidTitle}</h2>
          <p>{cancelRefundNote(booking.date_from, todayIso())}</p>
          <ErrorText error={cancel.error} />
          <div className="actions">
            <Link to="/my/bookings" className="button">
              {en.nav.myBookings}
            </Link>
          </div>
        </div>
      )}

      {view === "cancelled" && (
        <div role="status">
          <h2>{t.cancelledTitle}</h2>
          {premiseLink}
        </div>
      )}
      {view === "completed" && (
        <div role="status">
          <h2>{t.completedTitle}</h2>
        </div>
      )}
    </section>
  );
}
