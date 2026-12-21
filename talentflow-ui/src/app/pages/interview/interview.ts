import { Component, computed, inject, signal, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';

const BASE = 'http://127.0.0.1:8000/api';

interface Req {
  id: number;
  req_id?: string;
  customer?: string;
  title: string;
  location: string;
}
interface ResumeRow {
  id: number;
  name: string;
  filename: string;
  experience_years: number;
}
interface Question {
  id: string;
  skill: string;
  question: string;
  answer: string;
  follow_up: string | null;
}
interface Section {
  title: string;
  hint: string;
  questions: Question[];
}
interface Guide {
  level: string;
  total: number;
  sections: Section[];
  requirement: {
    id: number; req_id?: string; customer?: string; title: string; location: string;
    experience_years: number; max_experience_years?: number;
  };
  candidate: null | {
    id: number; name: string; email: string; experience_years: number; score: number;
    matched: string[]; missing: string[];
  };
}
type NumberedQuestion = Question & { n: number };

// BEGIN print (pure function, no Angular)
function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function buildPrintHtml(g: Guide, includeAnswers: boolean, ratings: Record<string, number>): string {
  const r = g.requirement;
  let n = 0;
  const sections = g.sections
    .map((s) => {
      const qs = s.questions
        .map((q) => {
          n += 1;
          const rating = ratings[q.id];
          return (
            `<div class="q"><div class="qt"><b>${n}.</b> ${esc(q.question)} <span class="tag">${esc(q.skill)}</span></div>` +
            (q.follow_up ? `<div class="fu"><i>Follow-up:</i> ${esc(q.follow_up)}</div>` : '') +
            (includeAnswers ? `<div class="ans"><b>Good answer covers:</b> ${esc(q.answer)}</div>` : '') +
            `<div class="rate">Rating: ${[0, 1, 2].map((v) => (rating === v ? `[x] ${v}` : `[ ] ${v}`)).join('&nbsp;&nbsp;')}` +
            `&nbsp;&nbsp;&nbsp;Notes: ______________________________________________</div></div>`
          );
        })
        .join('');
      return `<h2>${esc(s.title)}</h2><p class="hint">${esc(s.hint)}</p>${qs}`;
    })
    .join('');
  const cand = g.candidate
    ? `<p><b>Candidate:</b> ${esc(g.candidate.name)} (${g.candidate.experience_years} yrs, match score ${g.candidate.score})<br>` +
      `<b>Matched:</b> ${esc(g.candidate.matched.join(', ') || '-')}<br><b>Not found on resume:</b> ${esc(g.candidate.missing.join(', ') || '-')}</p>`
    : '';
  return (
    `<!DOCTYPE html><html><head><meta charset="utf-8"><title>Interview guide - ${esc(r.title)}</title>` +
    `<style>body{font-family:Arial,sans-serif;max-width:850px;margin:24px auto;padding:0 16px;color:#111;font-size:13px}` +
    `h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;border-bottom:2px solid #d71920;padding-bottom:3px;margin-top:22px}` +
    `.hint{color:#555;margin:2px 0 8px}.q{margin:10px 0;padding-bottom:8px;border-bottom:1px solid #ddd;page-break-inside:avoid}` +
    `.tag{background:#eee;border-radius:4px;padding:1px 6px;font-size:11px;margin-left:6px}.fu{margin:4px 0;color:#444}` +
    `.ans{background:#f4f8f4;border-left:3px solid #2e7d32;padding:6px 8px;margin:6px 0}.rate{margin-top:6px;color:#333}` +
    `button{padding:6px 12px;margin-bottom:10px}@media print{button{display:none}}</style></head><body>` +
    `<button onclick="window.print()">Print / save as PDF</button>` +
    `<h1>Interview guide: ${esc(r.req_id || '')} ${esc(r.title)}</h1>` +
    `<p>${esc(r.customer || 'Unassigned')} | ${esc(r.location)} | Level: ${esc(g.level)} | ${g.total} questions</p>` +
    cand + sections + `</body></html>`
  );
}
// END print

@Component({
  selector: 'app-interview',
  imports: [FormsModule],
  template: `
    <h2>Interview guide</h2>
    <p class="hint">
      Pick a requirement to get interview questions with model answers. Add a candidate to focus on
      the skills missing from the resume and to verify the skills it claims.
    </p>

    <section class="box">
      <div class="controls">
        <label>Requirement
          <select [ngModel]="selReq()" (ngModelChange)="selReq.set($event)">
            <option [ngValue]="null">Select a requirement...</option>
            @for (r of reqs(); track r.id) {
              <option [ngValue]="r.id">{{ r.req_id }} {{ r.title }} ({{ r.customer || 'Unassigned' }}, {{ r.location }})</option>
            }
          </select>
        </label>
        <label>Candidate (optional)
          <select [ngModel]="selResume()" (ngModelChange)="selResume.set($event)">
            <option [ngValue]="null">No candidate - general guide</option>
            @for (c of resumes(); track c.id) {
              <option [ngValue]="c.id">{{ c.name || c.filename }} ({{ c.experience_years }} yrs)</option>
            }
          </select>
        </label>
        <label>Level
          <select [ngModel]="level()" (ngModelChange)="level.set($event)">
            <option value="auto">Auto (from experience)</option>
            <option value="junior">Junior (0-2 yrs)</option>
            <option value="mid">Mid (3-5 yrs)</option>
            <option value="senior">Senior (6-9 yrs)</option>
            <option value="lead">Lead (10+ yrs)</option>
          </select>
        </label>
        <label>Skill questions
          <select [ngModel]="maxSkills()" (ngModelChange)="maxSkills.set($event)">
            <option [ngValue]="5">5</option>
            <option [ngValue]="8">8</option>
            <option [ngValue]="10">10</option>
            <option [ngValue]="15">15</option>
          </select>
        </label>
      </div>
      <button class="primary" (click)="generate()" [disabled]="loading() || selReq() === null">
        {{ loading() ? 'Preparing...' : 'Create interview guide' }}
      </button>
      @if (error()) { <p class="err">{{ error() }}</p> }
    </section>

    @if (guide(); as g) {
      <section class="box head">
        <h3>{{ g.requirement.req_id }} {{ g.requirement.title }}</h3>
        <div class="chips">
          <span class="tag">{{ g.requirement.customer || 'Unassigned' }}</span>
          <span class="tag">{{ g.requirement.location }}</span>
          <span class="tag">Level: {{ g.level }}</span>
          <span class="tag">{{ g.total }} questions</span>
        </div>
        @if (g.candidate; as c) {
          <p><b>Candidate:</b> {{ c.name }} | {{ c.experience_years }} yrs | match score
            <span class="score" [class]="scoreClass(c.score)">{{ c.score }}</span></p>
          <div class="chips">
            @for (s of c.matched; track s) { <span class="chip">{{ s }}</span> }
            @for (s of c.missing; track s) { <span class="chip miss">{{ s }}</span> }
          </div>
          <p class="hint">Green skills appear on the resume. Red skills were not found.</p>
        }
        <div class="toolbar">
          <label class="check">
            <input type="checkbox" [ngModel]="showAnswers()" (ngModelChange)="showAnswers.set($event)" />
            Show model answers
          </label>
          <button class="small" (click)="openPrintWindow()">Open printable window</button>
          <button class="small" (click)="ratings.set({})">Reset ratings</button>
        </div>
        @if (stats(); as st) {
          <div class="fit">
            <b>Scorecard:</b> {{ st.rated }} of {{ g.total }} questions rated, {{ st.points }} of {{ st.max }} points
            ({{ st.pct }}%).
            @if (st.rated >= 5) { <b> {{ st.verdict }}</b> }
          </div>
        }
      </section>

      @for (s of numbered(); track s.title) {
        <section class="box">
          <h3>{{ s.title }}</h3>
          <p class="hint">{{ s.hint }}</p>
          @for (q of s.questions; track q.id) {
            <div class="q">
              <div class="qt"><b>{{ q.n }}.</b> {{ q.question }} <span class="tag">{{ q.skill }}</span></div>
              @if (q.follow_up) { <div class="fu"><i>Follow-up:</i> {{ q.follow_up }}</div> }
              @if (showAnswers() || revealed()[q.id]) {
                <div class="ans"><b>Good answer covers:</b> {{ q.answer }}</div>
              } @else {
                <button class="small" (click)="reveal(q.id)">Show answer</button>
              }
              <div class="rate">
                Rating:
                <button class="small" [class.on]="ratings()[q.id] === 0" (click)="rate(q.id, 0)">0 Weak</button>
                <button class="small" [class.on]="ratings()[q.id] === 1" (click)="rate(q.id, 1)">1 OK</button>
                <button class="small" [class.on]="ratings()[q.id] === 2" (click)="rate(q.id, 2)">2 Strong</button>
              </div>
            </div>
          }
        </section>
      }
    }
  `,
  styles: `
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; }
    .err { color:#b91c1c; font-size:13px; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:16px; }
    :host { display:block; max-width:100%; }
    .box { box-sizing:border-box; max-width:100%; }
    .controls { display:grid; grid-template-columns:minmax(0,2.2fr) minmax(0,2fr) minmax(0,1.3fr) minmax(0,0.9fr); gap:12px; margin-bottom:12px; align-items:end; }
    @media (max-width: 1000px) { .controls { grid-template-columns:minmax(0,1fr) minmax(0,1fr); } }
    @media (max-width: 640px) { .controls { grid-template-columns:minmax(0,1fr); } }
    label { display:flex; flex-direction:column; gap:4px; font-size:12px; color:#475569; min-width:0; }
    select { width:100%; min-width:0; box-sizing:border-box; padding:8px; border:1px solid #cbd5e1; border-radius:6px; font-size:13px; background:#fff; text-overflow:ellipsis; }
    button { cursor:pointer; }
    .primary { padding:9px 16px; background:#d71920; color:#fff; border:0; border-radius:8px; }
    button:disabled { opacity:.5; cursor:default; }
    .small { padding:4px 10px; border:1px solid #cbd5e1; background:#fff; border-radius:6px; font-size:12px; }
    .small.on { background:#d71920; border-color:#d71920; color:#fff; }
    .chips { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 10px; }
    .tag { font-size:12px; background:#f1f5f9; color:#334155; border-radius:6px; padding:2px 8px; margin-left:4px; }
    .chip { font-size:12px; background:#dcfce7; color:#166534; border-radius:99px; padding:2px 8px; }
    .chip.miss { background:#fee2e2; color:#b91c1c; }
    .score { font-weight:700; padding:2px 8px; border-radius:6px; }
    .score.good { background:#dcfce7; color:#166534; }
    .score.mid { background:#fef3c7; color:#92400e; }
    .score.low { background:#fee2e2; color:#b91c1c; }
    .toolbar { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin:8px 0; }
    .check { flex-direction:row; align-items:center; gap:6px; font-size:13px; color:#0f172a; }
    .fit { background:#fff7ed; border:1px solid #fed7aa; border-radius:8px; padding:8px 10px; font-size:13px; }
    .q { padding:10px 0; border-bottom:1px solid #e5e7eb; }
    .q:last-child { border-bottom:0; }
    .qt { font-size:14px; }
    .fu { margin:4px 0; color:#475569; font-size:13px; }
    .ans { background:#f0fdf4; border-left:3px solid #16a34a; padding:8px 10px; margin:6px 0; font-size:13px; }
    .rate { margin-top:6px; display:flex; gap:6px; align-items:center; font-size:12px; color:#475569; }
  `,
})
export class Interview implements OnInit {
  private http = inject(HttpClient);

  reqs = signal<Req[]>([]);
  resumes = signal<ResumeRow[]>([]);
  selReq = signal<number | null>(null);
  selResume = signal<number | null>(null);
  level = signal('auto');
  maxSkills = signal(10);

  guide = signal<Guide | null>(null);
  loading = signal(false);
  error = signal('');
  showAnswers = signal(false);
  revealed = signal<Record<string, boolean>>({});
  ratings = signal<Record<string, number>>({});

  numbered = computed(() => {
    const g = this.guide();
    if (!g) return [] as { title: string; hint: string; questions: NumberedQuestion[] }[];
    let n = 0;
    return g.sections.map((s) => ({
      title: s.title,
      hint: s.hint,
      questions: s.questions.map((q) => ({ ...q, n: ++n })),
    }));
  });

  stats = computed(() => {
    const g = this.guide();
    const r = this.ratings();
    if (!g) return null;
    const ids = g.sections.flatMap((s) => s.questions.map((q) => q.id));
    const rated = ids.filter((id) => r[id] !== undefined);
    if (!rated.length) return null;
    const points = rated.reduce((sum, id) => sum + r[id], 0);
    const max = rated.length * 2;
    const pct = Math.round((points / max) * 100);
    const verdict =
      pct >= 75 ? 'Strong: recommend the next round.' : pct >= 50 ? 'Mixed: consider a second opinion.' : 'Weak: not a fit for this role.';
    return { rated: rated.length, points, max, pct, verdict };
  });

  ngOnInit() {
    this.http.get<Req[]>(`${BASE}/requirements`).subscribe({
      next: (r) => {
        this.reqs.set(r);
        this.http.get<ResumeRow[]>(`${BASE}/resumes`).subscribe({
          next: (c) => { this.resumes.set(c); this.startFromUrl(); },
          error: () => { this.startFromUrl(); },
        });
      },
      error: () => this.error.set('Could not load requirements. Is the backend running?'),
    });
  }

  // opened from the Library page as /interview?req=ID&resume=ID
  private startFromUrl() {
    const p = new URLSearchParams(window.location.search);
    const req = Number(p.get('req'));
    const resume = Number(p.get('resume'));
    if (req) {
      this.selReq.set(req);
      if (resume) this.selResume.set(resume);
      this.generate();
    }
  }

  scoreClass(s: number): string {
    return s >= 70 ? 'good' : s >= 40 ? 'mid' : 'low';
  }

  reveal(id: string) {
    this.revealed.update((r) => ({ ...r, [id]: true }));
  }

  rate(id: string, v: number) {
    this.ratings.update((r) => {
      const next = { ...r };
      if (next[id] === v) delete next[id];
      else next[id] = v;
      return next;
    });
  }

  generate() {
    const req = this.selReq();
    if (req === null) return;
    this.error.set('');
    this.loading.set(true);
    const resume = this.selResume();
    const url =
      `${BASE}/interview/questions?requirement_id=${req}&level=${this.level()}&max_skills=${this.maxSkills()}` +
      (resume !== null ? `&resume_id=${resume}` : '');
    this.http.get<Guide>(url).subscribe({
      next: (g) => {
        this.guide.set(g);
        this.revealed.set({});
        this.ratings.set({});
        this.loading.set(false);
      },
      error: () => {
        this.error.set('Could not create the guide. Install the updated backend main.py and interview.py.');
        this.loading.set(false);
      },
    });
  }

  openPrintWindow() {
    const g = this.guide();
    if (!g) return;
    const w = window.open('', '_blank');
    if (!w) {
      this.error.set('The browser blocked the new window. Allow pop-ups for this site and try again.');
      return;
    }
    w.document.write(buildPrintHtml(g, this.showAnswers(), this.ratings()));
    w.document.close();
  }
}
