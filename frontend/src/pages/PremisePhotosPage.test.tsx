import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PremisePhoto } from "../api/types";

const get = vi.fn();
const post = vi.fn();
const del = vi.fn();
vi.mock("../api/client", () => ({
  api: {
    GET: (...a: unknown[]) => get(...a),
    POST: (...a: unknown[]) => post(...a),
    DELETE: (...a: unknown[]) => del(...a),
  },
}));

import { en } from "../i18n/en";
import { PremisePhotosPage } from "./PremisePhotosPage";

const t = en.photos;
let photos: PremisePhoto[];

const photo = (n: number): PremisePhoto => ({ id: `ph${n}`, url: `https://s3.test/${n}.webp` });
const jpeg = (name: string, size = 10) =>
  new File([new Uint8Array(size)], name, { type: "image/jpeg" });
const ok = (data: unknown, status = 200) => ({ data, response: new Response(null, { status }) });

async function openPage() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/landlord/premises/p1/photos"]}>
        <Routes>
          <Route path="landlord/premises/:id/photos" element={<PremisePhotosPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { level: 1 });
}

const choose = (...files: File[]) =>
  fireEvent.change(screen.getByLabelText(t.choose), { target: { files } });

beforeEach(() => {
  photos = [];
  for (const mock of [get, post, del]) mock.mockReset();
  get.mockImplementation(() =>
    Promise.resolve(ok([{ id: "p1", address: { street: "Main", city: "Aktobe" }, photos }])),
  );
});

describe("PremisePhotosPage", () => {
  it("shows a preview first and uploads only after the button, in order", async () => {
    post.mockImplementation((_path, options) => {
      const file = (options.bodySerializer() as FormData).get("file") as File;
      photos = [...photos, { id: file.name, url: `https://s3.test/${file.name}` }];
      return Promise.resolve(ok(photos.at(-1), 201));
    });
    await openPage();
    choose(jpeg("a.jpg"), jpeg("b.jpg"));
    expect((await screen.findByAltText("a.jpg")).getAttribute("src")).toMatch(/^data:image\/jpeg/);
    expect(post).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: t.upload(2) }));
    expect(await screen.findByAltText(t.position(2, 2))).toHaveAttribute(
      "src",
      "https://s3.test/b.jpg",
    );
    expect(photos.map((p) => p.id)).toEqual(["a.jpg", "b.jpg"]);
    await waitFor(() => expect(screen.queryByText(t.drafts)).not.toBeInTheDocument());
  });

  it("keeps a refused file with the server's reason and uploads the rest", async () => {
    post
      .mockResolvedValueOnce({
        error: { detail: "Not an image" },
        response: new Response(null, { status: 415 }),
      })
      .mockResolvedValueOnce(ok(photo(1), 201));
    await openPage();
    choose(jpeg("bad.jpg"), jpeg("good.jpg"));
    fireEvent.click(await screen.findByRole("button", { name: t.upload(2) }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not an image");
    await waitFor(() => expect(screen.queryByAltText("good.jpg")).not.toBeInTheDocument());
    expect(screen.getByAltText("bad.jpg")).toBeInTheDocument();
  });

  it("refuses wrong types and files over 5 MB without a request", async () => {
    await openPage();
    choose(new File(["x"], "doc.pdf", { type: "application/pdf" }), jpeg("big.jpg", 5242881));
    const alerts = (await screen.findAllByRole("alert")).map((a) => a.textContent);
    expect(alerts).toEqual([t.wrongType("doc.pdf"), t.tooLarge("big.jpg")]);
    expect(screen.queryByText(t.drafts)).not.toBeInTheDocument();
  });

  it("takes only as many files as there is room for", async () => {
    photos = Array.from({ length: 9 }, (_, i) => photo(i));
    await openPage();
    choose(jpeg("a.jpg"), jpeg("b.jpg"));
    expect(await screen.findByAltText("a.jpg")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(t.limit(10));
    expect(screen.queryByAltText("b.jpg")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(t.choose)).not.toBeInTheDocument();
  });

  it("deletes a photo only after a confirmation", async () => {
    photos = [photo(1), photo(2)];
    del.mockImplementation(() => {
      photos = [photo(2)];
      return Promise.resolve(ok(undefined, 204));
    });
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    await openPage();
    const button = screen.getByRole("button", { name: t.deleteNumber(1) });
    fireEvent.click(button);
    expect(del).not.toHaveBeenCalled();
    fireEvent.click(button);
    expect(await screen.findByAltText(t.position(1, 1))).toHaveAttribute("src", photo(2).url);
    expect(del.mock.calls[0]?.[1]).toEqual({
      params: { path: { premise_id: "p1", photo_id: "ph1" } },
    });
    confirm.mockRestore();
  });
});
