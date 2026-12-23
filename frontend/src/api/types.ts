import type { components } from "./schema";

type Schemas = components["schemas"];

export type Booking = Schemas["BookingResponse"];
export type BookingStatus = Booking["status"];
export type Premise = Schemas["PremiseResponse"];
export type ShortPremise = Schemas["ShortPremiseResponse"];
export type PremisePhoto = Schemas["PremisePhotoResponse"];
export type PremisePage = Schemas["PremisePage"];
export type PremiseType = Schemas["PremiseCreate"]["premise_type"];
export type User = Schemas["UserPrivate"];

export const PREMISE_TYPES: readonly PremiseType[] = [
  "apartments",
  "house",
  "country_house",
  "commercial",
  "warehouse",
];
