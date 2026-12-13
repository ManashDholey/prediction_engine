import { computed, inject } from '@angular/core';
import { HttpInterceptorFn, HttpErrorResponse } from '@angular/common/http';
import { CanActivateFn, Router } from '@angular/router';
import { signalStore, withState, withMethods, withComputed, patchState } from '@ngrx/signals';
import { rxMethod } from '@ngrx/signals/rxjs-interop';
import {
  Observable,
  EMPTY,
  Subject,
  catchError,
  exhaustMap,
  finalize,
  map,
  pipe,
  shareReplay,
  switchMap,
  tap,
  throwError,
  takeUntil,
} from 'rxjs';
import { Api, origin, failure } from './api';
import { Role, Tokens, User } from './contracts';
import { initial, loaded, loading, Notifications, withRequestStatus } from '../shared/state';
const empty = { user: null as User | null, tokens: null as Tokens | null };
export const AuthStore = signalStore(
  { providedIn: 'root' },
  withRequestStatus(),
  withState(empty),
  withComputed((s) => ({
    role: computed(() => s.user()?.role),
    isAuthenticated: computed(() => !!s.user()),
    isAdmin: computed(() => s.user()?.role === 'admin'),
    canManageUsers: computed(() => s.user()?.role === 'admin'),
    canTrainModels: computed(() => ['admin', 'analyst'].includes(s.user()?.role ?? '')),
  })),
  withMethods((s, api = inject(Api), router = inject(Router), notifications = inject(Notifications)) => {
    const end = new Subject<void>();
    let pending: Observable<string> | undefined;
    function clear() {
      end.next();
      pending = undefined;
      notifications.show('');
      patchState(s, empty, initial);
      void router.navigateByUrl('/login', { replaceUrl: true });
    }
    function restoreSession() {
      return api.call('me').pipe(
        tap(({ data }) => patchState(s, { user: data }, loaded())),
        takeUntil(end),
      );
    }
    return {
      sessionEnded: () => end.asObservable(),
      clear,
      restoreSession,
      login: rxMethod<{ email: string; password: string; returnTo: string }>(
        pipe(
          exhaustMap(({ returnTo, email, password }) => {
            patchState(s, loading);
            return api.call('login', { body: { email, password } }).pipe(
              tap(({ data }) => patchState(s, { tokens: data })),
              switchMap(restoreSession),
              tap(
                () =>
                  void router.navigateByUrl(
                    /^\/[a-z][\w/-]*(\?.*)?$/.test(returnTo) && !returnTo.startsWith('/login')
                      ? returnTo
                      : '/dashboard',
                    { replaceUrl: true },
                  ),
              ),
              catchError((e) => {
                patchState(s, empty, { status: 'error', error: failure(e) });
                return EMPTY;
              }),
              takeUntil(end),
            );
          }),
        ),
      ),
      refreshToken() {
        if (pending) return pending;
        const token = s.tokens()?.refresh_token;
        if (!token) {
          clear();
          return throwError(() => ({ code: 401 }));
        }
        pending = api.call('refresh', { body: { refresh_token: token } }).pipe(
          takeUntil(end),
          map(({ data }) => {
            patchState(s, { tokens: data });
            return data.access_token;
          }),
          catchError((e) => {
            clear();
            return throwError(() => e);
          }),
          finalize(() => (pending = undefined)),
          shareReplay({ bufferSize: 1, refCount: false }),
        );
        return pending;
      },
      logout: rxMethod<void>(
        pipe(
          exhaustMap(() => {
            const refresh_token = s.tokens()?.refresh_token;
            clearLocal();
            return api.call('logout', { body: { refresh_token } }).pipe(
              catchError(() => {
                notifications.show('Signed out locally. Server sign-out could not be confirmed.');
                return EMPTY;
              }),
              finalize(() => {
                patchState(s, empty, initial);
                void router.navigateByUrl('/login', { replaceUrl: true });
              }),
            );
          }),
        ),
      ),
    };
    function clearLocal() {
      end.next();
      notifications.show('');
      patchState(s, { user: null }, loading);
    }
  }),
);
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthStore);
  if (!req.url.startsWith(origin + '/api/') || /\/auth\/(login|refresh)$/.test(req.url))
    return next(req);
  const token = auth.tokens()?.access_token;
  if (!token) return next(req);
  const send = (t: string) => next(req.clone({ setHeaders: { Authorization: 'Bearer ' + t } }));
  return send(token).pipe(
    catchError((e) => {
      if (!(e instanceof HttpErrorResponse) || e.status !== 401 || req.url.endsWith('/logout'))
        return throwError(() => e);
      const now = auth.tokens()?.access_token;
      if (!now) return throwError(() => e);
      return now !== token ? send(now) : auth.refreshToken().pipe(switchMap(send));
    }),
  );
};
export const errorInterceptor: HttpInterceptorFn = (r, next) =>
  next(r).pipe(catchError((e) => throwError(() => failure(e))));
export const guard: CanActivateFn = (r, state) => {
  const auth = inject(AuthStore),
    router = inject(Router),
    roles = r.data['roles'] as Role[] | undefined;
  if (!auth.isAuthenticated())
    return router.createUrlTree(['/login'], { queryParams: { returnTo: state.url } });
  return !roles || roles.includes(auth.role()!) ? true : router.parseUrl('/dashboard');
};
