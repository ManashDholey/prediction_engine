import { Component, inject, AfterViewInit, ElementRef, viewChild } from '@angular/core';
import { ReactiveFormsModule, FormControl, FormRecord, Validators } from '@angular/forms';
import { AuthStore } from '../core/auth';
import { Row, routes } from '../core/contracts';
import { isRow, label } from '../core/api';
import { WorkspaceStore } from './workspace.store';
import { forms } from './actions';
import { Icon } from '../shared/icon';
import { Status } from '../shared/status';
@Component({
  selector: 'action-form',
  imports: [Icon, ReactiveFormsModule, Status],
  template: ` <dialog #box aria-labelledby="formTitle" (cancel)="dismiss()">
    <form [formGroup]="form" (ngSubmit)="send()" novalidate>
      <header>
        <h2 id="formTitle">{{ title }}</h2>
        <button type="button" class="icon" aria-label="Close" (click)="dismiss()">
          <ui-icon name="X" />
        </button>
      </header>
      @if (!fields.length) {
        <p>{{ confirmation }}</p>
      }
      @for (field of fields; track field.key) {
        <label [for]="'act' + field.key"
          >{{ field.title }} {{ field.optional ? '(optional)' : '' }}</label
        >
        @switch (field.type) {
          @case ('select') {
            <select [id]="'act' + field.key" [formControlName]="field.key">
              <option value="">{{ field.optional ? 'Keep current' : 'Choose…' }}</option>
              @for (choice of field.choices; track choice) {
                <option [value]="choice">{{ label(choice) }}</option>
              }
            </select>
          }
          @case ('file') {
            <input [id]="'act' + field.key" type="file" [accept]="accept" (change)="file($event)" />
          }
          @case ('textarea')
          @case ('json') {
            <textarea [id]="'act' + field.key" [formControlName]="field.key" rows="4"></textarea>
          }
          @default {
            <input
              [id]="'act' + field.key"
              [type]="field.type === 'list' || field.type === 'ids' ? 'text' : field.type"
              [formControlName]="field.key"
              step="any"
              [autocomplete]="field.type === 'password' ? 'new-password' : 'off'"
            />
          }
        }
        @if (field.hint) {
          <span class="hint">{{ field.hint }}</span>
        }
        @if (form.controls[field.key].touched && form.controls[field.key].invalid) {
          <small role="alert">Check {{ field.title.toLowerCase() }}.</small>
        }
      }
      @if (form.errors) {
        <small role="alert">Check your entries. Use the required format.</small>
      }
      <request-state />
      <footer class="row">
        <button type="button" (click)="dismiss()">Cancel</button
        ><button type="submit" [disabled]="s.busy()" [class]="destructive ? 'danger' : 'primary'">
          {{ title }}
        </button>
      </footer>
    </form>
  </dialog>`,
})
export class ActionForm implements AfterViewInit {
  s = inject(WorkspaceStore);
  auth = inject(AuthStore);
  key = this.s.dialog()!;
  spec = forms(this.auth.isAdmin())[this.key]!;
  title = this.spec[0];
  fields = this.spec.slice(1) as Exclude<(typeof this.spec)[number], string>[];
  label = label;
  box = viewChild.required<ElementRef<HTMLDialogElement>>('box');
  accept = this.key === 'uploadDataset' ? '.csv,.xlsx,.json' : '.csv,.xlsx';
  destructive = ['removeUser', 'deleteDataset'].includes(this.key);
  confirmation = this.destructive
    ? 'Permanently delete this record? This action cannot be undone.'
    : this.key === 'activate'
      ? 'Make this the active model for its group?'
      : 'Create a snapshot of customer revenue for CSV export?';
  form = new FormRecord<FormControl<string | File | null>>({});
  constructor() {
    for (const field of this.fields) {
      const k = field.key,
        v = this.s.selected()?.[k];
      const prefill =
        (k === 'email' || k === 'dataset_id' || k === 'status') && typeof v === 'string'
          ? v
          : k === '_id' && this.key === 'sync'
            ? String(this.s.selectedId() ?? '')
            : '';
      const rules = field.optional ? [] : [Validators.required];
      if (k === 'email') rules.push(Validators.email);
      if (k === 'password') rules.push(Validators.minLength(12));
      if (k === 'amount') rules.push(Validators.pattern(/^\d+(\.\d{1,2})?$/));
      if (k === 'reason') rules.push(Validators.maxLength(255));
      if (k === 'latitude') rules.push(Validators.min(-90), Validators.max(90));
      if (k === 'longitude') rules.push(Validators.min(-180), Validators.max(180));
      if (field.type === 'number' && !['latitude', 'longitude'].includes(k))
        rules.push(Validators.min(1), Validators.pattern(/^[1-9]\d*$/));
      if (k === 'question') rules.push(Validators.maxLength(300));
      if (k === 'notes' || k === 'note') rules.push(Validators.maxLength(2000));
      this.form.addControl(k, new FormControl<string | File | null>(prefill, rules));
    }
  }
  ngAfterViewInit() {
    this.box().nativeElement.showModal();
  }
  dismiss() {
    this.s.cancel();
    this.s.show(null);
  }
  file(event: Event) {
    const file = (event.target as HTMLInputElement).files?.[0],
      ctrl = this.form.controls['file'];
    ctrl.setValue(file ?? null);
    ctrl.markAsTouched();
    if (
      !file ||
      file.size === 0 ||
      file.size >= 10485760 ||
      !this.accept.split(',').some((x) => file.name.toLowerCase().endsWith(x))
    )
      ctrl.setErrors({ file: true });
  }
  send() {
    if (this.s.busy()) return;
    this.form.markAllAsTouched();
    if (!this.form.valid) return;
    const data: Row = {},
      values = this.form.getRawValue();
    let id = String(this.s.selectedId() ?? '');
    let upload: FormData | undefined;
    try {
      for (const field of this.fields) {
        const k = field.key,
          v = values[k];
        if (v instanceof File) {
          upload = new FormData();
          upload.append('file', v);
          continue;
        }
        if (v === null || v === '') continue;
        if (k === '_id') {
          id = v.trim();
          continue;
        }
        if (k === 'active') data[k] = v === 'Enable';
        else if (field.type === 'json') {
          const rows: unknown = JSON.parse(v);
          if (!Array.isArray(rows) || !rows.length || !rows.every(isRow)) throw Error();
          data[k] = rows;
        } else if (field.type === 'ids' || field.type === 'list') {
          const parts = v.split(',').map((x) => x.trim());
          if (parts.some((x) => !x || (field.type === 'ids' && !/^[1-9]\d*$/.test(x)))) throw Error();
          data[k] = field.type === 'ids' ? parts.map(Number) : parts;
        } else data[k] = field.type === 'number' ? Number(v) : k === 'password' ? v : v.trim();
      }
      if (this.key === 'updatePriority' && (data['status'] === 'snoozed') !== !!data['snooze_until'])
        throw Error();
      if (this.key === 'predict') data['model_id'] = id;
      if (this.key === 'train') data['async'] = true;
      this.s.submit({
        key: this.key,
        options: { id, body: routes[this.key][0] === 'GET' ? undefined : (upload ?? data) },
        title: routes[this.key][0] === 'GET' ? undefined : 'Saved successfully',
      });
    } catch {
      this.form.setErrors({ format: true });
    }
  }
}
