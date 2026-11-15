/**
 * Data-loading hook shared by every screen.
 *
 * It owns loading, error, empty and retry semantics so each screen renders the
 * same states instead of reimplementing fetch lifecycles.
 */

import { useCallback, useEffect, useState } from 'react';
import { ApiError } from './client';

export interface ApiResource<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

export function useApiResource<T>(
  load: (signal: AbortSignal) => Promise<T>,
  deps: readonly unknown[],
  options: { enabled?: boolean } = {},
): ApiResource<T> {
  const enabled = options.enabled ?? true;
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [attempt, setAttempt] = useState(0);

  // `load` is intentionally not a dependency: callers pass an inline closure and
  // declare the values it closes over through `deps`.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps);

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    run(controller.signal)
      .then((value) => {
        if (controller.signal.aborted) return;
        setData(value);
      })
      .catch((caught: unknown) => {
        if (controller.signal.aborted) return;
        if (caught instanceof ApiError && caught.code === 'CANCELLED') return;
        setError(
          caught instanceof ApiError
            ? caught
            : new ApiError(caught instanceof Error ? caught.message : 'Unexpected error', 0),
        );
        setData(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [run, enabled, attempt]);

  const reload = useCallback(() => setAttempt((value) => value + 1), []);

  return { data, error, loading, reload };
}
