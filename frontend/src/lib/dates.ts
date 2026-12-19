/** Format a Date as YYYY-MM-DD in the browser's local time zone. */
export function toIsoDate(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export function todayIso(): string {
  return toIsoDate(new Date());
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
