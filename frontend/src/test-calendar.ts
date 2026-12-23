import { fireEvent, screen } from "@testing-library/react";

import { en } from "./i18n/en";

/** Drive the date field in tests: open its calendar and click days. */
export const dateField = () => screen.getByLabelText(en.dates.legend);

export function dayButton(iso: string): HTMLElement {
  const button = document.querySelector<HTMLElement>(
    `[data-day="${iso}"]:not([data-outside]) button`,
  );
  if (!button) throw new Error(`No day ${iso} in the open calendar`);
  return button;
}

export function pickDays(...days: string[]) {
  if (!screen.queryByRole("dialog")) fireEvent.click(dateField());
  for (const iso of days) fireEvent.click(dayButton(iso));
}
