import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, Outlet, useNavigate } from "react-router";

import { api } from "../api/client";
import { check } from "../api/errors";
import { en } from "../i18n/en";
import { ME_KEY, isAdmin, isModerator, useMe } from "../lib/auth";
import { formatMoney } from "../lib/format";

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
            <svg width="28" height="28" viewBox="0 0 30 30" aria-hidden="true">
              <circle cx="15" cy="15" r="15" fill="#0b6e69" />
              <circle cx="15" cy="12" r="5" fill="#f2b544" />
              <path d="M2 21c8-6 17 2 26-2a15 15 0 0 1-26 2z" fill="#fff" />
            </svg>
            {en.appName}
          </Link>
          <nav className="nav">
            {me ? (
              <>
                <Link to="/my/bookings">{en.nav.myBookings}</Link>
                <Link to="/landlord">{en.nav.landlord}</Link>
                {isModerator(me) && (
                  <>
                    <Link to="/moderator">{en.nav.moderator}</Link>
                    <Link to="/moderation">{en.nav.moderation}</Link>
                  </>
                )}
                {isAdmin(me) && <Link to="/admin">{en.nav.admin}</Link>}
                <Link to="/top-up" className="balance">
                  {en.nav.balance}: {formatMoney(me.balance)} {en.common.currency}
                </Link>
                <Link to="/profile">{me.username}</Link>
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
