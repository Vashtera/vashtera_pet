import { type KeyboardEvent, useEffect, useRef } from "react";

import type { PremisePhoto } from "../api/types";
import { en } from "../i18n/en";
import { Photo } from "./Photo";

interface Props {
  photos: PremisePhoto[];
  index: number;
  onChange: (index: number) => void;
  onClose: () => void;
}

/** Shows whole photos over the page. Render it only while it is open. */
export function Lightbox({ photos, index, onChange, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const t = en.photos;

  // A modal <dialog> keeps the focus inside, closes on Escape and gives the focus back.
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, []);

  const close = () => ref.current?.close();
  const move = (step: number) => onChange((index + step + photos.length) % photos.length);

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === "ArrowLeft") move(-1);
    if (e.key === "ArrowRight") move(1);
  }

  return (
    <dialog
      ref={ref}
      className="lightbox"
      aria-label={t.title}
      onClose={onClose}
      onKeyDown={onKeyDown}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <button type="button" className="secondary lightbox-close" onClick={close}>
        {t.close}
      </button>
      <Photo url={photos[index]?.url} alt={t.position(index + 1, photos.length)} />
      {photos.length > 1 && (
        <div className="lightbox-nav">
          <button type="button" className="secondary" onClick={() => move(-1)}>
            {t.previous}
          </button>
          <span aria-live="polite">{t.position(index + 1, photos.length)}</span>
          <button type="button" className="secondary" onClick={() => move(1)}>
            {t.next}
          </button>
        </div>
      )}
    </dialog>
  );
}
