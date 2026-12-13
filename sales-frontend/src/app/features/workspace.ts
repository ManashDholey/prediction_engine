import {
  Component,
  inject,
  computed,
  OnDestroy,
  afterNextRender,
  Injector,
  ElementRef,
  viewChild,
} from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import {
  CdkVirtualScrollViewport,
  CdkFixedSizeVirtualScroll,
  CdkVirtualForOf,
} from '@angular/cdk/scrolling';
import { AuthStore } from '../core/auth';
import { Key, Row } from '../core/contracts';
import { display, asRows, flags, label, isRow } from '../core/api';
import { Icon } from '../shared/icon';
import { SalesChart } from '../shared/chart';
import { Status } from '../shared/status';
import { FilterStore, WorkspaceStore } from './workspace.store';
import { forms, setup, rowTools } from './actions';
import { ActionForm } from './action-form';
import { Page } from '../core/navigation';
const columns: Partial<Record<Key, string[]>> = {
  customers: ['name', 'id', 'territory_id', 'sales_rep_id'],
  territories: ['name', 'id'],
  winback: ['customer_id', 'kind', 'estimated_value', 'score'],
  expansion: ['customer_id', 'kind', 'estimated_value', 'score'],
  users: ['email', 'role_id', 'id'],
  models: ['name', 'model_type', 'active', 'model_id'],
  datasets: ['filename', 'rows', 'columns', 'created_at'],
  issues: ['type', 'count', 'status'],
  forecasts: ['subject_id', 'scope', 'target', 'forecast', 'gap_to_target'],
};
const priority = ['customer_name', 'priority_score', 'value_at_risk', 'expansion_value', 'status'];
@Component({
  imports: [
    Status,
    Icon,
    SalesChart,
    ActionForm,
    ReactiveFormsModule,
    CdkVirtualScrollViewport,
    CdkFixedSizeVirtualScroll,
    CdkVirtualForOf,
  ],
  providers: [FilterStore],
  templateUrl: './workspace.html',
})
export default class Workspace implements OnDestroy {
  s = inject(WorkspaceStore);
  auth = inject(AuthStore);
  filter = inject(FilterStore);
  page = inject(ActivatedRoute).snapshot.data as Page;
  path = this.page.path;
  config = setup(this.path, this.auth.role()!);
  spec = forms(this.auth.isAdmin());
  label = label;
  display = display;
  rows = asRows;
  entries = Object.entries;
  flags = flags;
  search = new FormControl('', { nonNullable: true });
  month = new FormControl('', { nonNullable: true });
  statuses = ['open', 'in_progress', 'won', 'lost'];
  tabs: Key[] =
    this.path === 'opportunities'
      ? ['winback', 'expansion']
      : this.path === 'alerts'
        ? ['reorder', 'decline']
        : [];
  table = computed(() => (this.s.source() ? this.s.rows() : this.s.created()));
  cols = computed(
    () =>
      columns[this.s.source()!] ??
      (this.s.source() === 'outcomes'
        ? []
        : !this.s.source()
          ? this.path === 'reports'
            ? ['id', 'status']
            : ['id', 'name', 'kind']
          : priority),
  );
  actions = computed(() =>
    this.s.selected() && this.auth.user()
      ? rowTools(this.path, this.s.selected()!, this.auth.user()!.role, this.auth.user()!.id)
      : [],
  );
  sections = computed(() =>
    Object.entries(this.s.detail()).map(([key, value]) => ({
      key,
      value: key === 'preview' && isRow(value) ? value['records'] : value,
    })),
  );
  private injector = inject(Injector);
  focusItem = viewChild<ElementRef<HTMLHeadingElement>>('focusItem');
  constructor() {
    this.s.start();
    this.s.load(this.config.keys);
  }
  ngOnDestroy() {
    this.s.reset();
  }
  changeTerm() {
    this.filter.change(this.search.value);
    this.s.search(this.search.value);
  }
  choose(row: Row) {
    const map: Record<string, Key[]> = {
      customers: [
        'customer',
        'insights',
        'purchases',
        'actions',
        ...(flags.customers ? (['brief', 'offers'] as Key[]) : []),
      ],
      territories: ['territory', 'performance'],
      priorities: ['priority'],
      alerts: ['priority'],
      'admin/users': ['user'],
      reports: ['report'],
      datasets: ['columns', 'statistics'],
      models: ['metrics'],
    };
    this.s.open(row, map[this.path]);
    afterNextRender(
      () => {
        this.focusItem()?.nativeElement.focus();
        window.scrollTo(0, 0);
      },
      { injector: this.injector },
    );
  }
  run(key: Key) {
    if (['columns', 'statistics', 'metrics', 'preview', 'download', 'outcomes'].includes(key)) {
      this.s.submit({ key, options: { id: String(this.s.selectedId()) } });
    } else this.s.show(key);
  }
  preview(delta: number) {
    const v = this.s.detail().preview as Row;
    this.s.submit({
      key: 'preview',
      options: {
        id: String(this.s.selectedId()),
        query: { offset: Number(v['offset']) + delta * Number(v['limit']) },
      },
    });
  }
  canMove(delta: number) {
    const v = this.s.detail().preview as Row;
    return delta < 0
      ? Number(v['offset']) > 0
      : Number(v['offset']) + Number(v['limit']) < Number(v['total']);
  }
  fields(r: Row) {
    return Object.entries(r).filter(
      ([k]) => !['artifact', 'artifact_sha256', 'error', 'password_hash', 'traceback'].includes(k),
    );
  }
  change(r: Row, ev: Event) {
    const select = ev.target as HTMLSelectElement;
    const status = select.value;
    select.value = String(r['status'] ?? '');
    this.s.submit({
      key: 'change',
      options: { id: String(r['id']), body: { status } },
      title: 'Opportunity updated',
    });
  }
  caption(r: Row) {
    return String(
      r['name'] ??
        r['email'] ??
        r['customer_name'] ??
        r['filename'] ??
        r['type'] ??
        'Record ' + (r['id'] ?? r['subject_id']),
    );
  }
}
