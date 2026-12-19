import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { resetAcknowledgementForTests } from "../lib/acknowledgement";
import { DisclaimerGate } from "./DisclaimerGate";

const app = <p>app content</p>;

beforeEach(() => {
  window.sessionStorage.clear();
  resetAcknowledgementForTests();
  vi.restoreAllMocks();
});

describe("DisclaimerGate", () => {
  it("shows the dialog first and keeps the app out of the page", () => {
    render(<DisclaimerGate>{app}</DisclaimerGate>);
    const dialog = screen.getByRole("dialog", { name: /demo project/i });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog).toHaveAccessibleDescription(/fictional/i);
    expect(screen.queryByText("app content")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /i understand/i })).toHaveFocus();
  });

  it("is not dismissed by Escape, Tab or a backdrop click", async () => {
    const user = userEvent.setup();
    render(<DisclaimerGate>{app}</DisclaimerGate>);
    await user.keyboard("{Escape}{Tab}");
    await user.click(document.querySelector(".gate-backdrop") as HTMLElement);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("button")).toHaveFocus();
  });

  it("opens the app after OK, shows the badge and remembers the choice", async () => {
    const user = userEvent.setup();
    const first = render(<DisclaimerGate>{app}</DisclaimerGate>);
    await user.click(screen.getByRole("button", { name: /i understand/i }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText("app content")).toBeInTheDocument();
    expect(screen.getByText(/fictional data/i)).toBeInTheDocument();
    first.unmount();

    // A new page load in the same session: no dialog.
    render(<DisclaimerGate>{app}</DisclaimerGate>);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("does not crash when storage throws", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    const user = userEvent.setup();
    render(<DisclaimerGate>{app}</DisclaimerGate>);
    await user.click(screen.getByRole("button", { name: /i understand/i }));
    expect(screen.getByText("app content")).toBeInTheDocument();
  });
});
