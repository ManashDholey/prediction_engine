import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { fakeAsync, TestBed, tick } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { display } from '../core/api';
import { AuthStore } from '../core/auth';
import { WorkspaceStore } from './workspace.store';

describe('exact monetary display', () => {
  it('uses the original decimal for targets, negative gaps, zero and ordinary cents', () => {
    const amount = new Intl.NumberFormat(undefined, { style: 'currency', currency: 'USD' });
    for (const v of ['9007199254740993.01', '-9007199254716721.01', '0.00', '12345.67'] as const) {
      expect(display(v, 'target')).toBe(amount.format(v));
      expect(display(v, 'gap_to_target')).toBe(amount.format(v));
    }
    expect(display('9007199254740993.01', 'revenue')).not.toBe(amount.format(9007199254740994));
    expect(display(42.25, 'price')).toBe(amount.format(42.25));
  });
});
describe('workspace request lifecycle', () => {
  let s: InstanceType<typeof WorkspaceStore>, http: HttpTestingController;
  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([]), WorkspaceStore],
    });
    s = TestBed.inject(WorkspaceStore);
    http = TestBed.inject(HttpTestingController);
  });
  afterEach(() => http.verify());
  it('preserves the month through paging, retry and reload and clears it on logout', () => {
    const params = { month: '2027-01' };
    s.load(['forecasts'], 0, params);
    params.month = '2029-01';
    const expectPage = (offset: number) =>
      http.expectOne(
        (r) =>
          r.url === '/api/v1/forecasts' &&
          r.params.get('month') === '2027-01' &&
          r.params.get('offset') === String(offset),
      );
    expectPage(0).flush({ data: [] });
    s.pageBy(1);
    expectPage(20).flush({}, { status: 500, statusText: 'Unavailable' });
    expect(s.retryRequest()).toEqual({ kind: 'list' });
    s.retry();
    expectPage(20).flush({ data: [] });
    expect(s.retryRequest()).toBeNull();
    s.reload();
    const req = expectPage(20);
    TestBed.inject(AuthStore).clear();
    expect(req.cancelled).toBeTrue();
    expect(s.filters()).toEqual({});
    expect(s.listKeys()).toEqual([]);
    expect(s.retryRequest()).toBeNull();
    s.retry();
  });
  it('retries detail reads without losing the list', () => {
    s.load(['customers']);
    http.expectOne((r) => r.url.endsWith('/customers')).flush({ data: [{ id: 3 }] });
    s.open({ id: 3 }, ['insights']);
    http.expectOne('/api/v1/customers/3/insights').flush({}, { status: 500, statusText: 'Unavailable' });
    s.retry();
    http.expectOne('/api/v1/customers/3/insights').flush({ data: { frequency: 3 } });
    expect(s.source()).toBe('customers');
    expect(s.detail().insights).toEqual({ frequency: 3 });
  });
  it('never retains a form body for automatic retry', () => {
    s.show('uploadDataset');
    s.submit({ key: 'uploadDataset', options: { body: new FormData() } });
    http.expectOne('/api/v1/datasets/upload').flush({}, { status: 400, statusText: 'Invalid' });
    expect(s.retryRequest()).toBeNull();
    s.retry();
    http.expectNone('/api/v1/datasets/upload');
  });
  it('aborts a hung training poll and retries the lookup without retraining', fakeAsync(() => {
    s.submit({ key: 'train' });
    http.expectOne('/api/v1/models/train').flush({ data: { job_id: 'abc' } });
    tick(0);
    const path = '/api/v1/models/jobs/abc';
    const stalled = http.expectOne(path);
    tick(30000);
    expect(stalled.cancelled).toBeTrue();
    expect(s.error()?.code).toBe(408);
    expect(s.working()).toBeFalse();
    s.retry();
    tick(0);
    http.expectOne(path).flush({ data: { id: 'abc', status: 'completed' } });
    expect(s.job()?.['status']).toBe('completed');
    expect(s.retryRequest()).toBeNull();
    tick(180000);
    expect(s.error()).toBeNull();
  }));
  it('enforces 180 seconds across successful polls even with the last request pending', fakeAsync(() => {
    s.submit({ key: 'ingestJob', options: { id: 7 } });
    const path = '/api/v1/ingestion/jobs/7';
    tick(0);
    for (let i = 0; i < 89; i++) {
      http.expectOne(path).flush({ data: { id: 7, status: 'running' } });
      tick(2000);
    }
    const last = http.expectOne(path);
    tick(2000);
    expect(last.cancelled).toBeTrue();
    expect(s.error()?.code).toBe(408);
    expect(s.working()).toBeFalse();
  }));
  it('cancels outstanding tracking on reset', fakeAsync(() => {
    s.submit({ key: 'ingestJob', options: { id: 8 } });
    tick(0);
    const pending = http.expectOne('/api/v1/ingestion/jobs/8');
    s.reset();
    tick(200000);
    expect(pending.cancelled).toBeTrue();
    expect(s.retryRequest()).toBeNull();
    expect(s.status()).toBe('idle');
  }));
});
