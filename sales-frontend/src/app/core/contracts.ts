export type Row = Record<string, unknown>;
export type Role = 'admin' | 'analyst' | 'sales_rep' | 'territory_manager';
export type User = { id: number; email: string; role: Role };
export type Tokens = { access_token: string; refresh_token: string };
export type Money = string | number;
type Id = { id: number };
type Name = Id & { name: string };
type Customer = Name & { territory_id: number; sales_rep_id: number };
type Rank = Name & { revenue: Money };
type Priority = Id & {
  customer_id: number;
  customer_name: string;
  status: string;
  priority_score: Money;
  reasons: string[];
  currency: string;
  value_at_risk: Money;
  types: string[];
};
type Opportunity = Id & {
  customer_id: number;
  kind: string;
  estimated_value: Money;
  score: number;
  reasons: string[];
  status?: string;
};
type Dataset = { dataset_id: string; filename: string; rows: number; columns: number };
type Model = {
  model_id: string;
  name: string;
  model_type: string;
  metrics: Row;
  features: string[];
  active?: boolean;
};
type Run = { model_id: string; run_id: string; predictions: number[] };
type Job = { id: number | string; status: string; result?: Row };
type Member = Id & { email: string; role_id: number };
type Plan = Id & { stops: Row[]; rep_id: number; as_of_date: string };
type Report = Id & { status: string };
export interface Results {
  assignment: { customer_id: number; territory_id: number; sales_rep_id: number };
  generate: { counts: Row; status: string };
  decline: Priority[];
  reorder: Priority[];
  ask: { answered: boolean; message?: string; value?: Money };
  login: Tokens;
  logout: null;
  me: User;
  refresh: Tokens;
  customers: Customer[];
  activity: Id & { kind: string; notes: string | null; created_at: string };
  brief: { profile: Customer; trend: Row[]; currency: string };
  offers: { category: string; estimated_value: Money }[];
  location: { customer_id: number; latitude: number; longitude: number; duration_minutes: number };
  customer: Customer;
  insights: { revenue: Money; frequency: number; last_purchase: string | null };
  purchases: Row[];
  actions: Opportunity[];
  trend: { month: string; revenue: Money }[];
  summary: { customers: number; orders: number; revenue: Money };
  topCustomers: Rank[];
  topProducts: Rank[];
  issues: (Report & { type: string; count: number })[];
  review: Report;
  source: Id;
  datasets: Dataset[];
  deleteDataset: null;
  columns: { name: string; dtype: string; missing: number; unique: number }[];
  preview: { total: number; records: Row[]; limit: number; offset: number };
  statistics: { rows: number; columns: number; duplicate_rows: number; missing_values: Row };
  uploadDataset: Dataset;
  forecasts: {
    scope: string;
    subject_id: number;
    target: Money;
    forecast: Money | null;
    gap_to_target: Money | null;
  }[];
  health: { healthy: boolean };
  sync: { job_id: number };
  ingestJob: Job;
  uploadSales: { job_id: number };
  models: Model[];
  activate: Model;
  metrics: Model;
  trainJob: Job;
  train: { job_id: string; status: string } | Model;
  mine: Priority[];
  change: Report;
  expansion: Opportunity[];
  winback: Opportunity[];
  predict: Run;
  prediction: Run;
  priority: Priority & { order_history: Row[] };
  updatePriority: Priority;
  ready: { ready: boolean };
  createReport: Report;
  report: Report;
  download: Blob;
  outcomes: {
    priorities: number;
    contacted: number;
    won: number;
    influenced_revenue: Money;
    currency: string;
  };
  target: { scope: string; subject_id: number; month: string; amount: Money; currency: string };
  team: Priority[];
  territories: Name[];
  territory: Name;
  performance: Row[];
  compare: { territory_id: number; revenue: Money; customers: number; reps: number }[];
  users: Member[];
  createUser: Id;
  user: Member;
  editUser: Member;
  removeUser: null;
  setStatus: Id & { active: boolean };
  assignTerritories: { user_id: number; territory_ids: number[] };
  createPlan: Plan;
  plan: Plan;
  legacyHealth: { service: string; status: string };
}
export type Key = keyof Results;
export type Meta = {
  currency?: string;
  offset?: number;
  limit?: number;
  data_warnings?: unknown[];
  month?: string;
  as_of_date?: string;
};
export type Envelope<K extends Key = Key> = { data: Results[K]; meta: Meta };
export interface Failure {
  code: number;
  message: string;
}
export const routes = {
  assignment: ['PUT', '/api/v1/admin/customers/:id/assignment'],
  generate: ['POST', '/api/v1/admin/priorities/generate'],
  decline: ['GET', '/api/v1/alerts/declining-spend'],
  reorder: ['GET', '/api/v1/alerts/reorder-due'],
  ask: ['POST', '/api/v1/assistant/ask'],
  login: ['POST', '/api/v1/auth/login'],
  logout: ['POST', '/api/v1/auth/logout'],
  me: ['GET', '/api/v1/auth/me'],
  refresh: ['POST', '/api/v1/auth/refresh'],
  customers: ['GET', '/api/v1/customers'],
  activity: ['POST', '/api/v1/customers/:id/activities'],
  brief: ['GET', '/api/v1/customers/:id/brief'],
  offers: ['GET', '/api/v1/customers/:id/cross-sell'],
  location: ['PATCH', '/api/v1/customers/:id/visit-location'],
  customer: ['GET', '/api/v1/customers/:id'],
  insights: ['GET', '/api/v1/customers/:id/insights'],
  purchases: ['GET', '/api/v1/customers/:id/purchase-history'],
  actions: ['GET', '/api/v1/customers/:id/recommended-actions'],
  trend: ['GET', '/api/v1/dashboard/revenue-trend'],
  summary: ['GET', '/api/v1/dashboard/summary'],
  topCustomers: ['GET', '/api/v1/dashboard/top-customers'],
  topProducts: ['GET', '/api/v1/dashboard/top-products'],
  issues: ['GET', '/api/v1/data-quality/issues'],
  review: ['PATCH', '/api/v1/data-quality/issues/:id'],
  source: ['POST', '/api/v1/data-sources'],
  datasets: ['GET', '/api/v1/datasets'],
  deleteDataset: ['DELETE', '/api/v1/datasets/:id'],
  columns: ['GET', '/api/v1/datasets/:id/columns'],
  preview: ['GET', '/api/v1/datasets/:id/preview'],
  statistics: ['GET', '/api/v1/datasets/:id/statistics'],
  uploadDataset: ['POST', '/api/v1/datasets/upload'],
  forecasts: ['GET', '/api/v1/forecasts'],
  health: ['GET', '/api/v1/health'],
  sync: ['POST', '/api/v1/ingestion/:id/sync'],
  ingestJob: ['GET', '/api/v1/ingestion/jobs/:id'],
  uploadSales: ['POST', '/api/v1/ingestion/upload'],
  models: ['GET', '/api/v1/models'],
  activate: ['POST', '/api/v1/models/:id/activate'],
  metrics: ['GET', '/api/v1/models/:id/metrics'],
  trainJob: ['GET', '/api/v1/models/jobs/:id'],
  train: ['POST', '/api/v1/models/train'],
  mine: ['GET', '/api/v1/my/priorities'],
  change: ['PATCH', '/api/v1/opportunities/:id'],
  expansion: ['GET', '/api/v1/opportunities/expansion'],
  winback: ['GET', '/api/v1/opportunities/win-back'],
  predict: ['POST', '/api/v1/predictions'],
  prediction: ['GET', '/api/v1/predictions/:id'],
  priority: ['GET', '/api/v1/priorities/:id'],
  updatePriority: ['PATCH', '/api/v1/priorities/:id'],
  ready: ['GET', '/api/v1/ready'],
  createReport: ['POST', '/api/v1/reports'],
  report: ['GET', '/api/v1/reports/:id'],
  download: ['GET', '/api/v1/reports/:id/download'],
  outcomes: ['GET', '/api/v1/reports/priority-outcomes'],
  target: ['POST', '/api/v1/targets'],
  team: ['GET', '/api/v1/team/priorities'],
  territories: ['GET', '/api/v1/territories'],
  territory: ['GET', '/api/v1/territories/:id'],
  performance: ['GET', '/api/v1/territories/:id/performance'],
  compare: ['GET', '/api/v1/territories/compare'],
  users: ['GET', '/api/v1/users'],
  createUser: ['POST', '/api/v1/users'],
  user: ['GET', '/api/v1/users/:id'],
  editUser: ['PATCH', '/api/v1/users/:id'],
  removeUser: ['DELETE', '/api/v1/users/:id'],
  setStatus: ['PATCH', '/api/v1/users/:id/status'],
  assignTerritories: ['PUT', '/api/v1/users/:id/territories'],
  createPlan: ['POST', '/api/v1/visit-plans'],
  plan: ['GET', '/api/v1/visit-plans/:id'],
  legacyHealth: ['GET', '/health'],
} as const satisfies Record<Key, readonly [string, string]>;
