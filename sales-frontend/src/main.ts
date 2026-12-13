import { Component, computed, inject, provideZonelessChangeDetection } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideHttpClient, withInterceptors, withXhr } from '@angular/common/http';
import {
  RouterLink,
  RouterLinkActive,
  RouterOutlet,
  provideRouter,
  Routes,
  Router,
  NavigationEnd,
} from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AuthStore, authInterceptor, errorInterceptor, guard } from './app/core/auth';
import { Brand, Icon } from './app/shared/icon';
import { ThemeStore, Notifications } from './app/shared/state';
import { visible, enabled } from './app/core/navigation';
const routes: Routes = [
  { path: 'login', loadComponent: () => import('./app/features/login') },
  ...enabled.map((p) => ({
    path: p.path,
    title: p.title + ' · Meridian',
    data: p,
    canActivate: [guard],
    loadChildren: () => import('./app/features/routes').then((m) => m.featureRoutes(p)),
  })),
  { path: '**', redirectTo: 'dashboard' },
];
@Component({
  selector: 'sales-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Brand, Icon],
  host: { '[class.dark]': 'theme.dark()', '(document:keydown.escape)': 'theme.menuOpen(false)' },
  template: ` @if (auth.user(); as user) {
      <a class="skip" href="#content">Skip navigation</a>
      <header class="mobile">
        <brand-mark /><button aria-label="Toggle navigation" (click)="theme.menuOpen(!theme.menu())">
          <ui-icon name="Menu" />
        </button>
      </header>
      @if (theme.menu()) {
        <button class="scrim" aria-label="Close navigation" (click)="theme.menuOpen(false)"></button>
      }
      <aside [class.open]="theme.menu()">
        <header>
          <brand-mark /><button class="icon close" aria-label="Close" (click)="theme.menuOpen(false)">
            <ui-icon name="X" />
          </button>
        </header>
        <nav>
          @for (p of nav(); track p.path; let i = $index) {
            @if (nav()[i - 1]?.section !== p.section) {
              <h3>{{ p.section }}</h3>
            }
            <a
              [routerLink]="'/' + p.path"
              routerLinkActive="active"
              ariaCurrentWhenActive="page"
              (click)="theme.menuOpen(false)"
              ><ui-icon [name]="p.icon" />{{ p.title }}</a
            >
          }
        </nav>
        <footer>
          <button (click)="theme.toggle()">
            <ui-icon [name]="theme.dark() ? 'Sun' : 'Moon'" />{{ theme.dark() ? 'Light' : 'Dark' }} mode
          </button>
          <div class="identity">
            <b>{{ user.email[0].toUpperCase() }}</b>
            <div>
              {{ user.email }}<span>{{ user.role.replaceAll('_', ' ') }}</span>
            </div>
            <button class="icon" aria-label="Sign out" title="Sign out" (click)="auth.logout()">
              <ui-icon name="LogOut" />
            </button>
          </div>
        </footer>
      </aside>
    }
    @if (note.message()) {
      <div class="notice" role="status">
        {{ note.message() }}
        <button class="icon" aria-label="Dismiss" (click)="note.show('')"><ui-icon name="X" /></button>
      </div>
    }
    <div id="content" tabindex="-1" [class.work]="auth.isAuthenticated()"><router-outlet /></div>`,
})
class Root {
  theme = inject(ThemeStore);
  note = inject(Notifications);
  auth = inject(AuthStore);
  nav = computed(() => (this.auth.role() ? visible(this.auth.role()!) : []));
  constructor() {
    inject(Router)
      .events.pipe(takeUntilDestroyed())
      .subscribe((e) => {
        if (e instanceof NavigationEnd) {
          this.theme.menuOpen(false);
          document.getElementById('content')?.focus();
          window.scrollTo(0, 0);
        }
      });
  }
}
bootstrapApplication(Root, {
  providers: [
    provideZonelessChangeDetection(),
    provideHttpClient(withXhr(), withInterceptors([errorInterceptor, authInterceptor])),
    provideRouter(routes),
  ],
});
