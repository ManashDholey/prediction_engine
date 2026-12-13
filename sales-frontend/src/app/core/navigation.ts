import { Role } from './contracts';
import { flags } from './api';
import { IconName } from '../shared/icon';
export type Page = {
  path: string;
  title: string;
  icon: IconName;
  roles?: Role[];
  flag?: keyof typeof flags;
  section: string;
};
const admin: Role[] = ['admin'],
  analysts: Role[] = ['admin', 'analyst'];
export const pages: Page[] = [
  { path: 'dashboard', title: 'Dashboard', icon: 'LayoutDashboard', section: 'Workspace' },
  {
    path: 'priorities',
    title: 'Today’s priorities',
    icon: 'ClipboardCheck',
    flag: 'priorities',
    roles: ['sales_rep', 'territory_manager', 'admin'],
    section: 'Workspace',
  },
  { path: 'customers', title: 'Customers', icon: 'Users', section: 'Workspace' },
  { path: 'territories', title: 'Territories', icon: 'Map', section: 'Workspace' },
  { path: 'opportunities', title: 'Opportunities', icon: 'Target', section: 'Workspace' },
  { path: 'alerts', title: 'Alerts', icon: 'Bell', flag: 'alerts', section: 'Workspace' },
  { path: 'visit-plans', title: 'Visit plans', icon: 'Route', flag: 'visits', section: 'Workspace' },
  { path: 'reports', title: 'Reports', icon: 'FileText', section: 'Insights' },
  {
    path: 'forecasts',
    title: 'Forecasts',
    icon: 'CalendarRange',
    flag: 'forecasts',
    section: 'Insights',
  },
  {
    path: 'assistant',
    title: 'Assistant',
    icon: 'MessagesSquare',
    flag: 'assistant',
    section: 'Insights',
  },
  { path: 'models', title: 'Models', icon: 'ChartNoAxesCombined', roles: analysts, section: 'Insights' },
  { path: 'datasets', title: 'Datasets', icon: 'Database', roles: analysts, section: 'Insights' },
  {
    path: 'data-quality',
    title: 'Data quality',
    icon: 'ShieldCheck',
    flag: 'quality',
    roles: analysts,
    section: 'Management',
  },
  { path: 'admin/users', title: 'Users', icon: 'UserCog', roles: admin, section: 'Management' },
  { path: 'system', title: 'Service status', icon: 'Activity', section: 'Management' },
  {
    path: 'admin/ingestion',
    title: 'Ingestion',
    icon: 'CloudUpload',
    roles: admin,
    section: 'Management',
  },
];
export const enabled = pages.filter((p) => !p.flag || flags[p.flag]);
export const visible = (role: Role) => enabled.filter((p) => !p.roles || p.roles.includes(role));
