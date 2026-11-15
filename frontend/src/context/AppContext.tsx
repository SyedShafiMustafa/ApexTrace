/* eslint-disable react-refresh/only-export-components */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { api } from '@/api/endpoints';
import { useApiResource } from '@/api/hooks';
import { driverMap, toLap } from '@/api/adapters';
import type { SessionDetail, SessionSummary } from '@/api/types';
import type { ApiResource } from '@/api/hooks';
import type { ApiError } from '@/api/client';
import type { DisplaySettings, Driver, Lap } from '@/types';
import { bestLapOf, driverBests } from '@/utils/lapStats';

const SETTINGS_KEY = 'apextrace.display-settings';

const DEFAULT_SETTINGS: DisplaySettings = {
  showSourceBadges: true,
  compactTables: false,
  units: 'metric',
  chartAnimations: true,
  reducedMotion: false,
};

interface AppContextValue {
  sessions: SessionSummary[];
  session: SessionDetail | null;
  drivers: Driver[];
  laps: Lap[];
  settings: DisplaySettings;
  loading: boolean;
  error: ApiError | null;
  reload: () => void;
  sessionId: number | null;
  referenceDriverId: string | null;
  targetDriverId: string | null;
  referenceLapId: number | null;
  targetLapId: number | null;
  cornerNumber: number;
  cornerLetter: string;
  referenceLap: Lap | null;
  targetLap: Lap | null;
  referenceDriver: Driver | null;
  targetDriver: Driver | null;
  selectSession: (sessionId: number) => void;
  selectReferenceDriver: (driverId: string) => void;
  selectTargetDriver: (driverId: string) => void;
  selectReferenceLap: (lapId: number) => void;
  selectTargetLap: (lapId: number) => void;
  selectCorner: (number: number, letter?: string) => void;
  swapDrivers: () => void;
  updateSettings: (patch: Partial<DisplaySettings>) => void;
  resetSettings: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

function loadSettings(): DisplaySettings {
  if (typeof window === 'undefined') return DEFAULT_SETTINGS;
  try {
    const stored = window.localStorage.getItem(SETTINGS_KEY);
    if (!stored) return DEFAULT_SETTINGS;
    const parsed = JSON.parse(stored) as Partial<DisplaySettings>;
    return { ...DEFAULT_SETTINGS, ...parsed };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

function describe(resource: ApiResource<unknown>): ApiError | null {
  return resource.error;
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [referenceDriverId, setReferenceDriverId] = useState<string | null>(null);
  const [targetDriverId, setTargetDriverId] = useState<string | null>(null);
  const [referenceLapId, setReferenceLapId] = useState<number | null>(null);
  const [targetLapId, setTargetLapId] = useState<number | null>(null);
  const [cornerNumber, setCornerNumber] = useState(1);
  const [cornerLetter, setCornerLetter] = useState('');
  const [settings, setSettings] = useState<DisplaySettings>(loadSettings);

  const sessionsRes = useApiResource<SessionSummary[]>(
    async (signal) => (await api.sessions({}, signal)).items,
    [],
  );
  const sessions = useMemo(() => sessionsRes.data ?? [], [sessionsRes.data]);

  useEffect(() => {
    if (sessionId === null && sessions.length > 0) {
      setSessionId(sessions[0].id);
    }
  }, [sessionId, sessions]);

  const enabled = sessionId !== null;
  const detailRes = useApiResource(
    (signal) => api.session(sessionId as number, signal),
    [sessionId],
    { enabled },
  );
  const driversRes = useApiResource(
    (signal) => api.drivers(sessionId as number, signal),
    [sessionId],
    { enabled },
  );
  const lapsRes = useApiResource(
    async (signal) => {
      const items = await api.lapsAll(sessionId as number, signal);
      return {
        items,
        meta: { limit: items.length, offset: 0, total: items.length, returned: items.length },
      };
    },
    [sessionId],
    { enabled },
  );

  const drivers = useMemo(() => {
    const map = driverMap(driversRes.data?.items ?? []);
    return [...map.values()];
  }, [driversRes.data]);

  const laps = useMemo(() => (lapsRes.data?.items ?? []).map(toLap), [lapsRes.data]);

  const driverById = useMemo(() => new Map(drivers.map((driver) => [driver.id, driver])), [drivers]);

  // Choose a sensible default lap pair once real laps arrive, or when the
  // selected session changes. Only timed laps are eligible.
  useEffect(() => {
    if (laps.length === 0 || drivers.length === 0) return;
    const best = driverBests(drivers, laps);
    // Prefer laps that actually have telemetry so the comparison screens open
    // with a usable default instead of immediately showing an empty state.
    const withTelemetry = best.filter((entry) => entry.lap.hasTelemetry);
    const reference = withTelemetry[0] ?? best[0];
    const target =
      withTelemetry.find((entry) => entry.driver.id !== reference?.driver.id) ??
      best.find((entry) => entry.driver.id !== reference?.driver.id) ??
      withTelemetry[1] ??
      best[0];

    setReferenceDriverId(reference?.driver.id ?? null);
    setReferenceLapId(reference?.lap.id ?? null);
    setTargetDriverId(target?.driver.id ?? null);
    setTargetLapId(target?.lap.id ?? null);
    setCornerNumber(1);
    setCornerLetter('');
  }, [laps, drivers]);

  const session = detailRes.data ?? null;

  const selectSession = useCallback((nextSessionId: number) => {
    setSessionId(nextSessionId);
  }, []);

  const selectReferenceDriver = useCallback(
    (driverId: string) => {
      setReferenceDriverId(driverId);
      const best = bestLapOf(laps.filter((lap) => lap.driverId === driverId));
      setReferenceLapId(best?.id ?? null);
    },
    [laps],
  );

  const selectTargetDriver = useCallback(
    (driverId: string) => {
      setTargetDriverId(driverId);
      const best = bestLapOf(laps.filter((lap) => lap.driverId === driverId));
      setTargetLapId(best?.id ?? null);
    },
    [laps],
  );

  const selectReferenceLap = useCallback((lapId: number) => {
    setReferenceLapId(lapId);
  }, []);

  const selectTargetLap = useCallback((lapId: number) => {
    setTargetLapId(lapId);
  }, []);

  const selectCorner = useCallback((nextNumber: number, nextLetter = '') => {
    setCornerNumber(nextNumber);
    setCornerLetter(nextLetter);
  }, []);

  const swapDrivers = useCallback(() => {
    setReferenceDriverId(targetDriverId);
    setTargetDriverId(referenceDriverId);
    setReferenceLapId(targetLapId);
    setTargetLapId(referenceLapId);
  }, [referenceDriverId, targetDriverId, referenceLapId, targetLapId]);

  const updateSettings = useCallback((patch: Partial<DisplaySettings>) => {
    setSettings((current) => ({ ...current, ...patch }));
  }, []);

  const resetSettings = useCallback(() => {
    setSettings(DEFAULT_SETTINGS);
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
    } catch {
      // Storage can be unavailable in private windows; settings stay in memory.
    }
  }, [settings]);

  const referenceLap = useMemo(
    () => laps.find((lap) => lap.id === referenceLapId) ?? null,
    [laps, referenceLapId],
  );
  const targetLap = useMemo(
    () => laps.find((lap) => lap.id === targetLapId) ?? null,
    [laps, targetLapId],
  );

  const referenceDriver = referenceDriverId ? driverById.get(referenceDriverId) ?? null : null;
  const targetDriver = targetDriverId ? driverById.get(targetDriverId) ?? null : null;

  const reload = useCallback(() => {
    sessionsRes.reload();
    detailRes.reload();
    driversRes.reload();
    lapsRes.reload();
  }, [sessionsRes, detailRes, driversRes, lapsRes]);

  const error =
    describe(sessionsRes) ?? describe(detailRes) ?? describe(driversRes) ?? describe(lapsRes);
  const loading =
    sessionsRes.loading || detailRes.loading || driversRes.loading || lapsRes.loading;

  const value: AppContextValue = {
    sessions,
    session,
    drivers,
    laps,
    settings,
    loading,
    error,
    reload,
    sessionId,
    referenceDriverId,
    targetDriverId,
    referenceLapId,
    targetLapId,
    cornerNumber,
    cornerLetter,
    referenceLap,
    targetLap,
    referenceDriver,
    targetDriver,
    selectSession,
    selectReferenceDriver,
    selectTargetDriver,
    selectReferenceLap,
    selectTargetLap,
    selectCorner,
    swapDrivers,
    updateSettings,
    resetSettings,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error('useApp must be used inside AppProvider');
  }
  return context;
}
