import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { en } from "../i18n/en";
import type { Filters } from "../lib/search";
import { dateField, dayButton, pickDays } from "../test-calendar";
import { SearchForm } from "./SearchForm";

function setup(initial: Filters = {}) {
  const onSearch = vi.fn();
  render(<SearchForm initial={initial} onSearch={onSearch} />);
  return {
    onSearch,
    search: () => fireEvent.click(screen.getByRole("button", { name: en.search.submit })),
  };
}

describe("SearchForm dates", () => {
  // The calendar opens on the current month and refuses past days.
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2999, 0, 5));
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("searches without dates", () => {
    const { onSearch, search } = setup();
    search();
    expect(onSearch).toHaveBeenCalledWith({ sort: "created_at", order: "desc" });
  });

  it("searches with both dates", () => {
    const { onSearch, search } = setup();
    pickDays("2999-01-10", "2999-01-12");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(dateField()).toHaveValue("10 Jan – 12 Jan");
    search();
    expect(onSearch).toHaveBeenCalledWith(
      expect.objectContaining({ date_from: "2999-01-10", date_to: "2999-01-12" }),
    );
  });

  it("blocks the search and asks for check-out when only check-in is picked", () => {
    const { onSearch, search } = setup();
    pickDays("2999-01-10");
    search();
    expect(onSearch).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_to);
    expect(dateField()).toBeInvalid();
    expect(dateField()).toHaveFocus();
  });

  it("blocks the search and asks for check-in when a link has only check-out", () => {
    const { onSearch, search } = setup({ date_to: "2999-01-12" });
    search();
    expect(onSearch).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_from);
    expect(dateField()).toBeInvalid();
    expect(dateField()).toHaveFocus();
  });

  it.each([
    ["picking the other date", () => pickDays("2999-01-12")],
    ["clearing the dates", () => fireEvent.click(screen.getByText(en.dates.clear))],
  ])("removes the error after %s", (_name, fix) => {
    const { onSearch, search } = setup();
    pickDays("2999-01-10");
    search();
    pickDays();
    fix();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    search();
    expect(onSearch).toHaveBeenCalledOnce();
  });

  it("shows the error at once when a link carries only one date", () => {
    setup({ date_from: "2999-01-10" });
    expect(dateField()).toBeInvalid();
  });

  it("offers neither past days nor a check-out on the check-in day", () => {
    setup();
    pickDays();
    expect(dayButton("2999-01-04")).toBeDisabled();
    pickDays("2999-01-10");
    // The focused day stays focusable, so it is marked with aria-disabled.
    expect(dayButton("2999-01-10")).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(dayButton("2999-01-10"));
    expect(dateField()).toHaveValue("10 Jan – Check-out");
  });

  it("opens from the keyboard and closes with Escape", () => {
    setup();
    fireEvent.keyDown(dateField(), { key: "Enter" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(document.activeElement).toBe(dayButton("2999-01-05"));
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(dateField()).toHaveFocus();
  });
});
