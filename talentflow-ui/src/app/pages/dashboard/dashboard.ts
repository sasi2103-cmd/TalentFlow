import { Component, inject, signal, computed, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { Api, Stats } from '../../api';

interface Profile {
  id: number;
  filename: string;
  name: string;
  email: string;
  experience_years: number;
  primary_skill: string;
  secondary_skills: string[];
  category: string;
}

const BASE = 'http://127.0.0.1:8000/api';

@Component({
  selector: 'app-dashboard',
  imports: [FormsModule],
  template: `
    <h2>Dashboard</h2>
    @if (stats(); as s) {
      <div class="grid">
        <div class="card"><span>{{ s.requirements }}</span>Requirements</div>
        <div class="card"><span>{{ s.resumes }}</span>Resumes</div>
        <div class="card"><span>{{ s.matches }}</span>Matches</div>
        <div class="card"><span>{{ s.interviews }}</span>Interviews</div>
      </div>
    } @else if (error()) {
      <p class="err">Could not reach the backend. Is uvicorn running?</p>
    } @else {
      <p>Loading…</p>
    }

    <section class="box">
      <div class="head">
        <div class="tabs">
          <button [class.on]="tab() === 'summary'" (click)="tab.set('summary')">All Profiles – Skill Summary</button>
          <button [class.on]="tab() === 'simple'" (click)="tab.set('simple')">Simple skill categorization</button>
        </div>
        <select [ngModel]="filter()" (ngModelChange)="filter.set($event)">
          <option value="">All categories</option>
          @for (c of categories(); track c) { <option [value]="c">{{ c }}</option> }
        </select>
      </div>

      @if (profileError()) { <p class="err">{{ profileError() }}</p> }

      @if (tab() === 'summary') {
        <table>
          <thead>
            <tr><th>#</th><th>Profile</th><th>Primary Skill</th><th>Secondary Skill</th><th></th></tr>
          </thead>
          <tbody>
            @for (p of filtered(); track p.id; let i = $index) {
              @if (editingId() === p.id) {
                <tr class="editing">
                  <td>{{ i + 1 }}</td>
                  <td><strong>{{ p.name }}</strong><div class="muted">{{ p.experience_years }} yrs</div></td>
                  <td>
                    <input [(ngModel)]="draft.primary" placeholder="Primary skill" />
                    <input [(ngModel)]="draft.category" placeholder="Category" />
                  </td>
                  <td><input [(ngModel)]="draft.secondary" placeholder="Comma separated skills" /></td>
                  <td class="nowrap">
                    <button (click)="save(p)">Save</button>
                    <button class="ghost" (click)="editingId.set(null)">Cancel</button>
                  </td>
                </tr>
              } @else {
                <tr>
                  <td>{{ i + 1 }}</td>
                  <td><strong>{{ p.name }} – {{ p.experience_years }} yrs</strong></td>
                  <td>
                    <strong>{{ p.primary_skill }}</strong>
                    <div class="muted">{{ p.category }}</div>
                  </td>
                  <td>
                    {{ p.secondary_skills.join(', ') }}
                    <div><span class="file">{{ p.filename }}</span></div>
                  </td>
                  <td><button class="link" (click)="edit(p)">Edit</button></td>
                </tr>
              }
            }
          </tbody>
        </table>
        @if (!filtered().length) { <p class="muted">No profiles yet. Upload resumes on the Resumes page.</p> }
      } @else {
        <ul class="simple">
          @for (p of filtered(); track p.id) {
            <li><strong>{{ p.name }}</strong> → {{ p.category }}</li>
          }
        </ul>
        @if (!filtered().length) { <p class="muted">No profiles yet. Upload resumes on the Resumes page.</p> }
        <div class="counts">
          @for (c of counts(); track c.name) {
            <span class="chip">{{ c.name }}: {{ c.count }}</span>
          }
        </div>
      }
      <p class="muted">Skills and categories are detected from resume text. Click Edit to correct any of them.</p>
    </section>
  `,
  styles: `
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:16px; margin-bottom:24px; }
    .card { background:#f3f4f6; border-radius:10px; padding:20px; color:#475569; }
    .card span { display:block; font-size:32px; font-weight:700; color:#0f172a; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; }
    .head { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:12px; }
    .tabs { display:flex; gap:8px; flex-wrap:wrap; }
    .tabs button { background:#e5e7eb; color:#334155; }
    .tabs button.on { background:#2b2b2b; color:#fff; }
    select { padding:6px 8px; border:1px solid #cbd5e1; border-radius:6px; }
    button { padding:6px 12px; background:#d71920; color:#fff; border:0; border-radius:6px; cursor:pointer; }
    button.ghost { background:#e5e7eb; color:#334155; }
    button.link { background:none; color:#d71920; padding:0; }
    table { width:100%; border-collapse:collapse; }
    th, td { text-align:left; padding:10px 8px; border-bottom:1px solid #e5e7eb; vertical-align:top; }
    td input { width:100%; padding:6px; margin-bottom:4px; border:1px solid #cbd5e1; border-radius:6px; box-sizing:border-box; }
    tr.editing { background:#fffbeb; }
    .nowrap { white-space:nowrap; }
    .muted { color:#64748b; font-size:13px; }
    .file { display:inline-block; margin-top:4px; padding:2px 8px; background:#f3f4f6; border-radius:10px; font-size:12px; color:#64748b; }
    .simple { list-style:disc; padding-left:22px; line-height:1.9; }
    .counts { margin-top:12px; }
    .chip { display:inline-block; padding:2px 10px; margin:2px 6px 2px 0; border-radius:10px; font-size:12px; background:#fde8e8; color:#9b1c1c; }
    .err { color:#b91c1c; }
  `,
})
export class Dashboard implements OnInit {
  private api = inject(Api);
  private http = inject(HttpClient);

  stats = signal<Stats | null>(null);
  error = signal(false);
  profiles = signal<Profile[]>([]);
  profileError = signal('');
  tab = signal<'summary' | 'simple'>('summary');
  filter = signal('');
  editingId = signal<number | null>(null);
  draft = { primary: '', secondary: '', category: '' };

  categories = computed(() =>
    [...new Set(this.profiles().map((p) => p.category).filter(Boolean))].sort(),
  );
  filtered = computed(() =>
    this.profiles().filter((p) => !this.filter() || p.category === this.filter()),
  );
  counts = computed(() => {
    const m = new Map<string, number>();
    this.filtered().forEach((p) => m.set(p.category, (m.get(p.category) ?? 0) + 1));
    return [...m.entries()].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);
  });

  ngOnInit() {
    this.api.getStats().subscribe({
      next: (s) => this.stats.set(s),
      error: () => this.error.set(true),
    });
    this.loadProfiles();
  }

  loadProfiles() {
    this.http.get<Profile[]>(`${BASE}/profiles`).subscribe({
      next: (p) => {
        this.profiles.set(p);
        this.profileError.set('');
      },
      error: () => this.profileError.set('Could not load profiles. Check the backend terminal.'),
    });
  }

  edit(p: Profile) {
    this.draft = {
      primary: p.primary_skill,
      secondary: p.secondary_skills.join(', '),
      category: p.category,
    };
    this.editingId.set(p.id);
  }

  save(p: Profile) {
    this.http
      .patch(`${BASE}/profiles/${p.id}`, {
        primary_skill: this.draft.primary,
        secondary_skills: this.draft.secondary,
        category: this.draft.category,
      })
      .subscribe({
        next: () => {
          this.editingId.set(null);
          this.loadProfiles();
        },
        error: () => this.profileError.set('Save failed. Check the backend terminal.'),
      });
  }
}
