import { Component, inject } from '@angular/core';
import { AuthService } from './auth';

// Temporary landing page for candidates and vendors until their portals are built.
@Component({
  selector: 'app-portal',
  template: `
    <section class="box">
      <h2>Welcome, {{ auth.user()?.name }}</h2>
      <p>
        You are signed in as a <b>{{ auth.user()?.role }}</b>
        @if (auth.user()?.vendor_name) { for <b>{{ auth.user()?.vendor_name }}</b> }.
      </p>
      <p class="hint">
        Your portal is being built. Soon you will be able to
        @if (auth.user()?.role === 'vendor') {
          see open requirements, submit several candidate profiles for each one and follow their status.
        } @else {
          see active requirements, apply to more than one and follow the status of each application.
        }
      </p>
      <button class="out" (click)="auth.logout()">Sign out</button>
    </section>
  `,
  styles: `
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:20px; max-width:640px; margin:24px auto; }
    .hint { color:#64748b; font-size:14px; }
    .out { padding:8px 14px; border:1px solid #cbd5e1; background:#fff; border-radius:8px; cursor:pointer; }
  `,
})
export class Portal {
  auth = inject(AuthService);
}
