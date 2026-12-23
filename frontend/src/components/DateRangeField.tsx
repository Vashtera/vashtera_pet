import { DayPicker } from "@daypicker/react";
import { enGB } from "@daypicker/react/locale";
import "@daypicker/react/style.css";
import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";

import { en } from "../i18n/en";
import { type DateKey, toIsoDate } from "../lib/dates";
import { formatShortDate } from "../lib/format";

interface Props {
  from: string;
  to: string;
  /** Empty dates to report. */
  missing: DateKey[];
  onChange: (from: string, to: string) => void;
}

/** YYYY-MM-DD as local midnight, the way the calendar counts days. */
function toDate(iso: string): Date | undefined {
  const [year, month, day] = iso.split("-").map(Number);
  return year && month && day ? new Date(year, month - 1, day) : undefined;
}

/**
 * Check-in and check-out as one field with one calendar. The parent form decides
 * which empty dates are errors.
 */
export function DateRangeField({ from, to, missing, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  const id = useId();
  const errorId = `${id}-error`;
  const popupId = `${id}-popup`;
  const t = en.dates;

  const start = toDate(from);
  const end = toDate(to);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const pickingEnd = !!start && !end;
  const text =
    from || to
      ? `${from ? formatShortDate(from) : t.checkIn} – ${to ? formatShortDate(to) : t.checkOut}`
      : "";

  useEffect(() => {
    if (!open) return;
    // After the calendar has taken focus, keep the whole popup clear of the demo badge.
    const frame = requestAnimationFrame(() =>
      popup.current?.scrollIntoView?.({ block: "nearest" }),
    );
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("pointerdown", outside);
    };
  }, [open]);

  function close() {
    setOpen(false);
    input.current?.focus();
  }

  function pick(day: Date) {
    const iso = toIsoDate(day);
    if (pickingEnd) {
      // An earlier day moves the check-in instead.
      if (iso < from) onChange(iso, "");
      else if (iso > from) {
        onChange(from, iso);
        close();
      }
    } else if (!from && to && iso < to) {
      onChange(iso, to);
      close();
    } else onChange(iso, "");
  }

  function onInputKey(e: KeyboardEvent) {
    // Enter would otherwise submit the form.
    if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
    }
  }

  return (
    <div
      ref={root}
      className="date-range"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.preventDefault();
          close();
        }
      }}
      onBlur={(e) => {
        // Tabbing out closes it. Clicks outside are handled above.
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <label>
        {t.legend}
        <input
          ref={input}
          name="dates"
          readOnly
          value={text}
          placeholder={`${t.checkIn} – ${t.checkOut}`}
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-controls={open ? popupId : undefined}
          aria-invalid={missing.length > 0}
          aria-describedby={missing.length > 0 ? errorId : undefined}
          onClick={() => setOpen(true)}
          onKeyDown={onInputKey}
        />
      </label>
      {missing.length > 0 && (
        <p id={errorId} className="error" role="alert">
          {missing.length === 2 ? t.missingBoth : t.missing[missing[0]!]}
        </p>
      )}
      {open && (
        <div ref={popup} id={popupId} className="calendar" role="dialog" aria-label={t.calendar}>
          <p className="calendar-hint" aria-live="polite">
            {pickingEnd ? t.pickEnd(formatShortDate(from)) : t.pickStart}
          </p>
          <DayPicker
            mode="range"
            locale={enGB}
            autoFocus
            selected={{ from: start, to: end }}
            defaultMonth={start ?? today}
            startMonth={today}
            // No past days, and no check-out on the check-in day.
            disabled={pickingEnd ? [{ before: today }, start] : { before: today }}
            onSelect={(_range, day, modifiers) => {
              if (!modifiers.disabled) pick(day);
            }}
          />
          <div className="calendar-actions">
            <button type="button" className="link-button" onClick={() => onChange("", "")}>
              {t.clear}
            </button>
            <button type="button" className="secondary" onClick={close}>
              {t.close}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
