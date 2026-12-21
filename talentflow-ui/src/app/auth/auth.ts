import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient, HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, tap, throwError } from 'rxjs';

export const API_BASE = 'http://127.0.0.1:8000/api';

export type Role = 'admin' | 'recruiter' | 'candidate' | 'vendor';

export interface AuthUser {
  id: number;
  name: string;
  email: string;
  role: Role;
  vendor_id: number | null;
  vendor_name: string | null;
}

interface Session {
  token: string;
  user: AuthUser;
}

const TOKEN_KEY = 'tf_token';
const USER_KEY = 'tf_user';

function readUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  user = signal<AuthUser | null>(readUser());
  isStaff = computed(() => this.user()?.role === 'admin' || this.user()?.role === 'recruiter');

  token(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  }

  has(...roles: Role[]): boolean {
    const u = this.user();
    return !!u && roles.includes(u.role);
  }

  // where each role lands after signing in
  homeFor(role: Role): string {
    if (role === 'vendor') return '/vendor';
    return role === 'admin' || role === 'recruiter' ? '/' : '/portal';
  }

  login(email: string, password: string, role: Role) {
    return this.http
      .post<Session>(`${API_BASE}/auth/login`, { email, password, role })
      .pipe(tap((s) => this.store(s)));
  }

  register(name: string, email: string, password: string) {
    return this.http
      .post<Session>(`${API_BASE}/auth/register`, { name, email, password })
      .pipe(tap((s) => this.store(s)));
  }

  logout(redirect = true) {
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } catch {
      /* storage blocked: nothing to clear */
    }
    this.user.set(null);
    if (redirect) this.router.navigate(['/login']);
  }

  private store(s: Session) {
    try {
      localStorage.setItem(TOKEN_KEY, s.token);
      localStorage.setItem(USER_KEY, JSON.stringify(s.user));
    } catch {
      /* storage blocked: the session lasts until the page is reloaded */
    }
    this.user.set(s.user);
  }
}

// Adds the sign-in token to every call to the TalentFlow API and signs out when it is rejected.
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  if (!req.url.startsWith(API_BASE)) return next(req);
  const token = auth.token();
  const signed = token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;
  return next(signed).pipe(
    catchError((e: HttpErrorResponse) => {
      if (e.status === 401 && !req.url.includes('/auth/login')) auth.logout();
      return throwError(() => e);
    }),
  );
};

// Route guards: signed-in users only, or only the listed roles.
export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  return auth.user() ? true : inject(Router).createUrlTree(['/login']);
};

export function roleGuard(roles: Role[]): CanActivateFn {
  return () => {
    const auth = inject(AuthService);
    const router = inject(Router);
    const u = auth.user();
    if (!u) return router.createUrlTree(['/login']);
    return roles.includes(u.role) ? true : router.createUrlTree([auth.homeFor(u.role)]);
  };
}
