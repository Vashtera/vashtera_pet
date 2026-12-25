import { en } from "../i18n/en";

/** Marks an archived premise. Shows nothing for any other status. */
export function ArchivedLabel({ status }: { status: string }) {
  if (status !== "archived") return null;
  return <span className="status status-archived">{en.premise.archived}</span>;
}
