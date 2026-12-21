import { Component, inject, signal, OnInit } from '@angular/core';
import { Router, NavigationEnd, RouterOutlet, RouterLink, RouterLinkActive } from '@angular/router';
import { filter } from 'rxjs';
import { Api, Stats } from './api';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <header class="top">
      <div class="top-in">
        <a class="brand" routerLink="/dashboard">
          <span class="logo">T</span>
          <span>TalentFlow</span>
        </a>
        <nav class="menu" aria-label="Main navigation">
          <a routerLink="/dashboard" routerLinkActive="active">Dashboard</a>
          <a routerLink="/customers" routerLinkActive="active">Customers</a>
          <a routerLink="/requirements" routerLinkActive="active">Requirements</a>
          <a routerLink="/resumes" routerLinkActive="active">Resumes</a>
          <a routerLink="/matches" routerLinkActive="active">Matches</a>
          <a routerLink="/resume-fit" routerLinkActive="active">Resume Fit</a>
        </nav>
      </div>
    </header>

    <div class="shell">
      <aside class="side">
        <div class="card profile">
          <div class="avatar">TF</div>
          <h3>Talent Acquisition</h3>
          <p class="muted">Recruitment workspace</p>
          <a class="btn" routerLink="/requirements">+ New requirement</a>
        </div>

        <div class="card pipeline">
          <h4>Pipeline</h4>
          @if (stats(); as s) {
            <a routerLink="/requirements"><span>Requirements</span><b>{{ s.requirements }}</b></a>
            <a routerLink="/resumes"><span>Resumes</span><b>{{ s.resumes }}</b></a>
            <a routerLink="/matches"><span>Matches</span><b>{{ s.matches }}</b></a>
            <a routerLink="/dashboard"><span>Interviews</span><b>{{ s.interviews }}</b></a>
          } @else {
            <p class="muted">Loadingâ€¦</p>
          }
        </div>
      </aside>

      <main class="main">
        <router-outlet />
      </main>
    </div>
  `,
  styles: `
    :host {
      display: block;
      width: 100%;
      min-width: 0;
    }

    .top {
      position: sticky;
      top: 0;
      z-index: 100;
      width: 100%;
      background: #fff;
      border-bottom: 1px solid var(--line);
      box-shadow: 0 2px 8px rgba(0,0,0,.06);
    }

    .top-in {
      width: 100%;
      max-width: none;
      margin: 0;
      padding: 0 12px;
      min-height: 66px;
      display: flex;
      align-items: center;
      gap: clamp(22px, 3vw, 48px);
    }

    .brand {
      display: flex;
      flex: 0 0 auto;
      align-items: center;
      gap: 10px;
      font-size: 22px;
      font-weight: 750;
      color: var(--ink);
      text-decoration: none;
      white-space: nowrap;
    }

    .logo {
      width: 34px;
      height: 34px;
      border-radius: 9px;
      background: var(--brand);
      color: #fff;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-weight: 800;
    }

    .menu {
      display: flex;
      align-items: stretch;
      gap: 4px;
      height: 66px;
      min-width: 0;
      overflow-x: auto;
      scrollbar-width: thin;
    }

    .menu a {
      display: flex;
      align-items: center;
      padding: 0 clamp(10px, 1.15vw, 18px);
      color: #374151;
      text-decoration: none;
      font-weight: 550;
      border-bottom: 3px solid transparent;
      white-space: nowrap;
      font-size: 15px;
    }

    .menu a:hover { color: var(--brand); }
    .menu a.active {
      color: var(--brand);
      border-bottom-color: var(--brand);
      font-weight: 650;
    }

    .shell {
      width: 100%;
      max-width: none;
      margin: 0;
      padding: 14px 12px 24px;
      display: grid;
      grid-template-columns: 270px minmax(0, 1fr);
      gap: 16px;
      align-items: start;
    }

    .side {
      position: sticky;
      top: 86px;
      min-width: 0;
      display: grid;
      gap: 16px;
    }

    .card {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 18px;
      min-width: 0;
    }

    .profile { text-align: center; }

    .avatar {
      width: 72px;
      height: 72px;
      margin: 0 auto 10px;
      border-radius: 50%;
      border: 3px solid var(--brand);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 22px;
      font-weight: 750;
      color: var(--brand);
      background: var(--brand-soft);
    }

    .profile h3 { margin: 0; }
    .muted { color: var(--muted); font-size: 13px; margin: 4px 0 12px; }

    .btn {
      display: inline-block;
      padding: 9px 18px;
      background: var(--brand);
      color: #fff;
      border-radius: 20px;
      text-decoration: none;
      font-weight: 650;
      font-size: 14px;
    }

    .btn:hover { background: var(--brand-dark); }
    .pipeline h4 { margin: 0 0 8px; }

    .pipeline a {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      padding: 9px 4px;
      color: var(--ink);
      text-decoration: none;
      border-top: 1px solid var(--line);
      font-size: 14px;
    }

    .pipeline a:hover { color: var(--brand); }
    .pipeline b { color: var(--brand); }

    .main {
      width: 100%;
      min-width: 0;
      max-width: none;
    }

    @media (max-width: 900px) {
      .shell {
        grid-template-columns: minmax(0, 1fr);
        padding: 14px 16px 24px;
      }
      .side { display: none; }
      .top-in { gap: 16px; }
      .brand { font-size: 18px; }
      .menu a { padding: 0 11px; font-size: 13px; }
    }

    @media (max-width: 560px) {
      .top-in {
        align-items: flex-start;
        flex-direction: column;
        gap: 0;
        padding-top: 10px;
      }
      .menu {
        width: 100%;
        height: 46px;
      }
      .shell { padding: 12px 10px 20px; }
    }
  `,
})
export class App implements OnInit {
  private api = inject(Api);
  private router = inject(Router);
  stats = signal<Stats | null>(null);

  ngOnInit() {
    this.refresh();
    // Refresh the sidebar counts after every page change.
    this.router.events
      .pipe(filter((event) => event instanceof NavigationEnd))
      .subscribe(() => this.refresh());
  }

  private refresh() {
    this.api.getStats().subscribe({
      next: (stats) => this.stats.set(stats),
      error: () => {},
    });
  }
}

