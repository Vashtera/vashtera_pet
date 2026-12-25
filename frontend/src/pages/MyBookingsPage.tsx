import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";

import { api } from "../api/client";
import { unwrap } from "../api/errors";
import type { Booking } from "../api/types";
import { BookingList } from "../components/BookingList";
import { ErrorText } from "../components/ErrorText";
import { Empty, Loading } from "../components/States";
import { en } from "../i18n/en";
import { ME_KEY } from "../lib/auth";
import { cancelRefundNote } from "../lib/booking";
import { todayIso } from "../lib/dates";

export function MyBookingsPage() {
  const queryClient = useQueryClient();
  const t = en.myBookings;

  const bookings = useQuery({
    queryKey: ["my-bookings"],
    queryFn: async () => unwrap(await api.GET("/api/users/me/bookings")),
  });

  const cancel = useMutation({
    mutationFn: async (id: string) =>
      unwrap(
        await api.POST("/api/bookings/{booking_id}/cancel", {
          params: { path: { booking_id: id } },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["my-bookings"] });
      void queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });

  function actions(b: Booking) {
    if (b.status !== "pending" && b.status !== "confirmed") return null;
    const note =
      b.status === "pending" ? t.cancelPendingNote : cancelRefundNote(b.date_from, todayIso());
    return (
      <>
        <p className="muted">{note}</p>
        <div className="actions">
          {b.status === "pending" && (
            <Link to={`/bookings/${b.id}`} className="button">
              {t.continuePay}
            </Link>
          )}
          <button
            className="secondary"
            disabled={cancel.isPending}
            onClick={() => {
              // Only a paid booking has money to talk about; the date is read at click time.
              const message =
                b.status === "confirmed"
                  ? `${t.confirmCancel}\n\n${cancelRefundNote(b.date_from, todayIso())}`
                  : t.confirmCancel;
              if (window.confirm(message)) cancel.mutate(b.id);
            }}
          >
            {en.booking.cancel}
          </button>
        </div>
      </>
    );
  }

  return (
    <section>
      <h1>{t.title}</h1>
      {bookings.isPending && <Loading />}
      <ErrorText error={bookings.error ?? cancel.error} />
      {bookings.data?.length === 0 && (
        <Empty
          action={
            <Link to="/" className="button">
              {en.search.title}
            </Link>
          }
        >
          {t.empty}
        </Empty>
      )}
      {bookings.data && <BookingList bookings={bookings.data} actions={actions} />}
    </section>
  );
}
