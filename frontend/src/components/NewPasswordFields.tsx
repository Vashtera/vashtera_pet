import { useId } from "react";

import { en } from "../i18n/en";
import { MIN_PASSWORD_LENGTH } from "../lib/password";

export interface NewPassword {
  password: string;
  repeat: string;
}

interface Props {
  value: NewPassword;
  /** Show the "passwords do not match" error. */
  mismatch: boolean;
  onChange: (value: NewPassword) => void;
}

/** New password typed twice. Shared by the reset and change forms. */
export function NewPasswordFields({ value, mismatch, onChange }: Props) {
  const hintId = useId();
  const errorId = useId();
  const t = en.password;
  return (
    <>
      <label>
        {t.new}
        <input
          type="password"
          required
          minLength={MIN_PASSWORD_LENGTH}
          autoComplete="new-password"
          aria-describedby={hintId}
          value={value.password}
          onChange={(e) => onChange({ ...value, password: e.target.value })}
        />
      </label>
      <p id={hintId} className="muted field-note">
        {t.hint}
      </p>
      <label>
        {t.repeat}
        <input
          type="password"
          name="repeat"
          required
          autoComplete="new-password"
          aria-invalid={mismatch}
          aria-describedby={mismatch ? errorId : undefined}
          value={value.repeat}
          onChange={(e) => onChange({ ...value, repeat: e.target.value })}
        />
      </label>
      {mismatch && (
        <p id={errorId} className="error field-note" role="alert">
          {t.mismatch}
        </p>
      )}
    </>
  );
}
