// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

/**
 * The APTIV wordmark: ·APTIV· — the word flanked by two accent dots.
 *
 * Drawn with type + CSS rather than a bitmap so it stays crisp at any size,
 * needs no asset request, and picks up the current theme (the word follows the
 * ink colour, the dots the brand accent).
 */
export default function Logo({ size = 15 }: { size?: number }) {
  return (
    <span className="aptiv-logo" style={{ fontSize: size }} aria-label="APTIV">
      <span className="aptiv-dot" aria-hidden />
      <span className="aptiv-word">APTIV</span>
      <span className="aptiv-dot" aria-hidden />
    </span>
  );
}
