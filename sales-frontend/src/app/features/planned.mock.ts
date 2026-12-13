import { Results } from '../core/contracts';
import { of } from 'rxjs';
// Explicit test provider only. Never fall back to fixtures after an API failure.
const priority = {
  id: 10,
  customer_id: 1,
  customer_name: 'Example',
  status: 'new',
  priority_score: '89',
  reasons: ['Reorder due'],
  currency: 'USD',
  value_at_risk: '200',
  types: ['reorder_due'],
};
const plan = { id: 5, stops: [], rep_id: 1, as_of_date: '2026-09-01' };
const examples = {
  mine: [priority],
  team: [priority],
  priority: { ...priority, order_history: [] },
  updatePriority: { ...priority, status: 'contacted' },
  outcomes: { priorities: 1, contacted: 0, won: 0, influenced_revenue: '0', currency: 'USD' },
  reorder: [priority],
  decline: [],
  offers: [{ category: 'Accessories', estimated_value: '30' }],
  brief: {
    profile: { id: 1, name: 'Example', territory_id: 4, sales_rep_id: 1 },
    trend: [],
    currency: 'USD',
  },
  activity: { id: 1, kind: 'note', notes: 'Call back', created_at: '2026-09-01T00:00:00Z' },
  issues: [{ id: 1, count: 2, type: 'invalid_order_lines', status: 'open' }],
  review: { id: 1, status: 'reviewed' },
  target: { scope: 'rep', subject_id: 1, month: '2026-09', amount: '1000', currency: 'USD' },
  forecasts: [{ scope: 'rep', subject_id: 1, target: '1000', forecast: '950', gap_to_target: '-50' }],
  createPlan: plan,
  plan,
  ask: { answered: true, value: '90' },
} satisfies Partial<Results>;
export class PlannedMockApi {
  call<K extends keyof typeof examples>(key: K) {
    return of({ data: examples[key], meta: {} });
  }
}
