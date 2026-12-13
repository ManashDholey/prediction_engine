import { render, screen } from '@testing-library/angular/zoneless';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { provideRouter, ActivatedRoute } from '@angular/router';
import { TestBed } from '@angular/core/testing';
import Workspace from './workspace';
import { WorkspaceStore } from './workspace.store';
import { AuthStore } from '../core/auth';
import { pages } from '../core/navigation';
describe('customer workspace', () => {
  it('renders loading, empty, error and success states with escaped text', async () => {
    const { fixture } = await render(Workspace, {
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        WorkspaceStore,
        {
          provide: AuthStore,
          useValue: {
            role: () => 'sales_rep',
            isAdmin: () => false,
            user: () => ({ id: 4 }),
            isAuthenticated: () => true,
            sessionEnded: () => new Subject<void>(),
          },
        },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { data: pages.find((p) => p.path === 'customers') } },
        },
      ],
    });
    const http = TestBed.inject(HttpTestingController);
    const request = () => http.expectOne((r) => r.url.endsWith('/customers'));
    expect(screen.getByLabelText('Loading')).toBeTruthy();
    request().flush({ data: [] });
    fixture.detectChanges();
    expect(screen.getByText('No records are available.')).toBeTruthy();
    fixture.componentInstance.s.reload();
    request().flush({ error: 'stacktrace' }, { status: 500, statusText: 'failed' });
    fixture.detectChanges();
    expect(screen.getByRole('alert').textContent).not.toContain('stacktrace');
    screen.getByText('Retry').click();
    request().flush({ data: [{ id: 4, name: '<script>example</script>' }] });
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(await screen.findByText('<script>example</script>')).toBeTruthy();
    http.verify();
  });
});
import { Subject } from 'rxjs';
import { PlannedMockApi } from './planned.mock';
import { adapt } from '../core/api';
it('can explicitly inject a planned feature fixture', () => {
  const api = new PlannedMockApi();
  api
    .call('mine')
    .subscribe((response) => expect(adapt('mine', response).data[0].priority_score).toBe('89'));
});
