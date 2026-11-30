import { render, screen } from '@testing-library/react';
import { MemoryRouter, Outlet } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import App from './App';

vi.mock('@/layouts/AppShell', () => ({
  AppShell: () => (
    <div>
      <span>shell</span>
      <Outlet />
    </div>
  ),
}));

vi.mock('@/pages/OverviewPage', () => ({ OverviewPage: () => <h1>overview page</h1> }));
vi.mock('@/pages/ComparePage', () => ({ ComparePage: () => <h1>compare page</h1> }));
vi.mock('@/pages/CornersPage', () => ({ CornersPage: () => <h1>corners page</h1> }));
vi.mock('@/pages/ExplorerPage', () => ({ ExplorerPage: () => <h1>explorer page</h1> }));
vi.mock('@/pages/DriverProfilePage', () => ({ DriversPage: () => <h1>drivers page</h1> }));
vi.mock('@/pages/AnalysisPage', () => ({ AnalysisPage: () => <h1>analysis page</h1> }));
vi.mock('@/pages/RaceHighlightsPage', () => ({ RaceHighlightsPage: () => <h1>highlights page</h1> }));
vi.mock('@/pages/SettingsPage', () => ({ SettingsPage: () => <h1>settings page</h1> }));

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe('App routing', () => {
  it.each([
    ['/', 'overview page'],
    ['/compare', 'compare page'],
    ['/corners', 'corners page'],
    ['/explorer', 'explorer page'],
    ['/drivers', 'drivers page'],
    ['/analysis', 'analysis page'],
    ['/highlights', 'highlights page'],
    ['/settings', 'settings page'],
  ])('renders %s inside the shell', (path, heading) => {
    renderAt(path);

    expect(screen.getByText('shell')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument();
  });

  it('redirects an unknown deep link to the overview', () => {
    renderAt('/does-not-exist');

    expect(screen.getByRole('heading', { name: 'overview page' })).toBeInTheDocument();
    expect(screen.queryByText('compare page')).not.toBeInTheDocument();
  });

  it('honours a percent-encoded nested path by falling back to the overview', () => {
    renderAt('/compare/target-lap/42');

    expect(screen.getByRole('heading', { name: 'overview page' })).toBeInTheDocument();
  });
});
