import { type FormEvent, useState } from "react";

import { PREMISE_TYPES } from "../api/types";
import { en } from "../i18n/en";
import { todayIso } from "../lib/dates";
import type { Filters } from "../lib/search";

interface Props {
  initial: Filters;
  onSearch: (filters: Filters) => void;
}

/** Search filters. Submitting always sets a sort, so an empty search means "show all". */
export function SearchForm({ initial, onSearch }: Props) {
  const [values, setValues] = useState<Filters>(initial);
  const t = en.search;

  const bind = (key: keyof Filters) => ({
    value: values[key] ?? "",
    onChange: (e: { target: { value: string } }) => setValues({ ...values, [key]: e.target.value }),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    const filters: Filters = { sort: "created_at", order: "desc" };
    for (const [key, value] of Object.entries(values)) {
      if (value?.trim()) filters[key as keyof Filters] = value.trim();
    }
    onSearch(filters);
  }

  return (
    <form className="card form-grid" onSubmit={submit}>
      <label>
        {t.city}
        <input {...bind("city")} />
      </label>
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
      <label>
        {t.dateFrom}
        <input type="date" min={todayIso()} {...bind("date_from")} />
      </label>
      <label>
        {t.dateTo}
        <input type="date" min={values.date_from || todayIso()} {...bind("date_to")} />
      </label>
      <label>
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
          <option value="views:desc">{t.sortViews}</option>
        </select>
      </label>
      <div className="form-actions">
        <button type="submit">{t.submit}</button>
      </div>
    </form>
  );
}
