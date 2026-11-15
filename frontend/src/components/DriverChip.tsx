import type { Driver } from '@/types';
import { cn } from '@/utils/cn';

const SIZES = {
  xs: 'h-6 w-6 text-[9px]',
  sm: 'h-8 w-8 text-[10px]',
  md: 'h-10 w-10 text-[12px]',
  lg: 'h-14 w-14 text-base',
};

export function DriverAvatar({
  driver,
  size = 'sm',
  className,
}: {
  driver: Driver;
  size?: keyof typeof SIZES;
  className?: string;
}) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-full border-2 font-semibold text-white',
        SIZES[size],
        className,
      )}
      style={{
        borderColor: driver.teamColor,
        backgroundColor: `${driver.teamColor}22`,
      }}
      aria-hidden="true"
    >
      {driver.code}
    </span>
  );
}

export function DriverIdentity({
  driver,
  secondary = 'team',
  className,
}: {
  driver: Driver;
  secondary?: 'team' | 'number' | 'none';
  className?: string;
}) {
  return (
    <span className={cn('flex min-w-0 items-center gap-2.5', className)}>
      <DriverAvatar driver={driver} />
      <span className="min-w-0">
        <span className="block truncate text-[12.5px] font-medium text-slate-200">
          {driver.fullName}
        </span>
        {secondary !== 'none' && (
          <span className="block truncate text-[10px] text-muted">
            {secondary === 'team' ? driver.team : `#${driver.number}`}
          </span>
        )}
      </span>
    </span>
  );
}

export function TeamStripe({ color, className }: { color: string; className?: string }) {
  return <span className={cn('block h-1 w-6 rounded-full', className)} style={{ backgroundColor: color }} />;
}
