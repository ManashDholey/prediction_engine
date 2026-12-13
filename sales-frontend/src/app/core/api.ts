import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpEventType, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { filter, map, throwError } from 'rxjs';
import { environment } from '../../environments/environment';
import { routes, Row, Key, Envelope, Failure, Results, Meta } from './contracts';
export const flags = environment.features;
export const origin = environment.origin.replace(/\/$/, '');
export function failure(e: unknown): Failure {
  const code =
    e instanceof HttpErrorResponse
      ? e.status
      : isRow(e) && typeof e['code'] === 'number'
        ? e['code']
        : 0;
  const retry = e instanceof HttpErrorResponse ? Number(e.headers.get('Retry-After')) : 0;
  const messages: Record<number, string> = {
    400: 'Check the information you entered and try again.',
    401: 'Please check your sign-in details or sign in again.',
    403: 'Your account does not have access.',
    404: 'This item is unavailable or no longer in your scope.',
    409: 'This conflicts with an existing record.',
    413: 'This file is too large. Choose a smaller file.',
    422: 'The response did not match the expected format.',
    429: 'Too many attempts. Try again in ' + (retry > 0 ? retry + ' seconds.' : 'a minute.'),
    408: 'Tracking timed out. Look up the job again to check its progress.',
  };
  return {
    code,
    message:
      messages[code] ??
      (code >= 500
        ? 'The service is temporarily unavailable. Try again shortly.'
        : 'Could not connect. Check your connection and try again.'),
  };
}
export function isRow(v: unknown): v is Row {
  return !!v && typeof v === 'object' && !Array.isArray(v) && !(v instanceof Blob);
}
export function asRows(v: unknown): Row[] {
  return Array.isArray(v) ? v.filter(isRow) : isRow(v) ? [v] : [];
}
const lists: Key[] = [
  'customers',
  'territories',
  'purchases',
  'actions',
  'trend',
  'topCustomers',
  'topProducts',
  'compare',
  'performance',
  'winback',
  'expansion',
  'users',
  'datasets',
  'columns',
  'models',
  'mine',
  'team',
  'decline',
  'reorder',
  'offers',
  'issues',
  'forecasts',
];
export function adapt<K extends Key>(key: K, raw: unknown): Envelope<K> {
  const wrapped = isRow(raw) && Object.hasOwn(raw, 'data');
  const data = wrapped ? raw['data'] : raw;
  const meta = wrapped && isRow(raw['meta']) ? raw['meta'] : {};
  const invalid = () => {
    throw { code: 422 };
  };
  if (lists.includes(key)) {
    if (!Array.isArray(data) || !data.every(isRow)) invalid();
  } else if (['logout', 'removeUser', 'deleteDataset'].includes(key)) {
    if (data !== null) invalid();
  } else if (!isRow(data)) invalid();
  else if (
    ['login', 'refresh'].includes(key) &&
    (typeof data['access_token'] !== 'string' || typeof data['refresh_token'] !== 'string')
  )
    invalid();
  else if (
    key === 'me' &&
    (!['admin', 'analyst', 'sales_rep', 'territory_manager'].includes(String(data['role'])) ||
      typeof data['id'] !== 'number' ||
      typeof data['email'] !== 'string')
  )
    invalid();
  else if (
    key === 'summary' &&
    ['orders', 'customers', 'revenue'].some((k) => !Number.isFinite(Number(data[k])))
  )
    invalid();
  return { data: data as Results[K], meta: meta as Meta };
}
export type Options = {
  id?: number | string;
  query?: Record<string, string | number>;
  body?: Row | FormData;
  progress?: (n: number) => void;
};
@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient);
  call<K extends Key>(key: K, o: Options = {}) {
    const [method, path] = routes[key];
    if (path.includes(':id') && !/^[\w-]+$/.test(String(o.id ?? '')))
      return throwError(() => ({ code: 400 }));
    const url = origin + path.replace(':id', encodeURIComponent(String(o.id)));
    const params = new HttpParams({ fromObject: o.query ?? {} });
    if (key === 'download')
      return this.http
        .get(url, { responseType: 'blob' })
        .pipe(map((data) => ({ data: data as Results[K], meta: {} as Meta })));
    return this.http
      .request<unknown>(method, url, {
        params,
        body: o.body,
        observe: 'events',
        reportProgress: !!o.progress,
      })
      .pipe(
        filter((e) => {
          if (e.type === HttpEventType.UploadProgress && e.total)
            o.progress?.(Math.round((e.loaded * 100) / e.total));
          return e.type === HttpEventType.Response;
        }),
        map((e) => adapt(key, e.type === HttpEventType.Response ? e.body : null)),
      );
  }
}
export function label(k: string) {
  return k
    .replaceAll('_', ' ')
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/^./, (s) => s.toUpperCase());
}
// Intl accepts decimal strings directly. Converting through Number first can lose cents.
function isAmount(value: unknown): value is number | `${number}` {
  return typeof value === 'number'
    ? Number.isFinite(value)
    : typeof value === 'string' && /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value);
}
export function display(v: unknown, k = '', currency = environment.currency): string {
  if (v === null || v === undefined || v === '') return '—';
  if (Array.isArray(v)) return v.map((x) => display(x, k, currency)).join(' · ') || '—';
  if (isRow(v))
    return Object.entries(v)
      .map(([name, x]) => label(name) + ' · ' + display(x, name, currency))
      .join('  /  ');
  if (
    /(revenue|amount|price|at_risk|estimated_value|expansion_value|monetary|target|forecast|gap_to_target|spend)$/.test(
      k,
    ) &&
    isAmount(v)
  )
    return new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency: /^[A-Z]{3}$/.test(currency) ? currency : environment.currency,
    }).format(v);
  if (
    typeof v === 'string' &&
    (/^\d{4}-\d\d-\d\d(T.*)?$/.test(v) || v.endsWith(' GMT')) &&
    Number.isFinite(Date.parse(v))
  )
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: 'medium',
      ...(v.length === 10 ? { timeZone: 'UTC' } : { timeStyle: 'short' }),
    }).format(new Date(v));
  return typeof v === 'number' && !k.endsWith('id') ? v.toLocaleString() : String(v);
}
