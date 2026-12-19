/** An error response from the API, with the FastAPI `detail` text. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
  }
}

/** Turn a FastAPI error body (`detail` is a string or a list of validation errors) into text. */
export function detailOf(body: unknown): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const { detail } = body as { detail: unknown };
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item: unknown) =>
          typeof item === "object" && item !== null && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : "",
        )
        .filter(Boolean)
        .join("; ");
    }
  }
  return "";
}

interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Return `data` of a successful call or throw an ApiError. */
export function unwrap<T>({ data, error, response }: Result<T>): T {
  if (!response.ok || data === undefined) {
    throw new ApiError(response.status, detailOf(error));
  }
  return data;
}

/** For calls without a response body (204 or an empty 200): throw an ApiError on failure. */
export function check({ error, response }: Result<unknown>): void {
  if (!response.ok) throw new ApiError(response.status, detailOf(error));
}
