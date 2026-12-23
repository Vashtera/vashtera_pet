import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { api } from "../api/client";
import { ApiError, unwrap } from "../api/errors";
import { ErrorText } from "../components/ErrorText";
import { en } from "../i18n/en";
import { ME_KEY } from "../lib/auth";

/** Only allow in-app redirects (a path starting with a single "/"), never other sites. */
function safeNext(value: string | null): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/";
}

async function signIn(email: string, password: string) {
  // The API expects an OAuth2 password form where `username` is the email.
  const result = await api.POST("/api/users/auth/sign-in", {
    body: { username: email, password, scope: "" },
    bodySerializer: (body) =>
      new URLSearchParams({ username: body.username, password: body.password }),
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  if (result.response.status === 401 || result.response.status === 400) {
    throw new ApiError(result.response.status, en.auth.badCredentials);
  }
  unwrap(result);
}

export function SignInPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const mutation = useMutation({
    mutationFn: () => signIn(email, password),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ME_KEY });
      await navigate(safeNext(params.get("next")), { replace: true });
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }

  return (
    <form className="card form-narrow" onSubmit={submit}>
      <h1>{en.auth.signInTitle}</h1>
      <label>
        {en.auth.email}
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </label>
      <label>
        {en.auth.password}
        <input
          type="password"
          required
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      <ErrorText error={mutation.error} unauthorized={en.auth.badCredentials} />
      <button type="submit" disabled={mutation.isPending}>
        {en.auth.signInSubmit}
      </button>
      <p className="muted">
        <Link to="/forgot-password">{en.password.forgotLink}</Link>
      </p>
      <p className="muted">
        {en.auth.noAccount} <Link to="/sign-up">{en.nav.signUp}</Link>
      </p>
    </form>
  );
}

export function SignUpPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ username: "", email: "", contact_number: "", password: "" });

  const mutation = useMutation({
    mutationFn: async () => {
      unwrap(await api.POST("/api/users/auth/sign-up", { body: form }));
      await signIn(form.email, form.password);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ME_KEY });
      await navigate("/", { replace: true });
    },
  });

  const field = (key: keyof typeof form) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }

  return (
    <form className="card form-narrow" onSubmit={submit}>
      <h1>{en.auth.signUpTitle}</h1>
      <label>
        {en.auth.username}
        <input required autoComplete="username" {...field("username")} />
      </label>
      <label>
        {en.auth.email}
        <input type="email" required autoComplete="email" {...field("email")} />
      </label>
      <label>
        {en.auth.contact}
        <input type="tel" maxLength={12} required autoComplete="tel" {...field("contact_number")} />
      </label>
      <label>
        {en.auth.password}
        <input type="password" required autoComplete="new-password" {...field("password")} />
      </label>
      <ErrorText error={mutation.error} />
      <button type="submit" disabled={mutation.isPending}>
        {en.auth.signUpSubmit}
      </button>
      <p className="muted">
        {en.auth.haveAccount} <Link to="/sign-in">{en.nav.signIn}</Link>
      </p>
    </form>
  );
}
