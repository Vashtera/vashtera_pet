import { useState } from "react";

import type { PremisePhoto } from "../api/types";
import { en } from "../i18n/en";
import { Lightbox } from "./Lightbox";
import { Photo } from "./Photo";

/** One large photo with buttons for the others. A click opens it in full. */
export function Gallery({ photos }: { photos: PremisePhoto[] }) {
  const [selected, setSelected] = useState(0);
  const [full, setFull] = useState(false);
  const index = Math.min(selected, Math.max(0, photos.length - 1));
  const t = en.photos;
  const photo = <Photo url={photos[index]?.url} alt={t.position(index + 1, photos.length)} />;
  return (
    <>
      <div className="gallery">
        {photos.length > 0 ? (
          <button
            type="button"
            className="photo-button"
            aria-label={t.openFull(index + 1)}
            onClick={() => setFull(true)}
          >
            {photo}
          </button>
        ) : (
          photo
        )}
        {photos.length > 1 && (
          <ul className="gallery-thumbs">
            {photos.map((photo, i) => (
              <li key={photo.id}>
                <button
                  type="button"
                  className="thumb"
                  aria-label={t.show(i + 1)}
                  aria-pressed={i === index}
                  onClick={() => setSelected(i)}
                >
                  <img src={photo.url} alt="" loading="lazy" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {full && (
        <Lightbox
          photos={photos}
          index={index}
          onChange={setSelected}
          onClose={() => setFull(false)}
        />
      )}
    </>
  );
}
