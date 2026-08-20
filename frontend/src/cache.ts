import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

/**
 * Client-side state that has to survive a page change.
 *
 * Every navigation in this SPA unmounts the page component, so anything held in
 * `useState` is gone: the catalogue lists have to be refetched (empty dropdowns
 * until the server answers — painful on a cold Render dyno) and, worse, whatever
 * the technician had typed but not yet saved is simply discarded.
 *
 * Two separate concerns, deliberately kept in separate namespaces:
 *
 *   REFERENCE DATA — `useCached`. Projects, lines, equipment, failure types, the
 *   technician list. Read on nearly every page, changed rarely, identical for
 *   everyone. Served stale-while-revalidate: the cached list paints immediately
 *   on mount, the network answer replaces it a moment later. Any write through
 *   `api` drops the whole namespace (see the "api-write" listener below), so an
 *   admin renaming a line can never leave a technician looking at the old name.
 *
 *   FORM DRAFTS — `readDraft` / `useDraftAutosave`. What has been typed but not
 *   yet sent. The server knows nothing about it, so leaving the page used to
 *   throw it away. Held only while the form actually has input, and dropped the
 *   moment it is saved or cleared.
 *
 * Both live in sessionStorage: they outlive a page change and an F5, but never
 * the tab. Both are wiped on logout — a shared shop-floor PC must not hand the
 * next technician the previous one's half-typed intervention.
 */

const CACHE_NS = "cache:";
const DRAFT_NS = "draft:";

/** Mirror of what is in sessionStorage, so a remount costs no JSON.parse. */
const memory = new Map<string, unknown>();

function read<T>(key: string): T | undefined {
  if (memory.has(key)) return memory.get(key) as T;
  try {
    const raw = sessionStorage.getItem(key);
    if (raw === null) return undefined;
    const value = JSON.parse(raw) as T;
    memory.set(key, value);
    return value;
  } catch {
    // Quota, private mode, or a shape left over from an older build. A cache
    // miss is always a safe answer — the caller refetches.
    return undefined;
  }
}

function write(key: string, value: unknown) {
  memory.set(key, value);
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* best-effort — the in-memory copy still serves the rest of this session */
  }
}

function drop(key: string) {
  memory.delete(key);
  try {
    sessionStorage.removeItem(key);
  } catch {
    /* best-effort */
  }
}

function dropNamespace(ns: string) {
  for (const key of [...memory.keys()]) if (key.startsWith(ns)) memory.delete(key);
  try {
    for (const key of Object.keys(sessionStorage)) if (key.startsWith(ns)) sessionStorage.removeItem(key);
  } catch {
    /* best-effort */
  }
}

/** Reference lists only — drafts survive, they are the user's own unsaved work. */
export function clearCachedData() {
  dropNamespace(CACHE_NS);
}

/** Called on logout: the next person at this machine starts clean. */
export function clearDrafts() {
  dropNamespace(DRAFT_NS);
}

// Any successful write invalidates every cached list. Blunt on purpose: the
// alternative is a per-endpoint dependency map that silently rots the first time
// someone adds a route. Refetching a handful of short lists costs nothing.
if (typeof window !== "undefined") {
  window.addEventListener("api-write", clearCachedData);
}

/**
 * Reference-data read, cached across page changes.
 *
 * Pass `null` as the path to mean "nothing to load yet" (equipment before a line
 * is picked) — the hook then just reports the fallback and makes no request.
 * Returns the value and a `reload` that forces a refetch past the cache.
 */
export function useCached<T>(path: string | null, fallback: T): [T, () => void] {
  // The fallback is nearly always a fresh `[]` literal, so it must not be a
  // dependency — pin the first one and use it for the life of the hook.
  const fallbackRef = useRef(fallback);
  const [value, setValue] = useState<T>(() =>
    path === null ? fallbackRef.current : read<T>(CACHE_NS + path) ?? fallbackRef.current,
  );
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (path === null) {
      setValue(fallbackRef.current);
      return;
    }
    const key = CACHE_NS + path;
    const cached = read<T>(key);
    if (cached !== undefined) setValue(cached);

    let alive = true;
    api
      .get<T>(path)
      .then((fresh) => {
        write(key, fresh);
        if (alive) setValue(fresh);
      })
      .catch(() => {
        /* Keep whatever we painted: a stale list beats an empty dropdown. */
      });
    return () => {
      alive = false;
    };
  }, [path, nonce]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return [value, reload];
}

/** Read a saved draft. Call once at mount, to seed `useState` initial values. */
export function readDraft<T>(key: string): T | undefined {
  return read<T>(DRAFT_NS + key);
}

/** Throw a draft away — after it has been saved to the server, say. */
export function clearDraft(key: string) {
  drop(DRAFT_NS + key);
}

/**
 * Keep `value` saved as the draft under `key` while `active` is true.
 *
 * `active` is what makes this self-cleaning: pages pass "the form has real input
 * in it", so clearing or submitting a form drops its draft without anyone having
 * to remember to. That matters — an empty draft left behind is not inert, it
 * would suppress the defaults a blank form is supposed to start with.
 */
export function useDraftAutosave<T>(key: string, value: T, active: boolean) {
  const lastWritten = useRef<string | undefined>(undefined);

  useEffect(() => {
    if (!active) {
      if (lastWritten.current !== undefined) {
        lastWritten.current = undefined;
        clearDraft(key);
      }
      return;
    }
    const serialized = JSON.stringify(value);
    if (serialized === lastWritten.current) return;
    lastWritten.current = serialized;
    write(DRAFT_NS + key, value);
  }, [key, value, active]);
}
