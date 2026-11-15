import { ChevronLeft, ChevronRight, Database, Filter, Search, SlidersHorizontal } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useApp } from '@/context/AppContext';
import { DriverAvatar } from '@/components/DriverChip';
import { ApiBadge } from '@/components/ui/ApiBadge';
import { SourceNote } from '@/components/ui/SourceNote';
import { Panel } from '@/components/ui/Panel';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { StatusPill } from '@/components/ui/StatusPill';
import { Button } from '@/components/ui/Button';
import { ResourceState } from '@/components/ui/ResourceState';
import type { Compound } from '@/types';
import { compoundColor, formatDate, formatLapTime } from '@/utils/format';
import { driverBests } from '@/utils/lapStats';
import { cn } from '@/utils/cn';

const PAGE_SIZE = 12;
type SortKey = 'time' | 'lap' | 'driver';
type CompoundFilter = 'ALL' | Compound;

const COMPOUNDS: Compound[] = ['SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET', 'UNKNOWN'];

export function ExplorerPage() {
  const {
    sessions,
    session,
    sessionId,
    drivers,
    laps,
    loading,
    error,
    reload,
    selectSession,
    selectReferenceDriver,
    selectTargetDriver,
    selectReferenceLap,
    selectTargetLap,
    referenceLapId,
    targetLapId,
  } = useApp();
  const navigate = useNavigate();

  const [driverFilter, setDriverFilter] = useState('all');
  const [compoundFilter, setCompoundFilter] = useState<CompoundFilter>('ALL');
  const [validOnly, setValidOnly] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>('time');
  const [page, setPage] = useState(1);

  const bests = useMemo(() => driverBests(drivers, laps), [drivers, laps]);
  const driverMap = useMemo(() => new Map(drivers.map((driver) => [driver.id, driver])), [drivers]);

  const filteredLaps = useMemo(() => {
    const rows = laps.filter((lap) => {
      if (driverFilter !== 'all' && lap.driverId !== driverFilter) return false;
      if (compoundFilter !== 'ALL' && lap.compound !== compoundFilter) return false;
      if (validOnly && !lap.valid) return false;
      return true;
    });
    return rows.sort((a, b) => {
      if (sortKey === 'lap') {
        return a.lapNumber - b.lapNumber || a.driverId.localeCompare(b.driverId);
      }
      if (sortKey === 'driver') {
        return a.driverId.localeCompare(b.driverId) || a.lapNumber - b.lapNumber;
      }
      if (a.lapTimeSeconds === null) return 1;
      if (b.lapTimeSeconds === null) return -1;
      return a.lapTimeSeconds - b.lapTimeSeconds;
    });
  }, [laps, driverFilter, compoundFilter, validOnly, sortKey]);

  useEffect(() => {
    setPage(1);
  }, [driverFilter, compoundFilter, validOnly, sortKey, sessionId]);

  const pageCount = Math.max(1, Math.ceil(filteredLaps.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount);
  const pageRows = filteredLaps.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const handleUseLap = (lapId: number, role: 'reference' | 'target') => {
    const lap = laps.find((entry) => entry.id === lapId);
    if (!lap) return;
    if (role === 'reference') {
      selectReferenceDriver(lap.driverId);
      selectReferenceLap(lapId);
    } else {
      selectTargetDriver(lap.driverId);
      selectTargetLap(lapId);
    }
    navigate('/analysis');
  };

  if (loading && !session) {
    return <ResourceState loading error={null} onRetry={reload} what="the session" />;
  }
  if (error && !session) {
    return <ResourceState loading={false} error={error} onRetry={reload} />;
  }
  if (!session) {
    return <p className="text-xs text-muted">No session data available from the API.</p>;
  }

  const sessionOptions = sessions.map((entry) => ({
    value: String(entry.id),
    label: `${entry.code} · ${entry.session_date ?? 'date not recorded'}`,
  }));

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow="Session explorer"
        title="Drivers, laps and availability"
        description="Browse the ingested session catalogue, filter the returned lap table and set comparison laps."
        actions={<ApiBadge />}
      />

      <Panel
        title="Session filters"
        subtitle="Session selection is shared with every other screen."
        actions={
          <span className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.1em] text-slate-500">
            <SlidersHorizontal className="h-3 w-3" />
            {filteredLaps.length} laps in view
          </span>
        }
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Select
            label="Session"
            value={sessionId === null ? '' : String(sessionId)}
            options={sessionOptions}
            onChange={(value) => selectSession(Number(value))}
          />
          <Select
            label="Driver"
            value={driverFilter}
            onChange={setDriverFilter}
            options={[
              { value: 'all', label: 'All drivers' },
              ...drivers.map((driver) => ({
                value: driver.id,
                label: `${driver.code} · ${driver.lastName}`,
              })),
            ]}
          />
          <div className="flex items-end">
            <div className="flex w-full items-center gap-2 rounded border border-line bg-ink-850 px-3 py-2 text-[11px] text-slate-400">
              <Database className="h-3.5 w-3.5 text-slate-500" />
              {laps.filter((lap) => lap.hasTelemetry).length} telemetry datasets
            </div>
          </div>
          <div className="flex items-end">
            <div className="flex w-full items-center gap-2 rounded border border-line bg-ink-850 px-3 py-2 text-[11px] text-slate-400">
              {session.status} · {session.fastf1_version ?? 'FastF1 n/a'}
            </div>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-end gap-3 border-t border-line-soft pt-3">
          <div className="w-full sm:w-44">
            <Select
              label="Compound"
              value={compoundFilter}
              onChange={(value) => setCompoundFilter(value as CompoundFilter)}
              options={[
                { value: 'ALL', label: 'All compounds' },
                ...COMPOUNDS.map((compound) => ({
                  value: compound,
                  label: compound === 'UNKNOWN' ? 'Not recorded' : compound[0] + compound.slice(1).toLowerCase(),
                })),
              ]}
            />
          </div>
          <div className="w-full sm:w-44">
            <Select
              label="Sort by"
              value={sortKey}
              onChange={(value) => setSortKey(value as SortKey)}
              options={[
                { value: 'time', label: 'Lap time' },
                { value: 'lap', label: 'Lap number' },
                { value: 'driver', label: 'Driver' },
              ]}
            />
          </div>
          <button
            type="button"
            onClick={() => setValidOnly((value) => !value)}
            aria-pressed={validOnly}
            className={cn(
              'flex items-center gap-2 rounded border px-3 py-2 text-[11px] font-medium transition-colors',
              validOnly
                ? 'border-accent/50 bg-accent/10 text-accent-soft'
                : 'border-line bg-ink-850 text-slate-400 hover:text-slate-200',
            )}
          >
            <Filter className="h-3.5 w-3.5" />
            Timed laps only
          </button>
          <Button
            variant="ghost"
            onClick={() => {
              setDriverFilter('all');
              setCompoundFilter('ALL');
              setValidOnly(false);
              setSortKey('time');
            }}
          >
            Reset filters
          </Button>
        </div>
      </Panel>

      <div className="grid gap-4 xl:grid-cols-4">
        <Panel
          title="Driver list"
          subtitle="Ranked by best timed lap. Select a driver to filter the table."
          className="xl:col-span-1"
          flush
        >
          <ul className="max-h-[520px] overflow-y-auto">
            {bests.map((entry) => {
              const selected = driverFilter === entry.driver.id;
              return (
                <li key={entry.driver.id}>
                  <button
                    type="button"
                    onClick={() => setDriverFilter(selected ? 'all' : entry.driver.id)}
                    className={cn(
                      'flex w-full items-center gap-2.5 border-b border-line-soft/60 px-3 py-2 text-left transition-colors last:border-0',
                      selected ? 'bg-accent/[0.07]' : 'hover:bg-ink-850/60',
                    )}
                  >
                    <span className="w-4 shrink-0 font-mono text-[10px] text-slate-600">
                      {entry.position}
                    </span>
                    <DriverAvatar driver={entry.driver} size="xs" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[11.5px] font-medium text-slate-200">
                        {entry.driver.code}
                      </span>
                      <span className="block truncate text-[9.5px] text-muted">{entry.driver.team}</span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="block font-mono text-[10px] text-slate-300">
                        {formatLapTime(entry.lap.lapTimeSeconds)}
                      </span>
                      <span className="block font-mono text-[9px] text-slate-600">
                        {entry.position === 1 ? 'best' : `+${entry.gapSeconds.toFixed(3)}`}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
          {bests.length === 0 && (
            <p className="px-3 py-8 text-center text-xs text-muted">No timed laps returned.</p>
          )}
        </Panel>

        <Panel
          title="Session metadata"
          subtitle={`${session.event.name} · ${session.name}`}
          className="xl:col-span-1"
        >
          <dl className="space-y-2 text-[11px]">
            <MetaRow label="Event" value={session.event.name} />
            <MetaRow label="Season" value={String(session.event.year)} />
            <MetaRow label="Round" value={String(session.event.round_number)} />
            <MetaRow label="Location" value={session.event.location ?? '—'} />
            <MetaRow label="Country" value={session.event.country ?? '—'} />
            <MetaRow label="Date" value={session.session_date ? formatDate(session.session_date) : '—'} />
            <MetaRow label="Start" value={session.session_start ?? '—'} />
            <MetaRow label="End" value={session.session_end ?? '—'} />
            <MetaRow label="Laps" value={String(session.lap_count)} />
            <MetaRow label="Drivers" value={String(session.driver_count)} />
            <MetaRow label="Status" value={session.status} />
          </dl>
          <div className="mt-3 rounded border border-line bg-ink-850/60 px-2.5 py-2 text-[10px] leading-relaxed text-slate-500">
            Weather is not exposed by the current API, so no weather values are shown.
          </div>
        </Panel>

        <Panel
          title="Data availability"
          subtitle="Derived from the responses on this page."
          className="xl:col-span-2"
          flush
        >
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] border-collapse text-left text-[11px]">
              <thead>
                <tr className="border-b border-line text-[9px] uppercase tracking-[0.12em] text-slate-500">
                  <th className="px-4 py-2 font-semibold">Dataset</th>
                  <th className="px-4 py-2 font-semibold">Scope</th>
                  <th className="px-4 py-2 font-semibold">Status</th>
                  <th className="px-4 py-2 font-semibold">Detail</th>
                </tr>
              </thead>
              <tbody>
                <AvailabilityRow
                  dataset="Session metadata"
                  scope={`${sessions.length} session${sessions.length === 1 ? '' : 's'}`}
                  status="available"
                  detail="Returned by /api/v1/sessions and /api/v1/sessions/{id}."
                />
                <AvailabilityRow
                  dataset="Drivers"
                  scope={`${drivers.length} entries`}
                  status="available"
                  detail="Driver number, abbreviation, name, team and team colour."
                />
                <AvailabilityRow
                  dataset="Laps"
                  scope={`${laps.length} laps · ${laps.filter((lap) => lap.valid).length} timed`}
                  status="available"
                  detail="Lap time, sectors, compound, tyre life and telemetry status."
                />
                <AvailabilityRow
                  dataset="Telemetry"
                  scope={`${laps.filter((lap) => lap.hasTelemetry).length} datasets`}
                  status={laps.some((lap) => lap.hasTelemetry) ? 'available' : 'unavailable'}
                  detail="Distance-aligned channels per lap; unavailable channels are not drawn."
                />
                <AvailabilityRow
                  dataset="Weather"
                  scope="Not exposed"
                  status="unavailable"
                  detail="No weather endpoint or field exists in the current API contract."
                />
              </tbody>
            </table>
          </div>
          <div className="flex items-center gap-2 border-t border-line-soft px-4 py-2 text-[10px] text-slate-600">
            <Database className="h-3 w-3" />
            Values above are counted from the live API response.
          </div>
        </Panel>
      </div>

      <Panel
        title="Lap table"
        subtitle={
          driverFilter === 'all'
            ? 'All drivers · “Ref” or “Tgt” loads a lap into the comparison.'
            : `${driverMap.get(driverFilter)?.fullName ?? driverFilter} · “Ref” or “Tgt” loads a lap into the comparison.`
        }
        actions={
          <span className="flex items-center gap-1.5 text-[10px] text-muted">
            <Search className="h-3 w-3" />
            {filteredLaps.length} results
          </span>
        }
        flush
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] border-collapse text-left text-[11px]">
            <thead>
              <tr className="border-b border-line text-[9px] uppercase tracking-[0.12em] text-slate-500">
                <th className="px-4 py-2 font-semibold">#</th>
                <th className="px-4 py-2 font-semibold">Driver</th>
                <th className="px-4 py-2 text-right font-semibold">Lap</th>
                <th className="px-4 py-2 text-right font-semibold">Time</th>
                <th className="px-4 py-2 text-right font-semibold">S1</th>
                <th className="px-4 py-2 text-right font-semibold">S2</th>
                <th className="px-4 py-2 text-right font-semibold">S3</th>
                <th className="px-4 py-2 font-semibold">Compound</th>
                <th className="px-4 py-2 text-right font-semibold">Tyre age</th>
                <th className="px-4 py-2 font-semibold">Telemetry</th>
                <th className="px-4 py-2 font-semibold">Flags</th>
                <th className="px-4 py-2 text-right font-semibold">Set</th>
              </tr>
            </thead>
            <tbody>
              {pageRows.map((lap, index) => {
                const driver = driverMap.get(lap.driverId);
                const isReference = referenceLapId === lap.id;
                const isTarget = targetLapId === lap.id;
                return (
                  <tr
                    key={lap.id}
                    className={cn(
                      'border-b border-line-soft/60 transition-colors last:border-0 hover:bg-ink-850/60',
                      (isReference || isTarget) && 'bg-accent/[0.04]',
                    )}
                  >
                    <td className="px-4 py-2 font-mono text-slate-600">
                      {(safePage - 1) * PAGE_SIZE + index + 1}
                    </td>
                    <td className="px-4 py-2">
                      <span className="flex items-center gap-2">
                        {driver && <DriverAvatar driver={driver} size="xs" />}
                        <span className="font-medium text-slate-200">{driver?.code ?? lap.driverId}</span>
                        <span className="text-[10px] text-muted">{driver?.team ?? '—'}</span>
                      </span>
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-slate-400">{lap.lapNumber}</td>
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
                    <td className="px-4 py-2">
                      <span className="inline-flex items-center gap-1.5 text-slate-300">
                        <span
                          className="h-2 w-2 rounded-full border border-white/20"
                          style={{ backgroundColor: compoundColor(lap.compound) }}
                        />
                        {lap.compound === 'UNKNOWN' ? '—' : lap.compound}
                      </span>
                    </td>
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
                    <td className="px-4 py-2">
                      <span className="flex flex-wrap gap-1">
                        {lap.isPersonalBest && (
                          <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-1 py-0.5 text-[8px] font-semibold uppercase tracking-[0.08em] text-emerald-300">
                            PB
                          </span>
                        )}
                        {!lap.valid && (
                          <span className="rounded border border-rose-500/30 bg-rose-500/10 px-1 py-0.5 text-[8px] font-semibold uppercase tracking-[0.08em] text-rose-300">
                            No time
                          </span>
                        )}
                        {!lap.hasTelemetry && (
                          <span className="rounded border border-line bg-ink-800 px-1 py-0.5 text-[8px] font-semibold uppercase tracking-[0.08em] text-slate-500">
                            No telemetry
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="px-4 py-2">
                      <span className="flex items-center justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => handleUseLap(lap.id, 'reference')}
                          className={cn(
                            'rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-[0.08em] transition-colors',
                            isReference
                              ? 'border-accent/50 bg-accent/15 text-accent-soft'
                              : 'border-line text-slate-500 hover:border-accent/40 hover:text-slate-200',
                          )}
                        >
                          Ref
                        </button>
                        <button
                          type="button"
                          onClick={() => handleUseLap(lap.id, 'target')}
                          className={cn(
                            'rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-[0.08em] transition-colors',
                            isTarget
                              ? 'border-sky-500/50 bg-sky-500/15 text-sky-300'
                              : 'border-line text-slate-500 hover:border-sky-500/40 hover:text-slate-200',
                          )}
                        >
                          Tgt
                        </button>
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {pageRows.length === 0 && (
          <div className="px-4 py-10 text-center text-xs text-muted">
            No laps match the current filters. Adjust the driver, compound or timed-lap filter.
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line-soft px-4 py-2 text-[10px] text-slate-500">
          <span>
            Showing {filteredLaps.length === 0 ? 0 : (safePage - 1) * PAGE_SIZE + 1}–
            {Math.min(safePage * PAGE_SIZE, filteredLaps.length)} of {filteredLaps.length} laps
          </span>
          <span className="flex items-center gap-1.5">
            <Button
              variant="ghost"
              onClick={() => setPage((value) => Math.max(1, value - 1))}
              disabled={safePage <= 1}
              aria-label="Previous page"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <span className="font-mono">
              {safePage} / {pageCount}
            </span>
            <Button
              variant="ghost"
              onClick={() => setPage((value) => Math.min(pageCount, value + 1))}
              disabled={safePage >= pageCount}
              aria-label="Next page"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </span>
        </div>
      </Panel>

      <SourceNote showLimitations />
    </div>
  );
}

function MetaRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <dt className="shrink-0 text-[9px] uppercase tracking-[0.1em] text-slate-500">{label}</dt>
      <dd className="min-w-0 text-right text-[10.5px] leading-snug text-slate-300">{value}</dd>
    </div>
  );
}

function AvailabilityRow({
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
