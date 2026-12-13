import { Component, inject } from '@angular/core';
import { WorkspaceStore } from '../features/workspace.store';
@Component({
  selector: 'request-state',
  template: `
    @if (store.error(); as e) {
      <div class="error" role="alert">
        {{ e.message }}
        @if (store.retryRequest()) {
          <button type="button" (click)="store.retry()">Retry</button>
        }
      </div>
    }
    @if (store.busy() && !store.working()) {
      <div class="skeleton" role="status" aria-label="Loading"><i></i><i></i><i></i></div>
    }
    @if (store.working()) {
      <div role="status" class="row">
        Working… <progress max="100" [attr.value]="store.progress() || null"></progress>
        @if (!store.dialog()) {
          <button type="button" (click)="store.cancel()">Cancel</button>
        }
      </div>
    }
  `,
})
export class Status {
  store = inject(WorkspaceStore);
}
