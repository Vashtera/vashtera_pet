import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import type { User } from "../api/types";

const put = vi.fn();
vi.mock("../api/client", () => ({ api: { PUT: (...a: unknown[]) => put(...a) } }));

import { en } from "../i18n/en";
import { AvatarEditor } from "./AvatarEditor";

const t = en.avatar;
const me: User = {
  id: "u1",
  username: "ann",
  email: "ann@example.com",
  contact_number: null,
  image_file: null,
  image_path: "/static/profile_pics/default.png",
  balance: "0.00",
  role: "user",
};

function setup(user = me) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AvatarEditor me={user} />
    </QueryClientProvider>,
  );
}

const choose = (label: string, type = "image/png") =>
  fireEvent.change(screen.getByLabelText(label), {
    target: { files: [new File(["x"], "me.png", { type })] },
  });

beforeEach(() => put.mockReset());

it("shows the first letter when there is no avatar, not the unserved default file", () => {
  setup();
  expect(screen.getByText("A")).toBeInTheDocument();
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: t.remove })).not.toBeInTheDocument();
});

it("saves only after the preview is confirmed", async () => {
  put.mockResolvedValue({ data: me, response: new Response(null, { status: 200 }) });
  setup();
  choose(t.add);
  expect(await screen.findByAltText(t.preview)).toBeInTheDocument();
  expect(put).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: t.save }));
  expect(await screen.findByLabelText(t.add)).toBeInTheDocument();
  expect(put).toHaveBeenCalledOnce();
});

it("cancel brings the current avatar back", async () => {
  setup({ ...me, image_file: "a.webp", image_path: "https://s3.test/a.webp" });
  choose(t.change);
  await screen.findByAltText(t.preview);
  fireEvent.click(screen.getByRole("button", { name: t.cancel }));
  expect(screen.getByAltText(t.current)).toHaveAttribute("src", "https://s3.test/a.webp");
});

it("refuses a wrong file type", async () => {
  setup();
  choose(t.add, "image/gif");
  expect(await screen.findByRole("alert")).toHaveTextContent(en.photos.wrongType("me.png"));
});
