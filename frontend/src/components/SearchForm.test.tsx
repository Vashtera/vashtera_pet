import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { en } from "../i18n/en";
import type { Filters } from "../lib/search";
import { SearchForm } from "./SearchForm";

function setup(initial: Filters = {}) {
  const onSearch = vi.fn();
  render(<SearchForm initial={initial} onSearch={onSearch} />);
  return {
    onSearch,
    checkIn: screen.getByLabelText(en.dates.checkIn),
    checkOut: screen.getByLabelText(en.dates.checkOut),
    search: () => fireEvent.click(screen.getByRole("button", { name: en.search.submit })),
  };
}

const setDate = (input: HTMLElement, value: string) =>
  fireEvent.change(input, { target: { value } });

describe("SearchForm dates", () => {
  it("searches without dates", () => {
    const { onSearch, search } = setup();
    search();
    expect(onSearch).toHaveBeenCalledWith({ sort: "created_at", order: "desc" });
  });

  it("searches with both dates", () => {
    const { onSearch, checkIn, checkOut, search } = setup();
    setDate(checkIn, "2999-01-10");
    setDate(checkOut, "2999-01-12");
    search();
    expect(onSearch).toHaveBeenCalledWith(
      expect.objectContaining({ date_from: "2999-01-10", date_to: "2999-01-12" }),
    );
  });

  it("blocks the search and marks check-out when only check-in is filled", () => {
    const { onSearch, checkIn, checkOut, search } = setup();
    setDate(checkIn, "2999-01-10");
    search();
    expect(onSearch).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_to);
    expect(checkOut).toBeInvalid();
    expect(checkOut).toHaveFocus();
    expect(checkIn).toBeValid();
  });

  it("blocks the search and marks check-in when only check-out is filled", () => {
    const { onSearch, checkIn, checkOut, search } = setup();
    setDate(checkOut, "2999-01-12");
    search();
    expect(onSearch).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(en.dates.missing.date_from);
    expect(checkIn).toBeInvalid();
    expect(checkIn).toHaveFocus();
  });

  it.each([
    ["filling the empty date", "checkOut", "2999-01-12"],
    ["clearing the other date", "checkIn", ""],
  ] as const)("removes the error after %s", (_name, field, value) => {
    const form = setup();
    setDate(form.checkIn, "2999-01-10");
    form.search();
    setDate(form[field], value);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    form.search();
    expect(form.onSearch).toHaveBeenCalledOnce();
  });

  it("shows the error at once when a link carries only one date", () => {
    const { checkOut } = setup({ date_from: "2999-01-10" });
    expect(checkOut).toBeInvalid();
  });

  it("does not offer a check-out on the check-in day", () => {
    const { checkIn, checkOut } = setup();
    setDate(checkIn, "2999-01-31");
    expect(checkOut).toHaveAttribute("min", "2999-02-01");
  });
});
