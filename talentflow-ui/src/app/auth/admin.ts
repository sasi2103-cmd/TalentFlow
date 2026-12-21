import { Component, computed, inject, signal, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { API_BASE } from './auth';

interface VendorStat {
  id: number; name: string; profiles: number; submissions: number; shortlisted: number; placed: number;
  rejected: number; in_review: number; avg_score: number | null; shortlist_rate: number;
}
interface AuditRow { id: number; at: string; user_name: string; role: string; action: string; detail: string; }

@Component({
  selector: 'app-admin',
  imports: [FormsModule],
  template: `
    <h2>Admin console</h2>
    <p class="hint">Vendor performance and a record of who did what. Manage accounts on the Users page.</p>
    @if (message()) { <p class="err">{{ message() }}</p> }

    <div class="cards">
      <div class="card"><b>{{ vendors().length }}</b><span>Vendor companies</span></div>
      <div class="card"><b>{{ total('submissions') }}</b><span>Vendor submissions</span></div>
      <div class="card good"><b>{{ total('shortlisted') }}</b><span>Shortlisted or further</span></div>
      <div class="card good"><b>{{ total('placed') }}</b><span>Placed</span></div>
    </div>

    <div class="tabs">
      <button [class.on]="tab() === 'vendors'" (click)="tab.set('vendors')">Vendor performance</button>
      <button [class.on]="tab() === 'audit'" (click)="tab.set('audit')">Audit log</button>
    </div>

    @if (tab() === 'vendors') {
      <section class="box">
        <div class="scroll">
          <table>
            <thead><tr><th>Vendor</th><th>Profiles</th><th>Submissions</th><th>In review</th><th>Shortlisted+</th><th>Placed</th><th>Rejected</th><th>Avg match</th><th>Shortlist rate</th></tr></thead>
            <tbody>
              @for (v of vendors(); track v.id) {
                <tr>
                  <td><b>{{ v.name }}</b></td><td>{{ v.profiles }}</td><td>{{ v.submissions }}</td><td>{{ v.in_review }}</td>
                  <td>{{ v.shortlisted }}</td><td>{{ v.placed }}</td><td>{{ v.rejected }}</td><td>{{ v.avg_score ?? '-' }}</td>
                  <td><span class="bar"><i [style.width.%]="v.shortlist_rate"></i></span> {{ v.shortlist_rate }}%</td>
                </tr>
              }
            </tbody>
          </table>
          @if (!vendors().length) { <p class="hint">No vendors yet. Add them on the Users page.</p> }
        </div>
      </section>
    }

    @if (tab() === 'audit') {
      <section class="box">
        <div class="bar2">
          <input placeholder="Search action, detail or person" [ngModel]="q()" (ngModelChange)="q.set($event)" (keyup.enter)="loadAudit()" />
          <button class="small primary" (click)="loadAudit()">Search</button>
          <button class="small" (click)="q.set(''); loadAudit()">Clear</button>
        </div>
        <div class="scroll tall">
          <table>
            <thead><tr><th>When (UTC)</th><th>Who</th><th>Role</th><th>Action</th><th>Detail</th></tr></thead>
            <tbody>
              @for (a of audit(); track a.id) {
                <tr><td>{{ a.at }}</td><td>{{ a.user_name }}</td><td>{{ a.role }}</td><td><code>{{ a.action }}</code></td><td>{{ a.detail }}</td></tr>
              }
            </tbody>
          </table>
          @if (!audit().length) { <p class="hint">No entries.</p> }
        </div>
      </section>
    }
  `,
  styles: `
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; } .err { color:#b91c1c; font-size:13px; }
    .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:14px; }
    .card { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:12px; display:flex; flex-direction:column; }
    .card b { font-size:26px; } .card span { color:#64748b; font-size:12px; } .card.good b { color:#166534; }
    .tabs { display:flex; gap:8px; margin:6px 0 12px; }
    .tabs button { padding:8px 16px; border:1px solid #cbd5e1; background:#fff; border-radius:8px; cursor:pointer; }
    .tabs button.on { background:#d71920; border-color:#d71920; color:#fff; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:16px; }
    .scroll { overflow:auto; } .scroll.tall { max-height:64vh; }
    table { width:100%; border-collapse:collapse; } th, td { text-align:left; padding:8px; border-bottom:1px solid #e5e7eb; font-size:13px; vertical-align:top; }
    th { position:sticky; top:0; background:#fff; }
    .bar { display:inline-block; width:80px; height:8px; background:#e2e8f0; border-radius:4px; overflow:hidden; vertical-align:middle; margin-right:6px; }
    .bar i { display:block; height:100%; background:#16a34a; }
    .bar2 { display:flex; gap:8px; margin-bottom:10px; flex-wrap:wrap; }
    .bar2 input { flex:1; min-width:200px; box-sizing:border-box; padding:8px; border:1px solid #cbd5e1; border-radius:6px; }
    .small { padding:6px 12px; border:1px solid #cbd5e1; background:#fff; border-radius:6px; font-size:12px; cursor:pointer; }
    .small.primary { background:#d71920; border-color:#d71920; color:#fff; } code { font-size:12px; background:#f1f5f9; padding:1px 6px; border-radius:4px; }
  `,
})
export class Admin implements OnInit {
  private http = inject(HttpClient);
  tab = signal<'vendors' | 'audit'>('vendors');
  vendors = signal<VendorStat[]>([]);
  audit = signal<AuditRow[]>([]);
  q = signal('');
  message = signal('');

  total = (key: 'submissions' | 'shortlisted' | 'placed'): number => this.vendors().reduce((n, v) => n + v[key], 0);

  ngOnInit() {
    this.http.get<VendorStat[]>(`${API_BASE}/admin/vendor-report`).subscribe({
      next: (v) => this.vendors.set(v), error: () => this.message.set('Could not load the vendor report. Install the updated backend main.py.'),
    });
    this.loadAudit();
  }

  loadAudit() {
    const url = `${API_BASE}/admin/audit?limit=300` + (this.q().trim() ? `&q=${encodeURIComponent(this.q().trim())}` : '');
    this.http.get<AuditRow[]>(url).subscribe({
      next: (a) => this.audit.set(a), error: () => this.message.set('Could not load the audit log.'),
    });
  }
}
