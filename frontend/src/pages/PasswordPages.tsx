import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { api } from "../api/client";
import { ApiError, check } from "../api/errors";
import { ErrorText } from "../components/ErrorText";
import { type NewPassword, NewPasswordFields } from "../components/NewPasswordFields";
import { en } from "../i18n/en";
import { focusField } from "../lib/forms";

const EMPTY: NewPassword = { password: "", repeat: "" };

const isBadRequest = (error: unknown) => error instanceof ApiError && error.status === 400;

/** Asks for a reset email. The answer is the same whether or not the account exists. */
export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const t = en.password;

  const mutation = useMutation({
    mutationFn: async () =>
      check(await api.POST("/api/users/forgot-password", { body: { email } })),
  });

  if (mutation.isSuccess) {
    return (
      <section className="card form-narrow">
        <h1>{t.sentTitle}</h1>
        <p role="status">{t.sentText(email)}</p>
        <button className="secondary" onClick={() => mutation.reset()}>
          {t.sendAgain}
        </button>
      </section>
    );
  }

  return (
    <form
      className="card form-narrow"
      onSubmit={(e) => {
        e.preventDefault();
        mutation.mutate();
      }}
    >
      <h1>{t.forgotTitle}</h1>
      <p className="muted">{t.forgotText}</p>
      <label>
        {en.auth.email}
        <input
          type="email"
          required
          maxLength={120}
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </label>
      <ErrorText error={mutation.error} />
      <button type="submit" disabled={mutation.isPending}>
        {t.send}
      </button>
      <p className="muted">
        <Link to="/sign-in">{t.backToSignIn}</Link>
      </p>
    </form>
  );
}

/** Opened from the reset email: /reset-password?token=... */
export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  // The token stays in memory only. It is removed from the address bar and the browser history.
  const [token] = useState(() => params.get("token") ?? "");
  const [value, setValue] = useState(EMPTY);
  const [mismatch, setMismatch] = useState(false);
  const t = en.password;

  const tokenInUrl = params.has("token");
  useEffect(() => {
    if (tokenInUrl) void navigate("/reset-password", { replace: true });
  }, [tokenInUrl, navigate]);

  const mutation = useMutation({
    mutationFn: async () =>
      check(
        await api.POST("/api/users/reset-password", {
          body: { token, new_password: value.password },
        }),
      ),
    onSuccess: () => setValue(EMPTY),
  });

  if (mutation.isSuccess) {
    return (
      <section className="card form-narrow">
        <h1>{t.resetDoneTitle}</h1>
        <p role="status">{t.resetDoneText}</p>
        <Link to="/sign-in">{en.nav.signIn}</Link>
      </section>
    );
  }

  // 400 covers unknown, used and expired tokens. Retrying with the same token cannot work.
  if (!token || isBadRequest(mutation.error)) {
    return (
      <section className="card form-narrow">
        <h1>{t.badLinkTitle}</h1>
        <p role="alert">{t.badLinkText}</p>
        <Link to="/forgot-password">{t.requestNew}</Link>
      </section>
    );
  }

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const differs = value.password !== value.repeat;
    setMismatch(differs);
    if (differs) focusField(e.currentTarget, "repeat");
    else mutation.mutate();
  }

  return (
    <form className="card form-narrow" onSubmit={submit}>
      <h1>{t.resetTitle}</h1>
      <NewPasswordFields
        value={value}
        mismatch={mismatch}
        onChange={(next) => {
          setValue(next);
          setMismatch(false);
        }}
      />
      <ErrorText error={mutation.error} />
      <button type="submit" disabled={mutation.isPending}>
        {t.save}
      </button>
    </form>
  );
}

/** Changes the password of the signed-in user, who must type the current one. */
export function ChangePasswordPage() {
  const [current, setCurrent] = useState("");
  const [value, setValue] = useState(EMPTY);
  const [mismatch, setMismatch] = useState(false);
  const t = en.password;

  const mutation = useMutation({
    mutationFn: async () =>
      check(
        await api.PATCH("/api/users/me/password", {
          body: { current_password: current, new_password: value.password },
        }),
      ),
    onSuccess: () => {
      setCurrent("");
      setValue(EMPTY);
    },
  });

  if (mutation.isSuccess) {
    return (
      <section className="card form-narrow">
        <h1>{t.changeDoneTitle}</h1>
        <p role="status">{t.changeDoneText}</p>
        <Link to="/profile">{t.backToProfile}</Link>
      </section>
    );
  }

  const wrongCurrent = isBadRequest(mutation.error);

  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const differs = value.password !== value.repeat;
    setMismatch(differs);
    if (differs) focusField(e.currentTarget, "repeat");
    else mutation.mutate();
  }

  return (
    <form className="card form-narrow" onSubmit={submit}>
      <h1>{t.changeTitle}</h1>
      <label>
        {t.current}
        <input
          type="password"
          required
          autoComplete="current-password"
          aria-invalid={wrongCurrent}
          aria-describedby={wrongCurrent ? "current-error" : undefined}
          value={current}
          onChange={(e) => {
            setCurrent(e.target.value);
            if (wrongCurrent) mutation.reset();
          }}
        />
      </label>
      {wrongCurrent && (
        <p id="current-error" className="error field-note" role="alert">
          {t.wrongCurrent}
        </p>
      )}
      <NewPasswordFields
        value={value}
        mismatch={mismatch}
        onChange={(next) => {
          setValue(next);
          setMismatch(false);
        }}
      />
      {!wrongCurrent && <ErrorText error={mutation.error} />}
      <button type="submit" disabled={mutation.isPending}>
        {t.save}
      </button>
      <p className="muted">
        <Link to="/profile">{t.backToProfile}</Link>
      </p>
    </form>
  );
}
