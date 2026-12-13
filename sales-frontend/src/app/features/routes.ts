import { stores } from './stores';
import { Page } from '../core/navigation';
import { Routes } from '@angular/router';
import { WorkspaceStore } from './workspace.store';
export function featureRoutes(p: Page): Routes {
  return [
    {
      path: '',
      data: p,
      providers: [{ provide: WorkspaceStore, useClass: stores[p.path] }],
      loadComponent: p.path === 'dashboard' ? () => import('./dashboard') : () => import('./workspace'),
    },
  ];
}
