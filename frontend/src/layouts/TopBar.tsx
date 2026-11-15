import { Menu } from 'lucide-react';
import { BackendStatus } from '@/components/BackendStatus';
import { useLocation } from 'react-router-dom';
import { useApp } from '@/context/AppContext';
import { Select } from '@/components/ui/Select';
import { NAV_ITEMS } from './navigation';

interface TopBarProps {
  onOpenMenu: () => void;
}

export function TopBar({ onOpenMenu }: TopBarProps) {
  const { session, sessions, selectSession } = useApp();
  const location = useLocation();
  const current =
    NAV_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to),
    ) ?? NAV_ITEMS[0];

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-ink-950/85 backdrop-blur">
      <div className="flex min-h-16 flex-wrap items-center gap-3 px-4 py-2.5 sm:px-6 lg:px-8">
        <button
          type="button"
          onClick={onOpenMenu}
          className="rounded border border-line bg-ink-850 p-2 text-slate-300 hover:border-line-strong hover:text-white lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-semibold uppercase tracking-[0.18em] text-slate-500">
              ApexTrace
            </span>
            <span className="text-slate-700">/</span>
            <span className="text-[10px] font-semibold uppercase tracking-[0.18em] text-accent-soft">
              {current.shortLabel}
            </span>
          </div>
          <p className="mt-0.5 truncate text-[13px] font-medium text-slate-200">{current.label}</p>
        </div>

        <BackendStatus />

        <div className="w-full min-w-0 sm:w-[268px]">
          <Select
            label="Active session"
            hideLabel
            value={session ? String(session.id) : ''}
            onChange={(value) => selectSession(Number(value))}
            options={sessions.map((entry) => ({
              value: String(entry.id),
              label: `${entry.code} · ${entry.session_date ?? `session ${entry.id}`}`,
            }))}
          />
        </div>

        <div
          className="flex h-8 w-8 items-center justify-center rounded-full border border-line bg-ink-800 text-[10px] font-semibold text-slate-300"
          title="ApexTrace workspace"
        >
          AT
        </div>
      </div>
    </header>
  );
}
