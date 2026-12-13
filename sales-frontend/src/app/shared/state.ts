import {
  signalStoreFeature,
  withState,
  withComputed,
  signalStore,
  patchState,
  withMethods,
} from '@ngrx/signals';
import { computed } from '@angular/core';
import { Failure } from '../core/contracts';
export const initial = {
  status: 'idle' as 'idle' | 'loading' | 'loaded' | 'error',
  error: null as Failure | null,
  lastLoadedAt: null as number | null,
};
export const loading = { status: 'loading' as const, error: null };
export const loaded = () => ({ status: 'loaded' as const, error: null, lastLoadedAt: Date.now() });
export const withRequestStatus = () =>
  signalStoreFeature(
    withState(initial),
    withComputed((s) => ({ busy: computed(() => s.status() === 'loading') })),
  );
export const withPagination = () =>
  signalStoreFeature(
    withState({ limit: 20, offset: 0 }),
    withComputed((s) => ({ page: computed(() => 1 + Math.floor(s.offset() / s.limit())) })),
  );
export const ThemeStore = signalStore(
  { providedIn: 'root' },
  withRequestStatus(),
  withState({ dark: localStorage.getItem('appearance') === 'dark', menu: false }),
  withMethods((s) => ({
    toggle() {
      patchState(s, { dark: !s.dark() });
      localStorage.setItem('appearance', s.dark() ? 'dark' : 'light');
    },
    menuOpen(menu: boolean) {
      patchState(s, { menu });
    },
  })),
);
export const Notifications = signalStore(
  { providedIn: 'root' },
  withRequestStatus(),
  withState({ message: '' }),
  withMethods((s) => ({
    show(message: string) {
      patchState(s, { message });
    },
  })),
);
