import { Key, Role, Row } from '../core/contracts';
import { flags } from '../core/api';
type Field = {
  key: string;
  title: string;
  type: string;
  choices?: string[];
  optional?: boolean;
  hint?: string;
};
const f = (key: string, title: string, type = 'text', optional = false, hint?: string): Field => ({
  key,
  title,
  type,
  optional,
  hint,
});
const select = (key: string, title: string, choices: string[], optional = false): Field => ({
  ...f(key, title, 'select', optional),
  choices,
});
const ref = (name: string) => f('_id', name);
const role = (optional = false) =>
  select('role', 'Role', ['admin', 'analyst', 'territory_manager', 'sales_rep'], optional);
const coordinates = [f('latitude', 'Latitude', 'number'), f('longitude', 'Longitude', 'number')];
const day = f('as_of_date', 'As of date', 'date', true);
const modelTypes = [
  'ols',
  'gls',
  'glm',
  'random_forest_regression',
  'random_forest_classification',
  'lasso',
  'elastic_net',
];
export function forms(isAdmin: boolean): Partial<Record<Key, [string, ...Field[]]>> {
  return {
    createReport: ['Create report'],
    report: ['Find report', ref('Report ID')],
    download: ['Download CSV'],
    outcomes: ['Priority outcomes'],
    createUser: [
      'Create user',
      f('email', 'Email', 'email'),
      f('password', 'Temporary password', 'password', false, 'At least 12 characters'),
      role(),
    ],
    editUser: ['Edit user', f('email', 'Email', 'email'), role(true)],
    removeUser: ['Delete user'],
    setStatus: ['Account access', select('active', 'Account status', ['Enable', 'Disable'])],
    assignTerritories: [
      'Assign territories',
      f(
        'territory_ids',
        'Manager territory IDs',
        'ids',
        false,
        'Comma-separated IDs. Replaces all current assignments.',
      ),
    ],
    source: [
      'Add source',
      f('name', 'Source name'),
      select('kind', 'Connector', ['mysql', 'rest', 'crm', 'erp']),
    ],
    sync: ['Sync source', ref('Source ID')],
    ingestJob: ['Find job', ref('Job ID')],
    uploadSales: ['Upload sales', f('file', 'CSV or XLSX · under 10 MiB', 'file')],
    uploadDataset: ['Upload dataset', f('file', 'CSV, XLSX or JSON · under 10 MiB', 'file')],
    deleteDataset: ['Delete dataset'],
    preview: ['Preview rows'],
    columns: ['Columns'],
    statistics: ['Statistics'],
    train: [
      'Train model',
      f('dataset_id', 'Dataset ID'),
      select('model_type', 'Algorithm', modelTypes),
      f('name', 'Model name', 'text', true),
      f('features', 'Feature columns', 'list', false, 'Separate column names with commas'),
      f('target', 'Target column'),
      f('date_column', 'Prediction date column'),
      f('feature_timestamp', 'Feature availability column'),
      f('label_timestamp', 'Label availability column', 'text', true),
      f('horizon_days', 'Horizon in days', 'number', true),
    ],
    trainJob: ['Training job', ref('Job ID')],
    activate: ['Activate model'],
    predict: [
      'Predict',
      f('data', 'Feature rows', 'json', false, 'JSON array of objects matching the feature columns'),
    ],
    prediction: ['Find prediction', ref('Run ID')],
    metrics: ['View metrics'],
    assignment: [
      'Assign customer',
      f('sales_rep_id', 'Sales rep ID', 'number'),
      f('territory_id', 'Territory ID', 'number'),
    ],
    activity: [
      'Log activity',
      select('kind', 'Activity', ['contact', 'contacted', 'call', 'email', 'meeting', 'note']),
      f('notes', 'Notes', 'textarea', true),
    ],
    location: [
      'Set visit location',
      ...coordinates,
      f('duration_minutes', 'Visit duration in minutes', 'number'),
    ],
    generate: ['Generate priorities', day],
    updatePriority: [
      'Update priority',
      select('status', 'New status', ['new', 'contacted', 'won', 'lost', 'not_relevant', 'snoozed']),
      f('reason', 'Reason'),
      f('notes', 'Notes', 'textarea', true),
      f('snooze_until', 'Snooze until', 'date', true),
    ],
    review: [
      'Review issue',
      select('status', 'Status', ['open', 'reviewed', 'resolved']),
      f('note', 'Review note', 'textarea', true),
    ],
    target: [
      'Set target',
      select('scope', 'Scope', isAdmin ? ['rep', 'territory'] : ['territory']),
      f('subject_id', 'Rep or territory ID', 'number'),
      f('month', 'Month', 'month'),
      f('amount', 'Amount', 'text'),
    ],
    createPlan: ['Plan visits', ...coordinates, f('work_minutes', 'Available minutes', 'number'), day],
    plan: ['Find visit plan', ref('Plan ID')],
    ask: [
      'Ask a question',
      f('question', 'Question', 'textarea', false, 'Example: Revenue this month'),
      day,
    ],
  };
}
export function setup(path: string, role: Role): { keys: Key[]; tools: Key[]; intro: string } {
  const admin = role === 'admin',
    rep = role === 'sales_rep';
  switch (path) {
    case 'customers':
      return { keys: ['customers'], tools: [], intro: 'Find accounts and review their buying history.' };
    case 'system':
      return {
        keys: ['ready', 'health', 'legacyHealth'],
        tools: [],
        intro: 'Check the API and its database and cache connections.',
      };
    case 'territories':
      return {
        keys: ['territories', 'compare'],
        tools: [],
        intro: 'Compare revenue across your sales areas.',
      };
    case 'opportunities':
      return {
        keys: ['winback'],
        tools: [],
        intro: 'Prioritize outreach by estimated value and score.',
      };
    case 'reports':
      return {
        keys: [],
        tools: ['createReport', 'report', ...(flags.priorities ? ['outcomes' as const] : [])],
        intro: 'Export customer revenue within your current access.',
      };
    case 'admin/users':
      return {
        keys: ['users'],
        tools: ['createUser'],
        intro: 'Manage workspace access and territory assignments.',
      };
    case 'admin/ingestion':
      return {
        keys: [],
        tools: ['uploadSales', 'source', 'sync', 'ingestJob'],
        intro: 'Import sales files or sync a configured source.',
      };
    case 'datasets':
      return {
        keys: ['datasets'],
        tools: ['uploadDataset'],
        intro: 'Inspect training data and column quality.',
      };
    case 'models':
      return {
        keys: ['models'],
        tools: ['train', 'trainJob', 'prediction'],
        intro: 'Compare metrics, activate models and run predictions.',
      };
    case 'priorities':
      return {
        keys: admin ? ['outcomes'] : [rep ? 'mine' : 'team'],
        tools: admin ? ['generate'] : [],
        intro: admin
          ? 'Generate daily recommendations and monitor outcomes.'
          : 'Review who to contact, why and what to offer.',
      };
    case 'alerts':
      return { keys: ['reorder'], tools: [], intro: 'Spot changes in buying patterns.' };
    case 'data-quality':
      return { keys: ['issues'], tools: [], intro: 'Review issues affecting sales recommendations.' };
    case 'forecasts':
      return {
        keys: ['forecasts'],
        tools: admin || role === 'territory_manager' ? ['target'] : [],
        intro: 'Review projections against monthly targets.',
      };
    case 'visit-plans':
      return {
        keys: [],
        tools: rep ? ['createPlan', 'plan'] : ['plan'],
        intro: 'Review planned stops and travel estimates.',
      };
    default:
      return { keys: [], tools: ['ask'], intro: 'Ask about your scoped sales activity.' };
  }
}
export function rowTools(path: string, row: Row, role: Role, uid: number): Key[] {
  switch (path) {
    case 'customers':
      return [
        ...(role === 'admin' ? ['assignment' as const] : []),
        ...(role !== 'analyst' && flags.customers ? ['activity' as const] : []),
        ...(role !== 'analyst' && flags.visits ? ['location' as const] : []),
      ];
    case 'admin/users':
      return row['id'] === uid ? [] : ['editUser', 'setStatus', 'assignTerritories', 'removeUser'];
    case 'datasets':
      return ['preview', 'columns', 'statistics', 'train', 'deleteDataset'];
    case 'models':
      return ['metrics', 'activate', 'predict'];
    case 'data-quality':
      return ['review'];
    case 'alerts':
    case 'priorities':
      return ['sales_rep', 'territory_manager'].includes(role) ? ['updatePriority'] : [];
    case 'reports':
      return ['download'];
    case 'admin/ingestion':
      return ['sync'];
    default:
      return [];
  }
}
