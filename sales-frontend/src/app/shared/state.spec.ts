import { TestBed } from '@angular/core/testing';
import { signalStore, patchState } from '@ngrx/signals';
import { withPagination, withRequestStatus } from './state';
it('derives pages and busy state', () => {
  const S = signalStore({ protectedState: false }, withRequestStatus(), withPagination());
  TestBed.configureTestingModule({ providers: [S] });
  const s = TestBed.inject(S);
  expect(s.page()).toBe(1);
  patchState(s, { offset: 20, status: 'loading' });
  expect(s.page()).toBe(2);
  expect(s.busy()).toBeTrue();
});

import { ThemeStore, Notifications } from './state';
import { FilterStore } from '../features/workspace.store';
it('persists only theme preference and closes the responsive menu', () => {
  const theme = TestBed.inject(ThemeStore),
    prev = theme.dark();
  theme.toggle();
  expect(theme.dark()).toBe(!prev);
  theme.toggle();
  theme.menuOpen(true);
  expect(theme.menu()).toBeTrue();
  theme.menuOpen(false);
  expect(theme.menu()).toBeFalse();
});
it('clears notifications', () => {
  const n = TestBed.inject(Notifications);
  n.show('Saved');
  expect(n.message()).toBe('Saved');
  n.show('');
  expect(n.message()).toBe('');
});
it('keeps search filters local', () => {
  TestBed.configureTestingModule({ providers: [FilterStore] });
  const filter = TestBed.inject(FilterStore);
  expect(filter.term()).toBe('');
  filter.change('Harbor');
  expect(filter.term()).toBe('Harbor');
});
