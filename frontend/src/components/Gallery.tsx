import { useState } from "react";

import type { PremisePhoto } from "../api/types";
import { en } from "../i18n/en";
import { Photo } from "./Photo";

/** One large photo with buttons for the others. */
export function Gallery({ photos }: { photos: PremisePhoto[] }) {
  const [selected, setSelected] = useState(0);
  const index = Math.min(selected, Math.max(0, photos.length - 1));
  const t = en.photos;
  return (
    <div className="gallery">
      <Photo url={photos[index]?.url} alt={t.position(index + 1, photos.length)} />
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
  );
}
