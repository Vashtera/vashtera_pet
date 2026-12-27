import { useMutation, useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api } from "../api/client";
import { check, unwrap } from "../api/errors";
import { ErrorText } from "../components/ErrorText";
import { StaffPanel } from "../components/StaffPanel";
import { en } from "../i18n/en";
import { isAdmin, useMe } from "../lib/auth";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

/** Entry page of an admin. The server checks the role as well. */
export function AdminPage() {
  const { data: me } = useMe();
  const allowed = isAdmin(me);
  const profile = useQuery({
    queryKey: ["admin-profile", me?.id],
    enabled: allowed,
    queryFn: async () => unwrap(await api.GET("/api/users/admin")),
  });

  if (!me || !allowed) return <p>{en.notFound}</p>;

  return (
    <>
      <StaffPanel title={en.staff.adminTitle} profile={profile.data} />
      <ErrorText error={profile.error} />
      <GrantModerator ownId={me.id} />
    </>
  );
}

/** Takes a user ID until there is a user search. */
function GrantModerator({ ownId }: { ownId: string }) {
  const [userId, setUserId] = useState("");
  const t = en.staff;

  const grant = useMutation({
    mutationFn: async (id: string) =>
      check(
        await api.PATCH("/api/users/admin/update-role", { params: { query: { user_id: id } } }),
      ),
    onSuccess: () => setUserId(""),
  });

  // The server would turn the admin into a moderator, and nothing can undo that.
  const own = userId.trim().toLowerCase() === ownId.toLowerCase();

  function submit(e: FormEvent) {
    e.preventDefault();
    const id = userId.trim();
    if (!own && window.confirm(t.confirmGrant(id))) grant.mutate(id);
  }

  return (
    <form className="card form-narrow" onSubmit={submit}>
      <h2>{t.grantTitle}</h2>
      <label>
        {t.userId}
        <input
          required
          pattern={UUID_PATTERN}
          title={t.userIdHint}
          autoComplete="off"
          value={userId}
          onChange={(e) => {
            setUserId(e.target.value);
            grant.reset();
          }}
        />
      </label>
      {own && (
        <p className="error" role="alert">
          {t.ownId}
        </p>
      )}
      <ErrorText error={grant.error} />
      {grant.isSuccess && <p role="status">{t.granted}</p>}
      <button type="submit" disabled={own || grant.isPending}>
        {t.grant}
      </button>
    </form>
  );
}
