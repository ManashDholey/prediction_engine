import { computed, inject } from '@angular/core';
import { patchState, signalStore, withComputed, withMethods, withHooks, withState } from '@ngrx/signals';
import { withEntities, setAllEntities, removeAllEntities, updateEntity } from '@ngrx/signals/entities';
import { rxMethod } from '@ngrx/signals/rxjs-interop';
import {
  EMPTY,
  Subject,
  pipe,
  of,
  exhaustMap,
  switchMap,
  forkJoin,
  tap,
  catchError,
  takeUntil,
  timer,
  map,
  takeWhile,
  throwError,
  mergeMap,
} from 'rxjs';
import {
  initial,
  withRequestStatus,
  withPagination,
  loading,
  loaded,
  Notifications,
} from '../shared/state';
import { Api, asRows, Options, failure, isRow } from '../core/api';
import { AuthStore } from '../core/auth';
import { Key, Row, Meta } from '../core/contracts';
type Entity = { id: string; record: Row };
export type Task = { key: Key; options?: Options; title?: string };
type Set = Partial<Record<Key, unknown>>;
const base = {
  source: null as Key | null,
  query: '',
  values: {} as Set,
  metadata: {} as Meta,
  selected: null as Row | null,
  detail: {} as Set,
  dialog: null as Key | null,
  progress: 0,
  working: false,
  job: null as Row | null,
  created: [] as Row[],
  comparison: null as Row | null,
};
const pageKeys: Key[] = [
  'customers',
  'territories',
  'issues',
  'forecasts',
  'reorder',
  'decline',
  'team',
  'mine',
  'preview',
  'compare',
];
export const items = (data: unknown) =>
  asRows(isRow(data) && Array.isArray(data['records']) ? data['records'] : data).map((record, i) => ({
    id: String(record['id'] ?? record['dataset_id'] ?? record['model_id'] ?? i),
    record,
  }));
export const FilterStore = signalStore(
  withRequestStatus(),
  withState({ term: '' }),
  withMethods((s) => ({
    change(term: string) {
      patchState(s, { term });
    },
  })),
);
export const WorkspaceStore = signalStore(
  withRequestStatus(),
  withPagination(),
  withEntities<Entity>(),
  withState(base),
  withComputed((s) => ({
    rows: computed(() => s.entities().map((e) => e.record)),
    paged: computed(() => pageKeys.includes(s.source()!)),
    canNext: computed(() => s.entities().length === s.limit()),
    summary: computed(() => asRows(s.values().summary)[0]),
    selectedId: computed(
      () => s.selected()?.['id'] ?? s.selected()?.['dataset_id'] ?? s.selected()?.['model_id'],
    ),
  })),
  withMethods((s, api = inject(Api), notify = inject(Notifications), auth = inject(AuthStore)) => {
    const stop = new Subject<void>(),
      searchStop = new Subject<void>();
    let retry = () => {},
      root: Key[] = [],
      query: Record<string, string | number> = {};
    function reset() {
      stop.next();
      searchStop.next();
      root = [];
      query = {};
      retry = () => {};
      patchState(s, base, { offset: 0, limit: 20 }, initial, removeAllEntities());
    }
    function failed(e: unknown) {
      patchState(s, { status: 'error', error: failure(e), working: false });
      return EMPTY;
    }
    const read = rxMethod<{ keys: Key[]; id?: string | number; detail: boolean }>(
      pipe(
        switchMap(({ keys, id, detail }) => {
          patchState(s, loading);
          return forkJoin(
            keys.map((k) =>
              api
                .call(k, {
                  id,
                  query: {
                    ...(!detail ? query : {}),
                    ...(pageKeys.includes(k)
                      ? { limit: s.limit(), offset: detail ? 0 : s.offset() }
                      : {}),
                    ...(k === 'customers' && s.query() ? { name: s.query() } : {}),
                  },
                })
                .pipe(map((res) => ({ key: k, ...res }))),
            ),
          ).pipe(
            takeUntil(stop),
            tap((list) => {
              const values = Object.fromEntries(list.map((x) => [x.key, x.data]));
              if (detail) patchState(s, { detail: values }, loaded());
              else
                patchState(
                  s,
                  { values, metadata: list[0].meta },
                  setAllEntities(items(list[0].data)),
                  loaded(),
                );
            }),
            catchError(failed),
          );
        }),
      ),
    );
    function load(keys: Key[], offset = 0, extra: Record<string, string | number> = {}) {
      if (s.working()) return;
      stop.next();
      root = keys;
      query = extra;
      patchState(
        s,
        {
          source: keys[0] ?? null,
          offset,
          selected: null,
          detail: {},
          dialog: null,
          values: {},
          metadata: {},
          job: null,
        },
        removeAllEntities(),
      );
      retry = () => load(keys, offset, extra);
      if (keys.length) read({ keys, detail: false });
      else patchState(s, loaded());
    }
    function open(selected: Row, keys: Key[] = []) {
      if (s.working()) return;
      searchStop.next();
      stop.next();
      patchState(s, { selected, detail: {}, dialog: null }, loaded());
      retry = () => open(selected, keys);
      if (keys.length) read({ keys, id: String(s.selectedId()), detail: true });
    }
    function close() {
      stop.next();
      retry = () => {};
      patchState(
        s,
        { selected: null, detail: {}, dialog: null, progress: 0, job: null, working: false },
        loaded(),
      );
    }
    function poll(key: 'trainJob' | 'ingestJob', id: string | number) {
      retry = () => submit({ key, options: { id } });
      return timer(0, 2000).pipe(
        exhaustMap((i) => (i >= 90 ? throwError(() => ({ code: 408 })) : api.call(key, { id }))),
        map((r) => r.data),
        takeWhile(
          (job) => ['queued', 'running', 'pending', 'started'].includes(job.status.toLowerCase()),
          true,
        ),
        tap((job) => {
          patchState(s, { job, dialog: null });
          if (['completed', 'completed_with_errors', 'failed'].includes(job.status)) {
            patchState(s, { working: false }, loaded());
            if (job.status === 'completed' && key === 'trainJob') {
              notify.show('Training complete');
              if (root[0] === 'models') load(['models']);
            }
          }
        }),
      );
    }
    const submit = rxMethod<Task>(
      pipe(
        exhaustMap(({ key, options = {}, title }) => {
          const before = s.entities();
          const submittedFrom = s.dialog();
          stop.next();
          patchState(s, loading, { progress: 0, working: true, job: null });
          retry = () => {
            if (submittedFrom) patchState(s, loaded());
            else submit({ key, options, title });
          };
          if (key === 'change') {
            const status = (options.body as Row)['status'];
            patchState(
              s,
              updateEntity({
                id: String(options.id),
                changes: (e) => ({ record: { ...e.record, status } }),
              }),
            );
          }
          const result =
            key === 'trainJob' || key === 'ingestJob'
              ? poll(key, options.id!)
              : api.call(key, { ...options, progress: (n) => patchState(s, { progress: n }) }).pipe(
                  mergeMap(({ data, meta }) => {
                    if (isRow(data) && 'job_id' in data) {
                      patchState(s, { dialog: null, job: { id: data['job_id'], status: 'queued' } });
                      return poll(key === 'train' ? 'trainJob' : 'ingestJob', String(data['job_id']));
                    }
                    patchState(s, { working: false, dialog: null }, loaded());
                    if (data instanceof Blob) {
                      const a = document.createElement('a');
                      a.href = URL.createObjectURL(data);
                      a.download = 'report-' + options.id + '.csv';
                      a.click();
                      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
                    } else if (['createReport', 'source'].includes(key)) {
                      const entry =
                        key === 'source' ? { ...options.body, ...asRows(data)[0] } : asRows(data)[0];
                      patchState(s, { selected: null, detail: {}, created: [entry, ...s.created()] });
                    } else if (['activity', 'assignment', 'location', 'activate'].includes(key)) {
                      const selected = s.selected();
                      if (selected) {
                        const next = { ...selected, ...(key === 'activity' ? {} : asRows(data)[0]) };
                        patchState(
                          s,
                          { selected: next, detail: { ...s.detail(), [key]: data } },
                          updateEntity({ id: String(s.selectedId()), changes: { record: next } }),
                        );
                      }
                    } else if (
                      [
                        'report',
                        'prediction',
                        'predict',
                        'plan',
                        'createPlan',
                        'ask',
                        'outcomes',
                        'metrics',
                        'statistics',
                        'columns',
                        'generate',
                        'activate',
                        'setStatus',
                        'assignTerritories',
                        'assignment',
                        'activity',
                        'location',
                      ].includes(key)
                    ) {
                      patchState(s, { detail: { [key]: data } });
                    } else if (key === 'preview') {
                      patchState(s, { detail: { preview: data }, metadata: meta });
                    } else if (key !== 'change' && root.length) load(root, s.offset(), query);
                    if (title) notify.show(title);
                    retry = () => {};
                    return of(data);
                  }),
                );
          return result.pipe(
            takeUntil(stop),
            catchError((e) => {
              if (key === 'change') patchState(s, setAllEntities(before));
              return failed(e);
            }),
          );
        }),
      ),
    );
    return {
      reset,
      load,
      open,
      submit,
      close,
      retry: () => retry(),
      pageBy: (delta: number) => load(root, s.offset() + s.limit() * delta, query),
      reload: () => load(root, s.offset(), query),
      show: (dialog: Key | null) => patchState(s, { dialog }, loaded()),
      compare: (comparison: Row | null) => patchState(s, { comparison }),
      cancel() {
        stop.next();
        patchState(s, { working: false, job: null, progress: 0 }, loaded());
      },
      search: rxMethod<string>(
        pipe(
          switchMap((term) =>
            timer(280).pipe(
              takeUntil(searchStop),
              map(() => term),
            ),
          ),
          tap((term) => {
            patchState(s, { query: term });
            load(root);
          }),
        ),
      ),
      listen: rxMethod<void>(pipe(tap(reset))),
      start() {
        reset();
        if (auth.isAuthenticated()) patchState(s, loaded());
      },
    };
  }),
  withHooks((s, auth = inject(AuthStore)) => ({
    onInit() {
      s.listen(auth.sessionEnded());
    },
    onDestroy() {
      s.reset();
    },
  })),
);
