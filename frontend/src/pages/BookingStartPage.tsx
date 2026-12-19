import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { api } from "../api/client";
import { unwrap } from "../api/errors";
import { ErrorText } from "../components/ErrorText";
import { en } from "../i18n/en";

/**
 * Creates the hold when the page opens, then replaces itself with /bookings/:id.
 * Replacing matters: reloading or going back never creates a second hold.
 */
export function BookingStartPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const premiseId = params.get("premise") ?? "";
  const dateFrom = params.get("from") ?? "";
  const dateTo = params.get("to") ?? "";
  const started = useRef(false); // StrictMode runs effects twice in development

  const hold = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/bookings", {
          body: { premise_id: premiseId, date_from: dateFrom, date_to: dateTo },
        }),
      ),
    onSuccess: async (booking) => {
      queryClient.setQueryData(["booking", booking.id], booking);
      await navigate(`/bookings/${booking.id}`, { replace: true });
    },
  });

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    hold.mutate();
  }, [hold]);

  return (
    <section>
      {hold.isError ? (
        <>
          <ErrorText error={hold.error} />
          <Link to={`/premises/${premiseId}`}>{en.booking.backToPremise}</Link>
        </>
      ) : (
        <p className="muted">{en.booking.creating}</p>
      )}
    </section>
  );
}
