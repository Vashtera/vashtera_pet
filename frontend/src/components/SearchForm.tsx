import { type FormEvent, useId, useState } from "react";

import { PREMISE_TYPES } from "../api/types";
import { en } from "../i18n/en";
import { type DateKey, halfEmptyDates } from "../lib/dates";
import { focusField } from "../lib/forms";
import type { Filters } from "../lib/search";
import { DateRangeField } from "./DateRangeField";

interface Props {
  initial: Filters;
  onSearch: (filters: Filters) => void;
  /** On the results view the sort stays visible next to the search bar. */
  showSort?: boolean;
}

const PANEL_KEYS = [
  "district",
  "premise_type",
  "price_min",
  "price_max",
  "rooms_min",
  "area_min",
] as const;

/** Search filters. Submitting always sets a sort, so an empty search means "show all". */
export function SearchForm({ initial, onSearch, showSort = false }: Props) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const [values, setValues] = useState<Filters>(initial);
  // A link can carry a single date, so the check also runs on the initial values.
  const [missing, setMissing] = useState<DateKey[]>(() =>
    halfEmptyDates(initial.date_from, initial.date_to),
  );
  const t = en.search;

  const bind = (key: keyof Filters) => ({
    value: values[key] ?? "",
    onChange: (e: { target: { value: string } }) => setValues({ ...values, [key]: e.target.value }),
  });

  function changeDate(key: DateKey, value: string) {
    const next = { ...values, [key]: value };
    setValues(next);
    // Clear a shown error once it is fixed. A new one appears only on submit.
    if (halfEmptyDates(next.date_from, next.date_to).length === 0) setMissing([]);
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const empty = halfEmptyDates(values.date_from, values.date_to);
    setMissing(empty);
    if (empty[0]) {
      focusField(e.currentTarget, empty[0]);
      return;
    }
    const filters: Filters = { sort: "created_at", order: "desc" };
    for (const [key, value] of Object.entries(values)) {
      if (value?.trim()) filters[key as keyof Filters] = value.trim();
    }
    onSearch(filters);
  }

  const active = PANEL_KEYS.filter((key) => values[key]?.trim()).length;

  const sortField = (
    <label className="sort">
      {t.sort}
      <select
        value={`${values.sort ?? "created_at"}:${values.order ?? "desc"}`}
        onChange={(e) => {
          const [sort, order] = e.target.value.split(":");
          setValues({ ...values, sort, order });
        }}
      >
        <option value="created_at:desc">{t.sortNewest}</option>
        <option value="price:asc">
          {t.sortPrice} ({t.orderAsc})
        </option>
        <option value="price:desc">
          {t.sortPrice} ({t.orderDesc})
        </option>
      </select>
    </label>
  );

  return (
    <form
      className="search"
      aria-label={t.formName}
      onSubmit={submit}
      // A wrong value in the closed panel would block the submit without a visible reason.
      onInvalidCapture={() => setOpen(true)}
    >
      <div className="search-bar">
        <label className="search-city">
          {t.city}
          <input {...bind("city")} />
        </label>
        <DateRangeField
          from={values.date_from ?? ""}
          to={values.date_to ?? ""}
          missing={missing}
          onChange={changeDate}
        />
        <button
          type="button"
          className="more"
          aria-expanded={open}
          aria-controls={panelId}
          onClick={() => setOpen(!open)}
        >
          {open ? t.fewer : t.more}
          {active > 0 && <span className="count">{active}</span>}
        </button>
        <button type="submit" className="go">
          {t.submit}
        </button>
      </div>
      <div id={panelId} className="search-panel" hidden={!open}>
        <label>
          {t.district}
          <input {...bind("district")} />
        </label>
        <label>
          {t.type}
          <select {...bind("premise_type")}>
            <option value="">{t.anyType}</option>
            {PREMISE_TYPES.map((type) => (
              <option key={type} value={type}>
                {en.premiseTypes[type]}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t.priceMin}
          <input type="number" min="0" step="any" {...bind("price_min")} />
        </label>
        <label>
          {t.priceMax}
          <input type="number" min="0" step="any" {...bind("price_max")} />
        </label>
        <label>
          {t.roomsMin}
          <input type="number" min="0" step="1" {...bind("rooms_min")} />
        </label>
        <label>
          {t.areaMin}
          <input type="number" min="0" step="any" {...bind("area_min")} />
        </label>
        {!showSort && sortField}
      </div>
      {showSort && <div className="search-tools">{sortField}</div>}
    </form>
  );
}
