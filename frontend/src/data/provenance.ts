export const DATA_SOURCE_LABEL = 'LIVE API DATA';

export const DATA_SOURCE_SHORT = 'ApexTrace API';

export const SOURCE_EXPLANATION =
  'Every session, driver, lap, telemetry sample, delta interval and corner metric shown in this interface is returned by the ApexTrace FastAPI backend, which reads FastF1-derived telemetry stored as Parquet and metadata stored in SQLite. No value is generated in the browser.';

export const SOURCE_DETAILS: string[] = [
  'Sessions, drivers and laps come from /api/v1/sessions endpoints.',
  'Telemetry samples come from the distance-aligned lap telemetry endpoint; channels the API does not return are not drawn.',
  'Comparison deltas and gain/loss intervals come from /api/v1/telemetry/compare without recalculation.',
  'Corner markers and metrics come from /api/v1/sessions/{id}/corners; the marker is a source reference, not an apex.',
  'Top and average speed are arithmetic over returned speed samples and are labelled as such.',
];

/**
 * Capabilities the current API contract does not expose. These are shown to the
 * user instead of approximated or fabricated.
 */
export const API_UNAVAILABLE: string[] = [
  'Weather observations (air/track temperature, humidity, wind, conditions).',
  'Championship standings, points, wins, podiums and season profiles.',
  'Race positions, classification and lap-by-lap replay.',
  'Circuit geometry for a drawn track map; only corner marker coordinates and marker distances exist.',
  'Per-lap top/average speed outside a lap whose telemetry is explicitly loaded.',
  'Corner names, directions and type labels.',
];

export const DATA_LIMITATIONS: string[] = [
  'The ingested snapshot contains one event: the 2022 Italian Grand Prix qualifying session.',
  'Laps without a recorded lap time are listed but excluded from pace statistics.',
  'Some laps have no telemetry dataset; their telemetry requests return no samples.',
];
