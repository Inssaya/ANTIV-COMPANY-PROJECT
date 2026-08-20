// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useState } from "react";

/** Subscribe to a media query. Breakpoints: sm 640 / md 768 / lg 1024 / xl 1280. */
export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);

  useEffect(() => {
    const mql = window.matchMedia(query);
    const onChange = (e: MediaQueryListEvent) => setMatches(e.matches);
    setMatches(mql.matches);
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, [query]);

  return matches;
}

/** True under the `md` breakpoint — the sidebar becomes an overlay drawer. */
export const useIsMobile = () => useMediaQuery("(max-width: 767px)");

/** True under the `lg` breakpoint — the sidebar is forced to an icon rail. */
export const useIsTablet = () => useMediaQuery("(max-width: 1023px)");
