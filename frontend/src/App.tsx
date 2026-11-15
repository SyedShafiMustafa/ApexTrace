import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from '@/layouts/AppShell';
import { OverviewPage } from '@/pages/OverviewPage';
import { ComparePage } from '@/pages/ComparePage';
import { CornersPage } from '@/pages/CornersPage';
import { ExplorerPage } from '@/pages/ExplorerPage';
import { DriversPage } from '@/pages/DriverProfilePage';
import { AnalysisPage } from '@/pages/AnalysisPage';
import { RaceHighlightsPage } from '@/pages/RaceHighlightsPage';
import { SettingsPage } from '@/pages/SettingsPage';

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OverviewPage />} />
        <Route path="compare" element={<ComparePage />} />
        <Route path="corners" element={<CornersPage />} />
        <Route path="explorer" element={<ExplorerPage />} />
        <Route path="drivers" element={<DriversPage />} />
        <Route path="analysis" element={<AnalysisPage />} />
        <Route path="highlights" element={<RaceHighlightsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
