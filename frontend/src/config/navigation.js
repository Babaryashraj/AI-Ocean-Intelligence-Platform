import {
  Activity,
  Anchor,
  Bot,
  CloudLightning,
  Database,
  Droplets,
  Fish,
  FileText,
  Flower2,
  History,
  LayoutDashboard,
  Map,
  Settings,
  Send,
  ShieldAlert,
  ShieldQuestion,
  ThermometerSun,
  Trash2,
  ScanSearch,
  Users,
  Building2,
  LogIn,
} from 'lucide-react';
import { MODULE_CATEGORIES } from './modules.js';

export const NAVIGATION_GROUPS = [
  {
    label: MODULE_CATEGORIES.CORE,
    items: [
      { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
      { to: '/marine-map', label: 'Marine Map', icon: Map },
    ],
  },
  {
    label: MODULE_CATEGORIES.POLLUTION,
    items: [
      { to: '/debris-detection', label: 'Marine Debris', icon: Trash2 },
      { to: '/oil-spill', label: 'Oil Spill', icon: Droplets },
      { to: '/hab-detection', label: 'HAB Detection', icon: Activity },
    ],
  },
  {
    label: MODULE_CATEGORIES.ECOSYSTEMS,
    items: [
      { to: '/coral-reef', label: 'Coral Reef', icon: Flower2 },
      { to: '/coral-bleaching', label: 'Coral Bleaching', icon: ThermometerSun },
      { to: '/coral-health', label: 'Coral Health', icon: ShieldQuestion },
      { to: '/marine-animals', label: 'Marine Animals', icon: Fish },
    ],
  },
  {
    label: MODULE_CATEGORIES.MARITIME,
    items: [
      { to: '/vessels', label: 'Vessel Monitoring', icon: Anchor },
      { to: '/illegal-fishing', label: 'Illegal Fishing Risk', icon: ShieldAlert },
    ],
  },
  {
    label: MODULE_CATEGORIES.ATMOSPHERE,
    items: [{ to: '/weather', label: 'Cyclone & Weather', icon: CloudLightning }],
  },
  {
    label: 'Environmental Intelligence',
    items: [
      { to: '/environmental-intelligence', label: 'Environmental Intelligence', icon: ScanSearch },
      { to: '/ai-report-center', label: 'AI Report Center', icon: FileText },
      { to: '/marine-guide', label: 'MarineGuide AI', icon: Bot },
      { to: '/data-ingestion', label: 'Data Ingestion', icon: Database },
      { to: '/government-submissions', label: 'Government Submissions', icon: Send },
      { to: '/case-tracking', label: 'Case Tracking', icon: History },
    ],
  },
  {
    label: 'Accounts & Portals',
    items: [
      { to: '/login', label: 'Sign in', icon: LogIn, auth: 'guest' },
      { to: '/register/public', label: 'Public registration', icon: Users, auth: 'guest' },
      { to: '/register/researcher', label: 'Researcher registration', icon: ScanSearch, auth: 'guest' },
      { to: '/government/apply', label: 'Government organization', icon: Building2, auth: 'any' },
      { to: '/government/activate', label: 'Officer activation', icon: Building2, auth: 'guest' },
      { to: '/portal', label: 'My portal', icon: Users, auth: 'authenticated' },
      {
        to: '/government',
        label: 'Government portal',
        icon: Building2,
        roles: ['government_admin', 'government_officer', 'field_officer', 'resolution_verifier', 'platform_admin'],
      },
      { to: '/admin/organizations', label: 'Organization review', icon: Building2, roles: ['platform_admin'] },
    ],
  },
  {
    label: MODULE_CATEGORIES.RECORDS,
    items: [
      { to: '/history', label: 'Detection History', icon: History },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];
