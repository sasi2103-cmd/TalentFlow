import { Component, inject } from '@angular/core';
import { AuthService } from './auth';

// Small "signed in as ... Sign out" chip. Fixed to the top-right so it can be dropped into any template.
@Component({
  selector: 'app-userbar',
  template: `
    @if (auth.user(); as u) {
      <div class="chip">
        <span>{{ u.name }} <small>({{ u.role }})</small></span>
        <button (click)="auth.logout()">Sign out</button>
      </div>
    }
  `,
  styles: `
    .chip { position:fixed; top:14px; right:18px; z-index:900; display:flex; align-items:center; gap:10px; background:#fff; border:1px solid #e5e7eb; border-radius:99px; padding:5px 6px 5px 14px; font-size:13px; box-shadow:0 2px 8px rgba(15,23,42,.08); }
    small { color:#64748b; }
    button { border:0; background:#d71920; color:#fff; border-radius:99px; padding:5px 12px; cursor:pointer; font-size:12px; }
  `,
})
export class Userbar {
  auth = inject(AuthService);
}
