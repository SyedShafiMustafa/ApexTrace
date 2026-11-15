import { Activity, ChevronRight, Flag, X } from 'lucide-react';
import { NavLink } from 'react-router-dom';
import { useApp } from '@/context/AppContext';
import { DATA_SOURCE_SHORT } from '@/data/provenance';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';
import { NAV_ITEMS } from './navigation';

interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ open, onClose }: SidebarProps) {
  const { session, loading } = useApp();

  return (
    <>
      <div
        className={cn(
          'fixed inset-0 z-30 bg-black/60 backdrop-blur-sm transition-opacity lg:hidden',
          open ? 'opacity-100' : 'pointer-events-none opacity-0',
        )}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 flex w-[248px] flex-col border-r border-line bg-ink-900 transition-transform duration-200 lg:translate-x-0',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
        aria-label="Primary navigation"
      >
        <div className="flex h-16 items-center justify-between border-b border-line-soft px-4">
          <NavLink to="/" className="group flex items-center gap-2.5" onClick={onClose}>
            <span className="relative flex h-8 w-8 items-center justify-center rounded bg-accent/12 ring-1 ring-inset ring-accent/40">
              <Activity className="h-4 w-4 text-accent-soft" aria-hidden="true" />
              <span className="absolute -bottom-1 -right-1 flex h-3.5 w-3.5 items-center justify-center rounded-sm bg-accent text-[7px] font-bold text-white">
                AT
              </span>
            </span>
            <span className="leading-none">
              <span className="block text-[15px] font-semibold tracking-[0.16em] text-white">
                APEXTRACE
              </span>
              <span className="mt-1 block text-[8px] font-medium uppercase tracking-[0.24em] text-slate-500">
                Telemetry intelligence
              </span>
            </span>
          </NavLink>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-ink-750 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-4">
          <p className="mb-2 px-2 text-[9px] font-semibold uppercase tracking-[0.2em] text-slate-600">
            Workspace
          </p>
          <ul className="space-y-0.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.end}
                    onClick={onClose}
                    className={({ isActive }) =>
                      cn(
                        'group relative flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[12.5px] transition-colors',
                        isActive
                          ? 'bg-ink-750 text-white'
                          : 'text-slate-400 hover:bg-ink-800 hover:text-slate-200',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <span
                          className={cn(
                            'absolute left-0 top-1/2 h-5 w-[2px] -translate-y-1/2 rounded-r bg-accent transition-opacity',
                            isActive ? 'opacity-100' : 'opacity-0',
                          )}
                        />
                        <Icon
                          className={cn(
                            'h-4 w-4 shrink-0',
                            isActive ? 'text-accent-soft' : 'text-slate-500 group-hover:text-slate-300',
                          )}
                          aria-hidden="true"
                        />
                        <span className="min-w-0 flex-1 truncate font-medium">{item.label}</span>
                        {isActive && <ChevronRight className="h-3 w-3 text-slate-500" />}
                      </>
                    )}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="border-t border-line-soft p-3">
          <div className="rounded-md border border-line bg-ink-850 p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[9px] font-semibold uppercase tracking-[0.16em] text-slate-500">
                Active session
              </span>
              <Flag className="h-3 w-3 text-accent-soft" aria-hidden="true" />
            </div>
            <p className="mt-1.5 text-[12px] font-medium leading-snug text-slate-200">
              {session ? `${session.event.year} ${session.event.name}` : loading ? 'Loading…' : 'No session'}
            </p>
            <p className="mt-0.5 text-[10px] text-muted">
              {session ? `${session.name} · ${session.session_date ? formatDate(session.session_date) : 'date not recorded'}` : '—'}
            </p>
            <div className="mt-2 flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              <span className="text-[9px] font-semibold uppercase tracking-[0.12em] text-emerald-300/90">
                {DATA_SOURCE_SHORT}
              </span>
            </div>
          </div>
          <p className="mt-3 px-1 text-[9px] uppercase tracking-[0.14em] text-slate-600">
            API-backed dashboard · v0.1.0
          </p>
        </div>
      </aside>
    </>
  );
}
