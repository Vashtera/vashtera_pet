import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, Outlet, useNavigate } from "react-router";

import { api } from "../api/client";
import { check } from "../api/errors";
import { en } from "../i18n/en";
import { ME_KEY, useMe } from "../lib/auth";

/** Header with navigation and the account area, plus the routed page below it. */
export function Layout() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const signOut = useMutation({
    mutationFn: async () => check(await api.POST("/api/users/auth/sign-out")),
    onSuccess: async () => {
      // Drop everything that belongs to the previous user.
      queryClient.clear();
      queryClient.setQueryData(ME_KEY, null);
      await navigate("/");
    },
  });

  return (
    <>
      <header className="header">
        <div className="container header-inner">
          <Link to="/" className="logo">
            {en.appName}
          </Link>
          <nav className="nav">
            {me ? (
              <>
                <Link to="/my/bookings">{en.nav.myBookings}</Link>
                <Link to="/landlord">{en.nav.landlord}</Link>
                <Link to="/top-up" className="balance">
                  {en.nav.balance}: {me.balance} {en.common.currency}
                </Link>
                <span className="muted">{me.username}</span>
                <button className="link-button" onClick={() => signOut.mutate()}>
                  {en.nav.signOut}
                </button>
              </>
            ) : (
              <>
                <Link to="/sign-in">{en.nav.signIn}</Link>
                <Link to="/sign-up">{en.nav.signUp}</Link>
              </>
            )}
          </nav>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
    </>
  );
}
