/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the API. Empty (default) means same origin: Vite/nginx proxy /api. */
  readonly VITE_API_BASE_URL?: string;
}
