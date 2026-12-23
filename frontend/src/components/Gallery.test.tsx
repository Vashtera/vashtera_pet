import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { en } from "../i18n/en";
import { Gallery } from "./Gallery";

const t = en.photos;
const photos = [1, 2].map((n) => ({ id: String(n), url: `https://s3.test/${n}.webp` }));

it("shows a placeholder without photos", () => {
  render(<Gallery photos={[]} />);
  expect(screen.getByText(t.none)).toBeInTheDocument();
});

it("switches the large photo", () => {
  render(<Gallery photos={photos} />);
  expect(screen.getByAltText(t.position(1, 2))).toHaveAttribute("src", photos[0]?.url);
  fireEvent.click(screen.getByRole("button", { name: t.show(2) }));
  expect(screen.getByAltText(t.position(2, 2))).toHaveAttribute("src", photos[1]?.url);
});

it("shows the placeholder for a photo that cannot be loaded, but not for the next one", () => {
  render(<Gallery photos={photos} />);
  fireEvent.error(screen.getByAltText(t.position(1, 2)));
  expect(screen.getByText(t.broken)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: t.show(2) }));
  expect(screen.getByAltText(t.position(2, 2))).toBeInTheDocument();
});
