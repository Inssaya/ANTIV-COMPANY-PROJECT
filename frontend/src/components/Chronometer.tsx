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
    <div
      style={{
        fontSize: "clamp(36px, 12vw, 56px)",  /* scales down on phone screens */
        fontVariantNumeric: "tabular-nums",
        fontWeight: 700,
        textAlign: "center",
        padding: "16px 0",
        color: "#1d4ed8",
      }}
    >
      {formatDuration(elapsed)}
    </div>
  );
}
