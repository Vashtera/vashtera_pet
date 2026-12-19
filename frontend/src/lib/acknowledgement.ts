/**
 * Remembers that the visitor accepted the demo disclaimer.
 *
 * sessionStorage means the dialog shows again in every new browser session.
 * To remember longer, change `STORE` to `localStorage` (the only line to edit).
 * Storage can throw (private mode, blocked cookies), so every access is wrapped
 * and the answer is also kept in memory for the life of the page.
 */
const KEY = "vashtera.disclaimer.accepted";
const STORE = (): Storage => window.sessionStorage;

let inMemory = false;

export function isAcknowledged(): boolean {
  if (inMemory) return true;
  try {
    return STORE().getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function acknowledge(): void {
  inMemory = true;
  try {
    STORE().setItem(KEY, "1");
  } catch {
    // Storage is unavailable: the in-memory flag above is the fallback.
  }
}

/** Test helper: forget the in-memory flag. */
export function resetAcknowledgementForTests(): void {
  inMemory = false;
}
