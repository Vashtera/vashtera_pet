import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, useRef, useState } from "react";
import { Link, useParams } from "react-router";

import { api } from "../api/client";
import { ApiError, check, unwrap } from "../api/errors";
import type { PremisePhoto } from "../api/types";
import { ArchivedLabel } from "../components/ArchivedLabel";
import { ErrorText } from "../components/ErrorText";
import { Lightbox } from "../components/Lightbox";
import { Photo } from "../components/Photo";
import { ReviewLabel } from "../components/ReviewLabel";
import { en } from "../i18n/en";
import {
  IMAGE_TYPES,
  MAX_PREMISE_PHOTOS,
  fileBody,
  imageProblem,
  readPreview,
} from "../lib/images";

interface Draft {
  id: number;
  file: File;
  preview: string;
  error?: string;
}

const MY_PREMISES = ["my-premises"] as const;

/** The landlord adds and deletes photos of one premise. */
export function PremisePhotosPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [problems, setProblems] = useState<string[]>([]);
  const [full, setFull] = useState<number>(); // the photo opened in full
  const nextId = useRef(0);
  const t = en.photos;

  // The list of own premises, because opening the premise itself counts as a view.
  const premises = useQuery({
    queryKey: MY_PREMISES,
    queryFn: async () => unwrap(await api.GET("/api/users/me/premises")),
  });
  const premise = premises.data?.find((p) => p.id === id);

  const refresh = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: MY_PREMISES }),
      // The next visit of the premise page loads the new photos.
      queryClient.removeQueries({ queryKey: ["premise", id] }),
    ]);

  const upload = useMutation({
    // One after another, so the photos keep the order in which they are shown.
    mutationFn: async (files: Draft[]) => {
      for (const draft of files) {
        try {
          unwrap(
            await api.POST("/api/premises/{premise_id}/photos", {
              params: { path: { premise_id: id } },
              ...fileBody(draft.file),
            }),
          );
          setDrafts((all) => all.filter((d) => d.id !== draft.id));
        } catch (error) {
          const text = (error instanceof ApiError && error.message) || en.common.error;
          setDrafts((all) => all.map((d) => (d.id === draft.id ? { ...d, error: text } : d)));
        }
      }
    },
    onSettled: refresh,
  });

  const remove = useMutation({
    mutationFn: async (photo: PremisePhoto) =>
      check(
        await api.DELETE("/api/premises/{premise_id}/photos/{photo_id}", {
          params: { path: { premise_id: id, photo_id: photo.id } },
        }),
      ),
    onSettled: refresh,
  });

  if (premises.isPending) return <p className="muted">{en.common.loading}</p>;
  if (premises.error) return <ErrorText error={premises.error} />;
  if (!premise) return <p>{en.premise.notFound}</p>;

  const photos = premise.photos;
  const room = MAX_PREMISE_PHOTOS - photos.length - drafts.length;
  const busy = upload.isPending || remove.isPending;

  async function choose(e: ChangeEvent<HTMLInputElement>) {
    const files = [...(e.target.files ?? [])];
    e.target.value = ""; // choosing the same file again must fire a change
    const found: string[] = [];
    const good = files.filter((file) => {
      const problem = imageProblem(file);
      if (problem) found.push(problem);
      return !problem;
    });
    if (good.length > room) found.push(t.limit(MAX_PREMISE_PHOTOS));
    setProblems(found);
    const added = await Promise.all(
      good.slice(0, room).map(async (file) => ({
        id: nextId.current++,
        file,
        preview: await readPreview(file),
      })),
    );
    setDrafts((all) => [...all, ...added]);
  }

  return (
    <>
      <p>
        <Link to="/landlord">{t.back}</Link>
      </p>
      <h1>
        {t.title}: {premise.address.street}, {premise.address.city}{" "}
        <ArchivedLabel status={premise.status} />
        <ReviewLabel status={premise.status} />
      </h1>
      <p className="muted">{t.help(photos.length, MAX_PREMISE_PHOTOS)}</p>

      {photos.length > 0 && (
        <ul className="photo-grid">
          {photos.map((photo, i) => (
            <li key={photo.id}>
              <button
                type="button"
                className="photo-button"
                aria-label={t.openFull(i + 1)}
                onClick={() => setFull(i)}
              >
                <Photo url={photo.url} alt={t.position(i + 1, photos.length)} />
              </button>
              <button
                type="button"
                className="secondary"
                aria-label={t.deleteNumber(i + 1)}
                disabled={busy}
                onClick={() => {
                  if (window.confirm(t.confirmDelete)) remove.mutate(photo);
                }}
              >
                {t.delete}
              </button>
            </li>
          ))}
        </ul>
      )}
      {full !== undefined && (
        <Lightbox
          photos={photos}
          index={full}
          onChange={setFull}
          onClose={() => setFull(undefined)}
        />
      )}
      <ErrorText error={remove.error} />

      {drafts.length > 0 && (
        <section aria-labelledby="drafts-title">
          <h2 id="drafts-title">{t.drafts}</h2>
          <ul className="photo-grid">
            {drafts.map((draft) => (
              <li key={draft.id}>
                <Photo url={draft.preview} alt={draft.file.name} />
                {draft.error && (
                  <p className="error" role="alert">
                    {draft.error}
                  </p>
                )}
                <button
                  type="button"
                  className="secondary"
                  aria-label={t.discardName(draft.file.name)}
                  disabled={busy}
                  onClick={() => setDrafts(drafts.filter((d) => d.id !== draft.id))}
                >
                  {t.discard}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {problems.map((problem) => (
        <p key={problem} className="error" role="alert">
          {problem}
        </p>
      ))}
      <div className="actions">
        {room > 0 && (
          <label className="button secondary file-button">
            {t.choose}
            <input
              type="file"
              multiple
              className="visually-hidden"
              accept={IMAGE_TYPES.join(",")}
              disabled={busy}
              onChange={(e) => void choose(e)}
            />
          </label>
        )}
        {drafts.length > 0 && (
          <button type="button" disabled={busy} onClick={() => upload.mutate(drafts)}>
            {upload.isPending ? t.uploading : t.upload(drafts.length)}
          </button>
        )}
      </div>
    </>
  );
}
