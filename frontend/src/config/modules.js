/**
 * Central registry of platform routes and FastAPI module integration metadata.
 *
 * IMPORTANT:
 * - No backend endpoint URLs are invented here.
 * - `apiStatus` reflects actual verified integration state:
 *     'pending-config'  => FastAPI endpoint path not yet verified/configured
 *     'local-only'      => Client-side interface (preferences/workspace shell)
 */

export const MODULE_CATEGORIES = {
  CORE: 'Core Operations',
  POLLUTION: 'Pollution & Hazards',
  ECOSYSTEMS: 'Coral & Biodiversity',
  MARITIME: 'Maritime & Security',
  ATMOSPHERE: 'Atmosphere & Climate',
  INTELLIGENCE: 'Environmental Intelligence',
  RECORDS: 'Records & System',
};

export const PLATFORM_MODULES = [
  {
    id: 'dashboard',
    route: '/',
    name: 'Dashboard',
    shortName: 'Dashboard',
    category: MODULE_CATEGORIES.CORE,
    description:
      'Unified operational overview of marine environment monitoring modules, map readiness, and platform integration status.',
    serviceKey: 'dashboardService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/health',
    endpointNote:
      'Wired to GET /api/health (live model/router readiness) and GET /api/v1/vessels/snapshot (saved historical activity).',
    inputType: 'telemetry',
  },
  {
    id: 'marine-map',
    route: '/marine-map',
    name: 'Marine Intelligence Map',
    shortName: 'Marine Map',
    category: MODULE_CATEGORIES.CORE,
    description:
      'Interactive geospatial canvas with ocean basin focus, coordinate graticule, and real GeoJSON/snapshot overlay controls.',
    serviceKey: 'marineMapService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/vessels/snapshot',
    endpointNote:
      'Plots verified historical vessel snapshot points and illegal-fishing screening coordinates when synced from FastAPI.',
    inputType: 'geospatial',
  },
  {
    id: 'debris-detection',
    route: '/debris-detection',
    name: 'Marine Debris Detection',
    shortName: 'Marine Debris',
    category: MODULE_CATEGORIES.POLLUTION,
    description:
      'Floating plastic and marine debris screening workspace prepared for satellite imagery or aerial frame inference.',
    serviceKey: 'debrisService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/marine-debris/detect',
    endpointNote:
      'POST /api/marine-debris/detect (YOLOv8x FathomNet; supports optional ?include_annotated=true and ?conf=). Summary/list/detail DB endpoints remain pending.',
    inputType: 'imagery',
  },
  {
    id: 'oil-spill',
    route: '/oil-spill',
    name: 'Oil Spill Detection',
    shortName: 'Oil Spill',
    category: MODULE_CATEGORIES.POLLUTION,
    description:
      'SAR and optical surface slick monitoring interface awaiting backend segmentation and spill extent estimation APIs.',
    serviceKey: 'oilSpillService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/oil-spill/detect',
    endpointNote:
      'POST /api/oil-spill/detect (U-Net++ EfficientNet-B0; supports optional ?include_mask=true and ?save_geotiff=true). Predictions are not confirmed oil spills.',
    inputType: 'imagery',
  },
  {
    id: 'hab-detection',
    route: '/hab-detection',
    name: 'Harmful Algal Bloom Detection',
    shortName: 'HAB Detection',
    category: MODULE_CATEGORIES.POLLUTION,
    description:
      'Chlorophyll anomaly and harmful algal bloom monitoring workspace ready to connect to ocean-color inference APIs.',
    serviceKey: 'habService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/hab/detect',
    endpointNote:
      'POST /api/hab/detect (AMFITRITE ResNet18, 10-band 256×256 Sentinel-2 GeoTIFF; returns probabilities and geospatial bounds when present).',
    inputType: 'imagery',
  },
  {
    id: 'coral-reef',
    route: '/coral-reef',
    name: 'Coral Reef Monitoring',
    shortName: 'Coral Reef',
    category: MODULE_CATEGORIES.ECOSYSTEMS,
    description:
      'Reef habitat classification and benthic coverage monitoring panel prepared for underwater and remote-sensing surveys.',
    serviceKey: 'coralReefService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/coral-reef/segment',
    endpointNote:
      'POST /api/coral-reef/segment (SegFormer MiT-B5 CoralscapesV2; supports optional ?include_mask=true for colorized mask preview).',
    inputType: 'imagery',
  },
  {
    id: 'coral-bleaching',
    route: '/coral-bleaching',
    name: 'Coral Bleaching Monitoring',
    shortName: 'Coral Bleaching',
    category: MODULE_CATEGORIES.ECOSYSTEMS,
    description:
      'Thermal stress and bleaching severity tracking interface prepared for sea-surface temperature and imagery classification APIs.',
    serviceKey: 'coralBleachingService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/coral-bleaching/detect',
    endpointNote:
      'Wired to POST /api/v1/coral-bleaching/detect (BioCLIP 2.5 ViT-H/14 + ReefNet LoRA, 386/386 tensors). Binary healthy vs bleached only.',
    inputType: 'imagery',
  },
  {
    id: 'coral-health',
    route: '/coral-health',
    name: 'Coral Health / Condition',
    shortName: 'Coral Health',
    category: MODULE_CATEGORIES.ECOSYSTEMS,
    description:
      'Reserved module for multi-class coral disease and pathology classification (distinct from segmentation and binary bleaching).',
    serviceKey: 'coralHealthService',
    apiStatus: 'pending-config',
    statusEndpoint: '/api/v1/coral-health/health',
    endpointNote:
      'GET /api/v1/coral-health/health is active. The multi-class disease inference endpoint is unavailable because no independent verified checkpoint is bundled.',
    inputType: 'imagery',
  },
  {
    id: 'marine-animals',
    route: '/marine-animals',
    name: 'Marine Animal Detection',
    shortName: 'Marine Animals',
    category: MODULE_CATEGORIES.ECOSYSTEMS,
    description:
      'Wildlife sighting classification and underwater/aerial detection workspace prepared for species recognition APIs.',
    serviceKey: 'marineAnimalsService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/marine-animals/detect',
    endpointNote:
      'Wired to POST /api/v1/marine-animals/detect (FathomNet 2025 MBARI Benthic Supercategory Detector YOLO11x, 29 classes, CC-BY-4.0).',
    inputType: 'imagery',
  },
  {
    id: 'vessels',
    route: '/vessels',
    name: 'Vessel Monitoring',
    shortName: 'Vessels',
    category: MODULE_CATEGORIES.MARITIME,
    description:
      'Maritime vessel tracking and SAR/AIS correlation table ready for live backend feeds without simulated coordinates.',
    serviceKey: 'vesselsService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/vessels/fishing-activity',
    endpointNote:
      'Wired to GFW historical fishing-activity API (/api/v1/vessels/fishing-activity) and saved snapshot (/api/v1/vessels/snapshot). Not live AIS.',
    inputType: 'tabular',
  },
  {
    id: 'illegal-fishing',
    route: '/illegal-fishing',
    name: 'Illegal Fishing Risk Screening',
    shortName: 'Illegal Fishing',
    category: MODULE_CATEGORIES.MARITIME,
    description:
      'IUU risk screening console for zone compliance review, dark-vessel flags, and track anomaly review once connected.',
    serviceKey: 'illegalFishingService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/illegal-fishing/analyze',
    endpointNote:
      'Wired to /api/v1/illegal-fishing/analyze, /save, /history (MongoDB), /assessments-snapshot, and /mpa-reference. Indicators do not prove illegal fishing.',
    inputType: 'tabular',
  },
  {
    id: 'weather',
    route: '/weather',
    name: 'Cyclone and Weather Monitoring',
    shortName: 'Weather & Cyclones',
    category: MODULE_CATEGORIES.ATMOSPHERE,
    description:
      'Marine meteorology, sea-state, and cyclone track monitoring interface awaiting backend weather telemetry integration.',
    serviceKey: 'weatherService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/weather/forecast',
    endpointNote:
      'Wired to IMD cityforecast wrapper (/api/v1/weather/forecast) and offline risk evaluator (/api/v1/weather/assess-risk). Live IMD access requires IP authorization & credentials.',
    inputType: 'telemetry',
  },
  {
    id: 'environmental-intelligence',
    route: '/environmental-intelligence',
    name: 'Environmental Intelligence',
    shortName: 'Environmental Intel',
    category: MODULE_CATEGORIES.INTELLIGENCE,
    description:
      'Review backend model readiness, persist evidence-backed incidents in MongoDB Atlas, and generate cautious Gemini draft reports.',
    serviceKey: 'intelligenceService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/incidents',
    endpointNote:
      'Wired to GET /api/v1/intelligence/health, /modules, /incidents, and POST /api/v1/incidents/{id}/generate-report.',
    inputType: 'tabular',
  },
  {
    id: 'ai-report-center',
    route: '/ai-report-center',
    name: 'AI Report Center',
    shortName: 'AI Report Center',
    category: MODULE_CATEGORIES.INTELLIGENCE,
    description:
      'Inspect 14-section structured reports, edit and version drafts, download PDFs, and record protected human approvals.',
    serviceKey: 'intelligenceService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/reports',
    endpointNote:
      'Wired to GET/PUT /api/v1/reports/{id}, /versions, /pdf, and POST /api/v1/reports/{id}/approve.',
    inputType: 'tabular',
  },
  {
    id: 'government-submissions',
    route: '/government-submissions',
    name: 'Government Submissions',
    shortName: 'Gov Submissions',
    category: MODULE_CATEGORIES.INTELLIGENCE,
    description:
      'Assisted manual submission workflow for Indian official portals (CPGRAMS, CPCB PWM). No undocumented API automation.',
    serviceKey: 'intelligenceService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/authorities',
    endpointNote:
      'Wired to GET /api/v1/authorities, POST /api/v1/government-cases, and POST /api/v1/reports/{id}/submit-manual.',
    inputType: 'tabular',
  },
  {
    id: 'case-tracking',
    route: '/case-tracking',
    name: 'Case Tracking',
    shortName: 'Case Tracking',
    category: MODULE_CATEGORIES.INTELLIGENCE,
    description:
      'Persistent MongoDB Atlas case lifecycle with status transitions, department communications, resolution verification, and audit history.',
    serviceKey: 'intelligenceService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/government-cases',
    endpointNote:
      'Wired to GET /api/v1/government-cases, /{id}/history, and POST /{id}/status.',
    inputType: 'tabular',
  },
  {
    id: 'history',
    route: '/history',
    name: 'Detection and Assessment History',
    shortName: 'History',
    category: MODULE_CATEGORIES.RECORDS,
    description:
      'Cross-module audit ledger for MongoDB-backed detections, model runs, and assessment exports once connected.',
    serviceKey: 'historyService',
    apiStatus: 'connected',
    analyzeEndpoint: '/api/v1/illegal-fishing/history',
    endpointNote:
      'Wired to MongoDB-backed GET /api/v1/illegal-fishing/history (requires MONGODB_URI on backend).',
    inputType: 'tabular',
  },
  {
    id: 'settings',
    route: '/settings',
    name: 'Settings',
    shortName: 'Settings',
    category: MODULE_CATEGORIES.RECORDS,
    description:
      'Inspect VITE_API_BASE_URL runtime configuration, customize local map preferences, and manage client-side display options.',
    serviceKey: null,
    apiStatus: 'local-only',
    endpointNote: 'Client-side configuration stored in browser localStorage.',
    inputType: 'config',
  },
];

export const MAP_BASIN_PRESETS = [
  { id: 'indian-ocean', label: 'Indian Ocean', center: [-5, 78], zoom: 4 },
  { id: 'arabian-sea', label: 'Arabian Sea', center: [14, 65], zoom: 5 },
  { id: 'bay-of-bengal', label: 'Bay of Bengal', center: [14, 88], zoom: 5 },
  { id: 'global', label: 'Global Ocean', center: [10, 20], zoom: 2 },
  { id: 'pacific', label: 'Pacific Basin', center: [5, -155], zoom: 3 },
  { id: 'atlantic', label: 'Atlantic Basin', center: [18, -40], zoom: 3 },
];

export const MAP_BASEMAPS = [
  {
    id: 'carto-dark',
    label: 'Dark Matter (Ocean Dark)',
    url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
    attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
    subdomains: 'abcd',
  },
  {
    id: 'osm-standard',
    label: 'OpenStreetMap Standard',
    url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
    subdomains: 'abc',
  },
];

export function getModuleById(id) {
  return PLATFORM_MODULES.find((mod) => mod.id === id) || null;
}
