import type { TelemetryChannelKey, TelemetryChannelMeta } from '@/types';

/**
 * Presentation metadata for the telemetry channels returned by the API.
 *
 * Units and channel availability come from the response; these entries only
 * describe labels, colours and axis domains for rendering.
 */
export const TELEMETRY_CHANNELS: TelemetryChannelMeta[] = [
  { key: 'speed', label: 'Speed', unit: 'km/h', domain: [0, 360], color: '#ff3b30', step: false, decimals: 0 },
  { key: 'throttle', label: 'Throttle', unit: '%', domain: [0, 100], color: '#22c55e', step: false, decimals: 0 },
  { key: 'brake', label: 'Brake', unit: 'state', domain: [0, 1], color: '#f97316', step: true, decimals: 0 },
  { key: 'gear', label: 'Gear', unit: 'gear', domain: [0, 8], color: '#38bdf8', step: true, decimals: 0 },
  { key: 'rpm', label: 'RPM', unit: 'rpm', domain: [0, 15000], color: '#a78bfa', step: false, decimals: 0 },
  { key: 'drs', label: 'DRS', unit: 'code', domain: [0, 16], color: '#22d3ee', step: true, decimals: 0 },
];

export const DEFAULT_VISIBLE_CHANNELS: TelemetryChannelKey[] = [
  'speed',
  'throttle',
  'brake',
  'gear',
  'rpm',
  'drs',
];

export function channelMeta(key: TelemetryChannelKey): TelemetryChannelMeta {
  const meta = TELEMETRY_CHANNELS.find((channel) => channel.key === key);
  if (!meta) throw new Error(`Unknown telemetry channel: ${key}`);
  return meta;
}
