import { Component, inject } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButton } from '@angular/material/button';
import { AuthStore } from '../core/auth';
import { Icon, Brand } from '../shared/icon';
import { ThemeStore } from '../shared/state';
@Component({ imports: [ReactiveFormsModule, Icon, Brand, MatButton], templateUrl: './login.html' })
export default class Login {
  auth = inject(AuthStore);
  theme = inject(ThemeStore);
  route = inject(ActivatedRoute);
  form = inject(FormBuilder).nonNullable.group({
    email: ['', [Validators.email, Validators.required]],
    password: ['', Validators.required],
  });
  submit() {
    this.form.markAllAsTouched();
    if (this.form.valid)
      this.auth.login({
        ...this.form.getRawValue(),
        returnTo: this.route.snapshot.queryParamMap.get('returnTo') ?? '/dashboard',
      });
  }
}
