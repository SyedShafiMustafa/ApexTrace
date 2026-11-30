# ApexTrace Dashboard

React + TypeScript dashboard for the ApexTrace telemetry API. Every value on
screen is returned by the FastAPI backend; no telemetry is generated in the
browser.

Built with Vite, Tailwind CSS, Apache ECharts and Lucide icons.

## Requirements

- Node.js 20 or newer (developed with Node 24)
- npm 10 or newer
- A running ApexTrace API (see the repository README)

## Configuration

Copy `.env.example` to `.env.local` and set the API base URL if it differs from
the default:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```

When `VITE_API_BASE_URL` is unset the client requests `/api/v1` on the same
origin, which the Vite dev server proxies to `http://127.0.0.1:8000`. Override the
proxy target only with `VITE_PROXY_TARGET`.

No production API URL is hardcoded.

## Installation and development

```bash
cd frontend
npm install
npm run dev
```

Vite serves the dashboard at `http://localhost:5173`.

## Production build

```bash
npm run build
npm run preview
```

`npm run build` runs the TypeScript project build and then the Vite production
bundle into `frontend/dist/`.

## Quality checks

```bash
npm run typecheck   # tsc -b
npm run lint        # eslint
npm test            # Vitest, single run
npm run build       # tsc -b && vite build
```

## Testing

Vitest and React Testing Library run in jsdom against mocked API responses;
tests never contact a live backend and never download Formula 1 data.

```bash
npm test                # run once; exits non-zero on failure
npm run test:watch      # watch mode
npm run test:coverage   # V8 coverage into frontend/coverage/
```

The suite covers the API adapters (channel mapping and delta filtering),
`useApiResource` loading/error/retry semantics, chart option construction (series,
discrete stepping, imperial conversion), route deep links, and the Compare and
Settings screens including their failure states. Coverage is reported for
information only: no threshold is enforced, and this suite does not replace the
backend analytics tests.

## Dependency policy

- `package-lock.json` is committed and is the only source of installed versions.
  `npm ci` is the reproducible install used by CI; run `npm install` only to
  change dependencies deliberately, then commit the regenerated lockfile.
- `npm audit --omit=dev` must report zero production vulnerabilities and
  `npm audit` zero overall. CI fails on either report.
- Upgrades are made one advisory at a time with the full frontend gate re-run
  afterwards. `npm audit fix --force` and blanket major upgrades are not used.
- React Router runs in declarative mode (`BrowserRouter` + `Routes`) only; the
  application has no SSR, data-router or framework-mode routes.

## Routes

| Route | Screen | Data source |
| --- | --- | --- |
| `/` | Overview | session metadata, lap table, telemetry preview |
| `/compare` | Telemetry Comparison | distance-aligned channels, delta, gain/loss intervals |
| `/corners` | Corner Intelligence | corner markers, metrics and warnings |
| `/explorer` | Session Explorer | drivers and laps with filters and pagination |
| `/drivers` | Driver Profile | session statistics derived from returned laps |
| `/analysis` | Lap Analysis | sectors, lap trend, telemetry and cumulative delta |
| `/highlights` | Race Highlights | explains that positions/classification are not exposed |
| `/settings` | Settings & Data | health, readiness and data availability |

## Architecture

```
src/
├── api/          typed client, endpoint functions, resource hooks, adapters
├── charts/       ECharts wrappers, theme and channel presentation metadata
├── components/   shared UI primitives and API status indicators
├── context/      session, driver and lap selection plus display settings
├── layouts/      app shell, sidebar, top bar and navigation
├── pages/        eight screens
├── types/        view contracts derived from API schemas
└── utils/        formatting and lap statistics
```

- Requests are centralised in `src/api/`. Components never call `fetch`.
- `useApiResource` provides loading, error, abort and retry behaviour.
- Telemetry and comparison values are copied from API responses; only top and
  average speed are computed, as arithmetic over returned speed samples.
- Data the API does not expose (weather, standings, race positions, circuit
  geometry) is shown as an explicit limitation rather than approximated.

## API requirements

The dashboard consumes these read-only endpoints:

- `/seasons`, `/events`, `/sessions`, `/sessions/{id}`
- `/sessions/{id}/drivers`, `/sessions/{id}/laps`
- `/sessions/{id}/laps/{lap}/telemetry`, `/telemetry/compare`
- `/sessions/{id}/corners`, `/sessions/{id}/corners/{number}`
- `/health`, `/health/ready`

If the API is unreachable, screens show the configured base URL and a retry
button; they never fall back to sample data.
