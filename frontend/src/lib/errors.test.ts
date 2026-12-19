import { describe, expect, it } from "vitest";

import { ApiError, check, detailOf, unwrap } from "../api/errors";

const response = (status: number) => new Response(null, { status });

describe("detailOf", () => {
  it("reads a string detail", () => {
    expect(detailOf({ detail: "Dates are taken" })).toBe("Dates are taken");
  });

  it("joins validation messages", () => {
    expect(detailOf({ detail: [{ msg: "a" }, { msg: "b" }] })).toBe("a; b");
  });

  it("returns an empty string for unknown bodies", () => {
    expect(detailOf(undefined)).toBe("");
  });
});

describe("unwrap / check", () => {
  it("returns data on success", () => {
    expect(unwrap({ data: 1, response: response(200) })).toBe(1);
  });

  it("throws ApiError with status and detail", () => {
    expect(() => unwrap({ error: { detail: "nope" }, response: response(409) })).toThrow(ApiError);
    try {
      check({ error: { detail: "nope" }, response: response(409) });
    } catch (e) {
      expect((e as ApiError).status).toBe(409);
      expect((e as ApiError).message).toBe("nope");
    }
  });
});
