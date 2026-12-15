import { useState } from "react";

export type CoverThumbProps = {
  src?: string | null;
  title: string;
  alt: string;
  label?: string;
  className?: string;
  onClick?: () => void;
  onDoubleClick?: () => void;
};

/** Cover image with a typographic jacket when the artwork is absent or broken. */
export function CoverThumb({
  src, title, alt, label, className = "", onClick, onDoubleClick,
}: CoverThumbProps) {
  const [broken, setBroken] = useState(false);
  const initial = (title || "Livre").trim().charAt(0).toUpperCase() || "L";
  const classes = `admin-cover-thumb ${className}`.trim();
  if (!src || broken) {
    return (
      <span
        className={`admin-cover-fallback ${className}`.trim()}
        role="img"
        aria-label={label || `Couverture indisponible pour ${title || "ce livre"}`}
        onClick={onClick}
        onDoubleClick={onDoubleClick}
        onKeyDown={onClick ? (event) => {
          if (event.key === "Enter" || event.key === " ") onClick();
        } : undefined}
        tabIndex={onClick ? 0 : undefined}
      >
        <span aria-hidden="true">{initial}</span>
      </span>
    );
  }
  return (
    <img
      className={classes}
      src={src}
      alt={alt}
      title={label}
      referrerPolicy="no-referrer"
      loading="lazy"
      width={64}
      height={80}
      onClick={onClick}
      onDoubleClick={onDoubleClick}
      onError={() => setBroken(true)}
    />
  );
}
