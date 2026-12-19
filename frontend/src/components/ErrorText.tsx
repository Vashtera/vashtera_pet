import { ApiError } from "../api/errors";
import { en } from "../i18n/en";

/** Show an error from a query or mutation. Uses the server's message when there is one. */
export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  let message: string = en.common.error;
  if (error instanceof ApiError) {
    if (error.status === 401) message = en.booking.needSignIn;
    else if (error.message) message = error.message;
  }
  return (
    <p className="error" role="alert">
      {message}
    </p>
  );
}
