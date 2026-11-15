import { CircleAlert, CircleCheck, Loader2, RefreshCw } from 'lucide-react';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import type { HealthResponse } from '@/api/types';
import { cn } from '@/utils/cn';

/**
 * Live backend status for the shell.
 *
 * This is a real request to `/health`, so the pill reports the actual state of
 * the configured API instead of a hardcoded placeholder.
 */
export function BackendStatus() {
  const { data, error, loading, reload } = useApiResource<HealthResponse>(
    (signal) => api.health(signal),
    [],
  );

  if (loading && !data && !error) {
    return (
      <span className="hidden items-center gap-1.5 rounded border border-line bg-ink-850 px-2 py-1.5 md:inline-flex">
        <Loader2 className="h-3 w-3 animate-spin text-slate-400" aria-hidden="true" />
        <span className="text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-400">
          Connecting
        </span>
      </span>
    );
  }

  if (error || !data) {
    return (
      <button
        type="button"
        onClick={reload}
        title={error?.message ?? 'Backend unavailable'}
        className="hidden items-center gap-1.5 rounded border border-rose-500/30 bg-rose-500/[0.07] px-2 py-1.5 text-rose-300 transition-colors hover:border-rose-400/50 md:inline-flex"
      >
        <CircleAlert className="h-3 w-3" aria-hidden="true" />
        <span className="text-[9px] font-semibold uppercase tracking-[0.12em]">Backend offline</span>
        <RefreshCw className="h-2.5 w-2.5 opacity-70" aria-hidden="true" />
      </button>
    );
  }

  return (
    <span
      className={cn(
        'hidden items-center gap-1.5 rounded border border-emerald-500/30 bg-emerald-500/[0.07] px-2 py-1.5',
        'md:inline-flex',
      )}
      title={`${data.service} ${data.version} · ${data.status}`}
    >
      <CircleCheck className="h-3 w-3 text-emerald-400" aria-hidden="true" />
      <span className="text-[9px] font-semibold uppercase tracking-[0.12em] text-emerald-300">
        API {data.version}
      </span>
    </span>
  );
}
