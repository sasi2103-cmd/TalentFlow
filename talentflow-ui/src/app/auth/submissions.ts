import { Component, computed, inject, signal, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { API_BASE, AuthService } from './auth';

interface Sub {
  id: number; requirement_id: number; resume_id: number; score: number;
  matched_skills: string[]; missing_skills: string[]; status: string; notes: string; feedback: string;
  source: string; vendor_id: number | null; vendor_name: string | null;
  submitted_at: string | null; updated_at: string | null;
  req_id: string; title: string; customer: string; req_location: string;
  candidate: string; filename: string; email: string; resume_experience: number; comment_count: number;
}
interface Cmt { id: number; author_name: string; author_role: string; body: string; visibility: string; created_at: string; }
interface Req { id: number; req_id?: string; title: string; customer?: string; }
interface ResumeRow { id: number; name: string; filename: string; vendor?: string | null; }

const STATUSES: { id: string; label: string }[] = [
  { id: 'pending', label: 'New' }, { id: 'screening', label: 'Screening' }, { id: 'shortlisted', label: 'Shortlisted' },
  { id: 'interview', label: 'Interview' }, { id: 'offered', label: 'Offered' }, { id: 'placed', label: 'Placed' },
  { id: 'on_hold', label: 'On hold' }, { id: 'rejected', label: 'Rejected' }, { id: 'withdrawn', label: 'Withdrawn' },
];

@Component({
  selector: 'app-submissions',
  imports: [FormsModule],
  template: `
    <h2>Profile review</h2>
    <p class="hint">Vendor submissions and any profile you open for review. Check the match, set the status and comment on each profile.</p>
    @if (message()) { <p class="msg" [class.err]="isError()">{{ message() }}</p> }

    <section class="box">
      <div class="filters">
        <select [ngModel]="fReq()" (ngModelChange)="fReq.set($event); reload()">
          <option [ngValue]="null">All requirements</option>
          @for (r of reqs(); track r.id) { <option [ngValue]="r.id">{{ r.req_id }} {{ r.title }}</option> }
        </select>
        <select [ngModel]="fVendor()" (ngModelChange)="fVendor.set($event); reload()">
          <option [ngValue]="null">All sources</option>
          @for (v of vendorOptions(); track v.id) { <option [ngValue]="v.id">Vendor: {{ v.name }}</option> }
        </select>
        <select [ngModel]="fStatus()" (ngModelChange)="fStatus.set($event); reload()">
          <option value="">Any status</option>
          @for (s of statuses; track s.id) { <option [value]="s.id">{{ s.label }}</option> }
        </select>
        <label class="check"><input type="checkbox" [ngModel]="showAll()" (ngModelChange)="showAll.set($event); reload()" /> Show every scored pair</label>
      </div>
      <details class="add">
        <summary>Open another profile for review</summary>
        <div class="addrow">
          <select [ngModel]="addReq()" (ngModelChange)="addReq.set($event)">
            <option [ngValue]="null">Requirement...</option>
            @for (r of reqs(); track r.id) { <option [ngValue]="r.id">{{ r.req_id }} {{ r.title }}</option> }
          </select>
          <select [ngModel]="addResume()" (ngModelChange)="addResume.set($event)">
            <option [ngValue]="null">Profile...</option>
            @for (c of resumes(); track c.id) { <option [ngValue]="c.id">{{ c.name || c.filename }}{{ c.vendor ? ' (' + c.vendor + ')' : '' }}</option> }
          </select>
          <button class="small primary" [disabled]="addReq() === null || addResume() === null" (click)="openForReview()">Open</button>
        </div>
      </details>
    </section>

    <div class="split">
      <section class="box list">
        <p class="hint">{{ subs().length }} profile(s)</p>
        <div class="rows">
          @for (s of subs(); track s.id) {
            <button class="row" [class.sel]="sel()?.id === s.id" (click)="select(s)">
              <span class="top"><b>{{ s.candidate || s.filename }}</b>
                <span class="score" [class]="tone(s.score)">{{ s.score }}</span></span>
              <small>{{ s.req_id }} {{ s.title }}</small>
              <small>{{ s.vendor_name ? 'Vendor: ' + s.vendor_name : 'Direct' }} | <span class="pill" [class]="'st-' + s.status">{{ label(s.status) }}</span>
                @if (s.comment_count) { | {{ s.comment_count }} comment(s) }</small>
            </button>
          }
          @if (!subs().length) { <p class="hint">Nothing to review yet. Vendor submissions appear here automatically.</p> }
        </div>
      </section>

      <section class="box">
        @if (sel(); as s) {
          <h3>{{ s.candidate || s.filename }}</h3>
          <p class="hint">{{ s.req_id }} {{ s.title }} | {{ s.customer || 'Unassigned' }} | {{ s.req_location }}
            | {{ s.vendor_name ? 'Submitted by ' + s.vendor_name : 'Direct profile' }}</p>
          <div class="chips">
            <span class="score" [class]="tone(s.score)">Match {{ s.score }}</span>
            @for (m of s.matched_skills; track m) { <span class="chip">{{ m }}</span> }
            @for (m of s.missing_skills; track m) { <span class="chip miss">{{ m }}</span> }
          </div>
          <div class="actions">
            <button class="small" (click)="toggleResume()">{{ resumeText() === null ? 'Read resume' : 'Hide resume' }}</button>
            <a class="small" [href]="'/interview?req=' + s.requirement_id + '&amp;resume=' + s.resume_id" target="_blank">Interview guide</a>
          </div>
          @if (resumeText() !== null) { <pre class="text">{{ resumeText() }}</pre> }

          <h4>Status</h4>
          <div class="statusrow">
            <select [ngModel]="s.status" (ngModelChange)="setStatus(s, $event)">
              @for (o of statuses; track o.id) { <option [value]="o.id">{{ o.label }}</option> }
            </select>
            <button class="small" (click)="setStatus(s, 'shortlisted')">Shortlist</button>
            <button class="small" (click)="setStatus(s, 'rejected')">Reject</button>
          </div>

          @if (s.vendor_id) {
            <h4>Message to the vendor <small>(they see this)</small></h4>
            <textarea rows="2" [ngModel]="feedback()" (ngModelChange)="feedback.set($event)" placeholder="For example: please confirm notice period and expected CTC."></textarea>
            <button class="small" (click)="saveFeedback(s)">Save message</button>
          }

          <h4>Comments</h4>
          <div class="thread">
            @for (c of comments(); track c.id) {
              <div class="cmt" [class.shared]="c.visibility === 'vendor'">
                <div class="meta"><b>{{ c.author_name }}</b> ({{ c.author_role }}) | {{ c.created_at }}
                  <span class="vis">{{ c.visibility === 'vendor' ? 'Shared with vendor' : 'Internal only' }}</span></div>
                <div>{{ c.body }}</div>
              </div>
            }
            @if (!comments().length) { <p class="hint">No comments yet.</p> }
          </div>
          <textarea rows="3" [ngModel]="draft()" (ngModelChange)="draft.set($event)" placeholder="Write a comment on this profile..."></textarea>
          <div class="statusrow">
            <label class="check"><input type="radio" name="vis" value="internal" [ngModel]="visibility()" (ngModelChange)="visibility.set($event)" /> Internal only</label>
            <label class="check" [class.dim]="!s.vendor_id"><input type="radio" name="vis" value="vendor" [disabled]="!s.vendor_id" [ngModel]="visibility()" (ngModelChange)="visibility.set($event)" /> Share with vendor</label>
            <button class="small primary" [disabled]="!draft().trim()" (click)="addComment(s)">Add comment</button>
          </div>
        } @else {
          <p class="hint">Select a profile on the left to review it.</p>
        }
      </section>
    </div>
  `,
  styles: `
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; } .msg { font-size:13px; color:#166534; } .err { color:#b91c1c; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:16px; }
    .filters { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:8px; align-items:center; }
    select, textarea { width:100%; min-width:0; box-sizing:border-box; padding:8px; border:1px solid #cbd5e1; border-radius:6px; font:inherit; font-size:13px; background:#fff; }
    textarea { margin:4px 0; resize:vertical; }
    .check { display:flex; gap:6px; align-items:center; font-size:13px; } .check.dim { opacity:.5; }
    .add { margin-top:10px; font-size:13px; } .addrow { display:grid; grid-template-columns:1fr 1fr auto; gap:8px; margin-top:8px; }
    .split { display:grid; grid-template-columns:minmax(260px,380px) minmax(0,1fr); gap:16px; align-items:start; }
    @media (max-width:950px) { .split { grid-template-columns:1fr; } }
    .rows { display:flex; flex-direction:column; gap:4px; max-height:66vh; overflow:auto; }
    .row { text-align:left; padding:8px 10px; border:1px solid transparent; background:none; border-radius:8px; cursor:pointer; display:flex; flex-direction:column; gap:2px; }
    .row:hover { background:#f8fafc; } .row.sel { background:#fde8e9; border-color:#d71920; } .row small { color:#64748b; }
    .top { display:flex; justify-content:space-between; gap:8px; }
    .score { font-weight:700; padding:2px 8px; border-radius:6px; font-size:12px; }
    .score.good { background:#dcfce7; color:#166534; } .score.mid { background:#fef3c7; color:#92400e; } .score.low { background:#fee2e2; color:#b91c1c; }
    .pill { font-size:11px; border-radius:99px; padding:1px 8px; background:#e0f2fe; color:#075985; }
    .pill.st-shortlisted, .pill.st-offered, .pill.st-placed { background:#dcfce7; color:#166534; } .pill.st-rejected { background:#fee2e2; color:#b91c1c; }
    .pill.st-interview { background:#fef3c7; color:#92400e; } .pill.st-withdrawn, .pill.st-on_hold { background:#f1f5f9; color:#64748b; }
    .chips { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 10px; align-items:center; }
    .chip { font-size:12px; background:#dcfce7; color:#166534; border-radius:99px; padding:2px 8px; } .chip.miss { background:#fee2e2; color:#b91c1c; }
    .small { padding:4px 10px; border:1px solid #cbd5e1; background:#fff; border-radius:6px; font-size:12px; cursor:pointer; margin-right:4px; text-decoration:none; color:#0f172a; display:inline-block; }
    .small.primary { background:#d71920; border-color:#d71920; color:#fff; } button:disabled { opacity:.45; cursor:default; }
    .actions { display:flex; gap:6px; margin-bottom:8px; } .statusrow { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
    .statusrow select { width:auto; min-width:160px; } h4 { margin:14px 0 6px; } h4 small { font-weight:400; color:#64748b; }
    pre.text { white-space:pre-wrap; background:#f8fafc; border:1px solid #e5e7eb; border-radius:8px; padding:10px; max-height:260px; overflow:auto; font-family:inherit; font-size:13px; }
    .thread { display:grid; gap:6px; margin-bottom:6px; }
    .cmt { background:#f8fafc; border-left:3px solid #94a3b8; border-radius:6px; padding:6px 10px; font-size:13px; }
    .cmt.shared { border-left-color:#d71920; background:#fff7f7; } .meta { color:#64748b; font-size:12px; margin-bottom:2px; }
    .vis { margin-left:8px; font-size:11px; background:#e2e8f0; border-radius:99px; padding:1px 8px; }
  `,
})
export class Submissions implements OnInit {
  private http = inject(HttpClient);
  auth = inject(AuthService);
  statuses = STATUSES;

  subs = signal<Sub[]>([]);
  sel = signal<Sub | null>(null);
  comments = signal<Cmt[]>([]);
  resumeText = signal<string | null>(null);
  reqs = signal<Req[]>([]);
  resumes = signal<ResumeRow[]>([]);
  message = signal('');
  isError = signal(false);

  fReq = signal<number | null>(null);
  fVendor = signal<number | null>(null);
  fStatus = signal('');
  showAll = signal(false);
  addReq = signal<number | null>(null);
  addResume = signal<number | null>(null);

  // opened from the Matches page as /submissions?match=ID
  private pendingMatch: number | null = Number(new URLSearchParams(window.location.search).get('match')) || null;

  draft = signal('');
  visibility = signal('internal');
  feedback = signal('');

  vendorOptions = computed(() => {
    const seen = new Map<number, string>();
    this.subs().forEach((s) => { if (s.vendor_id && s.vendor_name) seen.set(s.vendor_id, s.vendor_name); });
    return [...seen.entries()].map(([id, name]) => ({ id, name }));
  });

  ngOnInit() {
    this.http.get<Req[]>(`${API_BASE}/requirements`).subscribe({ next: (r) => this.reqs.set(r), error: () => {} });
    this.http.get<ResumeRow[]>(`${API_BASE}/resumes`).subscribe({ next: (r) => this.resumes.set(r), error: () => {} });
    this.reload();
  }

  label(s: string): string { return STATUSES.find((x) => x.id === s)?.label ?? s; }
  tone(n: number): string { return n >= 65 ? 'good' : n >= 40 ? 'mid' : 'low'; }
  private ok(t: string) { this.isError.set(false); this.message.set(t); }
  private fail(e: { error?: { detail?: string } }, fallback: string) { this.isError.set(true); this.message.set(e.error?.detail ?? fallback); }

  reload(keepId?: number) {
    let url = `${API_BASE}/submissions?scope=${this.showAll() ? 'all' : 'inbox'}`;
    if (this.fReq() !== null) url += `&requirement_id=${this.fReq()}`;
    if (this.fVendor() !== null) url += `&vendor_id=${this.fVendor()}`;
    if (this.fStatus()) url += `&status=${this.fStatus()}`;
    this.http.get<Sub[]>(url).subscribe({
      next: (rows) => {
        this.subs.set(rows);
        if (this.pendingMatch !== null) {
          const hit = rows.find((r) => r.id === this.pendingMatch);
          if (hit) { this.pendingMatch = null; this.select(hit); return; }
          if (!this.showAll()) { this.showAll.set(true); this.reload(); return; }
          this.pendingMatch = null;
        }
        const id = keepId ?? this.sel()?.id;
        const again = rows.find((r) => r.id === id) ?? null;
        if (again) this.sel.set(again);
        else if (!rows.some((r) => r.id === this.sel()?.id)) this.sel.set(null);
      },
      error: (e) => this.fail(e, 'Could not load the review list.'),
    });
  }

  select(s: Sub) {
    this.sel.set(s);
    this.resumeText.set(null);
    this.draft.set('');
    this.visibility.set('internal');
    this.feedback.set(s.feedback ?? '');
    this.loadComments(s.id);
  }

  private loadComments(id: number) {
    this.http.get<Cmt[]>(`${API_BASE}/matches/${id}/comments`).subscribe({ next: (c) => this.comments.set(c), error: () => this.comments.set([]) });
  }

  toggleResume() {
    const s = this.sel();
    if (!s) return;
    if (this.resumeText() !== null) { this.resumeText.set(null); return; }
    this.http.get<{ text: string }>(`${API_BASE}/resumes/${s.resume_id}`).subscribe({
      next: (r) => this.resumeText.set(r.text || 'No text was extracted from this file.'), error: (e) => this.fail(e, 'Could not open the resume.'),
    });
  }

  setStatus(s: Sub, status: string) {
    this.http.patch(`${API_BASE}/matches/${s.id}`, { status }).subscribe({
      next: () => { this.ok(`${s.candidate || s.filename}: ${this.label(status)}.`); this.reload(s.id); },
      error: (e) => this.fail(e, 'Could not change the status.'),
    });
  }

  saveFeedback(s: Sub) {
    this.http.patch(`${API_BASE}/matches/${s.id}`, { feedback: this.feedback() }).subscribe({
      next: () => { this.ok('Message saved. The vendor can see it.'); this.reload(s.id); }, error: (e) => this.fail(e, 'Could not save.'),
    });
  }

  addComment(s: Sub) {
    this.http.post(`${API_BASE}/matches/${s.id}/comments`, { body: this.draft(), visibility: this.visibility() }).subscribe({
      next: () => { this.draft.set(''); this.ok('Comment added.'); this.loadComments(s.id); this.reload(s.id); },
      error: (e) => this.fail(e, 'Could not add the comment.'),
    });
  }

  openForReview() {
    const body = { requirement_id: this.addReq(), resume_id: this.addResume() };
    this.http.post<{ id: number; created: boolean }>(`${API_BASE}/submissions`, body).subscribe({
      next: (r) => {
        this.ok(r.created ? 'Profile added for review.' : 'That profile is already in review.');
        this.showAll.set(true);
        this.http.get<Sub[]>(`${API_BASE}/submissions?scope=all&requirement_id=${body.requirement_id}`).subscribe({
          next: (rows) => { this.subs.set(rows); const hit = rows.find((x) => x.id === r.id); if (hit) this.select(hit); },
        });
      },
      error: (e) => this.fail(e, 'Could not open the profile.'),
    });
  }
}
