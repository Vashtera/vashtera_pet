import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In development the browser talks to Vite only; Vite forwards /api to the
// backend. The API is therefore same-origin, so the httpOnly auth cookie works
// without CORS. Production does the same with nginx (see nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: process.env.VITE_DEV_PROXY_TARGET ?? "http://localhost:8000" },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    globals: false,
  },
});
