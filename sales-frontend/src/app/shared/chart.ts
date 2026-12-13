import { Component, ElementRef, input, viewChild, effect, inject } from '@angular/core';
import {
  Chart,
  LineController,
  LineElement,
  PointElement,
  BarController,
  BarElement,
  LinearScale,
  CategoryScale,
  Filler,
  Tooltip,
} from 'chart.js';
import { Row } from '../core/contracts';
import { display } from '../core/api';
import { ThemeStore } from './state';
Chart.register(
  LineController,
  LineElement,
  PointElement,
  BarController,
  BarElement,
  LinearScale,
  CategoryScale,
  Filler,
  Tooltip,
);
@Component({
  selector: 'sales-chart',
  template: `@if (rows().length) {
      <div class="graph"><canvas #cnv aria-hidden="true"></canvas></div>
      <details>
        <summary>View chart data</summary>
        @for (row of rows(); track $index) {
          <p>{{ row['month'] ?? row['territory_id'] }} · {{ display(row['revenue'], 'revenue') }}</p>
        }
      </details>
    } @else {
      <p class="empty">No revenue recorded yet.</p>
    }`,
})
export class SalesChart {
  rows = input.required<Row[]>();
  bars = input(false);
  canvas = viewChild<ElementRef<HTMLCanvasElement>>('cnv');
  display = display;
  theme = inject(ThemeStore);
  constructor() {
    effect((clean) => {
      const ctx = this.canvas()?.nativeElement.getContext('2d');
      if (!ctx) return;
      const dark = this.theme.dark(),
        ink = dark ? '#bfd1d0' : '#536577',
        teal = dark ? '#62dfc4' : '#08796c';
      const fill = ctx.createLinearGradient(0, 0, 0, 250);
      fill.addColorStop(0, 'rgba(19,168,148,.32)');
      fill.addColorStop(1, 'rgba(19,168,148,.01)');
      // Use numeric coordinates for geometry only. Keep exact API values for labels.
      const rows = this.rows();
      const chart = new Chart(ctx, {
        type: this.bars() ? 'bar' : 'line',
        data: {
          labels: rows.map((x) => String(x['month'] ?? 'Area ' + x['territory_id'])),
          datasets: [
            {
              data: rows.map((x) => Number(x['revenue'])),
              backgroundColor: this.bars() ? teal : fill,
              borderColor: teal,
              borderWidth: 2,
              fill: true,
              tension: 0.3,
              pointRadius: 3,
            },
          ],
        },
        options: {
          animation: false,
          maintainAspectRatio: false,
          interaction: { intersect: false, mode: 'index' },
          plugins: {
            tooltip: { callbacks: { label: (t) => display(rows[t.dataIndex]['revenue'], 'revenue') } },
          },
          scales: {
            x: { ticks: { color: ink, maxTicksLimit: 8 }, grid: { display: false } },
            y: {
              ticks: {
                color: ink,
                callback: (n) =>
                  new Intl.NumberFormat(undefined, { notation: 'compact' }).format(Number(n)),
              },
              grid: { color: '#8799a62a' },
            },
          },
        },
      });
      clean(() => chart.destroy());
    });
  }
}
