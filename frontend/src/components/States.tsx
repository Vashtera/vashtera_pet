import type { ReactNode } from "react";

import { en } from "../i18n/en";

/** Grey placeholders while data loads; screen readers get the text. */
export function Loading({ cards = 0 }: { cards?: number }) {
  return (
    <div className="loading">
      <p className={cards ? "visually-hidden" : "muted"}>{en.common.loading}</p>
      {cards > 0 && (
        <div className="grid" aria-hidden="true">
          {Array.from({ length: cards }, (_, i) => (
            <div key={i} className="skeleton" />
          ))}
        </div>
      )}
    </div>
  );
}

/** Nothing to show, with an optional way forward. */
export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <p>{children}</p>
      {action}
    </div>
  );
}
