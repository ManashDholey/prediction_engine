import { TestBed } from '@angular/core/testing';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import {
  provideRouter,
  Router,
  ActivatedRouteSnapshot,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { AuthStore, authInterceptor, errorInterceptor, guard } from './auth';
import { Api, adapt, failure } from './api';
import { routes, Key } from './contracts';
import { visible } from './navigation';
import { stores } from '../features/stores';
import { WorkspaceStore } from '../features/workspace.store';
import evidence from '../../../step-0/docker-checks.json';
import operations from '../../../step-0/operations.json';
describe('API and stores', () => {
  let auth: InstanceType<typeof AuthStore>, http: HttpTestingController, api: Api;
  const prefix = '/api/v1/';
  function login() {
    auth.login({ email: 'rep@example.invalid', password: 'test', returnTo: '/customers' });
    const req = http.expectOne(prefix + 'auth/login');
    expect(req.request.headers.has('Authorization')).toBeFalse();
    req.flush({ data: { access_token: 'one', refresh_token: 'alpha' } });
    http
      .expectOne(prefix + 'auth/me')
      .flush({ data: { id: 2, role: 'sales_rep', email: 'rep@example.invalid' } });
  }
  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([errorInterceptor, authInterceptor])),
        provideHttpClientTesting(),
        ...Object.values(stores),
      ],
    });
    auth = TestBed.inject(AuthStore);
    api = TestBed.inject(Api);
    http = TestBed.inject(HttpTestingController);
    spyOn(TestBed.inject(Router), 'navigateByUrl').and.resolveTo(true);
  });
  afterEach(() => http.verify());
  it('maps all registered methods and paths', () => {
    const actual = Object.values(routes)
      .map(([m, p]) => m + ' ' + p)
      .sort();
    expect(actual).toEqual(
      operations.map((o) => o.method + ' ' + o.path.replace(/\{.*?\}/, ':id')).sort(),
    );
  });
  it('reads captured Flask success envelopes and rejects malformed rows', () => {
    for (const r of evidence) {
      if (!r.sample || r.status >= 300) continue;
      const key = (Object.keys(routes) as Key[]).find(
        (k) => routes[k][0] === r.method && routes[k][1] === r.path.split('?')[0],
      )!;
      expect(key).toBeDefined();
      expect(adapt(key, r.sample).data).toEqual(r.sample.data!);
    }
    expect(() => adapt('customers', { data: [false] })).toThrow();
    expect(() => adapt('summary', { data: {} })).toThrow();
  });
  it('does not expose backend messages', () => {
    for (const code of [400, 401, 403, 404, 409, 429, 500]) {
      const e = failure({ code, message: 'sensitive' });
      expect(e.message).not.toContain('sensitive');
      expect(e.code).toBe(code);
    }
  });
  it('shares one rotating refresh and retries with the new access token', () => {
    login();
    let count = 0;
    for (let i = 0; i < 2; i++) api.call('users').subscribe(() => count++);
    const requests = http.match(prefix + 'users');
    for (const r of requests) {
      expect(r.request.headers.get('Authorization')).toBe('Bearer one');
      r.flush({}, { status: 401, statusText: 'Expired' });
    }
    const refresh = http.expectOne(prefix + 'auth/refresh');
    expect(refresh.request.body.refresh_token).toBe('alpha');
    refresh.flush({ data: { access_token: 'two', refresh_token: 'beta' } });
    for (const r of http.match(prefix + 'users')) {
      expect(r.request.headers.get('Authorization')).toBe('Bearer two');
      r.flush({ data: [] });
    }
    expect(count).toBe(2);
    expect(auth.tokens()?.refresh_token).toBe('beta');
  });
  it('ends the session when refresh fails', () => {
    login();
    api.call('customers').subscribe({ error: () => {} });
    for (const path of ['customers', 'auth/refresh'])
      http.expectOne(prefix + path).flush({}, { status: 401, statusText: 'Expired' });
    expect(auth.tokens()).toBeNull();
    expect(auth.isAuthenticated()).toBeFalse();
  });
  it('guards deep links and rejects a rep on an admin page', () => {
    const check = () =>
      TestBed.runInInjectionContext(() =>
        guard(
          { data: { roles: ['admin'] } } as unknown as ActivatedRouteSnapshot,
          { url: '/admin/users' } as RouterStateSnapshot,
        ),
      ) as UrlTree;
    expect(check().toString()).toContain('/login?returnTo=');
    login();
    expect(check().toString()).toBe('/dashboard');
    expect(visible('sales_rep').some((p) => p.path === 'admin/users')).toBeFalse();
    expect(visible('analyst').some((p) => p.path === 'models')).toBeTrue();
  });
  for (const [name, store] of Object.entries(stores)) {
    it(
      name + ' store loads, derives state, cancels stale data, handles errors and resets on logout',
      () => {
        login();
        const s: InstanceType<typeof WorkspaceStore> = TestBed.inject(store);
        expect(s.status()).toBe('idle');
        s.load(['customers']);
        const first = http.expectOne((r) => r.url === prefix + 'customers');
        s.load(['customers'], 20);
        expect(first.cancelled).toBeTrue();
        expect(s.busy()).toBeTrue();
        http
          .expectOne((r) => r.url === prefix + 'customers')
          .flush({ data: [{ id: 3, name: 'Example' }] });
        expect(s.rows().length).toBe(1);
        expect(s.page()).toBe(2);
        expect(s.status()).toBe('loaded');
        s.reload();
        http
          .expectOne((r) => r.url === prefix + 'customers')
          .flush({}, { status: 403, statusText: 'Denied' });
        expect(s.error()?.code).toBe(403);
        s.retry();
        const outstanding = http.expectOne((r) => r.url === prefix + 'customers');
        auth.clear();
        expect(outstanding.cancelled).toBeTrue();
        expect(s.rows()).toEqual([]);
        expect(s.status()).toBe('idle');
      },
    );
  }
  it('rolls back optimistic changes', () => {
    login();
    const s = TestBed.inject(stores['opportunities']);
    s.load(['winback']);
    http.expectOne(prefix + 'opportunities/win-back').flush({ data: [{ id: 3, status: 'open' }] });
    s.submit({ key: 'change', options: { id: 3, body: { status: 'won' } } });
    expect(s.rows()[0]['status']).toBe('won');
    http.expectOne(prefix + 'opportunities/3').flush({}, { status: 409, statusText: 'Conflict' });
    expect(s.rows()[0]['status']).toBe('open');
  });
});
