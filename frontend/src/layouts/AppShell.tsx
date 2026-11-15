import { useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';
import { DATA_SOURCE_SHORT } from '@/data/provenance';

export function AppShell() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  return (
    <div className="min-h-screen bg-ink-950 text-slate-200">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="lg:pl-[248px]">
        <TopBar onOpenMenu={() => setSidebarOpen(true)} />
        <main className="mx-auto w-full max-w-[1640px] px-4 py-5 sm:px-6 lg:px-8">
          <Outlet />
          <footer className="mt-8 flex flex-wrap items-center justify-between gap-2 border-t border-line-soft pt-4 text-[10px] uppercase tracking-[0.12em] text-slate-600">
            <span>ApexTrace dashboard · values served by the ApexTrace API</span>
            <span className="flex items-center gap-1.5">
              <span className="h-1 w-1 rounded-full bg-emerald-400" />
              {DATA_SOURCE_SHORT}
            </span>
          </footer>
        </main>
      </div>
    </div>
  );
}
