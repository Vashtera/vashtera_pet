/** Format a Date as YYYY-MM-DD in the browser's local time zone. */
export function toIsoDate(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function todayIso(): string {
  return toIsoDate(new Date());
}

/** The two halves of a date range, named as the search API names them. */
export type DateKey = "date_from" | "date_to";

/** The dates of a range that are still empty. */
export function emptyDates(from: string | undefined, to: string | undefined): DateKey[] {
  const empty: DateKey[] = [];
  if (!from) empty.push("date_from");
  if (!to) empty.push("date_to");
  return empty;
}

/** The empty date when only one of the two is filled. A range with no dates is complete. */
export function halfEmptyDates(from: string | undefined, to: string | undefined): DateKey[] {
  const empty = emptyDates(from, to);
  return empty.length === 1 ? empty : [];
}

/** The day after a YYYY-MM-DD date ("" if the date is invalid). */
export function nextDay(iso: string): string {
  const ms = Date.parse(`${iso}T00:00:00Z`);
  return Number.isNaN(ms) ? "" : new Date(ms + 86_400_000).toISOString().slice(0, 10);
}

/** Whole nights between two YYYY-MM-DD dates (0 if the range is invalid). */
export function nightsBetween(from: string, to: string): number {
  const ms = Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`);
  return Number.isNaN(ms) ? 0 : Math.max(0, Math.round(ms / 86_400_000));
}

/**
 * Seconds left on a hold. The server sends `secondsLeft` at `receivedAtMs`;
 * we count down from that moment, so the browser's clock is never compared
 * with the server's clock.
 */
export function remainingSeconds(secondsLeft: number, receivedAtMs: number, nowMs: number): number {
  return Math.max(0, Math.ceil(secondsLeft - Math.max(0, nowMs - receivedAtMs) / 1000));
}

/** 905 -> "15:05". */
export function formatClock(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}
