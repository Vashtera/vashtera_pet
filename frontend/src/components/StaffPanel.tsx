import { Link } from "react-router";

import { en } from "../i18n/en";

interface Props {
  title: string;
  profile: { username: string; email: string } | undefined;
}

/** The part that the admin and moderator pages share: who is signed in and the queue. */
export function StaffPanel({ title, profile }: Props) {
  return (
    <section className="card">
      <h1>{title}</h1>
      {profile && (
        <p className="muted">
          {profile.username} · {profile.email}
        </p>
      )}
      <Link to="/moderation" className="button">
        {en.staff.viewPending}
      </Link>
    </section>
  );
}
