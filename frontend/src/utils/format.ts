import type { Compound, DisplaySettings } from '@/types';

const KM_PER_MILE = 1.609344;

export function formatLapTime(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—';
  const minutes = Math.floor(seconds / 60);
  const rest = seconds - minutes * 60;
  if (minutes <= 0) return rest.toFixed(3);
  return `${minutes}:${rest.toFixed(3).padStart(6, '0')}`;
}

export function formatDelta(seconds: number | null | undefined, digits = 3): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—';
  const sign = seconds > 0 ? '+' : seconds < 0 ? '−' : '';
  return `${sign}${Math.abs(seconds).toFixed(digits)}`;
}

export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return value.toFixed(digits);
}

export function formatSpeed(kph: number | null | undefined, units: DisplaySettings['units']): string {
  if (kph === null || kph === undefined || !Number.isFinite(kph)) return '—';
  if (units === 'imperial') return `${Math.round(kph / KM_PER_MILE)} mph`;
  return `${Math.round(kph)} km/h`;
}

export function formatDistance(
  metres: number | null | undefined,
  units: DisplaySettings['units'],
): string {
  if (metres === null || metres === undefined || !Number.isFinite(metres)) return '—';
  if (units === 'imperial') {
    const feet = metres * 3.28084;
    return feet >= 5280 ? `${(feet / 5280).toFixed(2)} mi` : `${Math.round(feet)} ft`;
  }
  return metres >= 1000 ? `${(metres / 1000).toFixed(3)} km` : `${Math.round(metres)} m`;
}

export function formatTemperature(
  celsius: number | null | undefined,
  units: DisplaySettings['units'],
): string {
  if (celsius === null || celsius === undefined || !Number.isFinite(celsius)) return '—';
  if (units === 'imperial') return `${Math.round((celsius * 9) / 5 + 32)} °F`;
  return `${celsius.toFixed(1)} °C`;
}

export function formatDate(iso: string): string {
  // The API returns both date-only values and full ISO timestamps.
  const date = new Date(iso.includes('T') ? iso : `${iso}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(date);
}

export function compoundColor(compound: Compound): string {
  switch (compound) {
    case 'SOFT':
      return '#ef4444';
    case 'MEDIUM':
      return '#eab308';
    case 'HARD':
      return '#e5e7eb';
    case 'INTERMEDIATE':
      return '#22c55e';
    case 'WET':
      return '#3b82f6';
    default:
      return '#8b93a1';
  }
}

export function statusLabel(status: string): string {
  switch (status) {
    case 'available':
      return 'Available';
    case 'partial':
      return 'Partial';
    case 'unavailable':
      return 'Unavailable';
    default:
      return status;
  }
}
