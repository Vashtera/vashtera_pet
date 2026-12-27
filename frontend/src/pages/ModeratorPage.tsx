import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { api } from "../api/client";
import { unwrap } from "../api/errors";
import { ErrorText } from "../components/ErrorText";
import { StaffPanel } from "../components/StaffPanel";
import { en } from "../i18n/en";
import { isModerator, useMe } from "../lib/auth";

/** Entry page of a moderator. The server checks the role as well. */
export function ModeratorPage() {
  const { data: me } = useMe();
  const allowed = isModerator(me);
  const profile = useQuery({
    queryKey: ["moderator-profile", me?.id],
    enabled: allowed,
    queryFn: async () => unwrap(await api.GET("/api/users/moderator")),
  });

  if (!allowed) return <p>{en.notFound}</p>;

  return (
    <>
      <StaffPanel title={en.staff.moderatorTitle} profile={profile.data}>
        <Link to="/moderation" className="button">
          {en.staff.viewPending}
        </Link>
      </StaffPanel>
      <ErrorText error={profile.error} />
    </>
  );
}
