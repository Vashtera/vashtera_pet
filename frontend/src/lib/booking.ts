import type { BookingStatus } from "../api/types";
import { en } from "../i18n/en";

export type BookingView =
  "holding" | "timed-out" | "confirmed" | "completed" | "cancelled" | "expired";

/**
 * Which state the booking page shows. A pending booking whose countdown reached
 * zero is "timed-out": the page stops offering Pay without waiting for the server
 * (the server still re-checks expires_at when pay is called).
 */
export function bookingView(status: BookingStatus, remaining: number): BookingView {
  if (status === "pending") return remaining > 0 ? "holding" : "timed-out";
  if (status === "expired") return "expired";
  return status;
}

/** True if cancelling a paid booking today still gives a full refund (before the check-in date). */
export function refundsInFull(dateFrom: string, todayIso: string): boolean {
  return todayIso < dateFrom; // ISO dates compare correctly as text
}

/** What cancelling a paid booking today does with the money, as text for the renter. */
export function cancelRefundNote(dateFrom: string, todayIso: string): string {
  return refundsInFull(dateFrom, todayIso) ? en.myBookings.refundBefore : en.myBookings.refundAfter;
}
