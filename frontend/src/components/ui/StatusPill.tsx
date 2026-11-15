import type { MetricStatus } from '@/types';
import { statusLabel } from '@/utils/format';
import { cn } from '@/utils/cn';

const STYLES: Record<MetricStatus, string> = {
  available: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  partial: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  unavailable: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
};

export function StatusPill({ status, label }: { status: MetricStatus; label?: string }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-[0.1em]',
        STYLES[status],
      )}
    >
      <span className="h-1 w-1 rounded-full bg-current" />
      {label ?? statusLabel(status)}
    </span>
  );
}
