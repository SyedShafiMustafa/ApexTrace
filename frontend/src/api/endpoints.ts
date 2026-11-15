/**
 * Typed endpoint functions, one place for every request path.
 *
 * Screens call these through the hooks in `hooks.ts` instead of fetching
 * directly, so query construction and parameter names live in one module.
 */

import { apiGet } from './client';
import type {
  ChannelRegistry,
  Comparison,
  CornerDetail,
  CornerList,
  Driver,
  EventSummary,
  HealthResponse,
  Lap,
  LapTelemetry,
  Page,
  ReadinessResponse,
  Season,
  SessionDetail,
  SessionSummary,
} from './types';

/** The comparison endpoint rejects grids larger than `max_points`. */
const COMPARE_MAX_POINTS = 2000;
const TELEMETRY_MAX_POINTS = 2000;

export const api = {
  health: (signal?: AbortSignal) =>
    apiGet<HealthResponse>('/health', undefined, { signal, timeoutMs: 8000 }),

  readiness: (signal?: AbortSignal) =>
    apiGet<ReadinessResponse>('/health/ready', undefined, { signal, timeoutMs: 8000 }),

  seasons: (signal?: AbortSignal) => apiGet<Page<Season>>('/seasons', { limit: 200 }, { signal }),

  events: (params: { year?: number } = {}, signal?: AbortSignal) =>
    apiGet<Page<EventSummary>>('/events', { year: params.year, limit: 200 }, { signal }),

  sessions: (params: { year?: number } = {}, signal?: AbortSignal) =>
    apiGet<Page<SessionSummary>>('/sessions', { year: params.year, limit: 200 }, { signal }),

  session: (sessionId: number, signal?: AbortSignal) =>
    apiGet<SessionDetail>(`/sessions/${sessionId}`, undefined, { signal }),

  drivers: (sessionId: number, signal?: AbortSignal) =>
    apiGet<Page<Driver>>(`/sessions/${sessionId}/drivers`, { limit: 200 }, { signal }),

  laps: (
    sessionId: number,
    params: { driverNumber?: string; telemetryStatus?: string; limit?: number; offset?: number } = {},
    signal?: AbortSignal,
  ) =>
    apiGet<Page<Lap>>(
      `/sessions/${sessionId}/laps`,
      {
        driver_number: params.driverNumber,
        telemetry_status: params.telemetryStatus,
        limit: params.limit ?? 200,
        offset: params.offset ?? 0,
      },
      { signal },
    ),

  /**
   * Fetch every lap page. The API caps `limit` at 200, so sessions with more
   * laps must be paged to avoid silently dropping laps.
   */
  lapsAll: async (sessionId: number, signal?: AbortSignal): Promise<Lap[]> => {
    const pageSize = 200;
    const items: Lap[] = [];
    for (let pageIndex = 0; pageIndex < 50; pageIndex += 1) {
      const page = await apiGet<Page<Lap>>(
        `/sessions/${sessionId}/laps`,
        { limit: pageSize, offset: items.length },
        { signal },
      );
      items.push(...page.items);
      if (page.items.length === 0 || items.length >= page.meta.total) break;
    }
    return items;
  },

  channels: (signal?: AbortSignal) =>
    apiGet<ChannelRegistry>('/telemetry/channels', undefined, { signal }),

  lapTelemetry: (sessionId: number, lapId: number, signal?: AbortSignal) =>
    apiGet<LapTelemetry>(
      `/sessions/${sessionId}/laps/${lapId}/telemetry`,
      { max_points: TELEMETRY_MAX_POINTS },
      { signal },
    ),

  compare: (sessionId: number, referenceLapId: number, targetLapId: number, signal?: AbortSignal) =>
    apiGet<Comparison>(
      '/telemetry/compare',
      {
        session_id: sessionId,
        reference_lap_id: referenceLapId,
        target_lap_id: targetLapId,
        max_points: COMPARE_MAX_POINTS,
      },
      { signal },
    ),

  corners: (sessionId: number, signal?: AbortSignal) =>
    apiGet<CornerList>(`/sessions/${sessionId}/corners`, { limit: 200 }, { signal }),

  corner: (
    sessionId: number,
    cornerNumber: number,
    params: { cornerLetter?: string; driverNumber?: string; lapNumber?: number } = {},
    signal?: AbortSignal,
  ) =>
    apiGet<CornerDetail>(
      `/sessions/${sessionId}/corners/${cornerNumber}`,
      {
        corner_letter: params.cornerLetter,
        driver_number: params.driverNumber,
        lap_number: params.lapNumber,
      },
      { signal },
    ),
};
