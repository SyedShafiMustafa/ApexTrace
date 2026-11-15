import { ArrowLeftRight, Eye, EyeOff, Info, Timer, TrendingDown, TrendingUp } from 'lucide-react';
import { useMemo, useState } from 'react';
import { useApp } from '@/context/AppContext';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import { toComparison, toLap, toTrace } from '@/api/adapters';
import { DriverAvatar } from '@/components/DriverChip';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { StatTile } from '@/components/ui/StatTile';
import { ResourceState } from '@/components/ui/ResourceState';
import { Button } from '@/components/ui/Button';
import { TelemetryComparisonChart } from '@/charts/TelemetryComparisonChart';
import { DeltaChart } from '@/charts/DeltaChart';
import { TELEMETRY_CHANNELS } from '@/charts/channels';
import type { ChannelSeries } from '@/api/types';
import type { TelemetryChannelKey } from '@/types';
import { formatDelta, formatLapTime, formatNumber } from '@/utils/format';
import { cn } from '@/utils/cn';

const API_CHANNEL_NAMES: Record<TelemetryChannelKey, string> = {
  speed: 'speed',
  throttle: 'throttle',
  brake: 'brake',
  gear: 'ngear',
  rpm: 'rpm',
  drs: 'drs',
};

function hasChannel(channels: ChannelSeries[], key: TelemetryChannelKey): boolean {
  return channels.some((channel) => channel.name.toLowerCase() === API_CHANNEL_NAMES[key]);
}

export function ComparePage() {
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

  const [visibleChannels, setVisibleChannels] = useState<TelemetryChannelKey[]>(
    TELEMETRY_CHANNELS.map((channel) => channel.key),
  );
  const [showReference, setShowReference] = useState(true);
  const [showTarget, setShowTarget] = useState(true);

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

  const comparisonRes = useApiResource(
    (signal) => api.compare(sessionId as number, referenceLap!.id, targetLap!.id, signal),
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

  const referenceChannels = useMemo(
    () => comparisonRes.data?.laps.find((entry) => entry.role === 'reference')?.channels ?? [],
    [comparisonRes.data],
  );
  const targetChannels = useMemo(
    () => comparisonRes.data?.laps.find((entry) => entry.role === 'target')?.channels ?? [],
    [comparisonRes.data],
  );

  const referenceTrace = useMemo(() => {
    const data = comparisonRes.data;
    if (!data) return null;
    return toTrace(
      toLap(data.reference),
      referenceChannels,
      data.distance_m,
      data.alignment.spacing_m,
    );
  }, [comparisonRes.data, referenceChannels]);

  const targetTrace = useMemo(() => {
    const data = comparisonRes.data;
    if (!data) return null;
    return toTrace(toLap(data.target), targetChannels, data.distance_m, data.alignment.spacing_m);
  }, [comparisonRes.data, targetChannels]);

  const availableChannels = TELEMETRY_CHANNELS.filter((channel) =>
    hasChannel(referenceChannels, channel.key) || hasChannel(targetChannels, channel.key),
  );
  const activeChannels = visibleChannels.filter((key) =>
    availableChannels.some((channel) => channel.key === key),
  );

  const toggleChannel = (key: TelemetryChannelKey) => {
    setVisibleChannels((current) =>
      current.includes(key) ? current.filter((entry) => entry !== key) : [...current, key],
    );
  };

  const delta = comparison?.finalDeltaSeconds ?? null;
  const maxGain = comparison
    ? Math.max(...comparison.gainIntervals.map((interval) => Math.abs(interval.gainSeconds)), 0.001)
    : 1;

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
        eyebrow="Telemetry comparison"
        title="Reference vs target"
        description={`${session.event.name} · ${session.name} · distance-aligned channel overlay returned by the API.`}
        actions={<ApiBadge />}
      />

      <Panel
        title="Lap selection"
        subtitle="Driver changes automatically select that driver's fastest timed lap; each lap remains individually selectable."
        actions={
          <Button onClick={swapDrivers} variant="secondary">
            <ArrowLeftRight className="h-3.5 w-3.5" />
            Swap
          </Button>
        }
      >
        <div className="grid gap-3 lg:grid-cols-2">
          <div className="rounded-md border border-line bg-ink-850/50 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-[9px] font-semibold uppercase tracking-[0.14em] text-[#ff6b61]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#ff3b30]" />
                Reference
              </span>
              {referenceDriver && <DriverAvatar driver={referenceDriver} size="xs" />}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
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
          </div>

          <div className="rounded-md border border-line bg-ink-850/50 p-3">
            <div className="mb-2 flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-[9px] font-semibold uppercase tracking-[0.14em] text-sky-300">
                <span className="h-1.5 w-1.5 rounded-full bg-[#3b82f6]" />
                Target
              </span>
              {targetDriver && <DriverAvatar driver={targetDriver} size="xs" />}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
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
        </div>
      </Panel>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label={`${referenceDriver?.code ?? 'Reference'} lap time`}
          value={referenceLap ? formatLapTime(referenceLap.lapTimeSeconds) : '—'}
          unit="s"
          icon={Timer}
          hint={
            referenceLap
              ? `Lap ${referenceLap.lapNumber} · ${referenceLap.compound}`
              : 'No lap selected'
          }
        />
        <StatTile
          label={`${targetDriver?.code ?? 'Target'} lap time`}
          value={targetLap ? formatLapTime(targetLap.lapTimeSeconds) : '—'}
          unit="s"
          icon={Timer}
          hint={
            targetLap ? `Lap ${targetLap.lapNumber} · ${targetLap.compound}` : 'No lap selected'
          }
        />
        <StatTile
          label="Net delta"
          value={formatDelta(delta)}
          unit="s"
          icon={delta !== null && delta < 0 ? TrendingDown : TrendingUp}
          accent
          hint={`${targetDriver?.code ?? 'Target'} − ${referenceDriver?.code ?? 'reference'}, summed over the aligned grid`}
        />
        <StatTile
          label="Valid delta points"
          value={
            comparison ? `${comparison.validCount} / ${comparison.pointCount}` : '—'
          }
          icon={Info}
          hint="Grid points with a computable delta"
        />
      </div>

      <Panel
        title="Channel overlay"
        subtitle="Only channels present in the API response are listed. Scroll to zoom the distance axis; drag to pan."
        actions={
          <div className="flex items-center gap-1.5">
            <Button
              variant={showReference ? 'secondary' : 'ghost'}
              onClick={() => setShowReference((value) => !value)}
              aria-pressed={showReference}
            >
              {showReference ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
              {referenceDriver?.code ?? 'Ref'}
            </Button>
            <Button
              variant={showTarget ? 'secondary' : 'ghost'}
              onClick={() => setShowTarget((value) => !value)}
              aria-pressed={showTarget}
            >
              {showTarget ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
              {targetDriver?.code ?? 'Tgt'}
            </Button>
          </div>
        }
      >
        <div className="mb-3 flex flex-wrap gap-1.5">
          {availableChannels.map((channel) => {
            const active = activeChannels.includes(channel.key);
            return (
              <button
                key={channel.key}
                type="button"
                onClick={() => toggleChannel(channel.key)}
                aria-pressed={active}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded border px-2 py-1 text-[10px] font-medium uppercase tracking-[0.08em] transition-colors',
                  active
                    ? 'border-line-strong bg-ink-750 text-slate-200'
                    : 'border-line bg-transparent text-slate-600 hover:text-slate-400',
                )}
              >
                <span
                  className="h-1.5 w-1.5 rounded-full"
                  style={{ backgroundColor: active ? channel.color : '#3f4753' }}
                />
                {channel.label}
              </button>
            );
          })}
          <span className="ml-auto self-center text-[10px] text-muted">
            Distance axis in metres · speed {settings.units === 'imperial' ? 'mph' : 'km/h'}
          </span>
        </div>

        <div className="mb-2 flex flex-wrap items-center gap-3 text-[10px] uppercase tracking-[0.1em] text-slate-500">
          <span className="flex items-center gap-1.5">
            <span className="h-0.5 w-5 bg-[#ff3b30]" />
            {referenceDriver?.code ?? 'Reference'} reference
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-0.5 w-5 bg-[#3b82f6]" />
            {targetDriver?.code ?? 'Target'} target
          </span>
        </div>

        <ResourceState
          loading={comparisonRes.loading}
          error={comparisonRes.error}
          onRetry={comparisonRes.reload}
          what="the comparison"
        />

        {referenceTrace && targetTrace && referenceDriver && targetDriver ? (
          <TelemetryComparisonChart
            reference={referenceTrace}
            target={targetTrace}
            referenceCode={referenceDriver.code}
            targetCode={targetDriver.code}
            visibleChannels={activeChannels}
            showReference={showReference}
            showTarget={showTarget}
            settings={settings}
          />
        ) : (
          !comparisonRes.loading &&
          !comparisonRes.error && (
            <p className="rounded border border-dashed border-line-strong px-4 py-12 text-center text-xs text-muted">
              A reference and target lap with telemetry are required before channels can be displayed.
            </p>
          )
        )}
      </Panel>

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Target vs reference delta"
          subtitle={
            comparisonRes.data?.delta.sign_convention ??
            'Positive delta means the target is behind.'
          }
          actions={
            <span className="font-mono text-[12px] text-slate-200">{formatDelta(delta)} s</span>
          }
        >
          {comparison && comparison.deltaSeries.length > 0 && referenceDriver && targetDriver ? (
            <DeltaChart
              comparison={comparison}
              referenceCode={referenceDriver.code}
              targetCode={targetDriver.code}
              animations={settings.chartAnimations && !settings.reducedMotion}
            />
          ) : (
            !comparisonRes.loading &&
            !comparisonRes.error && (
              <p className="rounded border border-dashed border-line-strong px-4 py-10 text-center text-xs text-muted">
                Select two laps with telemetry to generate a delta curve.
              </p>
            )
          )}
        </Panel>

        <Panel title="Gain / loss intervals" subtitle="Intervals returned by the comparison endpoint.">
          {comparison && comparison.gainIntervals.length > 0 ? (
            <ul className="space-y-2.5">
              {comparison.gainIntervals.map((interval, index) => {
                const gaining = interval.gainSeconds < 0;
                return (
                  <li key={`${interval.startM}-${interval.endM}-${index}`}>
                    <div className="flex items-center justify-between gap-2 text-[10px]">
                      <span className="text-slate-400">
                        {interval.classification}
                        <span className="ml-1.5 font-mono text-slate-600">
                          {Math.round(interval.startM)}–{Math.round(interval.endM)} m
                        </span>
                      </span>
                      <span
                        className={cn(
                          'font-mono',
                          gaining ? 'text-emerald-400' : interval.gainSeconds > 0 ? 'text-rose-400' : 'text-slate-400',
                        )}
                      >
                        {formatDelta(interval.gainSeconds)}
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-ink-750">
                      <div
                        className={cn('h-full rounded-full', gaining ? 'bg-emerald-500/70' : 'bg-rose-500/70')}
                        style={{ width: `${Math.min(100, (Math.abs(interval.gainSeconds) / maxGain) * 100)}%` }}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-xs text-muted">
              {comparisonRes.loading ? 'Loading intervals…' : 'No classified intervals returned.'}
            </p>
          )}
          {comparisonRes.data && (
            <p className="mt-3 border-t border-line-soft pt-2 text-[10px] leading-relaxed text-slate-600">
              Intervals use noise {formatNumber(comparisonRes.data.intervals.config.noise_seconds, 4)} s,
              minimum change {formatNumber(comparisonRes.data.intervals.config.min_delta_seconds, 3)} s and
              minimum length {formatNumber(comparisonRes.data.intervals.config.min_interval_distance_m, 0)} m.
            </p>
          )}
        </Panel>
      </div>

      {comparisonRes.data && (
        <Panel title="Alignment and warnings" subtitle="Reported by the API with this comparison.">
          <dl className="grid gap-2 text-[11px] sm:grid-cols-2 lg:grid-cols-4">
            <Fact label="Algorithm" value={comparisonRes.data.alignment.algorithm} />
            <Fact label="Spacing" value={`${comparisonRes.data.alignment.spacing_m} m`} />
            <Fact
              label="Grid"
              value={`${comparisonRes.data.alignment.start_m}–${comparisonRes.data.alignment.end_m} m`}
            />
            <Fact label="Points" value={String(comparisonRes.data.alignment.point_count)} />
          </dl>
          {comparisonRes.data.warnings.length > 0 ? (
            <ul className="mt-3 space-y-1.5">
              {comparisonRes.data.warnings.map((warning) => (
                <li
                  key={`${warning.code}-${warning.message}`}
                  className="rounded border border-amber-500/20 bg-amber-500/[0.04] px-3 py-2 text-[11px] leading-relaxed text-amber-200/80"
                >
                  <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-amber-300/80">
                    {warning.code}
                  </span>{' '}
                  {warning.message}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-xs text-muted">No warnings were reported for this comparison.</p>
          )}
        </Panel>
      )}
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-line bg-ink-850/60 px-3 py-2">
      <dt className="text-[9px] uppercase tracking-[0.1em] text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-mono text-[11px] text-slate-300">{value}</dd>
    </div>
  );
}
