import { Link } from "react-router";

import { AvatarEditor } from "../components/AvatarEditor";
import { en } from "../i18n/en";
import { useMe } from "../lib/auth";
import { formatMoney } from "../lib/format";

/** Account data of the signed-in user. The route is guarded by RequireAuth. */
export function ProfilePage() {
  const { data: me } = useMe();
  const t = en.profile;
  if (!me) return null;

  return (
    <section className="card profile">
      <h1>{t.title}</h1>
      <AvatarEditor me={me} />
      <dl className="summary">
        <dt>{en.auth.username}</dt>
        <dd>{me.username}</dd>
        <dt>{en.auth.email}</dt>
        <dd>{me.email}</dd>
        {me.contact_number && (
          <>
            <dt>{en.auth.contact}</dt>
            <dd>{me.contact_number}</dd>
          </>
        )}
        <dt>{en.nav.balance}</dt>
        <dd>
          {formatMoney(me.balance)} {en.common.currency} <Link to="/top-up">{en.nav.topUp}</Link>
        </dd>
      </dl>
      <ul className="profile-links">
        <li>
          <Link to="/my/bookings">{en.nav.myBookings}</Link>
        </li>
        <li>
          <Link to="/landlord">{en.nav.landlord}</Link>
        </li>
        <li>
          <Link to="/profile/password">{en.password.changeTitle}</Link>
        </li>
      </ul>
    </section>
  );
}
