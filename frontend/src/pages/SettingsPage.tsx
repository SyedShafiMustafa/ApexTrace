import { Database, HardDrive, RotateCcw, Server, Settings2, ShieldCheck } from 'lucide-react';
import { useApp } from '@/context/AppContext';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import { API_BASE_URL } from '@/api/client';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { SourceNote } from '@/components/ui/SourceNote';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { Toggle } from '@/components/ui/Toggle';
import { Button } from '@/components/ui/Button';
import { ResourceState } from '@/components/ui/ResourceState';
import { API_UNAVAILABLE } from '@/data/provenance';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';

export function SettingsPage() {
  const { session, sessions, drivers, laps, settings, updateSettings, resetSettings } = useApp();

  const healthRes = useApiResource((signal) => api.health(signal), []);
  const readinessRes = useApiResource((signal) => api.readiness(signal), []);
  const cornersRes = useApiResource(
    (signal) => (session ? api.corners(session.id, signal) : Promise.resolve(null)),
    [session?.id],
    { enabled: session !== null },
  );

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Settings & data"
        title="Configuration"
        description="Display preferences persist in local storage. Data panels below report the live API state."
        actions={<ApiBadge />}
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Display settings"
          subtitle="These controls affect every screen and are stored locally in this browser."
          actions={<Settings2 className="h-4 w-4 text-slate-500" />}
        >
          <div className="divide-y divide-line-soft">
            <Toggle
              label="Show data-source badges"
              description="Inline labels confirming that a panel reads from the API."
              checked={settings.showSourceBadges}
              onChange={(checked) => updateSettings({ showSourceBadges: checked })}
            />
            <Toggle
              label="Compact tables"
              description="Reduces row density in data tables on wide screens."
              checked={settings.compactTables}
              onChange={(checked) => updateSettings({ compactTables: checked })}
            />
            <Toggle
              label="Chart animations"
              description="Short entry animations for chart series. Disable for a fully static interface."
              checked={settings.chartAnimations}
              onChange={(checked) => updateSettings({ chartAnimations: checked })}
            />
            <Toggle
              label="Reduced motion"
              description="Overrides chart animations and keeps transitions minimal."
              checked={settings.reducedMotion}
              onChange={(checked) => updateSettings({ reducedMotion: checked })}
            />
          </div>

          <div className="mt-4 border-t border-line-soft pt-4">
            <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">Units</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {(['metric', 'imperial'] as const).map((unit) => (
                <button
                  key={unit}
                  type="button"
                  onClick={() => updateSettings({ units: unit })}
                  aria-pressed={settings.units === unit}
                  className={cn(
                    'rounded border px-3 py-2 text-[11px] font-medium capitalize transition-colors',
                    settings.units === unit
                      ? 'border-accent/50 bg-accent/10 text-accent-soft'
                      : 'border-line bg-ink-850 text-slate-400 hover:text-slate-200',
                  )}
                >
                  {unit === 'metric' ? 'Metric · km/h, m' : 'Imperial · mph, ft'}
                </button>
              ))}
            </div>
            <p className="mt-2 text-[10px] text-slate-600">
              Unit conversion is presentation-only; API values are metric.
            </p>
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line-soft pt-3">
            <span className="text-[10px] text-slate-600">
              Settings are stored under <span className="font-mono">apextrace.display-settings</span>.
            </span>
            <Button variant="danger" onClick={resetSettings}>
              <RotateCcw className="h-3.5 w-3.5" />
              Reset settings
            </Button>
          </div>
        </Panel>

        <Panel
          title="Active session"
          subtitle="Context shared by every screen."
          actions={<Database className="h-4 w-4 text-slate-500" />}
        >
          {session ? (
            <dl className="space-y-2 text-[11px]">
              <SettingRow label="Event" value={session.event.name} />
              <SettingRow label="Session" value={session.name} />
              <SettingRow label="Season" value={String(session.event.year)} />
              <SettingRow label="Round" value={String(session.event.round_number)} />
              <SettingRow label="Location" value={session.event.location ?? '—'} />
              <SettingRow
                label="Date"
                value={session.session_date ? formatDate(session.session_date) : '—'}
              />
              <SettingRow label="Start" value={session.session_start ?? '—'} />
              <SettingRow label="Laps" value={String(session.lap_count)} />
              <SettingRow label="Drivers" value={String(session.driver_count)} />
            </dl>
          ) : (
            <p className="text-xs text-muted">No session loaded.</p>
          )}
          <div className="mt-3 rounded border border-line bg-ink-850/60 px-3 py-2">
            <p className="text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">
              API base URL
            </p>
            <p className="mt-1 break-all font-mono text-[10.5px] text-slate-300">{API_BASE_URL}</p>
            <p className="mt-1 text-[10px] leading-relaxed text-slate-500">
              Configured through <span className="font-mono">VITE_API_BASE_URL</span>.
            </p>
          </div>
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Backend health"
          subtitle="GET /api/v1/health"
          actions={<Server className="h-4 w-4 text-slate-500" />}
        >
          <ResourceState
            loading={healthRes.loading}
            error={healthRes.error}
            onRetry={healthRes.reload}
            what="health status"
          />
          {healthRes.data && (
            <dl className="space-y-2 text-[11px]">
              <SettingRow label="Status" value={healthRes.data.status} />
              <SettingRow label="Service" value={healthRes.data.service} />
              <SettingRow label="Version" value={healthRes.data.version} />
            </dl>
          )}
        </Panel>

        <Panel
          title="Readiness"
          subtitle="GET /api/v1/health/ready"
          actions={<ShieldCheck className="h-4 w-4 text-emerald-400/80" />}
        >
          <ResourceState
            loading={readinessRes.loading}
            error={readinessRes.error}
            onRetry={readinessRes.reload}
            what="readiness"
          />
          {readinessRes.data && (
            <>
              <div className="mb-2 flex items-center gap-2">
                <StatusPill
                  status={readinessRes.data.status === 'ready' ? 'available' : 'unavailable'}
                  label={readinessRes.data.status}
                />
                <span className="text-[10px] text-slate-500">version {readinessRes.data.version}</span>
              </div>
              <ul className="space-y-1.5">
                {readinessRes.data.checks.map((check) => (
                  <li
                    key={check.name}
                    className="flex items-center justify-between gap-3 rounded border border-line bg-ink-850/50 px-3 py-2 text-[11px]"
                  >
                    <span className="text-slate-300">{check.name.replace(/_/g, ' ')}</span>
                    <span className="flex items-center gap-2 text-right">
                      <span className="text-[10px] text-muted">{check.detail}</span>
                      <StatusPill status={check.ready ? 'available' : 'unavailable'} />
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Panel>
      </div>

      <Panel
        title="Data availability"
        subtitle="Counts from the loaded session responses."
        actions={<HardDrive className="h-4 w-4 text-slate-500" />}
        flush
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] border-collapse text-left text-[11px]">
            <thead>
              <tr className="border-b border-line text-[9px] uppercase tracking-[0.12em] text-slate-500">
                <th className="px-4 py-2 font-semibold">Dataset</th>
                <th className="px-4 py-2 font-semibold">Scope</th>
                <th className="px-4 py-2 font-semibold">Status</th>
                <th className="px-4 py-2 font-semibold">Detail</th>
              </tr>
            </thead>
            <tbody>
              <Row
                dataset="Seasons and events"
                scope={`${sessions.length} sessions`}
                status="available"
                detail="Session catalogue with event, season and round metadata."
              />
              <Row
                dataset="Drivers"
                scope={`${drivers.length} entries`}
                status="available"
                detail="Driver number, code, name, team and team colour."
              />
              <Row
                dataset="Laps"
                scope={`${laps.length} laps · ${laps.filter((lap) => lap.valid).length} timed`}
                status="available"
                detail="Lap time, sector splits, compound, tyre life, telemetry status."
              />
              <Row
                dataset="Telemetry"
                scope={`${laps.filter((lap) => lap.hasTelemetry).length} datasets`}
                status={laps.some((lap) => lap.hasTelemetry) ? 'available' : 'unavailable'}
                detail="Distance-aligned channels returned per lap."
              />
              <Row
                dataset="Comparison"
                scope="On demand"
                status="available"
                detail="Delta values, gain/loss intervals and alignment warnings."
              />
              <Row
                dataset="Corner metrics"
                scope={
                  cornersRes.data
                    ? `${cornersRes.data.circuit.corner_count} markers`
                    : cornersRes.loading
                      ? 'Loading'
                      : 'Unavailable'
                }
                status={
                  cornersRes.loading ? 'partial' : cornersRes.data ? 'available' : 'unavailable'
                }
                detail={
                  cornersRes.data
                    ? `Session-specific source markers for ${cornersRes.data.circuit.circuit_name}.`
                    : cornersRes.error
                      ? cornersRes.error.message
                      : 'No session-specific circuit marker metadata is available.'
                }
              />
            </tbody>
          </table>
        </div>
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Data policy"
          subtitle="Where the displayed values come from."
          actions={<ShieldCheck className="h-4 w-4 text-emerald-400/80" />}
        >
          <SourceNote />
        </Panel>

        <Panel title="Not available from the API" subtitle="Rendered as limitations, never as estimates.">
          <ul className="space-y-2">
            {API_UNAVAILABLE.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2 rounded border border-line bg-ink-850/50 px-3 py-2 text-[11px] leading-relaxed text-slate-400"
              >
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400/70" />
                {item}
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  );
}

function SettingRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="shrink-0 text-[9px] uppercase tracking-[0.1em] text-slate-500">{label}</dt>
      <dd className="min-w-0 break-words text-right text-[10.5px] leading-snug text-slate-300">
        {value}
      </dd>
    </div>
  );
}

function Row({
  dataset,
  scope,
  status,
  detail,
}: {
  dataset: string;
  scope: string;
  status: 'available' | 'partial' | 'unavailable';
  detail: string;
}) {
  return (
    <tr className="border-b border-line-soft/60 last:border-0">
      <td className="px-4 py-2 font-medium text-slate-300">{dataset}</td>
      <td className="px-4 py-2 text-muted">{scope}</td>
      <td className="px-4 py-2">
        <StatusPill status={status} />
      </td>
      <td className="px-4 py-2 text-muted">{detail}</td>
    </tr>
  );
}
