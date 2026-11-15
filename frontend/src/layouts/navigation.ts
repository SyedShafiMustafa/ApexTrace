import {
  ChartSpline,
  CornerDownRight,
  LayoutDashboard,
  Radio,
  Settings2,
  Table2,
  Timer,
  UserRound,
  type LucideIcon,
} from 'lucide-react';

export interface NavItem {
  to: string;
  label: string;
  shortLabel: string;
  description: string;
  icon: LucideIcon;
  end?: boolean;
}

export const NAV_ITEMS: NavItem[] = [
  {
    to: '/',
    label: 'Overview',
    shortLabel: 'Overview',
    description: 'Session context and performance snapshot',
    icon: LayoutDashboard,
    end: true,
  },
  {
    to: '/compare',
    label: 'Telemetry Comparison',
    shortLabel: 'Telemetry',
    description: 'Distance-aligned channel overlay',
    icon: ChartSpline,
  },
  {
    to: '/corners',
    label: 'Corner Intelligence',
    shortLabel: 'Corners',
    description: 'Corner-by-corner execution metrics',
    icon: CornerDownRight,
  },
  {
    to: '/explorer',
    label: 'Session Explorer',
    shortLabel: 'Sessions',
    description: 'Drivers, laps and data availability',
    icon: Table2,
  },
  {
    to: '/drivers',
    label: 'Driver Profile',
    shortLabel: 'Drivers',
    description: 'Season form and performance shape',
    icon: UserRound,
  },
  {
    to: '/analysis',
    label: 'Lap Analysis',
    shortLabel: 'Laps',
    description: 'Single-lap detail and sector breakdown',
    icon: Timer,
  },
  {
    to: '/highlights',
    label: 'Race Highlights',
    shortLabel: 'Highlights',
    description: 'Live race replay with driver positions',
    icon: Radio,
  },
  {
    to: '/settings',
    label: 'Settings & Data',
    shortLabel: 'Settings',
    description: 'Display preferences and provenance',
    icon: Settings2,
  },
];
