# AI Ocean Intelligence Platform — Frontend

Frontend foundation for the **AI Ocean Intelligence Platform – Marine Environment Monitoring and Prediction**.

Built with **React**, **Vite**, **JavaScript**, **Tailwind CSS v4**, **React Router DOM**, **Axios**, **Lucide React**, **Recharts**, and **React Leaflet / Leaflet**.

> **Data Integrity Notice:** No backend API integrations are active yet, and no endpoint paths are invented. The interface displays zero fake AI predictions, zero synthetic vessel positions, and zero fabricated scientific metrics. All service methods remain clearly marked as **Pending Configuration** until wired to verified FastAPI routes.

## Technology Stack

- React 18 + Vite 6 (JavaScript)
- Tailwind CSS v4 (`@tailwindcss/vite`)
- React Router DOM v6
- Axios (configurable via `VITE_API_BASE_URL`)
- Lucide React icons
- Recharts
- Leaflet & React Leaflet

## Routes

| Route | Page | Service File | API Status |
| --- | --- | --- | --- |
| `/` | Dashboard | `src/services/dashboardService.js` | Pending Configuration |
| `/marine-map` | Marine Intelligence Map | `src/services/marineMapService.js` | Pending Configuration |
| `/debris-detection` | Marine Debris Detection | `src/services/debrisService.js` | Pending Configuration |
| `/oil-spill` | Oil Spill Detection | `src/services/oilSpillService.js` | Pending Configuration |
| `/hab-detection` | Harmful Algal Bloom Detection | `src/services/habService.js` | Pending Configuration |
| `/coral-reef` | Coral Reef Monitoring | `src/services/coralReefService.js` | Pending Configuration |
| `/coral-bleaching` | Coral Bleaching Monitoring | `src/services/coralBleachingService.js` | Pending Configuration |
| `/marine-animals` | Marine Animal Detection | `src/services/marineAnimalsService.js` | Pending Configuration |
| `/vessels` | Vessel Monitoring | `src/services/vesselsService.js` | Pending Configuration |
| `/illegal-fishing` | Illegal Fishing Risk Screening | `src/services/illegalFishingService.js` | Pending Configuration |
| `/weather` | Cyclone and Weather Monitoring | `src/services/weatherService.js` | Pending Configuration |
| `/history` | Detection and Assessment History | `src/services/historyService.js` | Pending Configuration |
| `/settings` | Settings | Local browser preferences | Local Only |

## Folder Structure

```text
├── .env.example
├── index.html
├── package.json
├── vite.config.js
├── public/
│   └── favicon.svg
└── src/
    ├── main.jsx
    ├── index.css                    # Tailwind CSS v4 theme tokens & Leaflet styling
    ├── App.jsx                      # React Router route definitions
    ├── config/
    │   ├── env.js                   # Reads VITE_API_BASE_URL, timeout & env label
    │   ├── modules.js               # Module metadata, basin presets, basemaps
    │   └── navigation.js            # Categorized sidebar navigation
    ├── services/
    │   ├── apiClient.js             # Axios instance, interceptors, error normalization
    │   ├── moduleServiceFactory.js  # Shared factory with pending-config guards
    │   └── *Service.js              # Planned FastAPI services (endpoints = null)
    ├── hooks/
    │   ├── useApiHealth.js          # Manual connectivity probe (no assumed /health)
    │   ├── useAsyncState.js         # Unified loading / pending-config / empty / error hook
    │   ├── useLocalSettings.js      # Persisted UI & map preferences
    │   └── usePageMeta.js           # Document title management
    ├── components/
    │   ├── charts/                  # Recharts wrappers (coverage & time-series shell)
    │   ├── layout/                  # AppShell, responsive Sidebar, TopBar
    │   ├── map/                     # React Leaflet basin canvas with graticule
    │   └── ui/                      # Reusable buttons, cards, tables, states, banners
    └── pages/
        ├── templates/
        │   └── MonitoringModulePage.jsx
        └── *Page.jsx                # All 13 platform pages + NotFoundPage
```

## Installation & Local Development

1. **Install dependencies**

   ```bash
   npm install
   ```

2. **Configure environment variables**

   Copy `.env.example` to `.env`:

   ```bash
   cp .env.example .env
   ```

   On Windows PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

   Update `VITE_API_BASE_URL` when your FastAPI backend is ready (for example `http://localhost:8000`, without a trailing slash). Leave it empty while working in UI-only foundation mode.

3. **Start the development server**

   ```bash
   npm run dev
   ```

   Vite will print the local URL (default `http://localhost:5173`).

4. **Build for production**

   ```bash
   npm run build
   ```

5. **Preview the production build**

   ```bash
   npm run preview
   ```

## Wiring Your FastAPI Endpoints Later

1. Set `VITE_API_BASE_URL` in `.env` and restart the Vite server.
2. Open the corresponding file in `src/services/<module>Service.js`.
3. Replace only the `null` endpoint slots (`summary`, `list`, `detail`, `analyze`) with the **exact verified paths** from your FastAPI OpenAPI documentation.
4. Optionally test any verified GET path manually from the **Settings** page connectivity probe.
