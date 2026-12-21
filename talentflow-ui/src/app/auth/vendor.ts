import { Component, computed, inject, signal, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { API_BASE, AuthService } from './auth';

interface PReq {
  id: number; req_id: string; title: string; skills: string; desirable_skills: string;
  experience_years: number; max_experience_years: number; location: string; openings: number;
  priority: string; status: string; education: string; notice_period: string; posted_date: string;
  description: string; open: boolean; submitted_resume_ids: number[];
  project_domain?: string; duration_months?: number; grade?: string; deliverables?: string;
  responsibilities?: string; education_experience_requirements?: string;
}
interface PProfile {
  id: number; filename: string; name: string; email: string; phone: string;
  experience_years: number; uploaded_at: string; submissions: number; text?: string;
}
interface PComment { author: string; body: string; at: string; }
interface PSub {
  id: number; status: string; feedback: string; submitted_at: string | null; updated_at: string | null;
  requirement_id: number; req_id: string; title: string; location: string;
  resume_id: number; candidate: string; filename: string; comments: PComment[];
}
interface PSubs { summary: Record<string, number>; items: PSub[]; }
type Modal =
  | { kind: 'req'; req: PReq }
  | { kind: 'profile'; p: PProfile }
  | { kind: 'submit'; req: PReq };

const LABELS: Record<string, string> = {
  pending: 'Submitted', screening: 'Screening', shortlisted: 'Shortlisted', interview: 'Interview',
  offered: 'Offered', placed: 'Placed', on_hold: 'On hold', rejected: 'Rejected', withdrawn: 'Withdrawn',
};
const FLOW = ['pending', 'screening', 'shortlisted', 'interview', 'offered', 'placed'];

@Component({
  selector: 'app-vendor',
  imports: [FormsModule],
  template: `
    <h2>{{ auth.user()?.vendor_name }} workspace</h2>
    <p class="hint">View open requirements, upload your candidate profiles, submit them and follow each status.</p>

    <div class="cards">
      <div class="card"><b>{{ openCount() }}</b><span>Open requirements</span></div>
      <div class="card"><b>{{ profiles().length }}</b><span>Your profiles</span></div>
      <div class="card"><b>{{ subs().items.length }}</b><span>Submissions</span></div>
      <div class="card good"><b>{{ progressed() }}</b><span>Shortlisted or further</span></div>
    </div>

    <div class="tabs">
      <button [class.on]="tab() === 'req'" (click)="tab.set('req')">Open requirements</button>
      <button [class.on]="tab() === 'prof'" (click)="tab.set('prof')">My profiles ({{ profiles().length }})</button>
      <button [class.on]="tab() === 'subs'" (click)="tab.set('subs')">My submissions ({{ subs().items.length }})</button>
    </div>
    @if (message()) { <p class="msg" [class.err]="isError()">{{ message() }}</p> }

    <!-- REQUIREMENTS (read only) -->
    @if (tab() === 'req') {
      <section class="box">
        <div class="filters">
          <input placeholder="Search title, Req ID, skill or location" [ngModel]="reqQuery()" (ngModelChange)="reqQuery.set($event)" />
          <label class="check"><input type="checkbox" [ngModel]="onlyOpen()" (ngModelChange)="onlyOpen.set($event)" /> Open only</label>
        </div>
        <div class="scroll tall">
          <table>
            <thead><tr><th>Req ID</th><th>Title</th><th>Location</th><th>Exp (yrs)</th><th>Openings</th><th>Priority</th><th>Status</th><th>Sent by you</th><th></th></tr></thead>
            <tbody>
              @for (r of filteredReqs(); track r.id) {
                <tr>
                  <td>{{ r.req_id }}</td>
                  <td><button class="link" (click)="openReq(r)">{{ r.title }}</button></td>
                  <td>{{ r.location }}</td>
                  <td>{{ exp(r) }}</td>
                  <td>{{ r.openings }}</td>
                  <td>{{ r.priority }}</td>
                  <td><span class="pill" [class.off]="!r.open">{{ r.status || 'Open' }}</span></td>
                  <td>{{ r.submitted_resume_ids.length }}</td>
                  <td class="actions">
                    <button class="small" (click)="openReq(r)">View</button>
                    <button class="small primary" [disabled]="!r.open || !profiles().length" (click)="openSubmit(r)">Submit profiles</button>
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!filteredReqs().length) { <p class="hint">No requirements match.</p> }
        </div>
      </section>
    }

    <!-- PROFILES -->
    @if (tab() === 'prof') {
      <section class="box">
        <h3>Upload candidate profiles</h3>
        <p class="hint">PDF or Word resumes. You can select several files at once. A profile with an email you already uploaded is skipped.</p>
        <input type="file" multiple accept=".pdf,.doc,.docx,.txt" (change)="onFiles($event)" />
        @for (e of uploadErrors(); track $index) { <p class="err small-text">{{ e }}</p> }
      </section>
      <section class="box">
        <div class="scroll tall">
          <table>
            <thead><tr><th>Candidate</th><th>File</th><th>Email</th><th>Exp (yrs)</th><th>Uploaded</th><th>Submitted to</th><th></th></tr></thead>
            <tbody>
              @for (p of profiles(); track p.id) {
                <tr>
                  <td><button class="link" (click)="openProfile(p)">{{ p.name || p.filename }}</button></td>
                  <td>{{ p.filename }}</td><td>{{ p.email }}</td><td>{{ p.experience_years }}</td><td>{{ p.uploaded_at }}</td>
                  <td>{{ p.submissions }} requirement(s)</td>
                  <td class="actions">
                    <button class="small" (click)="openProfile(p)">View</button>
                    <button class="small" (click)="remove(p)">Delete</button>
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!profiles().length) { <p class="hint">No profiles yet. Upload resumes above.</p> }
        </div>
      </section>
    }

    <!-- SUBMISSIONS / STATUS -->
    @if (tab() === 'subs') {
      <section class="box">
        <div class="chips">
          <button class="chipbtn" [class.on]="subStatus() === ''" (click)="subStatus.set('')">All ({{ subs().items.length }})</button>
          @for (k of statusKeys(); track k) {
            <button class="chipbtn" [class.on]="subStatus() === k" (click)="subStatus.set(k)">{{ label(k) }} ({{ subs().summary[k] }})</button>
          }
        </div>
        <div class="scroll tall">
          <table>
            <thead><tr><th>Candidate</th><th>Requirement</th><th>Status</th><th>Progress</th><th>Message from the recruiter</th><th>Updated</th><th></th></tr></thead>
            <tbody>
              @for (s of filteredSubs(); track s.id) {
                <tr>
                  <td>{{ s.candidate || s.filename }}</td>
                  <td>{{ s.req_id }} {{ s.title }}<br /><small>{{ s.location }}</small></td>
                  <td><span class="pill" [class]="'st-' + s.status">{{ label(s.status) }}</span></td>
                  <td>
                    <span class="steps">
                      @for (f of flow; track f) { <i [class.done]="reached(s.status, f)"></i> }
                    </span>
                  </td>
                  <td>
                    @if (s.feedback) { <div>{{ s.feedback }}</div> }
                    @for (c of s.comments; track $index) { <div class="note"><b>{{ c.author }}:</b> {{ c.body }}</div> }
                  </td>
                  <td>{{ s.updated_at || s.submitted_at }}</td>
                  <td>
                    @if (s.status !== 'placed' && s.status !== 'withdrawn') {
                      <button class="small" (click)="withdraw(s)">Withdraw</button>
                    }
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!filteredSubs().length) { <p class="hint">Nothing here yet. Submit profiles from the Open requirements tab.</p> }
        </div>
      </section>
    }

    <!-- POP-UPS -->
    @if (modal()) {
      <div class="overlay" (click)="modal.set(null)">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="mhead"><span class="spacer"></span><button class="small" (click)="modal.set(null)">Close</button></div>

          @if (reqModal(); as v) {
            <h3>{{ v.req.req_id }} {{ v.req.title }}</h3>
            <div class="chips">
              <span class="tag">{{ v.req.location }}</span><span class="tag">Experience: {{ exp(v.req) }} yrs</span>
              <span class="tag">Openings: {{ v.req.openings }}</span><span class="tag">Status: {{ v.req.status || 'Open' }}</span>
              @if (v.req.priority) { <span class="tag">Priority: {{ v.req.priority }}</span> }
              @if (v.req.notice_period) { <span class="tag">Notice: {{ v.req.notice_period }}</span> }
              @if (v.req.posted_date) { <span class="tag">Posted: {{ v.req.posted_date }}</span> }
            </div>
            @if (v.req.education) { <p><b>Education:</b> {{ v.req.education }}</p> }
            @if (v.req.project_domain || v.req.grade || v.req.duration_months) {
              <div class="chips">
                @if (v.req.project_domain) { <span class="tag">Domain: {{ v.req.project_domain }}</span> }
                @if (v.req.grade) { <span class="tag">Grade: {{ v.req.grade }}</span> }
                @if (v.req.duration_months) { <span class="tag">Duration: {{ v.req.duration_months }} months</span> }
              </div>
            }
            @if (v.req.education_experience_requirements) { <p><b>Education and experience:</b> {{ v.req.education_experience_requirements }}</p> }
            <h4>Essential skills</h4>
            <div class="chips">@for (s of list(v.req.skills); track s) { <span class="chip">{{ s }}</span> }</div>
            @if (list(v.req.desirable_skills).length) {
              <h4>Desirable skills</h4>
              <div class="chips">@for (s of list(v.req.desirable_skills); track s) { <span class="chip alt">{{ s }}</span> }</div>
            }
            @if (v.req.responsibilities) { <h4>Responsibilities</h4><pre class="text">{{ v.req.responsibilities }}</pre> }
            @if (v.req.deliverables) { <h4>Deliverables</h4><pre class="text">{{ v.req.deliverables }}</pre> }
            <h4>Job description</h4>
            <pre class="text">{{ v.req.description || 'No job description provided.' }}</pre>
            <button class="primary" [disabled]="!v.req.open || !profiles().length" (click)="openSubmit(v.req)">Submit profiles</button>
            @if (!v.req.open) { <span class="hint"> This requirement is not accepting submissions.</span> }
            @if (v.req.open && !profiles().length) { <span class="hint"> Upload profiles first.</span> }
          }

          @if (profileModal(); as v) {
            <h3>{{ v.p.name || v.p.filename }}</h3>
            <div class="chips">
              <span class="tag">{{ v.p.email || 'no email' }}</span><span class="tag">{{ v.p.phone || 'no phone' }}</span>
              <span class="tag">{{ v.p.experience_years }} yrs</span><span class="tag">{{ v.p.filename }}</span>
            </div>
            <pre class="text big">{{ v.p.text || 'No text was extracted from this file.' }}</pre>
          }

          @if (submitModal(); as v) {
            <h3>Submit profiles to {{ v.req.req_id }} {{ v.req.title }}</h3>
            <p class="hint">Tick one or more of your profiles. Profiles already sent to this requirement are greyed out.</p>
            <div class="picklist">
              @for (p of profiles(); track p.id) {
                <label class="pick" [class.dim]="sent(v.req, p.id)">
                  <input type="checkbox" [disabled]="sent(v.req, p.id)" [checked]="picked().includes(p.id)" (change)="toggle(p.id)" />
                  <span><b>{{ p.name || p.filename }}</b> <small>{{ p.experience_years }} yrs | {{ p.email }}</small></span>
                  @if (sent(v.req, p.id)) { <span class="tag">already submitted</span> }
                </label>
              }
            </div>
            <button class="primary" [disabled]="!picked().length || busy()" (click)="submit(v.req)">
              {{ busy() ? 'Submitting...' : 'Submit ' + picked().length + ' profile(s)' }}
            </button>
          }
        </div>
      </div>
    }
  `,
  styles: `
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; }
    .msg { font-size:13px; color:#166534; } .err { color:#b91c1c; } .small-text { font-size:12px; margin:2px 0; }
    .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:14px; }
    .card { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:12px; display:flex; flex-direction:column; }
    .card b { font-size:26px; } .card span { color:#64748b; font-size:12px; } .card.good b { color:#166534; }
    .tabs { display:flex; gap:8px; margin:6px 0 12px; flex-wrap:wrap; }
    .tabs button { padding:8px 16px; border:1px solid #cbd5e1; background:#fff; border-radius:8px; cursor:pointer; }
    .tabs button.on { background:#d71920; border-color:#d71920; color:#fff; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:16px; }
    .filters { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin-bottom:10px; }
    .filters input[type=text], .filters input:not([type]) { flex:1; min-width:200px; }
    input:not([type=checkbox]):not([type=file]) { box-sizing:border-box; padding:8px; border:1px solid #cbd5e1; border-radius:6px; }
    .check { display:flex; gap:6px; align-items:center; font-size:13px; }
    .scroll { overflow:auto; } .scroll.tall { max-height:64vh; }
    table { width:100%; border-collapse:collapse; }
    th, td { text-align:left; padding:8px; border-bottom:1px solid #e5e7eb; font-size:13px; vertical-align:top; }
    th { position:sticky; top:0; background:#fff; }
    .actions { white-space:nowrap; }
    .link { background:none; border:0; padding:0; color:#d71920; cursor:pointer; text-align:left; font:inherit; text-decoration:underline; }
    .small { padding:4px 10px; border:1px solid #cbd5e1; background:#fff; border-radius:6px; font-size:12px; cursor:pointer; margin-right:4px; }
    .small.primary, .primary { background:#d71920; border-color:#d71920; color:#fff; }
    .primary { padding:9px 16px; border:0; border-radius:8px; cursor:pointer; margin-top:12px; }
    button:disabled { opacity:.45; cursor:default; }
    .pill { font-size:12px; border-radius:99px; padding:2px 10px; background:#dcfce7; color:#166534; white-space:nowrap; }
    .pill.off { background:#f1f5f9; color:#64748b; }
    .pill.st-pending { background:#e0f2fe; color:#075985; } .pill.st-screening { background:#ede9fe; color:#5b21b6; }
    .pill.st-shortlisted { background:#dcfce7; color:#166534; } .pill.st-interview { background:#fef3c7; color:#92400e; }
    .pill.st-offered, .pill.st-placed { background:#bbf7d0; color:#14532d; } .pill.st-on_hold { background:#f1f5f9; color:#475569; }
    .pill.st-rejected { background:#fee2e2; color:#b91c1c; } .pill.st-withdrawn { background:#f1f5f9; color:#94a3b8; }
    .steps { display:inline-flex; gap:3px; } .steps i { width:14px; height:6px; border-radius:3px; background:#e2e8f0; }
    .steps i.done { background:#16a34a; }
    .chips { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 10px; }
    .chipbtn { border:1px solid #cbd5e1; background:#fff; border-radius:99px; padding:4px 12px; font-size:12px; cursor:pointer; }
    .chipbtn.on { background:#d71920; border-color:#d71920; color:#fff; }
    .tag { font-size:12px; background:#f1f5f9; color:#334155; border-radius:6px; padding:2px 8px; }
    .chip { font-size:12px; background:#dcfce7; color:#166534; border-radius:99px; padding:2px 8px; } .chip.alt { background:#fef3c7; color:#92400e; }
    .note { font-size:12px; color:#334155; background:#f8fafc; border-left:3px solid #94a3b8; padding:3px 6px; margin-top:4px; }
    .overlay { position:fixed; inset:0; background:rgba(15,23,42,.55); z-index:1000; display:flex; align-items:center; justify-content:center; padding:16px; }
    .modal { background:#fff; border-radius:14px; width:min(900px,96vw); max-height:92vh; overflow:auto; padding:16px 20px 20px; }
    .mhead { display:flex; margin-bottom:6px; } .spacer { flex:1; }
    pre.text { white-space:pre-wrap; background:#f8fafc; border:1px solid #e5e7eb; border-radius:8px; padding:10px; max-height:280px; overflow:auto; font-family:inherit; font-size:13px; }
    pre.text.big { max-height:55vh; } h4 { margin:12px 0 6px; }
    .picklist { display:grid; gap:6px; max-height:48vh; overflow:auto; margin:8px 0; }
    .pick { display:flex; align-items:center; gap:10px; border:1px solid #e5e7eb; border-radius:8px; padding:8px 10px; cursor:pointer; }
    .pick.dim { opacity:.55; cursor:default; } .pick small { color:#64748b; }
  `,
})
export class Vendor implements OnInit {
  private http = inject(HttpClient);
  auth = inject(AuthService);
  flow = FLOW;

  tab = signal<'req' | 'prof' | 'subs'>('req');
  reqs = signal<PReq[]>([]);
  profiles = signal<PProfile[]>([]);
  subs = signal<PSubs>({ summary: {}, items: [] });
  message = signal('');
  isError = signal(false);
  uploadErrors = signal<string[]>([]);
  busy = signal(false);
  modal = signal<Modal | null>(null);
  picked = signal<number[]>([]);
  reqQuery = signal('');
  onlyOpen = signal(true);
  subStatus = signal('');

  reqModal = computed(() => { const m = this.modal(); return m && m.kind === 'req' ? m : null; });
  profileModal = computed(() => { const m = this.modal(); return m && m.kind === 'profile' ? m : null; });
  submitModal = computed(() => { const m = this.modal(); return m && m.kind === 'submit' ? m : null; });

  openCount = computed(() => this.reqs().filter((r) => r.open).length);
  progressed = computed(() =>
    this.subs().items.filter((s) => ['shortlisted', 'interview', 'offered', 'placed'].includes(s.status)).length);
  statusKeys = computed(() => Object.keys(this.subs().summary));
  filteredReqs = computed(() => {
    const q = this.reqQuery().trim().toLowerCase();
    return this.reqs().filter(
      (r) => (!this.onlyOpen() || r.open) &&
        (!q || `${r.req_id} ${r.title} ${r.skills} ${r.location}`.toLowerCase().includes(q)),
    );
  });
  filteredSubs = computed(() => this.subs().items.filter((s) => !this.subStatus() || s.status === this.subStatus()));

  ngOnInit() {
    this.loadReqs();
    this.loadProfiles();
    this.loadSubs();
  }

  // ---- helpers ----
  label(s: string): string { return LABELS[s] ?? s; }
  list(s?: string): string[] { return (s ?? '').split(',').map((x) => x.trim()).filter((x) => x); }
  exp(r: PReq): string { return r.max_experience_years > r.experience_years ? `${r.experience_years}-${r.max_experience_years}` : `${r.experience_years}`; }
  sent(r: PReq, resumeId: number): boolean { return r.submitted_resume_ids.includes(resumeId); }
  reached(status: string, step: string): boolean {
    const i = FLOW.indexOf(status);
    return i >= 0 && FLOW.indexOf(step) <= i;
  }
  private ok(t: string) { this.isError.set(false); this.message.set(t); }
  private fail(e: { error?: { detail?: string } }, fallback: string) { this.isError.set(true); this.message.set(e.error?.detail ?? fallback); }

  // ---- loading ----
  loadReqs() {
    this.http.get<PReq[]>(`${API_BASE}/portal/requirements`).subscribe({
      next: (r) => this.reqs.set(r), error: (e) => this.fail(e, 'Could not load requirements.'),
    });
  }
  loadProfiles() {
    this.http.get<PProfile[]>(`${API_BASE}/portal/profiles`).subscribe({
      next: (p) => this.profiles.set(p), error: (e) => this.fail(e, 'Could not load your profiles.'),
    });
  }
  loadSubs() {
    this.http.get<PSubs>(`${API_BASE}/portal/submissions`).subscribe({
      next: (s) => this.subs.set(s), error: (e) => this.fail(e, 'Could not load your submissions.'),
    });
  }

  // ---- profiles ----
  onFiles(ev: Event) {
    const input = ev.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (!files.length) return;
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    this.ok('Uploading...');
    this.uploadErrors.set([]);
    this.http.post<{ added: number; errors: string[] }>(`${API_BASE}/portal/profiles`, form).subscribe({
      next: (r) => { this.ok(`${r.added} profile(s) uploaded.`); this.uploadErrors.set(r.errors); input.value = ''; this.loadProfiles(); },
      error: (e) => this.fail(e, 'Upload failed.'),
    });
  }
  remove(p: PProfile) {
    if (!window.confirm(`Delete ${p.name || p.filename}?`)) return;
    this.http.delete(`${API_BASE}/portal/profiles/${p.id}`).subscribe({
      next: () => { this.ok('Profile deleted.'); this.loadProfiles(); }, error: (e) => this.fail(e, 'Could not delete.'),
    });
  }

  // ---- pop-ups ----
  openReq(r: PReq) { this.modal.set({ kind: 'req', req: r }); }
  openProfile(p: PProfile) {
    this.http.get<PProfile>(`${API_BASE}/portal/profiles/${p.id}`).subscribe({
      next: (full) => this.modal.set({ kind: 'profile', p: full }), error: (e) => this.fail(e, 'Could not open the profile.'),
    });
  }
  openSubmit(r: PReq) { this.picked.set([]); this.modal.set({ kind: 'submit', req: r }); }
  toggle(id: number) {
    this.picked.update((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  }

  // ---- submit and withdraw ----
  submit(r: PReq) {
    this.busy.set(true);
    this.http.post<{ added: number; skipped: string[] }>(`${API_BASE}/portal/submissions`,
      { requirement_id: r.id, resume_ids: this.picked() }).subscribe({
      next: (res) => {
        this.busy.set(false);
        this.modal.set(null);
        this.ok(`${res.added} profile(s) submitted.` + (res.skipped.length ? ` Skipped: ${res.skipped.join('; ')}` : ''));
        this.loadReqs(); this.loadProfiles(); this.loadSubs();
        this.tab.set('subs');
      },
      error: (e) => { this.busy.set(false); this.fail(e, 'Submission failed.'); },
    });
  }
  withdraw(s: PSub) {
    if (!window.confirm(`Withdraw ${s.candidate || s.filename} from ${s.req_id}?`)) return;
    this.http.post(`${API_BASE}/portal/submissions/${s.id}/withdraw`, {}).subscribe({
      next: () => { this.ok('Submission withdrawn.'); this.loadReqs(); this.loadProfiles(); this.loadSubs(); },
      error: (e) => this.fail(e, 'Could not withdraw.'),
    });
  }
}
