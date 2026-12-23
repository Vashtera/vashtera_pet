import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, useState } from "react";

import { api } from "../api/client";
import { check, unwrap } from "../api/errors";
import type { User } from "../api/types";
import { en } from "../i18n/en";
import { ME_KEY } from "../lib/auth";
import { IMAGE_TYPES, fileBody, imageProblem, readPreview } from "../lib/images";
import { ErrorText } from "./ErrorText";

/** Shows the avatar of the signed-in user and lets them replace or remove it. */
export function AvatarEditor({ me }: { me: User }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<{ file: File; preview: string }>();
  const [problem, setProblem] = useState<string | null>(null);
  const t = en.avatar;

  const save = useMutation({
    mutationFn: async (file: File) => unwrap(await api.PUT("/api/users/me/avatar", fileBody(file))),
    onSuccess: (user) => {
      queryClient.setQueryData(ME_KEY, user);
      setDraft(undefined);
    },
  });
  const remove = useMutation({
    mutationFn: async () => check(await api.DELETE("/api/users/me/avatar")),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ME_KEY }),
  });
  const busy = save.isPending || remove.isPending;

  async function choose(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // choosing the same file again must fire a change
    if (!file) return;
    save.reset();
    remove.reset();
    const found = imageProblem(file);
    setProblem(found);
    setDraft(found ? undefined : { file, preview: await readPreview(file) });
  }

  const src = draft?.preview ?? (me.image_file ? me.image_path : undefined);

  return (
    <div className="avatar-editor">
      {src ? (
        <img className="avatar" src={src} alt={draft ? t.preview : t.current} />
      ) : (
        <span className="avatar" aria-hidden="true">
          {me.username.charAt(0).toUpperCase()}
        </span>
      )}
      <div className="actions">
        {draft ? (
          <>
            <button type="button" disabled={busy} onClick={() => save.mutate(draft.file)}>
              {save.isPending ? en.photos.uploading : t.save}
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => {
                setDraft(undefined);
                save.reset();
              }}
            >
              {t.cancel}
            </button>
          </>
        ) : (
          <>
            <label className="button secondary file-button">
              {me.image_file ? t.change : t.add}
              <input
                type="file"
                className="visually-hidden"
                accept={IMAGE_TYPES.join(",")}
                disabled={busy}
                onChange={(e) => void choose(e)}
              />
            </label>
            {me.image_file && (
              <button
                type="button"
                className="secondary"
                disabled={busy}
                onClick={() => remove.mutate()}
              >
                {t.remove}
              </button>
            )}
          </>
        )}
      </div>
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
      <ErrorText error={save.error ?? remove.error} />
    </div>
  );
}
