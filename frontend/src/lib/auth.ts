import { useQuery } from "@tanstack/react-query";

import { api } from "../api/client";
import { unwrap } from "../api/errors";
import type { User } from "../api/types";

/** Query key of the current user; invalidate it after balance changes. */
export const ME_KEY = ["me"] as const;

/** The signed-in user, `null` for guests (401), `undefined` while loading. */
export function useMe() {
  return useQuery<User | null>({
    queryKey: ME_KEY,
    queryFn: async () => {
      const result = await api.GET("/api/users/me");
      if (result.response.status === 401) return null;
      return unwrap(result);
    },
    staleTime: 60_000,
    retry: false,
  });
}

/** The same rule as `CurrentAdmin` in the backend. */
export function isAdmin(user: User | null | undefined): boolean {
  return user?.role === "admin";
}

/** The same rule as `CurrentModerator` in the backend: only this role, not admins. */
export function isModerator(user: User | null | undefined): boolean {
  return user?.role === "moderator";
}
