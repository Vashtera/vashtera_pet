import { en } from "../i18n/en";

/** Sky, headline and a drawn steppe horizon. Text sits on the flat sky only. */
export function Hero() {
  return (
    <div className="hero bleed">
      <div className="hero-text">
        <h1>{en.search.headline}</h1>
        <p>{en.search.lead}</p>
      </div>
      <svg viewBox="0 0 1280 190" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
        <circle cx="1010" cy="62" r="44" fill="#f2b544" />
        <path d="M0 112C220 70 420 128 660 104S1080 66 1280 98v92H0z" fill="#9cc3b4" />
        <path d="M0 142c260-34 470 22 740-6s390-24 540-4v58H0z" fill="#d9c27e" />
        <path d="M0 168c300-22 640 14 1280-10v32H0z" fill="#0b6e69" />
        <path d="M880 112h46v30h-46zM874 114l29-22 29 22zM940 100h32v42h-32z" fill="#173238" />
        <path
          d="M890 122h9v9h-9zM908 122h9v9h-9zM947 108h7v8h-7zM959 108h7v8h-7zM947 124h7v8h-7z"
          fill="#f2b544"
        />
      </svg>
    </div>
  );
}
