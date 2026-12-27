import type { ReactNode } from "react";

interface Props {
  title: string;
  profile: { username: string; email: string } | undefined;
  children?: ReactNode;
}

/** The header of the admin and moderator pages: the title and who is signed in. */
export function StaffPanel({ title, profile, children }: Props) {
  return (
    <section className="card">
      <h1>{title}</h1>
      {profile && (
        <p className="muted">
          {profile.username} · {profile.email}
        </p>
      )}
      {children}
    </section>
  );
}
