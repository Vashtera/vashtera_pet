import { Link } from "react-router";

import type { Booking } from "../api/types";
import { en } from "../i18n/en";

/** Booking rows; `actions` adds per-booking controls (used for the renter's list). */
export function BookingList({
  bookings,
  actions,
}: {
  bookings: Booking[];
  actions?: (booking: Booking) => React.ReactNode;
}) {
  return (
    <ul className="list">
      {bookings.map((b) => (
        <li key={b.id} className="card">
          <div className="section-head">
            <Link to={`/premises/${b.premise.id}`}>
              {b.premise.address.city}, {b.premise.address.street}
            </Link>
            <span className={`status status-${b.status}`}>{en.booking.status[b.status]}</span>
          </div>
          <p>
            {b.date_from} → {b.date_to} · {b.total_price} {en.common.currency}
          </p>
          {actions?.(b)}
        </li>
      ))}
    </ul>
  );
}
