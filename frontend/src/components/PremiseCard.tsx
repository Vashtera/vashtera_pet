import { Link } from "react-router";

import type { ShortPremise } from "../api/types";
import { en } from "../i18n/en";
import { Photo } from "./Photo";

/** Compact premise card used in search results, history and "my premises". */
export function PremiseCard({ premise }: { premise: ShortPremise }) {
  const { address, feature } = premise;
  const type =
    en.premiseTypes[premise.premise_type as keyof typeof en.premiseTypes] ?? premise.premise_type;
  return (
    <Link to={`/premises/${premise.id}`} className="card premise-card">
      <Photo url={premise.photos[0]?.url} alt="" />
      <h3>
        {type}, {address.city}
      </h3>
      <p className="muted">
        {address.district}, {address.street}
      </p>
      <p>
        {feature.rooms} · {feature.area} m²
      </p>
      <p className="price">
        {feature.price} {en.common.currency} <span className="muted">{en.common.perNight}</span>
      </p>
    </Link>
  );
}
