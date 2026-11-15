import { ArrowUpRight, Database, Flag, Gauge, MapPin, Radio, Route, Timer } from 'lucide-react';
import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { useApp } from '@/context/AppContext';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import { toTrace } from '@/api/adapters';
import { DriverAvatar } from '@/components/DriverChip';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { SourceNote } from '@/components/ui/SourceNote';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { StatTile } from '@/components/ui/StatTile';
import { ResourceState } from '@/components/ui/ResourceState';
import { buttonLinkClass } from '@/components/ui/buttonStyles';
import { LapTimeBarChart } from '@/charts/LapTimeBarChart';
import { TelemetryComparisonChart } from '@/charts/TelemetryComparisonChart';
import { driverBests, fastestLap } from '@/utils/lapStats';
import { formatDate, formatLapTime } from '@/utils/format';
import { cn } from '@/utils/cn';

export function OverviewPage() {
  const {
    sessions,
    session,
    sessionId,
    drivers,
    laps,
    settings,
    loading,
    error,
    reload,
    referenceLap,
    targetLap,
    referenceDriver,
    targetDriver,
    selectSession,
  } = useApp();

  const bests = useMemo(() => driverBests(drivers, laps), [drivers, laps]);
  const fastest = useMemo(() => fastestLap(laps), [laps]);
  const timedCount = useMemo(() => laps.filter((lap) => lap.valid).length, [laps]);
  const telemetryCount = useMemo(() => laps.filter((lap) => lap.hasTelemetry).length, [laps]);

  const referenceTraceRes = useApiResource(
    (signal) => api.lapTelemetry(sessionId as number, referenceLap!.id, signal),
    [sessionId, referenceLap?.id],
    { enabled: sessionId !== null && referenceLap !== null },
  );
  const targetTraceRes = useApiResource(
    (signal) => api.lapTelemetry(sessionId as number, targetLap!.id, signal),
    [sessionId, targetLap?.id],
    { enabled: sessionId !== null && targetLap !== null },
  );

  const referenceTrace = useMemo(
    () =>
      referenceTraceRes.data && referenceLap
        ? toTrace(
            referenceLap,
            referenceTraceRes.data.channels,
            referenceTraceRes.data.distance_m,
            referenceTraceRes.data.alignment.spacing_m,
          )
        : null,
    [referenceTraceRes.data, referenceLap],
  );
  const targetTrace = useMemo(
    () =>
      targetTraceRes.data && targetLap
        ? toTrace(
            targetLap,
            targetTraceRes.data.channels,
            targetTraceRes.data.distance_m,
            targetTraceRes.data.alignment.spacing_m,
          )
        : null,
    [targetTraceRes.data, targetLap],
  );

  const fastestDriver = fastest
    ? drivers.find((driver) => driver.id === fastest.driverId) ?? null
    : null;

  const sessionOptions = sessions.map((entry) => ({
    value: String(entry.id),
    label: `${entry.code} · ${entry.session_date ?? 'date not recorded'}`,
  }));

  const lapRows = bests.slice(0, 10).flatMap((row) =>
    row.lap.lapTimeSeconds === null
      ? []
      : [
          {
            driverId: row.driver.id,
            code: row.driver.code,
            teamColor: row.driver.teamColor,
            seconds: row.lap.lapTimeSeconds,
            lapLabel: `Lap ${row.lap.lapNumber} · ${row.lap.compound}`,
          },
        ],
  );

  if (loading && !session) {
    return <ResourceState loading error={null} onRetry={reload} what="the session" />;
  }
  if (error && !session) {
    return <ResourceState loading={false} error={error} onRetry={reload} />;
  }
  if (!session) {
    return (
      <Panel title="No sessions available">
        <p className="text-xs text-muted">
          The API returned no sessions. Nothing is displayed rather than showing sample data.
        </p>
      </Panel>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Session overview"
        title={`${session.event.year} ${session.event.name}`}
        description={
          <>
            {session.event.location ?? 'Location not recorded'} · {session.event.country ?? 'Country not recorded'} ·{' '}
            {session.name} ·{' '}
            {session.session_date ? formatDate(session.session_date) : 'Date not recorded'}
          </>
        }
        actions={
          <>
            <ApiBadge />
            <Link to="/compare" className={buttonLinkClass('primary')}>
              Open comparison
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </>
        }
      />

      <Panel
        title="Session context"
        subtitle="Selections are shared across every screen and come from /api/v1/sessions."
      >
        <div className="grid gap-3 sm:grid-cols-3">
          <Select
            label="Session"
            value={sessionId === null ? '' : String(sessionId)}
            options={sessionOptions}
            onChange={(value) => selectSession(Number(value))}
          />
          <div className="flex items-end">
            <div className="flex w-full items-center gap-2 rounded border border-line bg-ink-850 px-3 py-2 text-[11px] text-slate-400">
              <Radio className="h-3.5 w-3.5 text-emerald-400" />
              {drivers.length} drivers · {session.fastf1_version ?? 'FastF1 version not recorded'}
            </div>
          </div>
          <div className="flex items-end">
            <div className="flex w-full items-center gap-2 rounded border border-line bg-ink-850 px-3 py-2 text-[11px] text-slate-400">
              {referenceDriver && <DriverAvatar driver={referenceDriver} size="xs" />}
              <span className="truncate">
                {referenceDriver ? `${referenceDriver.code} reference` : 'No reference driver'} ·{' '}
                {targetDriver ? `${targetDriver.code} target` : 'no target'}
              </span>
            </div>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line-soft pt-3 text-[11px] text-muted">
          <span className="flex items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5 text-slate-500" />
            {session.event.location ?? '—'}
          </span>
          <span className="flex items-center gap-1.5">
            <Flag className="h-3.5 w-3.5 text-slate-500" />
            Round {session.event.round_number}
          </span>
          <span className="flex items-center gap-1.5">
            <Timer className="h-3.5 w-3.5 text-slate-500" />
            {laps.length} laps ingested
          </span>
          <span className="ml-auto rounded border border-emerald-500/25 bg-emerald-500/[0.06] px-2 py-0.5 text-[9px] font-semibold uppercase tracking-[0.1em] text-emerald-300">
            {session.status}
          </span>
        </div>
      </Panel>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="Fastest lap"
          value={fastest ? formatLapTime(fastest.lapTimeSeconds) : '—'}
          unit="s"
          icon={Timer}
          accent
          hint={
            fastest && fastestDriver
              ? `${fastestDriver.code} · lap ${fastest.lapNumber}`
              : 'No timed laps in this session'
          }
        />
        <StatTile
          label="Timed laps"
          value={timedCount}
          unit={`of ${laps.length}`}
          icon={Route}
          hint="Laps with a recorded lap time"
        />
        <StatTile
          label="Telemetry datasets"
          value={telemetryCount}
          unit="laps"
          icon={Database}
          hint="Laps whose telemetry is stored"
        />
        <StatTile
          label="Drivers"
          value={drivers.length}
          unit="entries"
          icon={Gauge}
          hint={`Session code ${session.code}`}
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Telemetry preview"
          subtitle="Speed overlay for the active reference and target laps, sampled by the API."
          actions={
            <Link to="/compare" className={buttonLinkClass('ghost')}>
              Full comparison
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          }
        >
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <span className="flex items-center gap-1.5 text-[11px] text-slate-300">
              {referenceDriver && <DriverAvatar driver={referenceDriver} size="xs" />}
              {referenceDriver?.code ?? '—'}
              <span className="text-muted">reference</span>
            </span>
            <span className="text-slate-700">vs</span>
            <span className="flex items-center gap-1.5 text-[11px] text-slate-300">
              {targetDriver && <DriverAvatar driver={targetDriver} size="xs" />}
              {targetDriver?.code ?? '—'}
              <span className="text-muted">target</span>
            </span>
            <span className="ml-auto text-[10px] text-muted">
              {referenceLap ? `Lap ${referenceLap.lapNumber}` : 'No lap'} ·{' '}
              {targetLap ? `Lap ${targetLap.lapNumber}` : 'No lap'}
            </span>
          </div>

          <ResourceState
            loading={referenceTraceRes.loading || targetTraceRes.loading}
            error={referenceTraceRes.error ?? targetTraceRes.error}
            onRetry={() => {
              referenceTraceRes.reload();
              targetTraceRes.reload();
            }}
            what="telemetry"
          />

          {referenceTrace && targetTrace && referenceDriver && targetDriver ? (
            <TelemetryComparisonChart
              reference={referenceTrace}
              target={targetTrace}
              referenceCode={referenceDriver.code}
              targetCode={targetDriver.code}
              visibleChannels={['speed']}
              showReference
              showTarget
              settings={settings}
            />
          ) : (
            !referenceTraceRes.loading &&
            !targetTraceRes.loading &&
            !referenceTraceRes.error &&
            !targetTraceRes.error && (
              <p className="rounded border border-dashed border-line-strong px-4 py-10 text-center text-xs text-muted">
                {referenceLap?.hasTelemetry && targetLap?.hasTelemetry
                  ? 'The API returned no speed samples for this lap pair.'
                  : 'Select a reference and target lap that have telemetry recorded.'}
              </p>
            )
          )}
        </Panel>

        <Panel title="Session summary" subtitle={`${session.event.name} · ${session.name}`}>
          <dl className="space-y-2.5 text-[12px]">
            <SummaryRow label="Event" value={session.event.name} />
            <SummaryRow label="Round" value={String(session.event.round_number)} />
            <SummaryRow label="Location" value={session.event.location ?? '—'} />
            <SummaryRow label="Country" value={session.event.country ?? '—'} />
            <SummaryRow label="Session start" value={session.session_start ?? '—'} />
            <SummaryRow label="Session end" value={session.session_end ?? '—'} />
            <SummaryRow label="Laps" value={String(session.lap_count)} />
            <SummaryRow label="Drivers" value={String(session.driver_count)} />
            <SummaryRow label="Ingested" value={session.last_ingested_at ?? '—'} />
          </dl>
          <div className="mt-4 rounded border border-line bg-ink-850/60 px-3 py-2 text-[10px] leading-relaxed text-slate-500">
            Weather, circuit length, DRS zones and per-lap top speed are not exposed by the current
            API and are therefore not shown.
          </div>
        </Panel>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel className="xl:col-span-1" title="Lap-time overview" subtitle="Best valid lap per driver, top ten.">
          {lapRows.length > 0 ? (
            <LapTimeBarChart
              rows={lapRows}
              referenceDriverId={referenceDriver?.id ?? ''}
              targetDriverId={targetDriver?.id ?? ''}
              animations={settings.chartAnimations && !settings.reducedMotion}
              height={300}
            />
          ) : (
            <p className="py-10 text-center text-xs text-muted">No timed laps recorded in this session.</p>
          )}
        </Panel>

        <Panel
          className="xl:col-span-2"
          title="Driver performance snapshot"
          subtitle="Ranked by best timed lap returned by the API."
          flush
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-[12px]">
              <thead>
                <tr className="border-b border-line text-[9px] uppercase tracking-[0.12em] text-slate-500">
                  <th className="px-4 py-2 font-semibold">Pos</th>
                  <th className="px-4 py-2 font-semibold">Driver</th>
                  <th className="px-4 py-2 font-semibold">Team</th>
                  <th className="px-4 py-2 text-right font-semibold">Best lap</th>
                  <th className="px-4 py-2 text-right font-semibold">Gap</th>
                  <th className="px-4 py-2 text-right font-semibold">Timed laps</th>
                  <th className="px-4 py-2 text-right font-semibold">Lap</th>
                </tr>
              </thead>
              <tbody>
                {bests.slice(0, 8).map((row) => {
                  const counted = laps.filter((lap) => lap.driverId === row.driver.id && lap.valid).length;
                  return (
                    <tr
                      key={row.driver.id}
                      className="border-b border-line-soft/70 transition-colors last:border-0 hover:bg-ink-850/60"
                    >
                      <td className="px-4 py-2 font-mono text-slate-400">{row.position}</td>
                      <td className="px-4 py-2">
                        <span className="flex items-center gap-2">
                          <DriverAvatar driver={row.driver} size="xs" />
                          <span className="font-medium text-slate-200">{row.driver.code}</span>
                          <span className="text-muted">{row.driver.lastName}</span>
                        </span>
                      </td>
                      <td className="px-4 py-2 text-muted">{row.driver.team}</td>
                      <td className="px-4 py-2 text-right font-mono text-slate-200">
                        {formatLapTime(row.lap.lapTimeSeconds)}
                      </td>
                      <td
                        className={cn(
                          'px-4 py-2 text-right font-mono',
                          row.position === 1 ? 'text-emerald-400' : 'text-slate-400',
                        )}
                      >
                        {row.position === 1 ? '—' : `+${row.gapSeconds.toFixed(3)}`}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-slate-400">{counted}</td>
                      <td className="px-4 py-2 text-right text-slate-500">{row.lap.lapNumber}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {bests.length === 0 && (
            <p className="px-4 py-10 text-center text-xs text-muted">
              No driver has a timed lap in this session.
            </p>
          )}
        </Panel>
      </div>

      <SourceNote />
    </div>
  );
}

function SummaryRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="shrink-0 text-[10px] uppercase tracking-[0.1em] text-slate-500">{label}</dt>
      <dd className="min-w-0 break-words text-right text-[11px] leading-snug text-slate-300">
        {value}
      </dd>
    </div>
  );
}
