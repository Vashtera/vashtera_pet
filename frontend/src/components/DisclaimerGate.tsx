import { type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react";

import { en } from "../i18n/en";
import { acknowledge, isAcknowledged } from "../lib/acknowledgement";

/**
 * Blocks the whole app behind a "this is a demo" dialog.
 *
 * Until the visitor accepts, `children` (the router and everything it would
 * fetch) is not rendered at all. That is stricter than `inert`: a deep link such
 * as /book?... cannot create a booking hold before the visitor has seen the notice.
 */
export function DisclaimerGate({ children }: { children: ReactNode }) {
  const [accepted, setAccepted] = useState(isAcknowledged);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const previousFocus = useRef<Element | null>(null);

  useEffect(() => {
    if (accepted) return;
    previousFocus.current = document.activeElement;
    buttonRef.current?.focus();
  }, [accepted]);

  function accept() {
    acknowledge();
    setAccepted(true);
    // The dialog is gone; give focus back to where it was, if that still exists.
    const element = previousFocus.current;
    if (element instanceof HTMLElement && element.isConnected && element !== document.body) {
      element.focus();
    }
  }

  // Escape must not dismiss. Tab is trapped: the button is the only focusable element.
  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape" || event.key === "Tab") {
      event.preventDefault();
      buttonRef.current?.focus();
    }
  }

  if (!accepted) {
    return (
      <div
        className="gate-backdrop"
        onKeyDown={onKeyDown}
        // Clicking outside the button must not move focus out of the dialog.
        onMouseDown={(e) => {
          if (e.target !== buttonRef.current) e.preventDefault();
        }}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="gate-title"
          aria-describedby="gate-text"
          className="gate-dialog"
        >
          <h1 id="gate-title">{en.gate.title}</h1>
          <p id="gate-text">{en.gate.text}</p>
          <button ref={buttonRef} onClick={accept}>
            {en.gate.accept}
          </button>
        </div>
      </div>
    );
  }

  return (
    <>
      {children}
      <footer className="demo-badge">{en.gate.badge}</footer>
    </>
  );
}
