import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService, Role } from './auth';

interface RoleCard {
  id: Role;
  label: string;
  hint: string;
}

@Component({
  selector: 'app-login',
  imports: [FormsModule],
  template: `
    <div class="screen">
      <div class="card">
        <div class="brand"><span class="logo">T</span><span class="name">TalentFlow</span></div>
        <h2>{{ mode() === 'register' ? 'Create your candidate account' : 'Sign in' }}</h2>
        <p class="hint">Choose how you use TalentFlow.</p>

        <div class="roles">
          @for (r of roles; track r.id) {
            <button type="button" class="role" [class.on]="role() === r.id" (click)="pick(r.id)">
              <b>{{ r.label }}</b>
              <small>{{ r.hint }}</small>
            </button>
          }
        </div>

        <form (ngSubmit)="submit()">
          @if (mode() === 'register') {
            <label>Full name
              <input name="name" [(ngModel)]="name" autocomplete="name" />
            </label>
          }
          <label>Email
            <input name="email" type="email" [(ngModel)]="email" autocomplete="username" />
          </label>
          <label>Password
            <span class="pw">
              <input name="password" [type]="show() ? 'text' : 'password'" [(ngModel)]="password"
                     [autocomplete]="mode() === 'register' ? 'new-password' : 'current-password'" />
              <button type="button" class="eye" (click)="show.set(!show())">{{ show() ? 'Hide' : 'Show' }}</button>
            </span>
          </label>
          @if (mode() === 'register') {
            <p class="hint">At least 8 characters, with a letter and a number.</p>
          }
          @if (error()) { <p class="err">{{ error() }}</p> }
          <button class="go" type="submit" [disabled]="busy()">
            {{ busy() ? 'Please wait...' : mode() === 'register' ? 'Create account' : 'Sign in as ' + roleLabel() }}
          </button>
        </form>

        @if (role() === 'candidate') {
          <p class="switch">
            @if (mode() === 'signin') {
              New here? <button type="button" class="link" (click)="mode.set('register')">Create a candidate account</button>
            } @else {
              Already registered? <button type="button" class="link" (click)="mode.set('signin')">Sign in</button>
            }
          </p>
        } @else {
          <p class="hint">Admin, recruiter and vendor accounts are created by an administrator.</p>
        }
      </div>
    </div>
  `,
  styles: `
    .screen { position:fixed; inset:0; z-index:5000; background:#f3f4f6; display:flex; align-items:center; justify-content:center; padding:16px; overflow:auto; }
    .card { background:#fff; border:1px solid #e5e7eb; border-radius:16px; padding:28px; width:min(520px,100%); box-sizing:border-box; box-shadow:0 10px 30px rgba(15,23,42,.08); }
    .brand { display:flex; align-items:center; gap:10px; margin-bottom:14px; }
    .logo { width:34px; height:34px; border-radius:8px; background:#d71920; color:#fff; font-weight:700; display:flex; align-items:center; justify-content:center; }
    .name { font-size:22px; font-weight:700; }
    h2 { margin:6px 0 2px; }
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; }
    .roles { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin:10px 0 14px; }
    .role { text-align:left; border:1px solid #cbd5e1; background:#fff; border-radius:10px; padding:10px 12px; cursor:pointer; display:flex; flex-direction:column; gap:2px; min-width:0; }
    .role small { color:#64748b; font-size:12px; }
    .role.on { border-color:#d71920; background:#fde8e9; }
    form { display:grid; gap:10px; }
    label { display:flex; flex-direction:column; gap:4px; font-size:13px; color:#475569; }
    input { width:100%; box-sizing:border-box; padding:10px; border:1px solid #cbd5e1; border-radius:8px; font-size:14px; }
    .pw { position:relative; display:block; }
    .pw input { padding-right:64px; }
    .eye { position:absolute; right:6px; top:6px; border:0; background:none; color:#d71920; cursor:pointer; padding:4px 8px; }
    .go { padding:11px; background:#d71920; color:#fff; border:0; border-radius:8px; font-size:14px; cursor:pointer; }
    .go:disabled { opacity:.6; cursor:default; }
    .err { color:#b91c1c; font-size:13px; margin:0; }
    .switch { font-size:13px; color:#475569; margin:14px 0 0; }
    .link { background:none; border:0; padding:0; color:#d71920; cursor:pointer; text-decoration:underline; font:inherit; }
    @media (max-width:480px) { .roles { grid-template-columns:1fr; } }
  `,
})
export class Login {
  private auth = inject(AuthService);
  private router = inject(Router);

  roles: RoleCard[] = [
    { id: 'admin', label: 'Admin', hint: 'Everything, plus users, vendors and reports' },
    { id: 'recruiter', label: 'Recruiter', hint: 'Upload resumes and requirements, review and comment' },
    { id: 'candidate', label: 'Candidate', hint: 'Find roles and apply' },
    { id: 'vendor', label: 'Vendor', hint: 'View requirements, submit profiles, track status' },
  ];
  role = signal<Role>('recruiter');
  mode = signal<'signin' | 'register'>('signin');
  show = signal(false);
  busy = signal(false);
  error = signal('');
  name = '';
  email = '';
  password = '';

  constructor() {
    const u = this.auth.user();
    if (u) this.router.navigateByUrl(this.auth.homeFor(u.role));
  }

  roleLabel(): string {
    return this.roles.find((r) => r.id === this.role())?.label ?? '';
  }

  pick(r: Role) {
    this.role.set(r);
    if (r !== 'candidate') this.mode.set('signin');
    this.error.set('');
  }

  submit() {
    this.error.set('');
    const email = this.email.trim();
    if (!email || !this.password) {
      this.error.set('Enter your email and password.');
      return;
    }
    if (this.mode() === 'register' && !this.name.trim()) {
      this.error.set('Enter your name.');
      return;
    }
    this.busy.set(true);
    const call =
      this.mode() === 'register'
        ? this.auth.register(this.name.trim(), email, this.password)
        : this.auth.login(email, this.password, this.role());
    call.subscribe({
      next: (s) => {
        this.busy.set(false);
        this.password = '';
        this.router.navigateByUrl(this.auth.homeFor(s.user.role));
      },
      error: (e) => {
        this.busy.set(false);
        this.error.set(e.error?.detail ?? 'Could not sign in. Is the backend running?');
      },
    });
  }
}
