import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";

import type { ShortPremise } from "../api/types";
import { en } from "../i18n/en";
import { PremiseCard, ViewedCard } from "./PremiseCard";

const premise = (status: string): ShortPremise => ({
  id: "p1",
  views: 0,
  created_at: "2026-01-01T00:00:00Z",
  status,
  premise_type: "apartments",
  feature: { floor: 1, area: 40, rooms: 2, price: "100.00" },
  address: { street: "Main", city: "Aktobe", district: "Center" },
  photos: [],
});

it.each([PremiseCard, ViewedCard])("marks only archived premises", (Card) => {
  const card = (status: string) => (
    <MemoryRouter>
      <Card premise={premise(status)} />
    </MemoryRouter>
  );
  const { rerender } = render(card("archived"));
  expect(screen.getByText(en.premise.archived)).toBeInTheDocument();
  rerender(card("available"));
  expect(screen.queryByText(en.premise.archived)).not.toBeInTheDocument();
});

it.each([
  ["pending", en.premise.awaitingApproval],
  ["cancelled", en.premise.rejected],
])("tells the owner that a %s premise is: %s", (status, label) => {
  render(
    <MemoryRouter>
      <PremiseCard premise={premise(status)} />
    </MemoryRouter>,
  );
  expect(screen.getByText(label)).toBeInTheDocument();
});
