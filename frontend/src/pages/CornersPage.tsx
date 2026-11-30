import { AlertTriangle, ChevronLeft, ChevronRight, Flag, Gauge, MapPin, MoveRight, Timer } from 'lucide-react';
import { useMemo } from 'react';
import { useApp } from '@/context/AppContext';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import { cornerDelta, toCornerMetrics, toTrace, traceWindow } from '@/api/adapters';
import { DriverAvatar } from '@/components/DriverChip';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { StatusPill } from '@/components/ui/StatusPill';
import { EmptyState } from '@/components/ui/EmptyState';
import { Button } from '@/components/ui/Button';
import { ResourceState } from '@/components/ui/ResourceState';
import { CornerTraceChart } from '@/charts/CornerTraceChart';
import type { CornerMetrics } from '@/types';
import { formatDistance, formatNumber } from '@/utils/format';
import { cn } from '@/utils/cn';

export function CornersPage() {
  const {
    session,
    sessionId,
    drivers,
    settings,
    loading,
    error,
    reload,
    cornerNumber,
    cornerLetter,
    referenceLap,
    targetLap,
    referenceDriver,
    targetDriver,
    referenceDriverId,
    targetDriverId,
    selectCorner,
    selectReferenceDriver,
    selectTargetDriver,
  } = useApp();

  const cornersRes = useApiResource(
    (signal) => api.corners(sessionId as number, signal),
    [sessionId],
    { enabled: sessionId !== null },
  );

  const corners = cornersRes.data?.items ?? [];
  const corner =
    corners.find((entry) => entry.number === cornerNumber && entry.letter === cornerLetter) ??
    corners[0] ??
    null;

  const cornerIndex = corner ? corners.findIndex((entry) => entry.label === corner.label) : -1;

  const detailRefRes = useApiResource(
    (signal) =>
      api.corner(
        sessionId as number,
        corner!.number,
        {
          cornerLetter: corner!.letter,
          driverNumber: referenceLap!.driverId,
          lapNumber: referenceLap!.lapNumber,
        },
        signal,
      ),
    [sessionId, corner?.number, corner?.letter, referenceLap?.driverId, referenceLap?.lapNumber],
    { enabled: sessionId !== null && corner !== null && referenceLap !== null },
  );

  const detailTargetRes = useApiResource(
    (signal) =>
      api.corner(
        sessionId as number,
        corner!.number,
        {
          cornerLetter: corner!.letter,
          driverNumber: targetLap!.driverId,
          lapNumber: targetLap!.lapNumber,
        },
        signal,
      ),
    [sessionId, corner?.number, corner?.letter, targetLap?.driverId, targetLap?.lapNumber],
    { enabled: sessionId !== null && corner !== null && targetLap !== null },
  );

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

  const referenceMetrics: CornerMetrics | null = useMemo(
    () =>
      corner && detailRefRes.data
        ? toCornerMetrics(
            corner.label,
            detailRefRes.data.metrics,
            detailRefRes.data.warnings.map((warning) => warning.message),
          )
        : null,
    [corner, detailRefRes.data],
  );
  const targetMetrics: CornerMetrics | null = useMemo(
    () =>
      corner && detailTargetRes.data
        ? toCornerMetrics(
            corner.label,
            detailTargetRes.data.metrics,
            detailTargetRes.data.warnings.map((warning) => warning.message),
          )
        : null,
    [corner, detailTargetRes.data],
  );

  const delta = referenceMetrics && targetMetrics ? cornerDelta(referenceMetrics, targetMetrics) : null;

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

  const windowStart = corner
    ? Math.max(0, corner.window.braking_search_window.start_m - 30)
    : 0;
  const windowEnd = corner ? corner.window.exit_distance_m + 30 : 0;

  const step = (direction: -1 | 1) => {
    if (corners.length === 0) return;
    const nextIndex = (cornerIndex + direction + corners.length) % corners.length;
    selectCorner(corners[nextIndex].number, corners[nextIndex].letter);
  };

  const warnings = useMemo(() => {
    const set = new Set<string>();
    for (const warning of referenceMetrics?.warnings ?? []) set.add(`Reference · ${warning}`);
    for (const warning of targetMetrics?.warnings ?? []) set.add(`Target · ${warning}`);
    return [...set];
  }, [referenceMetrics, targetMetrics]);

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
        eyebrow="Corner intelligence"
        title={corner ? `Marker T${corner.label}` : 'Corner markers'}
        description={
          corner
            ? `Source marker at ${formatDistance(corner.marker_distance_m, settings.units)} on ${
                cornersRes.data?.circuit.circuit_name ?? 'the circuit'
              } · coordinate ${corner.coordinate.x.toFixed(1)}, ${corner.coordinate.y.toFixed(
                1,
              )} · angle ${corner.angle.toFixed(1)}°. The marker is a source reference, not a braking point or apex.`
            : 'Corner marker data is returned by the API for this session.'
        }
        actions={
          <>
            <ApiBadge />
            <div className="flex items-center gap-1">
              <Button onClick={() => step(-1)} aria-label="Previous corner">
                <ChevronLeft className="h-3.5 w-3.5" />
              </Button>
              <Button onClick={() => step(1)} aria-label="Next corner">
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </>
        }
      />

      <ResourceState
        loading={cornersRes.loading}
        error={cornersRes.error}
        onRetry={cornersRes.reload}
        what="corner markers"
      />

      {cornersRes.data && (
        <div className="grid gap-4 xl:grid-cols-5">
          <Panel
            className="xl:col-span-2"
            title="Corner markers"
            subtitle="Returned marker distances, coordinates and angles. No synthetic track outline is drawn."
            actions={
              corner ? (
                <span className="font-mono text-[10px] text-slate-500">
                  {cornerIndex + 1} / {corners.length}
                </span>
              ) : null
            }
            flush
          >
            <div className="max-h-[420px] overflow-y-auto">
              <table className="w-full border-collapse text-left text-[11px]">
                <thead className="sticky top-0 bg-ink-900">
                  <tr className="border-b border-line text-[8px] uppercase tracking-[0.12em] text-slate-500">
                    <th className="px-3 py-2 font-semibold">Marker</th>
                    <th className="px-3 py-2 text-right font-semibold">Distance</th>
                    <th className="px-3 py-2 text-right font-semibold">X, Y</th>
                    <th className="px-3 py-2 text-right font-semibold">Angle</th>
                  </tr>
                </thead>
                <tbody>
                  {corners.map((entry) => {
                    const selected = corner?.label === entry.label;
                    return (
                      <tr
                        key={entry.label}
                        onClick={(event) => {
                          // Row-wide pointer selection so a click anywhere in the row
                          // still selects it. The marker button below is the only
                          // focusable control; clicks that originate on it are
                          // ignored here so one activation never selects twice.
                          if ((event.target as HTMLElement).closest('button')) return;
                          selectCorner(entry.number, entry.letter);
                        }}
                        className={cn(
                          'cursor-pointer border-b border-line-soft/60 transition-colors last:border-0',
                          selected ? 'bg-accent/[0.08]' : 'hover:bg-ink-850/60',
                        )}
                      >
                        <td className="px-3 py-1.5">
                          <button
                            type="button"
                            onClick={() => selectCorner(entry.number, entry.letter)}
                            aria-pressed={selected}
                            className={cn(
                              'rounded font-mono text-[10px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent',
                              selected ? 'text-accent-soft' : 'text-slate-400',
                            )}
                          >
                            T{entry.label}
                          </button>
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono text-slate-400">
                          {formatDistance(entry.marker_distance_m, settings.units)}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono text-slate-500">
                          {entry.coordinate.x.toFixed(0)}, {entry.coordinate.y.toFixed(0)}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono text-slate-500">
                          {entry.angle.toFixed(1)}°
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line-soft px-3 py-2 text-[10px] text-muted">
              <span className="flex items-center gap-1">
                <Flag className="h-3 w-3" />
                {cornersRes.data.circuit.corner_count} source markers
              </span>
              <span className="flex items-center gap-1">
                <MapPin className="h-3 w-3" />
                {cornersRes.data.circuit.circuit_name}
              </span>
            </div>
          </Panel>

          <Panel
            className="xl:col-span-3"
            title={corner ? `T${corner.label} · metrics` : 'Corner metrics'}
            subtitle="Metrics are computed by the API for the selected driver and lap. Unavailable metrics are reported, not filled in."
            actions={
              <div className="flex items-center gap-1.5">
                <StatusPill status={referenceMetrics?.status ?? 'unavailable'} label="Ref" />
                <StatusPill status={targetMetrics?.status ?? 'unavailable'} label="Tgt" />
              </div>
            }
          >
            <div className="grid gap-2 sm:grid-cols-2">
              <div className="flex items-center gap-2 rounded border border-line bg-ink-850/60 p-2">
                {referenceDriver && <DriverAvatar driver={referenceDriver} size="xs" />}
                <Select
                  hideLabel
                  label="Reference driver"
                  value={referenceDriverId ?? ''}
                  onChange={selectReferenceDriver}
                  options={drivers.map((driver) => ({
                    value: driver.id,
                    label: `${driver.code} · ${driver.lastName}`,
                  }))}
                  className="flex-1"
                />
              </div>
              <div className="flex items-center gap-2 rounded border border-line bg-ink-850/60 p-2">
                {targetDriver && <DriverAvatar driver={targetDriver} size="xs" />}
                <Select
                  hideLabel
                  label="Target driver"
                  value={targetDriverId ?? ''}
                  onChange={selectTargetDriver}
                  options={drivers.map((driver) => ({
                    value: driver.id,
                    label: `${driver.code} · ${driver.lastName}`,
                  }))}
                  className="flex-1"
                />
              </div>
            </div>

            <ResourceState
              loading={detailRefRes.loading || detailTargetRes.loading}
              error={detailRefRes.error ?? detailTargetRes.error}
              onRetry={() => {
                detailRefRes.reload();
                detailTargetRes.reload();
              }}
              what="corner metrics"
            />

            {referenceMetrics && targetMetrics ? (
              <>
                <div className="mt-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
                  <MetricCard
                    label="Braking onset"
                    hint="Detected in approach window"
                    reference={referenceMetrics.brakingPointM}
                    target={targetMetrics.brakingPointM}
                    delta={delta?.brakingPointM ?? null}
                    units="m"
                    status={referenceMetrics.status}
                    referenceCode={referenceDriver?.code ?? 'Ref'}
                    targetCode={targetDriver?.code ?? 'Tgt'}
                  />
                  <MetricCard
                    label="Entry speed"
                    hint="At entry boundary"
                    reference={referenceMetrics.entrySpeedKph}
                    target={targetMetrics.entrySpeedKph}
                    delta={delta?.entrySpeedKph ?? null}
                    units="km/h"
                    status={referenceMetrics.status}
                    referenceCode={referenceDriver?.code ?? 'Ref'}
                    targetCode={targetDriver?.code ?? 'Tgt'}
                    speed
                  />
                  <MetricCard
                    label="Minimum speed"
                    hint="Inside minimum-speed window"
                    reference={referenceMetrics.minSpeedKph}
                    target={targetMetrics.minSpeedKph}
                    delta={delta?.minSpeedKph ?? null}
                    units="km/h"
                    status={referenceMetrics.status}
                    referenceCode={referenceDriver?.code ?? 'Ref'}
                    targetCode={targetDriver?.code ?? 'Tgt'}
                    speed
                  />
                  <MetricCard
                    label="Exit speed"
                    hint="At exit boundary"
                    reference={referenceMetrics.exitSpeedKph}
                    target={targetMetrics.exitSpeedKph}
                    delta={delta?.exitSpeedKph ?? null}
                    units="km/h"
                    status={referenceMetrics.status}
                    referenceCode={referenceDriver?.code ?? 'Ref'}
                    targetCode={targetDriver?.code ?? 'Tgt'}
                    speed
                  />
                </div>

                <div className="mt-3 rounded border border-line bg-ink-850/50 px-3 py-2">
                  <p className="flex items-start gap-2 text-[10px] leading-relaxed text-muted">
                    <MoveRight className="mt-0.5 h-3 w-3 shrink-0 text-accent-soft" />
                    <span>
                      {corner && (
                        <>
                          <span className="text-slate-300">
                            Marker {formatDistance(corner.marker_distance_m, settings.units)}
                          </span>{' '}
                          is the source reference. Braking onset, minimum-speed location and exit
                          measurement are separate points inside the analytical window.
                        </>
                      )}
                      {referenceMetrics.minSpeedDistanceM !== null && (
                        <>
                          {' '}
                          Reference minimum speed occurs at{' '}
                          {formatDistance(referenceMetrics.minSpeedDistanceM, settings.units)}.
                        </>
                      )}
                    </span>
                  </p>
                </div>
              </>
            ) : (
              !detailRefRes.loading &&
              !detailTargetRes.loading &&
              !detailRefRes.error &&
              !detailTargetRes.error && (
                <div className="mt-3">
                  <EmptyState
                    icon={Gauge}
                    title="Corner metrics unavailable"
                    description="The API returned no metric payload for this corner and lap selection."
                  />
                </div>
              )
            )}

            <div className="mt-3 border-t border-line-soft pt-3">
              <div className="mb-2 flex flex-wrap items-center gap-3 text-[9px] uppercase tracking-[0.1em] text-slate-500">
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-5 border-t border-dashed border-slate-300" />
                  Circuit marker
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-5 border-t border-dotted border-[#ff3b30]" />
                  {referenceDriver?.code ?? 'Ref'} braking
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-5 border-t border-dotted border-[#3b82f6]" />
                  {targetDriver?.code ?? 'Tgt'} braking
                </span>
                <span className="ml-auto text-slate-600">
                  Window {Math.round(windowStart)}–{Math.round(windowEnd)} m
                </span>
              </div>
              {referenceTrace && targetTrace && referenceMetrics && targetMetrics && corner ? (
                <CornerTraceChart
                  reference={traceWindow(referenceTrace, windowStart, windowEnd)}
                  target={traceWindow(targetTrace, windowStart, windowEnd)}
                  referenceCode={referenceDriver?.code ?? 'Ref'}
                  targetCode={targetDriver?.code ?? 'Tgt'}
                  referenceMetrics={referenceMetrics}
                  targetMetrics={targetMetrics}
                  cornerDistanceM={corner.marker_distance_m}
                  windowStartM={windowStart}
                  windowEndM={windowEnd}
                  animations={settings.chartAnimations && !settings.reducedMotion}
                  height={240}
                />
              ) : (
                !referenceTraceRes.loading &&
                !targetTraceRes.loading &&
                !referenceTraceRes.error &&
                !targetTraceRes.error && (
                  <p className="py-8 text-center text-xs text-muted">
                    No telemetry window is available for the selected laps.
                  </p>
                )
              )}
            </div>
          </Panel>
        </div>
      )}

      <Panel
        title="Availability and warnings"
        subtitle="Warnings returned with the selected corner metrics."
        actions={<AlertTriangle className="h-4 w-4 text-amber-400" />}
      >
        {warnings.length > 0 ? (
          <ul className="grid gap-1.5 sm:grid-cols-2">
            {warnings.map((warning) => (
              <li
                key={warning}
                className="flex items-start gap-2 rounded border border-line bg-ink-850/50 px-3 py-2 text-[11px] leading-relaxed text-slate-400"
              >
                <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-400/80" />
                {warning}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-muted">No warnings for the current selection.</p>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-4 border-t border-line-soft pt-2 text-[10px] text-muted">
          <span className="flex items-center gap-1.5">
            <Timer className="h-3 w-3" />
            Metrics evaluated per lap window
          </span>
          <span className="flex items-center gap-1.5">
            <MoveRight className="h-3 w-3" />
            Δ = target − reference
          </span>
          <span className="ml-auto text-slate-600">
            Window config: {cornersRes.data?.window_config.algorithm ?? '—'}
          </span>
        </div>
      </Panel>
    </div>
  );
}

function MetricCard({
  label,
  hint,
  reference,
  target,
  delta,
  units,
  status,
  referenceCode,
  targetCode,
  speed = false,
}: {
  label: string;
  hint: string;
  reference: number | null;
  target: number | null;
  delta: number | null;
  units: string;
  status: CornerMetrics['status'];
  referenceCode: string;
  targetCode: string;
  speed?: boolean;
}) {
  return (
    <div className="rounded-md border border-line bg-ink-850/70 px-3 py-2.5">
      <p className="text-[9px] font-semibold uppercase tracking-[0.12em] text-slate-500">{label}</p>
      <p className="mt-0.5 text-[9px] leading-snug text-slate-600">{hint}</p>
      <div className="mt-2 grid grid-cols-2 gap-2">
        <div>
          <p className="text-[9px] uppercase tracking-[0.1em] text-[#ff6b61]">{referenceCode}</p>
          <p className="font-mono text-[13px] text-slate-200">
            {formatNumber(reference, 1)}
            <span className="ml-0.5 text-[9px] text-muted">{units}</span>
          </p>
        </div>
        <div>
          <p className="text-[9px] uppercase tracking-[0.1em] text-sky-300">{targetCode}</p>
          <p className="font-mono text-[13px] text-slate-200">
            {formatNumber(target, 1)}
            <span className="ml-0.5 text-[9px] text-muted">{units}</span>
          </p>
        </div>
      </div>
      <div className="mt-1.5 flex items-center justify-between border-t border-line-soft pt-1.5 text-[10px]">
        <StatusPill status={status} />
        <span>
          <span className="text-slate-600">Δ </span>
          <DeltaText value={delta} digits={1} speed={speed} />
        </span>
      </div>
    </div>
  );
}

function DeltaText({
  value,
  digits = 1,
  speed = false,
}: {
  value: number | null | undefined;
  digits?: number;
  speed?: boolean;
}) {
  if (value === null || value === undefined) return <span className="font-mono text-slate-600">—</span>;
  const positive = value > 0;
  const negative = value < 0;
  return (
    <span
      className={cn(
        'font-mono',
        speed
          ? positive
            ? 'text-emerald-400'
            : negative
              ? 'text-rose-400'
              : 'text-slate-400'
          : 'text-slate-300',
      )}
    >
      {positive ? '+' : negative ? '−' : ''}
      {Math.abs(value).toFixed(digits)}
    </span>
  );
}
