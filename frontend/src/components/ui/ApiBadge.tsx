import { Radio } from 'lucide-react';
import { useApp } from '@/context/AppContext';
import { DATA_SOURCE_LABEL } from '@/data/provenance';
import { cn } from '@/utils/cn';

interface ApiBadgeProps {
  className?: string;
  compact?: boolean;
}

/**
 * Indicates that values on the screen come from the live API.
 */
export function ApiBadge({ className, compact = false }: ApiBadgeProps) {
  const { settings } = useApp();
  if (!settings.showSourceBadges) return null;

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded border border-emerald-500/30 bg-emerald-500/[0.07] px-2 py-1 text-[9px] font-semibold uppercase tracking-[0.12em] text-emerald-300',
        className,
      )}
      title="Values on this screen are returned by the ApexTrace API"
    >
      <Radio className="h-3 w-3 shrink-0" aria-hidden="true" />
      {compact ? 'Live API' : DATA_SOURCE_LABEL}
    </span>
  );
}
