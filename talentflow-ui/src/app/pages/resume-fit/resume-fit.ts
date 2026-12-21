import { Component, inject, signal, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { Api, Resume } from '../../api';

interface FitResult {
  requirement_id: number;
  title: string;
  location: string;
  required_experience: number;
  openings: number;
  score: number;
  skill_score: number;
  exp_score: number;
  loc_score: number;
  matched_skills: string[];
  missing_skills: string[];
}

interface FitResponse {
  resume: { id: number; name: string; email: string; phone: string; experience_years: number };
  results: FitResult[];
}

@Component({
  selector: 'app-resume-fit',
  imports: [FormsModule],
  template: `
    <h2>Resume fit: one resume vs all requirements</h2>

    <section class="box">
      <select [ngModel]="selectedId()" (ngModelChange)="select($event)">
        <option [ngValue]="null">Select a resume…</option>
        @for (r of resumes(); track r.id) {
          <option [ngValue]="r.id">{{ r.name }} ({{ r.email || r.filename }})</option>
        }
      </select>
    </section>

    @if (loading()) { <p>Checking…</p> }
    @if (error()) { <p class="err">{{ error() }}</p> }

    @if (data(); as d) {
      <div class="cand">
        <strong>{{ d.resume.name }}</strong>
        <span class="muted">{{ d.resume.email }} · {{ d.resume.phone }} · {{ d.resume.experience_years }} yrs experience</span>
      </div>

      @if (d.results.length) {
        <div class="grid">
          <div class="card"><span>{{ d.results.length }}</span>Requirements checked</div>
          <div class="card"><span>{{ strong(d) }}</span>Strong fits (70%+)</div>
          <div class="card best">
            <span>{{ d.results[0].score }}%</span>
            Best fit: {{ d.results[0].title }}
          </div>
        </div>

        <table>
          <thead>
            <tr><th>Requirement</th><th>Fit</th><th>Skills</th><th>Exp</th><th>Location</th></tr>
          </thead>
          <tbody>
            @for (x of d.results; track x.requirement_id) {
              <tr>
                <td>
                  <strong>{{ x.title }}</strong>
                  <div class="muted">{{ x.location || 'any location' }} · needs {{ x.required_experience }} yrs</div>
                  <div>
                    @for (s of x.matched_skills; track s) { <span class="chip hit">{{ s }}</span> }
                    @for (s of x.missing_skills; track s) { <span class="chip miss">{{ s }}</span> }
                  </div>
                </td>
                <td class="nowrap">
                  <div class="barbg"><div [class]="level(x.score)" [style.width.%]="x.score"></div></div>
                  <strong>{{ x.score }}%</strong>
                </td>
                <td>{{ x.skill_score }}%</td>
                <td>{{ x.exp_score }}%</td>
                <td>{{ x.loc_score }}%</td>
              </tr>
            }
          </tbody>
        </table>
        <p class="hint">Green chips are skills found in the resume; red chips are required skills not found.</p>
      } @else {
        <p class="hint">No requirements yet. Add some on the Requirements page.</p>
      }
    } @else if (!loading() && !error()) {
      <p class="hint">Pick a resume to see how well it fits every requirement.</p>
    }
  `,
  styles: `
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:20px; }
    select { width:100%; padding:8px; border:1px solid #cbd5e1; border-radius:6px; }
    .cand { display:flex; flex-direction:column; gap:2px; margin-bottom:14px; font-size:18px; }
    .muted, .hint { color:#64748b; font-size:13px; }
    .err { color:#b91c1c; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:12px; }
    .card { background:#f3f4f6; border-radius:10px; padding:14px; color:#475569; font-size:13px; }
    .card span { display:block; font-size:24px; font-weight:700; color:#0f172a; }
    .card.best { background:#dcfce7; }
    table { width:100%; border-collapse:collapse; margin-top:12px; background:#fff; }
    th, td { text-align:left; padding:8px; border-bottom:1px solid #e5e7eb; vertical-align:top; }
    .nowrap { white-space:nowrap; }
    .barbg { width:110px; height:8px; background:#e5e7eb; border-radius:4px; overflow:hidden; display:inline-block; margin-right:6px; }
    .barfill { height:100%; } .high { background:#16a34a; } .mid { background:#f59e0b; } .low { background:#dc2626; }
    .chip { display:inline-block; padding:2px 8px; margin:3px 4px 0 0; border-radius:10px; font-size:12px; }
    .chip.hit { background:#dcfce7; color:#166534; } .chip.miss { background:#fee2e2; color:#991b1b; }
  `,
})
export class ResumeFit implements OnInit {
  private api = inject(Api);
  private http = inject(HttpClient);

  resumes = signal<Resume[]>([]);
  selectedId = signal<number | null>(null);
  data = signal<FitResponse | null>(null);
  loading = signal(false);
  error = signal('');

  ngOnInit() {
    this.api.getResumes().subscribe({
      next: (r) => this.resumes.set(r),
      error: () => this.error.set('Could not load resumes. Is the backend running?'),
    });
  }

  select(id: number | null) {
    this.selectedId.set(id);
    this.data.set(null);
    this.error.set('');
    if (!id) return;
    this.loading.set(true);
    this.http.get<FitResponse>(`http://127.0.0.1:8000/api/resumes/${id}/fit`).subscribe({
      next: (d) => {
        this.data.set(d);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Could not check this resume. See the backend terminal.');
        this.loading.set(false);
      },
    });
  }

  strong(d: FitResponse) {
    return d.results.filter((x) => x.score >= 70).length;
  }

  level(score: number) {
    return score >= 70 ? 'barfill high' : score >= 40 ? 'barfill mid' : 'barfill low';
  }
}
