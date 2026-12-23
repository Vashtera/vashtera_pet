import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import { App } from "./App";
import { DisclaimerGate } from "./components/DisclaimerGate";
import "./fonts.css";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: true } },
});

const root = document.getElementById("root");
if (!root) throw new Error("Root element #root not found");

// The gate wraps the router, so even a deep link shows the disclaimer first.
createRoot(root).render(
  <StrictMode>
    <DisclaimerGate>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </DisclaimerGate>
  </StrictMode>,
);
