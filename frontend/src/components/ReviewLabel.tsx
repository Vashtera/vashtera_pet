import { en } from "../i18n/en";

/** Tells the owner where the approval stands. Shows nothing once it is approved. */
export function ReviewLabel({ status }: { status: string }) {
  if (status === "pending") {
    return <span className="status status-pending">{en.premise.awaitingApproval}</span>;
  }
  // Only a moderator's rejection sets this status on a premise.
  if (status === "cancelled") {
    return <span className="status status-rejected">{en.premise.rejected}</span>;
  }
  return null;
}
