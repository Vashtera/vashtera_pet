import { useId, useState } from "react";

import { en } from "../i18n/en";
import { describeSearch } from "../lib/format";
import { type Filters, filtersFromHistory } from "../lib/search";

const SHOWN_SEARCHES = 4;
const SHOWN_FILTERS = 3;

/** The last searches as one row of chips. A chip applies all its filters. */
export function SearchHistory({
  entries,
  onApply,
}: {
  entries: Record<string, unknown>[];
  onApply: (filters: Filters) => void;
}) {
  const id = useId();
  // The tooltip lives outside the scrolling row, which would clip it.
  const [tip, setTip] = useState<{ index: number; left: number }>();

  const chips = entries.slice(0, SHOWN_SEARCHES).map((entry) => {
    const filters = filtersFromHistory(entry);
    const parts = describeSearch(filters);
    return { filters, parts: parts.length ? parts : [en.search.allPremises] };
  });
  const tipChip = tip && chips[tip.index];

  function show(index: number, chip: HTMLElement) {
    const row = chip.closest("ul");
    const width = row?.clientWidth ?? 0;
    const left = chip.offsetLeft - (row?.scrollLeft ?? 0);
    setTip({ index, left: Math.max(0, Math.min(left, width - 260)) });
  }

  return (
    <div className="history" onKeyDown={(e) => e.key === "Escape" && setTip(undefined)}>
      <ul className="chips" onScroll={() => setTip(undefined)}>
        {chips.map(({ filters, parts }, index) => {
          const rest = parts.length - SHOWN_FILTERS;
          return (
            <li key={index}>
              <button
                type="button"
                className="chip"
                aria-describedby={`${id}-${index}`}
                onClick={() => onApply(filters)}
                onMouseEnter={(e) => show(index, e.currentTarget)}
                onMouseLeave={() => setTip(undefined)}
                onFocus={(e) => show(index, e.currentTarget)}
                onBlur={() => setTip(undefined)}
              >
                {parts.slice(0, SHOWN_FILTERS).join(" · ")}
                {rest > 0 && <span className="chip-more">+{rest}</span>}
              </button>
              <span id={`${id}-${index}`} hidden>
                {parts.join(", ")}
              </span>
            </li>
          );
        })}
      </ul>
      {tipChip && (
        <div className="tooltip" role="presentation" style={{ left: tip.left }}>
          <strong>{en.search.tipTitle}</strong>
          <ul>
            {tipChip.parts.map((part) => (
              <li key={part}>{part}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
