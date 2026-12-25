import { Link } from "react-router";

import type { ShortPremise } from "../api/types";
import { en } from "../i18n/en";
import { formatPrice, premiseTitle } from "../lib/format";
import { ArchivedLabel } from "./ArchivedLabel";
import { Photo } from "./Photo";
import { ReviewLabel } from "./ReviewLabel";

/** Photo-first card used in search results and "my premises". */
export function PremiseCard({ premise }: { premise: ShortPremise }) {
  const { address, feature } = premise;
  return (
    <Link to={`/premises/${premise.id}`} className="premise-card">
      <Photo url={premise.photos[0]?.url} alt="" />
      <h3>
        {premiseTitle(premise)} <ArchivedLabel status={premise.status} />
        <ReviewLabel status={premise.status} />
      </h3>
      <p className="muted">
        {address.district}, {address.city}
      </p>
      <ul className="features">
        <li>{en.premise.roomCount(feature.rooms)}</li>
        <li>{feature.area} m²</li>
        {feature.floor !== null && <li>{en.premise.floorNumber(feature.floor)}</li>}
      </ul>
      <p>
        <span className="price">
          {formatPrice(feature.price)} {en.common.currency}
        </span>{" "}
        <span className="muted">{en.common.perNight}</span>
      </p>
    </Link>
  );
}

/** Small card for "recently viewed": thumbnail, title, city and price. */
export function ViewedCard({ premise }: { premise: ShortPremise }) {
  return (
    <Link to={`/premises/${premise.id}`} className="viewed-card">
      <Photo url={premise.photos[0]?.url} alt="" />
      <span>
        <strong>{premiseTitle(premise)}</strong>
        <ArchivedLabel status={premise.status} />
        <span className="muted">{premise.address.city}</span>
        <span className="price">
          {formatPrice(premise.feature.price)} {en.common.currency}
        </span>
      </span>
    </Link>
  );
}
