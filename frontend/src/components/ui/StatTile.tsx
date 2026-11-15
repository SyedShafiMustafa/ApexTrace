import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { cn } from '@/utils/cn';

interface StatTileProps {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: ReactNode;
  icon?: LucideIcon;
  accent?: boolean;
  className?: string;
}

export function StatTile({
  label,
  value,
  unit,
  hint,
  icon: Icon,
  accent = false,
  className,
}: StatTileProps) {
  return (
    <div
      className={cn(
        'group rounded-md border border-line bg-gradient-to-b from-ink-850/80 to-ink-900/70 px-3.5 py-3 transition-all duration-200 hover:border-line-strong hover:shadow-[0_10px_40px_-20px_rgba(148,163,184,0.4)]',
        accent && 'border-accent/30 bg-gradient-to-b from-accent/[0.08] to-ink-900/70 hover:border-accent/50',
        className,
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500 transition-colors group-hover:text-slate-400">{label}</p>
        {Icon && <Icon className={cn('h-3.5 w-3.5 transition-colors', accent ? 'text-accent-soft' : 'text-slate-500 group-hover:text-slate-400')} />}
      </div>
      <p className="mt-1.5 flex items-baseline gap-1 font-mono text-xl font-semibold tracking-tight text-slate-100">
        {value}
        {unit && <span className="text-[11px] font-normal tracking-normal text-slate-500">{unit}</span>}
      </p>
      {hint && <p className="mt-1 text-[11px] leading-snug text-slate-500">{hint}</p>}
    </div>
  );
}
