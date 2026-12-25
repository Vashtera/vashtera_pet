import { Link } from "react-router";

import type { Booking } from "../api/types";
import { en } from "../i18n/en";
import { formatDate, formatMoney, premiseTitle } from "../lib/format";
import { ArchivedLabel } from "./ArchivedLabel";
import { Photo } from "./Photo";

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
        <li key={b.id} className="card booking-row">
          <Photo url={b.premise.photos?.[0]?.url} alt="" />
          <div>
            <div className="section-head">
              <span>
                <Link to={`/premises/${b.premise.id}`}>{premiseTitle(b.premise)}</Link>{" "}
                <ArchivedLabel status={b.premise.status} />
              </span>
              <span className={`status status-${b.status}`}>{en.booking.status[b.status]}</span>
            </div>
            <p className="muted">
              {b.premise.address.city}, {b.premise.address.street}
            </p>
            <p>
              {formatDate(b.date_from)} to {formatDate(b.date_to)},{" "}
              <strong>
                {formatMoney(b.total_price)} {en.common.currency}
              </strong>
            </p>
            {actions?.(b)}
          </div>
        </li>
      ))}
    </ul>
  );
}
