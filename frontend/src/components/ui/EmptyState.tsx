import type { LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ icon: Icon, title, description, action }: EmptyStateProps) {
  return (
    <div className="group flex flex-col items-center justify-center gap-2.5 rounded-lg border border-dashed border-line-strong/80 bg-gradient-to-b from-ink-850/60 to-ink-900/40 px-6 py-12 text-center transition-all duration-300 hover:border-accent/40 hover:bg-gradient-to-b hover:from-ink-850/80 hover:to-ink-900/60">
      <div className="rounded-full border border-line-soft bg-ink-900/80 p-3 transition-all duration-300 group-hover:border-accent/40 group-hover:bg-accent/5">
        <Icon className="h-6 w-6 text-slate-500 transition-colors duration-300 group-hover:text-accent-soft" aria-hidden="true" />
      </div>
      <p className="text-sm font-semibold text-slate-200">{title}</p>
      <p className="max-w-sm text-xs leading-relaxed text-slate-400">{description}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}
