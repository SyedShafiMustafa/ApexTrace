import { ArrowLeftRight, Gauge, Timer, TrendingDown, Zap } from 'lucide-react';
import { useMemo } from 'react';
import { useApp } from '@/context/AppContext';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import { toComparison, toTrace } from '@/api/adapters';
import { DriverAvatar } from '@/components/DriverChip';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { StatTile } from '@/components/ui/StatTile';
import { ResourceState } from '@/components/ui/ResourceState';
import { Button } from '@/components/ui/Button';
import { TelemetryComparisonChart } from '@/charts/TelemetryComparisonChart';
import { LapTrendChart } from '@/charts/LapTrendChart';
import { DeltaChart } from '@/charts/DeltaChart';
import { bestLapOf } from '@/utils/lapStats';
import { formatDelta, formatLapTime, formatNumber } from '@/utils/format';
import { cn } from '@/utils/cn';

export function AnalysisPage() {
  const {
    session,
    sessionId,
    drivers,
    laps,
    settings,
    loading,
    error,
    reload,
    referenceDriver,
    targetDriver,
    referenceDriverId,
    targetDriverId,
    referenceLapId,
    targetLapId,
    referenceLap,
    targetLap,
    selectReferenceDriver,
    selectTargetDriver,
    selectReferenceLap,
    selectTargetLap,
    swapDrivers,
  } = useApp();

  const sessionBest = useMemo(() => bestLapOf(laps), [laps]);
  const sessionBestDriver = sessionBest
    ? drivers.find((driver) => driver.id === sessionBest.driverId) ?? null
    : null;

  const lapOptions = (driverId: string | null) =>
    laps
      .filter((lap) => lap.driverId === driverId)
      .sort((a, b) => a.lapNumber - b.lapNumber)
      .map((lap) => ({
        value: String(lap.id),
        label: `Lap ${lap.lapNumber} · ${formatLapTime(lap.lapTimeSeconds)} · ${lap.compound}${
          lap.valid ? '' : ' · no time'
        }${lap.hasTelemetry ? '' : ' · no telemetry'}`,
      }));

  const referenceTraceRes = useApiResource(
    (signal) => api.lapTelemetry(sessionId as number, referenceLap!.id, signal),
    [sessionId, referenceLap?.id],
    { enabled: sessionId !== null && referenceLap !== null && referenceLap.hasTelemetry },
  );
  const targetTraceRes = useApiResource(
    (signal) => api.lapTelemetry(sessionId as number, targetLap!.id, signal),
    [sessionId, targetLap?.id],
    { enabled: sessionId !== null && targetLap !== null && targetLap.hasTelemetry },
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

  const comparisonRes = useApiResource(
    (signal) =>
      api.compare(sessionId as number, referenceLap!.id, targetLap!.id, signal),
    [sessionId, referenceLap?.id, targetLap?.id],
    {
      enabled:
        sessionId !== null &&
        referenceLap !== null &&
        targetLap !== null &&
        referenceLap.hasTelemetry &&
        targetLap.hasTelemetry,
    },
  );

  const comparison = useMemo(
    () => (comparisonRes.data ? toComparison(comparisonRes.data) : null),
    [comparisonRes.data],
  );

  const speedStats = useMemo(() => {
    const speeds = (referenceTrace?.samples ?? [])
      .map((sample) => sample.speedKph)
      .filter((speed): speed is number => speed !== null);
    if (speeds.length === 0) return null;
    return {
      max: Math.max(...speeds),
      average: speeds.reduce((total, speed) => total + speed, 0) / speeds.length,
      count: speeds.length,
    };
  }, [referenceTrace]);

  const driverLaps = useMemo(
    () => laps.filter((lap) => lap.driverId === referenceDriverId),
    [laps, referenceDriverId],
  );
  const personalBest = useMemo(() => bestLapOf(driverLaps), [driverLaps]);

  const trendRows = driverLaps
    .filter((lap) => lap.lapTimeSeconds !== null)
    .sort((a, b) => a.lapNumber - b.lapNumber)
    .map((lap) => ({
      lapNumber: lap.lapNumber,
      seconds: lap.lapTimeSeconds as number,
      compound: lap.compound,
      isPitLap: false,
      isSelected: lap.id === referenceLapId,
      isPersonalBest: lap.id === personalBest?.id,
    }));

  const sectors =
    referenceLap && targetLap &&
    referenceLap.sector1Seconds !== null &&
    referenceLap.sector2Seconds !== null &&
    referenceLap.sector3Seconds !== null &&
    targetLap.sector1Seconds !== null &&
    targetLap.sector2Seconds !== null &&
    targetLap.sector3Seconds !== null
      ? [
          { label: 'Sector 1', reference: referenceLap.sector1Seconds, target: targetLap.sector1Seconds },
          { label: 'Sector 2', reference: referenceLap.sector2Seconds, target: targetLap.sector2Seconds },
          { label: 'Sector 3', reference: referenceLap.sector3Seconds, target: targetLap.sector3Seconds },
        ]
      : [];

  if (loading && !session) {
    return <ResourceState loading error={null} onRetry={reload} what="the session" />;
  }
  if (error && !session) {
    return <ResourceState loading={false} error={error} onRetry={reload} />;
  }
  if (!session) {
    return <p className="text-xs text-muted">No session data available from the API.</p>;
  }

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Lap analysis"
        title="Single-lap detail"
        description={`${session.event.name} · ${session.name} · sector splits, lap trend and telemetry for the active lap pair.`}
        actions={<ApiBadge />}
      />

      <Panel
        title="Lap selection"
        subtitle="The reference lap drives the trend and sector panels; both laps supply the comparison."
        actions={
          <Button onClick={swapDrivers} variant="secondary">
            <ArrowLeftRight className="h-3.5 w-3.5" />
            Swap
          </Button>
        }
      >
        <div className="grid gap-3 lg:grid-cols-2">
          <div className="grid gap-2 rounded border border-line bg-ink-850/50 p-3 sm:grid-cols-2">
            <div className="flex items-center justify-between sm:col-span-2">
              <span className="text-[9px] font-semibold uppercase tracking-[0.14em] text-[#ff6b61]">
                Reference lap
              </span>
              {referenceDriver && <DriverAvatar driver={referenceDriver} size="xs" />}
            </div>
            <Select
              label="Driver"
              value={referenceDriverId ?? ''}
              onChange={selectReferenceDriver}
              options={drivers.map((driver) => ({
                value: driver.id,
                label: `${driver.code} · ${driver.lastName}`,
              }))}
            />
            <Select
              label="Lap"
              value={referenceLapId === null ? '' : String(referenceLapId)}
              onChange={(value) => selectReferenceLap(Number(value))}
              options={lapOptions(referenceDriverId)}
            />
          </div>
          <div className="grid gap-2 rounded border border-line bg-ink-850/50 p-3 sm:grid-cols-2">
            <div className="flex items-center justify-between sm:col-span-2">
              <span className="text-[9px] font-semibold uppercase tracking-[0.14em] text-sky-300">
                Target lap
              </span>
              {targetDriver && <DriverAvatar driver={targetDriver} size="xs" />}
            </div>
            <Select
              label="Driver"
              value={targetDriverId ?? ''}
              onChange={selectTargetDriver}
              options={drivers.map((driver) => ({
                value: driver.id,
                label: `${driver.code} · ${driver.lastName}`,
              }))}
            />
            <Select
              label="Lap"
              value={targetLapId === null ? '' : String(targetLapId)}
              onChange={(value) => selectTargetLap(Number(value))}
              options={lapOptions(targetDriverId)}
            />
          </div>
        </div>
      </Panel>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="Reference lap"
          value={formatLapTime(referenceLap?.lapTimeSeconds)}
          unit="s"
          icon={Timer}
          hint={
            referenceLap
              ? `${referenceDriver?.code ?? referenceLap.driverId} · lap ${referenceLap.lapNumber}`
              : 'No lap'
          }
        />
        <StatTile
          label="Gap to session best"
          value={formatDelta(
            referenceLap && sessionBest && referenceLap.lapTimeSeconds !== null && sessionBest.lapTimeSeconds !== null
              ? referenceLap.lapTimeSeconds - sessionBest.lapTimeSeconds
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
          label="Average speed"
          value={speedStats ? formatNumber(speedStats.average, 1) : '—'}
          unit="km/h"
          icon={Gauge}
          hint={
            speedStats
              ? `Mean of ${speedStats.count} returned speed samples`
              : 'Load a lap with telemetry'
          }
        />
        <StatTile
          label="Top speed"
          value={speedStats ? formatNumber(speedStats.max, 1) : '—'}
          unit="km/h"
          icon={Zap}
          accent
          hint="Maximum returned speed sample"
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Lap-time trend"
          subtitle={`${referenceDriver?.code ?? '—'} · every timed lap in the selected session.`}
        >
          {trendRows.length > 0 ? (
            <LapTrendChart
              rows={trendRows}
              animations={settings.chartAnimations && !settings.reducedMotion}
              height={260}
            />
          ) : (
            <p className="py-10 text-center text-xs text-muted">
              No timed laps are available for this driver.
            </p>
          )}
        </Panel>

        <Panel title="Sector breakdown" subtitle="Target minus reference per sector.">
          {sectors.length > 0 ? (
            <div className="space-y-4">
              {sectors.map((sector) => {
                const max = Math.max(sector.reference, sector.target);
                const delta = sector.target - sector.reference;
                return (
                  <div key={sector.label}>
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="font-medium uppercase tracking-[0.1em] text-slate-400">
                        {sector.label}
                      </span>
                      <span
                        className={cn(
                          'font-mono',
                          delta < 0 ? 'text-emerald-400' : delta > 0 ? 'text-rose-400' : 'text-slate-400',
                        )}
                      >
                        {formatDelta(delta)}
                      </span>
                    </div>
                    <div className="mt-1.5 space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="w-8 shrink-0 font-mono text-[9px] text-[#ff6b61]">
                          {referenceDriver?.code ?? '—'}
                        </span>
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-750">
                          <div
                            className="h-full rounded-full bg-[#ff3b30]"
                            style={{ width: `${(sector.reference / max) * 100}%` }}
                          />
                        </div>
                        <span className="w-12 shrink-0 text-right font-mono text-[9px] text-slate-400">
                          {sector.reference.toFixed(3)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="w-8 shrink-0 font-mono text-[9px] text-sky-300">
                          {targetDriver?.code ?? '—'}
                        </span>
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-ink-750">
                          <div
                            className="h-full rounded-full bg-[#3b82f6]"
                            style={{ width: `${(sector.target / max) * 100}%` }}
                          />
                        </div>
                        <span className="w-12 shrink-0 text-right font-mono text-[9px] text-slate-400">
                          {sector.target.toFixed(3)}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
              <div className="border-t border-line-soft pt-2 text-[10px] text-slate-600">
                Bars share a per-sector scale; compare the deltas rather than absolute bar length.
              </div>
            </div>
          ) : (
            <p className="py-8 text-center text-xs text-muted">
              Both selected laps need recorded sector times to compare sectors.
            </p>
          )}
        </Panel>
      </div>

      <Panel
        title="Full-lap speed trace"
        subtitle="Reference and target speed over the returned distance grid."
        actions={
          <span className="text-[10px] uppercase tracking-[0.1em] text-slate-500">
            Distance axis · {settings.units === 'imperial' ? 'mph' : 'km/h'}
          </span>
        }
      >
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
              {referenceLap && targetLap
                ? 'One of the selected laps has no telemetry dataset, so no trace can be drawn.'
                : 'Select a reference and target lap to draw the speed trace.'}
            </p>
          )
        )}
      </Panel>

      <Panel
        title="Cumulative delta"
        subtitle="Returned by /api/v1/telemetry/compare. Positive delta means the target is behind."
        actions={
          <span className="font-mono text-[12px] text-slate-200">
            {formatDelta(comparison?.finalDeltaSeconds)} s
          </span>
        }
      >
        <ResourceState
          loading={comparisonRes.loading}
          error={comparisonRes.error}
          onRetry={comparisonRes.reload}
          what="the comparison"
        />
        {comparison && comparison.deltaSeries.length > 0 && referenceDriver && targetDriver ? (
          <DeltaChart
            comparison={comparison}
            referenceCode={referenceDriver.code}
            targetCode={targetDriver.code}
            animations={settings.chartAnimations && !settings.reducedMotion}
            height={190}
          />
        ) : (
          !comparisonRes.loading &&
          !comparisonRes.error && (
            <p className="py-8 text-center text-xs text-muted">
              A delta curve requires two laps with aligned telemetry.
            </p>
          )
        )}
      </Panel>
    </div>
  );
}
