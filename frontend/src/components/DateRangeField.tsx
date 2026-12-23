import { useId } from "react";

import { en } from "../i18n/en";
import { type DateKey, nextDay, todayIso } from "../lib/dates";

interface Props {
  from: string;
  to: string;
  /** Empty dates to highlight. */
  missing: DateKey[];
  onChange: (key: DateKey, value: string) => void;
}

/** Check-in and check-out as one control. The parent form decides which empty dates are errors. */
export function DateRangeField({ from, to, missing, onChange }: Props) {
  const errorId = useId();
  const t = en.dates;

  const input = (key: DateKey, value: string, min: string) => (
    <input
      type="date"
      name={key}
      min={min}
      value={value}
      onChange={(e) => onChange(key, e.target.value)}
      aria-invalid={missing.includes(key)}
      aria-describedby={missing.includes(key) ? errorId : undefined}
    />
  );

  return (
    <fieldset className="date-range">
      <legend className="visually-hidden">{t.legend}</legend>
      <div className="date-range-inputs">
        <label>
          {t.checkIn}
          {input("date_from", from, todayIso())}
        </label>
        <label>
          {t.checkOut}
          {input("date_to", to, from ? nextDay(from) : todayIso())}
        </label>
      </div>
      {missing.length > 0 && (
        <p id={errorId} className="error" role="alert">
          {missing.length === 2 ? t.missingBoth : t.missing[missing[0]!]}
        </p>
      )}
    </fieldset>
  );
}
