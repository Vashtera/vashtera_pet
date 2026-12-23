import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api } from "../api/client";
import { check } from "../api/errors";
import { ErrorText } from "../components/ErrorText";
import { en } from "../i18n/en";
import { ME_KEY, useMe } from "../lib/auth";
import { formatMoney } from "../lib/format";

export function TopUpPage() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const [sum, setSum] = useState("");
  const t = en.topUp;

  const mutation = useMutation({
    // The amount is sent as text: the client never does arithmetic on money.
    mutationFn: async () => check(await api.POST("/api/users/me/top-up", { body: { sum } })),
    onSuccess: async () => {
      setSum("");
      await queryClient.invalidateQueries({ queryKey: ME_KEY });
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }

  return (
    <form className="card form-narrow" onSubmit={submit}>
      <h1>{t.title}</h1>
      <p className="muted">{t.note}</p>
      {me && (
        <p className="price">
          {en.nav.balance}: {formatMoney(me.balance)} {en.common.currency}
        </p>
      )}
      <label>
        {t.amount}
        <input
          type="number"
          inputMode="decimal"
          min="0.01"
          step="0.01"
          required
          value={sum}
          onChange={(e) => setSum(e.target.value)}
        />
      </label>
      <ErrorText error={mutation.error} />
      {mutation.isSuccess && <p role="status">{t.done}</p>}
      <button type="submit" disabled={mutation.isPending}>
        {t.submit}
      </button>
    </form>
  );
}
