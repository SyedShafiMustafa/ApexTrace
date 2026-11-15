import { cn } from '@/utils/cn';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md';

export const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    'border-accent/70 bg-accent text-white hover:border-accent-bright hover:bg-accent-bright focus:ring-accent/40',
  secondary:
    'border-line-strong bg-ink-800 text-slate-200 hover:border-slate-500 hover:bg-ink-750 focus:ring-slate-500/30',
  ghost:
    'border-transparent bg-transparent text-slate-400 hover:bg-ink-800 hover:text-slate-200 focus:ring-slate-500/30',
  danger:
    'border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20 focus:ring-rose-500/30',
};

export const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: 'px-2.5 py-1.5 text-[11px]',
  md: 'px-3.5 py-2 text-[12px]',
};

export const buttonLinkClass = (
  variant: ButtonVariant = 'secondary',
  size: ButtonSize = 'sm',
): string =>
  cn(
    'inline-flex items-center justify-center gap-1.5 rounded border font-medium transition-colors focus:outline-none focus:ring-2',
    BUTTON_VARIANTS[variant],
    BUTTON_SIZES[size],
  );
