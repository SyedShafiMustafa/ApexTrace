import type { Driver, Lap } from '@/types';

export interface DriverBest {
  driver: Driver;
  lap: Lap;
  position: number;
  gapSeconds: number;
}

export function timedLaps(laps: Lap[]): Lap[] {
  return laps.filter((lap) => lap.valid && lap.lapTimeSeconds !== null);
}

export function bestLapOf(laps: Lap[]): Lap | null {
  return timedLaps(laps).reduce<Lap | null>(
    (best, lap) => (best === null || (lap.lapTimeSeconds ?? Infinity) < (best.lapTimeSeconds ?? Infinity) ? lap : best),
    null,
  );
}

/**
 * Best timed lap per driver, ranked. Ties keep the first lap returned by the API.
 */
export function driverBests(drivers: Driver[], laps: Lap[]): DriverBest[] {
  const bestByDriver = new Map<string, Lap>();
  for (const lap of timedLaps(laps)) {
    const current = bestByDriver.get(lap.driverId);
    if (!current || (lap.lapTimeSeconds ?? Infinity) < (current.lapTimeSeconds ?? Infinity)) {
      bestByDriver.set(lap.driverId, lap);
    }
  }

  const rows = drivers
    .map((driver) => ({ driver, lap: bestByDriver.get(driver.id) }))
    .filter((entry): entry is { driver: Driver; lap: Lap } => entry.lap !== undefined)
    .sort((a, b) => (a.lap.lapTimeSeconds ?? Infinity) - (b.lap.lapTimeSeconds ?? Infinity));

  const best = rows[0]?.lap.lapTimeSeconds ?? null;
  return rows.map((row, index) => ({
    ...row,
    position: index + 1,
    gapSeconds: best !== null && row.lap.lapTimeSeconds !== null ? row.lap.lapTimeSeconds - best : 0,
  }));
}

export function fastestLap(laps: Lap[]): Lap | null {
  return bestLapOf(laps);
}

export function averageLapTime(laps: Lap[]): number | null {
  const times = timedLaps(laps).map((lap) => lap.lapTimeSeconds as number);
  if (times.length === 0) return null;
  return times.reduce((total, time) => total + time, 0) / times.length;
}

/**
 * Population standard deviation of a driver's timed laps, in seconds. This is
 * arithmetic over returned lap times, not an inferred performance rating.
 */
export function lapTimeSpread(laps: Lap[]): number | null {
  const times = timedLaps(laps).map((lap) => lap.lapTimeSeconds as number);
  if (times.length < 2) return null;
  const mean = times.reduce((total, time) => total + time, 0) / times.length;
  const variance = times.reduce((total, time) => total + (time - mean) ** 2, 0) / times.length;
  return Math.sqrt(variance);
}
