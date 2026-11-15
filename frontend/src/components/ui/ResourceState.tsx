import { Loader2, RefreshCw, ServerCrash } from 'lucide-react';
import { API_BASE_URL } from '@/api/client';
import type { ApiError } from '@/api/client';
import { Button } from './Button';

interface ResourceStateProps {
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
  what?: string;
}

/**
 * Shared loading and error surface for API-backed screens.
 */
export function ResourceState({ loading, error, onRetry, what = 'data' }: ResourceStateProps) {
  if (loading && !error) {
    return (
      <div className="flex items-center justify-center gap-2.5 rounded-md border border-line bg-ink-850/50 px-4 py-16 text-xs text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        Loading {what} from the ApexTrace API…
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-md border border-rose-500/25 bg-rose-500/[0.05] px-4 py-10 text-center">
        <ServerCrash className="mx-auto h-6 w-6 text-rose-400" aria-hidden="true" />
        <p className="mt-2 text-sm font-semibold text-slate-200">
          {error.status === 0 ? 'Backend unavailable' : `Request failed (HTTP ${error.status})`}
        </p>
        <p className="mx-auto mt-1 max-w-lg text-xs leading-relaxed text-slate-400">{error.message}</p>
        <p className="mt-1 font-mono text-[10px] text-slate-600">{API_BASE_URL}</p>
        <Button variant="secondary" onClick={onRetry} className="mt-4">
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </Button>
      </div>
    );
  }

  return null;
}
