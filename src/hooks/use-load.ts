import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "@/lib/api";

export const messageOf = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong. Please try again.");

interface Result<T> {
  path: string;
  data: T | null;
  error: string | null;
}

/**
 * Loads `path`, and again whenever it changes. A failed load is an `error`, never empty data:
 * "nothing there" and "we do not know" must look different. Data that is already on screen stays
 * there when a later refresh fails.
 */
export function useLoad<T>(path: string) {
  const [result, setResult] = useState<Result<T> | null>(null);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const request = ++latest.current;
    setResult((prev) => (prev?.path === path && prev.data !== null ? prev : null));
    try {
      const data = await apiClient<T>(path);
      if (request === latest.current) setResult({ path, data, error: null });
    } catch (err) {
      if (request !== latest.current) return;
      setResult((prev) => ({ path, data: prev?.path === path ? prev.data : null, error: messageOf(err) }));
    }
  }, [path]);

  useEffect(() => {
    reload();
  }, [reload]);

  // The answer to an earlier path is not the answer to this one.
  const current = result?.path === path ? result : null;
  return { data: current?.data ?? null, error: current?.error ?? null, loading: !current, reload };
}
