import { Component, inject, OnDestroy } from '@angular/core';
import { RouterLink } from '@angular/router';
import { WorkspaceStore } from './workspace.store';
import { Icon } from '../shared/icon';
import { Status } from '../shared/status';
import { SalesChart } from '../shared/chart';
import { asRows, display } from '../core/api';
@Component({
  imports: [Icon, Status, SalesChart, RouterLink],
  template: ` <main>
    <header class="heading">
      <div>
        <p class="eyebrow">Overview</p>
        <h1>Dashboard</h1>
      </div>
      <button (click)="s.reload()" [disabled]="s.busy()"><ui-icon name="RefreshCw" />Refresh</button>
    </header>
    <request-state />
    @if (s.summary(); as totals) {
      <div class="metrics">
        @for (k of kpis; track k.key) {
          <section class="card">
            <div class="row"><ui-icon [name]="k.icon" />{{ k.name }}</div>
            <strong>{{ display(totals[k.key], k.key) }}</strong>
          </section>
        }
      </div>
      <section class="card">
        <header>
          <h2>Revenue trend</h2>
          <span class="tag">Monthly</span>
        </header>
        <sales-chart [rows]="rows(s.values().trend)" />
      </section>
      <div class="pair">
        @for (list of lists; track list.key) {
          <section class="card">
            <header>
              <h2>{{ list.name }}</h2>
              <span>Revenue</span>
            </header>
            @for (r of rows(s.values()[list.key]).slice(0, 5); track $index) {
              <div class="rank">
                <b>{{ $index + 1 }}</b><span>{{ r['name'] }}</span
                ><strong>{{ display(r['revenue'], 'revenue') }}</strong>
              </div>
            } @empty {
              <p class="empty">No sales recorded.</p>
            }
            @if (list.key === 'topCustomers') {
              <a routerLink="/customers">Explore customers →</a>
            }
          </section>
        }
      </div>
    }
  </main>`,
})
export default class Dashboard implements OnDestroy {
  s = inject(WorkspaceStore);
  display = display;
  rows = asRows;
  kpis = [
    { key: 'revenue', name: 'Total revenue', icon: 'CircleDollarSign' },
    { key: 'orders', name: 'Orders', icon: 'ShoppingBag' },
    { key: 'customers', name: 'Customers', icon: 'Users' },
  ] as const;
  lists = [
    { key: 'topCustomers', name: 'Top customers' },
    { key: 'topProducts', name: 'Top products' },
  ] as const;
  constructor() {
    this.s.start();
    this.s.load(['summary', 'trend', 'topCustomers', 'topProducts']);
  }
  ngOnDestroy() {
    this.s.reset();
  }
}
