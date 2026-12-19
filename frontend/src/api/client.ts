import createClient from "openapi-fetch";

import type { paths } from "./schema";

/**
 * Typed API client. Request and response types come from schema.d.ts, which is
 * generated from FastAPI's /openapi.json (`npm run api:gen`).
 * The auth token lives in an httpOnly cookie that the browser sends by itself,
 * so no token handling is needed here.
 */
export const api = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_BASE_URL ?? "",
  credentials: "include",
});
