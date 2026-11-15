import { ArrowUpRight, Database, Flag, Gauge, Target, Timer, TrendingDown } from 'lucide-react';
import { useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '@/context/AppContext';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { StatTile } from '@/components/ui/StatTile';
import { StatusPill } from '@/components/ui/StatusPill';
import { Button } from '@/components/ui/Button';
import { ResourceState } from '@/components/ui/ResourceState';
import { LapTrendChart } from '@/charts/LapTrendChart';
import { averageLapTime, bestLapOf, driverBests, lapTimeSpread } from '@/utils/lapStats';
import { formatDelta, formatLapTime, formatNumber } from '@/utils/format';

export function DriversPage() {
  const {
    session,
    drivers,
    laps,
    settings,
    loading,
    error,
    reload,
    referenceDriver,
    referenceDriverId,
    selectReferenceDriver,
    selectTargetDriver,
  } = useApp();
  const navigate = useNavigate();

  const driverLaps = useMemo(
    () => laps.filter((lap) => lap.driverId === referenceDriverId),
    [laps, referenceDriverId],
  );

  const best = useMemo(() => bestLapOf(driverLaps), [driverLaps]);
  const average = useMemo(() => averageLapTime(driverLaps), [driverLaps]);
  const spread = useMemo(() => lapTimeSpread(driverLaps), [driverLaps]);
  const timed = driverLaps.filter((lap) => lap.valid);
  const sessionBest = useMemo(() => bestLapOf(laps), [laps]);
  const sessionBestDriver = sessionBest
    ? drivers.find((driver) => driver.id === sessionBest.driverId) ?? null
    : null;
  const bests = useMemo(() => driverBests(drivers, laps), [drivers, laps]);
  const position = bests.find((entry) => entry.driver.id === referenceDriverId)?.position ?? null;

  const trendRows = timed
    .filter((lap) => lap.lapTimeSeconds !== null)
    .sort((a, b) => a.lapNumber - b.lapNumber)
    .map((lap) => ({
      lapNumber: lap.lapNumber,
      seconds: lap.lapTimeSeconds as number,
      compound: lap.compound,
      isPitLap: false,
      isSelected: lap.id === best?.id,
      isPersonalBest: lap.id === best?.id,
    }));

  const compounds = [...new Set(driverLaps.map((lap) => lap.compound))];

  if (loading && !session) {
    return <ResourceState loading error={null} onRetry={reload} what="the session" />;
  }
  if (error && !session) {
    return <ResourceState loading={false} error={error} onRetry={reload} />;
  }
  if (!session || !referenceDriver) {
    return <p className="text-xs text-muted">No driver data available from the API.</p>;
  }

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Driver profile"
        title={referenceDriver.fullName}
        description={`${referenceDriver.team} · #${referenceDriver.number} · session statistics for ${session.event.name} ${session.name}. These are not season standings.`}
        actions={
          <>
            <ApiBadge />
            <Button
              variant="primary"
              onClick={() => {
                if (referenceDriverId) selectTargetDriver(referenceDriverId);
                navigate('/compare');
              }}
            >
              Compare this driver
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Button>
          </>
        }
      />

      <Panel title="Driver and session" subtitle="Statistics below are computed from the laps returned for this session.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select
            label="Driver"
            value={referenceDriverId ?? ''}
            onChange={selectReferenceDriver}
            options={drivers.map((entry) => ({
              value: entry.id,
              label: `${entry.code} · ${entry.fullName}`,
            }))}
          />
          <InfoBox icon={Flag} label={`${session.event.name} · ${session.name}`} />
          <InfoBox icon={Database} label={`${driverLaps.length} laps · ${timed.length} timed`} />
          <InfoBox
            icon={Gauge}
            label={`Compounds: ${compounds.length > 0 ? compounds.join(', ') : 'not recorded'}`}
          />
        </div>
      </Panel>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="Best lap"
          value={best ? formatLapTime(best.lapTimeSeconds) : '—'}
          unit="s"
          icon={Timer}
          accent
          hint={best ? `Lap ${best.lapNumber} · ${best.compound}` : 'No timed laps'}
        />
        <StatTile
          label="Gap to session best"
          value={formatDelta(
            best && sessionBest && best.lapTimeSeconds !== null && sessionBest.lapTimeSeconds !== null
              ? best.lapTimeSeconds - sessionBest.lapTimeSeconds
              : null,
          )}
          unit="s"
          icon={TrendingDown}
          hint={
            sessionBest
              ? `${sessionBestDriver?.code ?? sessionBest.driverId} · ${formatLapTime(sessionBest.lapTimeSeconds)}`
              : '—'
          }
        />
        <StatTile
          label="Average timed lap"
          value={average === null ? '—' : formatLapTime(average)}
          unit="s"
          icon={Target}
          hint={`Mean of ${timed.length} timed laps`}
        />
        <StatTile
          label="Lap-time spread"
          value={spread === null ? '—' : formatNumber(spread, 3)}
          unit="s σ"
          icon={Gauge}
          hint="Population standard deviation"
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Lap-time trend"
          subtitle={`${referenceDriver.code} · every timed lap returned for this session.`}
        >
          {trendRows.length > 0 ? (
            <LapTrendChart
              rows={trendRows}
              animations={settings.chartAnimations && !settings.reducedMotion}
              height={280}
            />
          ) : (
            <p className="py-10 text-center text-xs text-muted">No timed laps for this driver.</p>
          )}
          <div className="mt-2 flex flex-wrap items-center gap-4 border-t border-line-soft pt-2 text-[10px] text-slate-600">
            <span>Best {best ? formatLapTime(best.lapTimeSeconds) : '—'}</span>
            <span>Average {average === null ? '—' : formatLapTime(average)}</span>
            <span className="ml-auto">Session position {position ?? '—'}</span>
          </div>
        </Panel>

        <Panel title="Session coverage" subtitle="What the API returned for this driver.">
          <dl className="space-y-2 text-[11px]">
            <Row label="Team" value={referenceDriver.team} />
            <Row label="Driver number" value={String(referenceDriver.number)} />
            <Row label="Laps" value={String(driverLaps.length)} />
            <Row label="Timed" value={String(timed.length)} />
            <Row
              label="With telemetry"
              value={String(driverLaps.filter((lap) => lap.hasTelemetry).length)}
            />
            <Row label="Session position" value={position === null ? '—' : `P${position}`} />
          </dl>
          <div className="mt-3 rounded border border-line bg-ink-850/60 px-3 py-2 text-[10px] leading-relaxed text-slate-500">
            Championship points, wins, podiums and season form are not available from this API. No
            season profile is inferred.
          </div>
        </Panel>
      </div>

      <Panel title="Lap list" subtitle="Every lap returned for the selected driver." flush>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse text-left text-[11px]">
            <thead>
              <tr className="border-b border-line text-[9px] uppercase tracking-[0.12em] text-slate-500">
                <th className="px-4 py-2 font-semibold">Lap</th>
                <th className="px-4 py-2 text-right font-semibold">Time</th>
                <th className="px-4 py-2 text-right font-semibold">S1</th>
                <th className="px-4 py-2 text-right font-semibold">S2</th>
                <th className="px-4 py-2 text-right font-semibold">S3</th>
                <th className="px-4 py-2 font-semibold">Compound</th>
                <th className="px-4 py-2 text-right font-semibold">Tyre age</th>
                <th className="px-4 py-2 font-semibold">Telemetry</th>
              </tr>
            </thead>
            <tbody>
              {driverLaps
                .slice()
                .sort((a, b) => a.lapNumber - b.lapNumber)
                .map((lap) => (
                  <tr key={lap.id} className="border-b border-line-soft/60 last:border-0">
                    <td className="px-4 py-2 font-mono text-slate-400">{lap.lapNumber}</td>
                    <td className="px-4 py-2 text-right font-mono text-slate-200">
                      {formatLapTime(lap.lapTimeSeconds)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-slate-500">
                      {formatLapTime(lap.sector1Seconds)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-slate-500">
                      {formatLapTime(lap.sector2Seconds)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-slate-500">
                      {formatLapTime(lap.sector3Seconds)}
                    </td>
                    <td className="px-4 py-2 text-slate-300">{lap.compound}</td>
                    <td className="px-4 py-2 text-right font-mono text-slate-500">
                      {lap.tyreAgeLaps ?? '—'}
                    </td>
                    <td className="px-4 py-2">
                      <StatusPill
                        status={
                          lap.telemetryStatus === 'available'
                            ? 'available'
                            : lap.telemetryStatus === 'pending'
                              ? 'partial'
                              : 'unavailable'
                        }
                      />
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        {driverLaps.length === 0 && (
          <p className="px-4 py-10 text-center text-xs text-muted">
            No laps returned for this driver in the selected session.
          </p>
        )}
      </Panel>
    </div>
  );
}

function InfoBox({ icon: Icon, label }: { icon: typeof Flag; label: string }) {
  return (
    <div className="flex items-end">
      <div className="flex w-full items-center gap-2 rounded border border-line bg-ink-850 px-3 py-2 text-[11px] text-slate-300">
        <Icon className="h-3.5 w-3.5 shrink-0 text-slate-500" />
        <span className="truncate">{label}</span>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="shrink-0 text-[9px] uppercase tracking-[0.1em] text-slate-500">{label}</dt>
      <dd className="min-w-0 text-right text-[10.5px] leading-snug text-slate-300">{value}</dd>
    </div>
  );
}
