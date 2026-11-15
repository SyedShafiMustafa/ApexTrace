import type { ReactNode } from 'react';
import { cn } from '@/utils/cn';

interface PanelProps {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  flush?: boolean;
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className,
  bodyClassName,
  flush = false,
}: PanelProps) {
  return (
    <section
      className={cn(
        'group overflow-hidden rounded-xl border border-line/80 bg-gradient-to-b from-ink-850/90 to-ink-900/90 shadow-[0_20px_60px_-30px_rgba(225,6,0,0.4)] backdrop-blur-sm transition-all duration-300 hover:border-accent/40 hover:shadow-[0_25px_70px_-25px_rgba(225,6,0,0.6)]',
        className,
      )}
    >
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line-soft/80 bg-gradient-to-r from-ink-900/60 to-transparent px-4 py-3 sm:px-5">
          <div className="min-w-0">
            {title && (
              <h2 className="text-[13px] font-semibold uppercase tracking-[0.16em] text-slate-100">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-1 text-xs leading-relaxed text-slate-400">{subtitle}</p>
            )}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn(flush ? '' : 'p-4 sm:p-5', bodyClassName)}>{children}</div>
    </section>
  );
}
