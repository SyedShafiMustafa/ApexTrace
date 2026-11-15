import { Database, Flag, Info, MapPin, Radio, Users } from 'lucide-react';
import { useApp } from '@/context/AppContext';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatTile } from '@/components/ui/StatTile';
import { ResourceState } from '@/components/ui/ResourceState';
import { API_UNAVAILABLE } from '@/data/provenance';

/**
 * Race positions and classification are not part of the current API contract.
 * The route is retained, but the page states the limitation instead of
 * animating driver positions derived from telemetry coordinates.
 */
export function RaceHighlightsPage() {
  const { session, drivers, laps, loading, error, reload } = useApp();

  if (loading && !session) {
    return <ResourceState loading error={null} onRetry={reload} what="the session" />;
  }
  if (error && !session) {
    return <ResourceState loading={false} error={error} onRetry={reload} />;
  }
  if (!session) {
    return <p className="text-xs text-muted">No session data available from the API.</p>;
  }

  const telemetryLaps = laps.filter((lap) => lap.hasTelemetry).length;

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Race replay"
        title="Race Highlights"
        description={`${session.event.year} ${session.event.name} · ${session.name}`}
        actions={<ApiBadge />}
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Drivers" value={drivers.length} unit="entries" icon={Users} />
        <StatTile label="Laps ingested" value={laps.length} unit="laps" icon={Flag} />
        <StatTile label="Telemetry datasets" value={telemetryLaps} unit="laps" icon={Database} />
        <StatTile label="Session status" value={session.status} icon={Radio} />
      </div>

      <Panel title="Replay and classification are not available" subtitle="Current API contract">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 rounded-full border border-amber-500/30 bg-amber-500/[0.07] p-2">
            <Info className="h-4 w-4 text-amber-300" aria-hidden="true" />
          </span>
          <div className="min-w-0 space-y-2 text-[12px] leading-relaxed text-slate-300">
            <p>
              The ApexTrace API does not expose race positions, lap-by-lap classification or timing
              gaps between cars. The telemetry payload contains per-lap X/Y/Z samples, but those
              coordinates are not a classification and deriving running order from them would invent
              a result.
            </p>
            <p className="text-slate-400">
              This screen therefore shows no replay, no track animation and no standings. The route
              and navigation entry are kept so the gap is visible rather than hidden behind sample
              data.
            </p>
          </div>
        </div>

        <div className="mt-4 rounded border border-line bg-ink-850/50 px-3 py-2">
          <p className="text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">
            Not exposed by the current API
          </p>
          <ul className="mt-1.5 grid gap-1 sm:grid-cols-2">
            {API_UNAVAILABLE.map((item) => (
              <li key={item} className="flex gap-2 text-[11px] leading-relaxed text-muted">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-slate-600" />
                {item}
              </li>
            ))}
          </ul>
        </div>
      </Panel>

      <Panel title="What this session does provide" subtitle="Available from the endpoints already consumed">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded border border-line bg-ink-850/50 px-3 py-2.5">
            <p className="flex items-center gap-1.5 text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">
              <MapPin className="h-3 w-3" /> Event
            </p>
            <p className="mt-1 text-[12px] text-slate-200">
              {session.event.name} · round {session.event.round_number}
            </p>
            <p className="text-[10.5px] text-muted">
              {session.event.location ?? '—'} · {session.event.country ?? '—'} ·{' '}
              {session.session_date ?? 'date not recorded'}
            </p>
          </div>
          <div className="rounded border border-line bg-ink-850/50 px-3 py-2.5">
            <p className="flex items-center gap-1.5 text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">
              <Radio className="h-3 w-3" /> Session window
            </p>
            <p className="mt-1 text-[12px] text-slate-200">
              {session.session_start ?? '—'} → {session.session_end ?? '—'}
            </p>
            <p className="text-[10.5px] text-muted">
              {session.lap_count} laps · {session.driver_count} drivers · code {session.code}
            </p>
          </div>
        </div>
        <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
          Per-lap telemetry, lap times, sector splits and corner metrics for this session are
          available on the other screens, where they are read from the API.
        </p>
      </Panel>
    </div>
  );
}
