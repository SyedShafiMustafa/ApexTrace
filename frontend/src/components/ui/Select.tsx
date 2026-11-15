import { ChevronDown } from 'lucide-react';
import { useId } from 'react';
import { cn } from '@/utils/cn';

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

interface SelectProps {
  label?: string;
  value: string;
  options: SelectOption[];
  onChange: (value: string) => void;
  className?: string;
  id?: string;
  disabled?: boolean;
  hideLabel?: boolean;
}

export function Select({
  label,
  value,
  options,
  onChange,
  className,
  id,
  disabled = false,
  hideLabel = false,
}: SelectProps) {
  const generatedId = useId();
  const selectId = id ?? generatedId;

  return (
    <div className={cn('min-w-0', className)}>
      {label && !hideLabel && (
        <label
          htmlFor={selectId}
          className="mb-1.5 block text-[10px] font-semibold uppercase tracking-[0.14em] text-muted"
        >
          {label}
        </label>
      )}
      <div className="relative">
        <select
          id={selectId}
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
          aria-label={hideLabel ? label : undefined}
          className={cn(
            'w-full appearance-none rounded border border-line bg-ink-850 py-2 pl-3 pr-9 text-[13px] text-slate-200',
            'transition-colors hover:border-line-strong focus:border-accent/70 focus:outline-none focus:ring-1 focus:ring-accent/30',
            'disabled:cursor-not-allowed disabled:opacity-50',
          )}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value} disabled={option.disabled}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown
          aria-hidden="true"
          className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted"
        />
      </div>
    </div>
  );
}
