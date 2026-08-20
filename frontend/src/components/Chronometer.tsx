// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useState } from "react";
import { formatDuration } from "../util";

/**
 * Server-authoritative chronometer display.
 * Elapsed time is always derived as (now - startTime); nothing is "counted"
 * in JS state, so a reload/crash/battery death cannot lose or skew it.
 */
export default function Chronometer({ startTime }: { startTime: string }) {
  const [, forceTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => forceTick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);

  const elapsed = (Date.now() - new Date(startTime).getTime()) / 1000;

  return (
    <div className="chrono" role="timer" aria-live="off">
      {formatDuration(elapsed)}
    </div>
  );
}
