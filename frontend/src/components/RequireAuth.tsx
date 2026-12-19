import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";

import { en } from "../i18n/en";
import { useMe } from "../lib/auth";

/** Render the children for signed-in users; send guests to sign-in and back. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { data: me, isPending } = useMe();
  const location = useLocation();

  if (isPending) return <p className="muted">{en.common.loading}</p>;
  if (!me) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/sign-in?next=${next}`} replace />;
  }
  return children;
}
