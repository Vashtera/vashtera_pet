import { useState } from "react";

import { en } from "../i18n/en";

interface Props {
  /** Missing when the premise has no photos. */
  url: string | undefined;
  alt: string;
  className?: string;
}

/** A premise photo, or a placeholder when there is none or it cannot be loaded. */
export function Photo({ url, alt, className = "" }: Props) {
  const [failedUrl, setFailedUrl] = useState<string>();
  if (!url || url === failedUrl) {
    return (
      <div className={`photo photo-empty ${className}`}>
        {url ? en.photos.broken : en.photos.none}
      </div>
    );
  }
  return (
    <img
      className={`photo ${className}`}
      src={url}
      alt={alt}
      loading="lazy"
      onError={() => setFailedUrl(url)}
    />
  );
}
