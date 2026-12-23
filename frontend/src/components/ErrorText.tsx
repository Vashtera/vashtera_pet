import { ApiError } from "../api/errors";
import { en } from "../i18n/en";

interface Props {
  error: unknown;
  /** Text for a 401. By default it asks the user to sign in. */
  unauthorized?: string;
}

/** Show an error from a query or mutation. Uses the server's message when there is one. */
export function ErrorText({ error, unauthorized = en.booking.needSignIn }: Props) {
  if (!error) return null;
  let message: string = en.common.error;
  if (error instanceof ApiError) {
    if (error.status === 401) message = unauthorized;
    else if (error.message) message = error.message;
  }
  return (
    <p className="error" role="alert">
      {message}
    </p>
  );
}
