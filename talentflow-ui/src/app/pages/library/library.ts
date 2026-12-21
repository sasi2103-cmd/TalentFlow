import { Component, HostListener, computed, inject, signal, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';

const BASE = 'http://127.0.0.1:8000/api';

interface Req {
  id: number;
  req_id?: string;
  customer?: string;
  title: string;
  skills: string;
  desirable_skills?: string;
  experience_years: number;
  max_experience_years?: number;
  location: string;
  openings: number;
  priority?: string;
  status?: string;
  education?: string;
  notice_period?: string;
  posted_date?: string;
  hiring_manager?: string;
  description?: string;
}

interface ResumeRow {
  id: number;
  filename: string;
  name: string;
  email: string;
  phone: string;
  experience_years: number;
  uploaded_at?: string;
  primary_skill?: string;
  category?: string;
  text?: string;
}

// one requirement vs all resumes
interface ResumeFitRow {
  resume_id: number;
  filename: string;
  name: string;
  email: string;
  experience_years: number;
  score: number;
  matched_skills: string[];
  missing_skills: string[];
}
interface ReqSummaryHead {
  id: number;
  req_id?: string;
  customer?: string;
  title: string;
  location: string;
  experience_years: number;
  max_experience_years?: number;
  openings: number;
}

// one resume vs all requirements
interface ReqFitRow {
  requirement_id: number;
  req_id?: string;
  customer?: string;
  title: string;
  location: string;
  required_experience: number;
  max_experience?: number;
  score: number;
  matched_skills: string[];
  missing_skills: string[];
}
interface ResumeHead {
  id: number;
  name: string;
  email: string;
  experience_years: number;
}

// overall summary (GET /api/summary)
interface SumReq {
  id: number; req_id: string; customer: string; title: string; location: string; openings: number;
  experience_years: number; max_experience_years: number;
  best_resume_id: number | null; best_name: string; best_filename: string; best_score: number; strong: number;
}
interface SumResume {
  id: number; name: string; filename: string; experience_years: number;
  best_requirement_id: number | null; best_req_code: string; best_title: string; best_customer: string;
  best_score: number; strong: number;
}
interface SumGroup {
  name: string; requirements: number; openings: number; covered: number; coverage_pct: number; avg_best_score: number;
}
interface SumSkill { skill: string; demand: number; supply: number; }
interface SumPair {
  score: number; requirement_id: number; req_code: string; title: string; customer: string;
  resume_id: number; name: string; filename: string;
}
interface Summary {
  thresholds: { strong: number; partial: number };
  totals: {
    requirements: number; openings: number; resumes: number; pairs: number; strong_pairs: number;
    partial_pairs: number; requirements_covered: number; requirements_uncovered: number;
    resumes_with_match: number; resumes_without_match: number;
    avg_best_score_requirement: number; avg_best_score_resume: number;
  };
  decisions: { shortlisted: number; rejected: number; pending: number };
  by_customer: SumGroup[];
  by_location: SumGroup[];
  skills: SumSkill[];
  requirements: SumReq[];
  resumes: SumResume[];
  top_pairs: SumPair[];
}

// what the pop-up window is showing; the last item is on screen, "Back" removes it
type FitContext = { title: string; score: number; matched: string[]; missing: string[] };
type View =
  | { kind: 'req'; req: Req; jdOnly: boolean }
  | { kind: 'resume'; resume: ResumeRow; fit: FitContext | null }
  | { kind: 'resumeFit'; req: ReqSummaryHead; rows: ResumeFitRow[] }
  | { kind: 'reqFit'; resume: ResumeHead; rows: ReqFitRow[] };

@Component({
  selector: 'app-library',
  imports: [FormsModule],
  template: `
    <h2>Library</h2>
    <p class="hint">
      Click a candidate name or file to read the resume. Click a requirement title, or its JD button,
      to read the job description.
    </p>

    <div class="tabs">
      <button [class.on]="tab() === 'requirements'" (click)="tab.set('requirements')">
        Requirements ({{ reqs().length }})
      </button>
      <button [class.on]="tab() === 'resumes'" (click)="tab.set('resumes')">
        Resumes ({{ resumes().length }})
      </button>
      <button [class.on]="tab() === 'summary'" (click)="openSummary()">Overall summary</button>
    </div>
    @if (error()) { <p class="err">{{ error() }}</p> }

    <!-- ===================== REQUIREMENTS ===================== -->
    @if (tab() === 'requirements') {
      <section class="box">
        <div class="filters">
          <input placeholder="Search title, Req ID, customer or skill"
                 [ngModel]="reqQuery()" (ngModelChange)="reqQuery.set($event)" />
          <select [ngModel]="reqCustomer()" (ngModelChange)="reqCustomer.set($event)">
            <option value="">All customers</option>
            @for (c of customers(); track c) { <option [value]="c">{{ c }}</option> }
          </select>
          <select [ngModel]="reqLocation()" (ngModelChange)="reqLocation.set($event)">
            <option value="">All locations</option>
            @for (l of locations(); track l) { <option [value]="l">{{ l }}</option> }
          </select>
        </div>
        <p class="hint">{{ filteredReqs().length }} shown</p>
        <div class="scroll tall">
          <table>
            <thead>
              <tr><th>Req ID</th><th>Title</th><th>Customer</th><th>Location</th><th>Exp (yrs)</th>
                  <th>Openings</th><th>Priority</th><th></th></tr>
            </thead>
            <tbody>
              @for (r of filteredReqs(); track r.id) {
                <tr>
                  <td>{{ r.req_id }}</td>
                  <td><button class="link" (click)="openReq(r.id, false)">{{ r.title }}</button></td>
                  <td>{{ r.customer || 'Unassigned' }}</td>
                  <td>{{ r.location }}</td>
                  <td>{{ expRange(r.experience_years, r.max_experience_years) }}</td>
                  <td>{{ r.openings }}</td>
                  <td>{{ r.priority }}</td>
                  <td class="actions">
                    <button class="small" (click)="openReq(r.id, true)">JD</button>
                    <button class="small primary" (click)="validateReq(r.id)">Validate resumes</button>
                    <a class="small" [href]="'/interview?req=' + r.id" target="_blank">Interview</a>
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!filteredReqs().length) { <p class="hint">No requirements found.</p> }
        </div>
      </section>
    }

    <!-- ===================== RESUMES ===================== -->
    @if (tab() === 'resumes') {
      <section class="box">
        <div class="filters">
          <input placeholder="Search name, file name or email"
                 [ngModel]="resumeQuery()" (ngModelChange)="resumeQuery.set($event)" />
        </div>
        <p class="hint">{{ filteredResumes().length }} shown</p>
        <div class="scroll tall">
          <table>
            <thead>
              <tr><th>Candidate</th><th>File</th><th>Email</th><th>Phone</th><th>Exp (yrs)</th><th></th></tr>
            </thead>
            <tbody>
              @for (r of filteredResumes(); track r.id) {
                <tr>
                  <td><button class="link" (click)="openResume(r.id, null)">{{ r.name || r.filename }}</button></td>
                  <td><button class="link" (click)="openResume(r.id, null)">{{ r.filename }}</button></td>
                  <td>{{ r.email }}</td>
                  <td>{{ r.phone }}</td>
                  <td>{{ r.experience_years }}</td>
                  <td class="actions">
                    <button class="small primary" (click)="validateResume(r.id)">Validate requirements</button>
                  </td>
                </tr>
              }
            </tbody>
          </table>
          @if (!filteredResumes().length) { <p class="hint">No resumes found. Upload them on the Resumes page.</p> }
        </div>
      </section>
    }

    <!-- ===================== OVERALL SUMMARY ===================== -->
    @if (tab() === 'summary') {
      <div class="bar">
        <button class="small primary" (click)="loadSummary()" [disabled]="loading()">
          {{ loading() ? 'Calculating...' : 'Refresh summary' }}
        </button>
        <span class="hint">Every resume is scored against every requirement. Strong match = score {{ summary()?.thresholds?.strong ?? 70 }} or more.</span>
      </div>

      @if (summary(); as s) {
        <section class="box lead">
          <h3>Overall summary</h3>
          <p>{{ narrative() }}</p>
        </section>

        <div class="cards">
          <div class="card"><b>{{ s.totals.requirements }}</b><span>Requirements<br />({{ s.totals.openings }} openings)</span></div>
          <div class="card"><b>{{ s.totals.resumes }}</b><span>Resumes</span></div>
          <div class="card good"><b>{{ s.totals.requirements_covered }}</b><span>Requirements with a strong match</span></div>
          <div class="card low"><b>{{ s.totals.requirements_uncovered }}</b><span>Requirements with no strong match</span></div>
          <div class="card good"><b>{{ s.totals.resumes_with_match }}</b><span>Resumes matching a requirement strongly</span></div>
          <div class="card low"><b>{{ s.totals.resumes_without_match }}</b><span>Resumes with no strong match</span></div>
          <div class="card"><b>{{ s.totals.avg_best_score_requirement }}</b><span>Average best score per requirement</span></div>
          <div class="card"><b>{{ s.decisions.shortlisted }} / {{ s.decisions.rejected }}</b><span>Shortlisted / rejected so far</span></div>
        </div>

        <div class="two">
          <section class="box">
            <h4>By customer</h4>
            <table>
              <thead><tr><th>Customer</th><th>Req.</th><th>Openings</th><th>With strong match</th><th>Avg best score</th></tr></thead>
              <tbody>
                @for (g of s.by_customer; track g.name) {
                  <tr><td>{{ g.name }}</td><td>{{ g.requirements }}</td><td>{{ g.openings }}</td>
                      <td>{{ g.covered }} ({{ g.coverage_pct }}%)</td>
                      <td><span class="score" [class]="scoreClass(g.avg_best_score)">{{ g.avg_best_score }}</span></td></tr>
                }
              </tbody>
            </table>
          </section>
          <section class="box">
            <h4>By location</h4>
            <table>
              <thead><tr><th>Location</th><th>Req.</th><th>Openings</th><th>With strong match</th><th>Avg best score</th></tr></thead>
              <tbody>
                @for (g of s.by_location; track g.name) {
                  <tr><td>{{ g.name }}</td><td>{{ g.requirements }}</td><td>{{ g.openings }}</td>
                      <td>{{ g.covered }} ({{ g.coverage_pct }}%)</td>
                      <td><span class="score" [class]="scoreClass(g.avg_best_score)">{{ g.avg_best_score }}</span></td></tr>
                }
              </tbody>
            </table>
          </section>
        </div>

        <section class="box">
          <h4>Top 10 matches</h4>
          <div class="scroll">
            <table>
              <thead><tr><th>#</th><th>Candidate</th><th>Requirement</th><th>Customer</th><th>Score</th></tr></thead>
              <tbody>
                @for (p of s.top_pairs; track $index; let i = $index) {
                  <tr>
                    <td>{{ i + 1 }}</td>
                    <td><button class="link" (click)="openResume(p.resume_id, null)">{{ p.name }}</button></td>
                    <td><button class="link" (click)="openReq(p.requirement_id, false)">{{ p.req_code }} {{ p.title }}</button></td>
                    <td>{{ p.customer }}</td>
                    <td><span class="score" [class]="scoreClass(p.score)">{{ p.score }}</span></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>

        <div class="two">
          <section class="box">
            <h4>Requirements with no strong match ({{ uncovered().length }})</h4>
            @if (!uncovered().length) { <p class="hint">Every requirement has at least one strong match.</p> }
            <div class="scroll short">
              <table>
                <tbody>
                  @for (r of uncovered(); track r.id) {
                    <tr>
                      <td><button class="link" (click)="openReq(r.id, false)">{{ r.req_id }} {{ r.title }}</button><br />
                          <small>{{ r.customer }} | {{ r.location }}</small></td>
                      <td>best: {{ r.best_score }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </section>
          <section class="box">
            <h4>Resumes with no strong match ({{ unmatched().length }})</h4>
            @if (!unmatched().length) { <p class="hint">Every resume matches at least one requirement.</p> }
            <div class="scroll short">
              <table>
                <tbody>
                  @for (r of unmatched(); track r.id) {
                    <tr>
                      <td><button class="link" (click)="openResume(r.id, null)">{{ r.name }}</button><br />
                          <small>{{ r.filename }}</small></td>
                      <td>closest: {{ r.best_req_code }} ({{ r.best_score }})</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <section class="box">
          <h4>Skills asked for vs found in resumes</h4>
          <p class="hint">"Needed by" counts requirements listing the skill as essential. "Found in" counts resumes that mention it.</p>
          <div class="scroll short">
            <table>
              <thead><tr><th>Skill</th><th>Needed by</th><th>Found in</th></tr></thead>
              <tbody>
                @for (k of s.skills; track k.skill) {
                  <tr><td>{{ k.skill }}</td><td>{{ k.demand }}</td>
                      <td><span class="score" [class]="k.supply === 0 ? 'low' : k.supply < k.demand ? 'mid' : 'good'">{{ k.supply }}</span></td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>

        <section class="box">
          <h4>Best candidate for each requirement</h4>
          <div class="scroll tall">
            <table>
              <thead><tr><th>Requirement</th><th>Customer</th><th>Location</th><th>Openings</th><th>Best candidate</th><th>Score</th><th>Strong matches</th></tr></thead>
              <tbody>
                @for (r of s.requirements; track r.id) {
                  <tr>
                    <td><button class="link" (click)="openReq(r.id, false)">{{ r.req_id }} {{ r.title }}</button></td>
                    <td>{{ r.customer }}</td><td>{{ r.location }}</td><td>{{ r.openings }}</td>
                    <td>
                      @if (r.best_resume_id) {
                        <button class="link" (click)="openResume(r.best_resume_id!, null)">{{ r.best_name }}</button>
                      }
                    </td>
                    <td><span class="score" [class]="scoreClass(r.best_score)">{{ r.best_score }}</span></td>
                    <td>{{ r.strong }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>

        <section class="box">
          <h4>Best requirement for each resume</h4>
          <div class="scroll tall">
            <table>
              <thead><tr><th>Candidate</th><th>File</th><th>Exp</th><th>Best requirement</th><th>Customer</th><th>Score</th><th>Strong matches</th></tr></thead>
              <tbody>
                @for (r of s.resumes; track r.id) {
                  <tr>
                    <td><button class="link" (click)="openResume(r.id, null)">{{ r.name }}</button></td>
                    <td><button class="link" (click)="openResume(r.id, null)">{{ r.filename }}</button></td>
                    <td>{{ r.experience_years }}</td>
                    <td>
                      @if (r.best_requirement_id) {
                        <button class="link" (click)="openReq(r.best_requirement_id!, false)">{{ r.best_req_code }} {{ r.best_title }}</button>
                      }
                    </td>
                    <td>{{ r.best_customer }}</td>
                    <td><span class="score" [class]="scoreClass(r.best_score)">{{ r.best_score }}</span></td>
                    <td>{{ r.strong }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      } @else {
        @if (!loading()) { <p class="hint">No summary yet. Press "Refresh summary".</p> }
      }
    }

    <!-- ===================== POP-UP VIEWER ===================== -->
    @if (current()) {
      <div class="overlay" (click)="close()">
        <div class="modal" (click)="$event.stopPropagation()">
          <div class="mhead">
            @if (stack().length > 1) { <button class="small" (click)="back()">Back</button> }
            <span class="spacer"></span>
            <button class="small" (click)="close()">Close</button>
          </div>

          @if (reqView(); as v) {
            <h3>{{ v.req.req_id }} {{ v.req.title }}</h3>
            @if (v.jdOnly) {
              <p class="hint">{{ v.req.customer || 'Unassigned' }} | {{ v.req.location }}
                | <button class="link" (click)="showFull()">Show all details</button></p>
              <pre class="text big">{{ v.req.description || 'No job description saved for this requirement.' }}</pre>
            } @else {
              <div class="chips">
                <span class="tag">Customer: {{ v.req.customer || 'Unassigned' }}</span>
                <span class="tag">Location: {{ v.req.location }}</span>
                <span class="tag">Experience: {{ expRange(v.req.experience_years, v.req.max_experience_years) }} yrs</span>
                <span class="tag">Openings: {{ v.req.openings }}</span>
                @if (v.req.priority) { <span class="tag">Priority: {{ v.req.priority }}</span> }
                @if (v.req.status) { <span class="tag">Status: {{ v.req.status }}</span> }
                @if (v.req.notice_period) { <span class="tag">Notice: {{ v.req.notice_period }}</span> }
                @if (v.req.hiring_manager) { <span class="tag">Manager: {{ v.req.hiring_manager }}</span> }
                @if (v.req.posted_date) { <span class="tag">Posted: {{ v.req.posted_date }}</span> }
              </div>
              @if (v.req.education) { <p><b>Education:</b> {{ v.req.education }}</p> }
              <h4>Essential skills</h4>
              <div class="chips">@for (s of skillList(v.req.skills); track s) { <span class="chip">{{ s }}</span> }</div>
              @if (skillList(v.req.desirable_skills).length) {
                <h4>Desirable skills</h4>
                <div class="chips">@for (s of skillList(v.req.desirable_skills); track s) { <span class="chip alt">{{ s }}</span> }</div>
              }
              <h4>Job description</h4>
              <pre class="text">{{ v.req.description || 'No job description saved for this requirement.' }}</pre>
            }
            <button class="primary" (click)="validateReq(v.req.id)" [disabled]="loading()">
              {{ loading() ? 'Validating...' : 'Validate all resumes against this requirement' }}
            </button>
            <a class="small primary" style="margin-left:8px" [href]="'/interview?req=' + v.req.id" target="_blank">Interview questions</a>
          }

          @if (resumeView(); as v) {
            <h3>{{ v.resume.name || v.resume.filename }}</h3>
            <div class="chips">
              <span class="tag">Email: {{ v.resume.email || '-' }}</span>
              <span class="tag">Phone: {{ v.resume.phone || '-' }}</span>
              <span class="tag">Experience: {{ v.resume.experience_years }} yrs</span>
              <span class="tag">File: {{ v.resume.filename }}</span>
              @if (v.resume.uploaded_at) { <span class="tag">Uploaded: {{ v.resume.uploaded_at }}</span> }
              @if (v.resume.category) { <span class="tag">Category: {{ v.resume.category }}</span> }
            </div>
            @if (v.fit; as f) {
              <div class="fit">
                <b>Match for {{ f.title }}:</b>
                <span class="score" [class]="scoreClass(f.score)">{{ f.score }}</span>
                <div class="chips">
                  @for (s of f.matched; track s) { <span class="chip">{{ s }}</span> }
                  @for (s of f.missing; track s) { <span class="chip miss">{{ s }}</span> }
                </div>
              </div>
            }
            <h4>Resume text</h4>
            <pre class="text big">{{ v.resume.text || 'No text was extracted from this file.' }}</pre>
            <button class="primary" (click)="validateResume(v.resume.id)" [disabled]="loading()">
              {{ loading() ? 'Validating...' : 'Validate this resume against all requirements' }}
            </button>
          }

          @if (resumeFitView(); as v) {
            <h3>Resumes ranked for {{ v.req.req_id }} {{ v.req.title }}</h3>
            <p class="hint">{{ v.req.customer || 'Unassigned' }} | {{ v.req.location }} |
              {{ strong(v.rows) }} strong matches of {{ v.rows.length }} resumes</p>
            @if (!v.rows.length) { <p class="hint">No resumes uploaded yet.</p> }
            <div class="scroll">
              <table>
                <thead><tr><th>#</th><th>Candidate</th><th>File</th><th>Exp</th><th>Score</th><th>Matched</th><th>Missing</th></tr></thead>
                <tbody>
                  @for (f of v.rows; track f.resume_id; let i = $index) {
                    <tr>
                      <td>{{ i + 1 }}</td>
                      <td><button class="link" (click)="openResume(f.resume_id, fitOf(v.req.req_id, v.req.title, f))">{{ f.name || f.filename }}</button></td>
                      <td><button class="link" (click)="openResume(f.resume_id, fitOf(v.req.req_id, v.req.title, f))">{{ f.filename }}</button><br />
                          <a class="small" [href]="'/interview?req=' + v.req.id + '&amp;resume=' + f.resume_id" target="_blank">Interview guide</a></td>
                      <td>{{ f.experience_years }}</td>
                      <td><span class="score" [class]="scoreClass(f.score)">{{ f.score }}</span></td>
                      <td>@for (s of f.matched_skills; track s) { <span class="chip">{{ s }}</span> }</td>
                      <td>@for (s of f.missing_skills; track s) { <span class="chip miss">{{ s }}</span> }</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }

          @if (reqFitView(); as v) {
            <h3>Requirements ranked for {{ v.resume.name }}</h3>
            <p class="hint">{{ v.resume.experience_years }} yrs experience |
              {{ strong(v.rows) }} strong matches of {{ v.rows.length }} requirements</p>
            @if (!v.rows.length) { <p class="hint">No requirements uploaded yet.</p> }
            <div class="scroll">
              <table>
                <thead><tr><th>#</th><th>Requirement</th><th>Customer</th><th>Location</th><th>Exp</th><th>Score</th><th>Matched</th><th>Missing</th><th></th></tr></thead>
                <tbody>
                  @for (f of v.rows; track f.requirement_id; let i = $index) {
                    <tr>
                      <td>{{ i + 1 }}</td>
                      <td><button class="link" (click)="openReq(f.requirement_id, false)">{{ f.req_id }} {{ f.title }}</button></td>
                      <td>{{ f.customer || 'Unassigned' }}</td>
                      <td>{{ f.location }}</td>
                      <td>{{ expRange(f.required_experience, f.max_experience) }}</td>
                      <td><span class="score" [class]="scoreClass(f.score)">{{ f.score }}</span></td>
                      <td>@for (s of f.matched_skills; track s) { <span class="chip">{{ s }}</span> }</td>
                      <td>@for (s of f.missing_skills; track s) { <span class="chip miss">{{ s }}</span> }</td>
                      <td><button class="small" (click)="openReq(f.requirement_id, true)">JD</button></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </div>
      </div>
    }
  `,
  styles: `
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; }
    .err { color:#b91c1c; font-size:13px; }
    .tabs { display:flex; gap:8px; margin:12px 0; flex-wrap:wrap; }
    .tabs button { padding:8px 16px; border:1px solid #cbd5e1; background:#fff; border-radius:8px; cursor:pointer; }
    .tabs button.on { background:#d71920; border-color:#d71920; color:#fff; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:16px; }
    .box.lead { border-color:#d71920; }
    .filters { display:grid; grid-template-columns:minmax(0,2fr) minmax(0,1fr) minmax(0,1fr); gap:8px; }
    @media (max-width: 800px) { .filters { grid-template-columns:minmax(0,1fr); } }
    input, select { width:100%; min-width:0; box-sizing:border-box; padding:8px; border:1px solid #cbd5e1; border-radius:6px; }
    input[type=checkbox] { width:auto; }
    .scroll { overflow:auto; }
    .scroll.tall { max-height:68vh; }
    .scroll.short { max-height:280px; }
    table { width:100%; border-collapse:collapse; }
    th, td { text-align:left; padding:8px; border-bottom:1px solid #e5e7eb; vertical-align:top; font-size:13px; }
    th { position:sticky; top:0; background:#fff; }
    .actions { white-space:nowrap; }
    .link { background:none; border:0; padding:0; color:#d71920; cursor:pointer; text-align:left; font:inherit; text-decoration:underline; }
    .small { padding:4px 10px; border:1px solid #cbd5e1; background:#fff; border-radius:6px; cursor:pointer; font-size:12px; }
    .small.primary, .primary { background:#d71920; border-color:#d71920; color:#fff; }
    .primary { margin:14px 0 4px; padding:9px 16px; border:0; border-radius:8px; cursor:pointer; }
    button:disabled { opacity:.5; }
    a.small { text-decoration:none; color:#0f172a; display:inline-block; }
    a.small.primary { color:#fff; }
    .bar { display:flex; gap:12px; align-items:center; margin-bottom:12px; flex-wrap:wrap; }
    .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-bottom:16px; }
    .card { background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:12px; display:flex; flex-direction:column; gap:4px; }
    .card b { font-size:26px; }
    .card span { color:#64748b; font-size:12px; }
    .card.good b { color:#166534; }
    .card.low b { color:#b91c1c; }
    .two { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
    @media (max-width: 1000px) { .two { grid-template-columns:1fr; } }
    h4 { margin:12px 0 6px; }
    .chips { display:flex; flex-wrap:wrap; gap:6px; margin:6px 0 10px; }
    .tag { font-size:12px; background:#f1f5f9; color:#334155; border-radius:6px; padding:2px 8px; }
    .chip { font-size:12px; background:#dcfce7; color:#166534; border-radius:99px; padding:2px 8px; margin:0 4px 4px 0; display:inline-block; }
    .chip.alt { background:#fef3c7; color:#92400e; }
    .chip.miss { background:#fee2e2; color:#b91c1c; }
    .score { font-weight:700; padding:2px 8px; border-radius:6px; }
    .score.good { background:#dcfce7; color:#166534; }
    .score.mid { background:#fef3c7; color:#92400e; }
    .score.low { background:#fee2e2; color:#b91c1c; }
    .overlay { position:fixed; inset:0; background:rgba(15,23,42,.55); z-index:1000; display:flex; align-items:center; justify-content:center; padding:16px; }
    .modal { background:#fff; border-radius:14px; width:min(1050px,96vw); max-height:92vh; overflow:auto; padding:16px 20px 20px; }
    .mhead { display:flex; gap:8px; margin-bottom:6px; }
    .spacer { flex:1; }
    pre.text { white-space:pre-wrap; background:#f8fafc; border:1px solid #e5e7eb; border-radius:8px; padding:10px; max-height:300px; overflow:auto; font-family:inherit; font-size:13px; }
    pre.text.big { max-height:55vh; }
    .fit { background:#fff7ed; border:1px solid #fed7aa; border-radius:8px; padding:8px 10px; margin:8px 0; font-size:13px; }
  `,
})
export class Library implements OnInit {
  private http = inject(HttpClient);

  tab = signal<'requirements' | 'resumes' | 'summary'>('requirements');
  reqs = signal<Req[]>([]);
  resumes = signal<ResumeRow[]>([]);
  summary = signal<Summary | null>(null);
  error = signal('');
  loading = signal(false);

  reqQuery = signal('');
  reqCustomer = signal('');
  reqLocation = signal('');
  resumeQuery = signal('');

  stack = signal<View[]>([]);
  current = computed<View | null>(() => {
    const s = this.stack();
    return s.length ? s[s.length - 1] : null;
  });
  reqView = computed(() => { const v = this.current(); return v && v.kind === 'req' ? v : null; });
  resumeView = computed(() => { const v = this.current(); return v && v.kind === 'resume' ? v : null; });
  resumeFitView = computed(() => { const v = this.current(); return v && v.kind === 'resumeFit' ? v : null; });
  reqFitView = computed(() => { const v = this.current(); return v && v.kind === 'reqFit' ? v : null; });

  customers = computed(() =>
    [...new Set(this.reqs().map((r) => r.customer || '').filter((c) => c))].sort(),
  );
  locations = computed(() =>
    [...new Set(this.reqs().map((r) => r.location || '').filter((l) => l))].sort(),
  );
  filteredReqs = computed(() => {
    const q = this.reqQuery().trim().toLowerCase();
    const c = this.reqCustomer();
    const l = this.reqLocation();
    return this.reqs().filter(
      (r) =>
        (!c || r.customer === c) &&
        (!l || r.location === l) &&
        (!q ||
          `${r.req_id ?? ''} ${r.title} ${r.customer ?? ''} ${r.skills} ${r.desirable_skills ?? ''}`
            .toLowerCase()
            .includes(q)),
    );
  });
  filteredResumes = computed(() => {
    const q = this.resumeQuery().trim().toLowerCase();
    return this.resumes().filter(
      (r) => !q || `${r.name} ${r.filename} ${r.email}`.toLowerCase().includes(q),
    );
  });
  uncovered = computed(() => (this.summary()?.requirements ?? []).filter((r) => r.strong === 0));
  unmatched = computed(() => (this.summary()?.resumes ?? []).filter((r) => r.strong === 0));

  narrative = computed(() => {
    const s = this.summary();
    if (!s) return '';
    const t = s.totals;
    const pct = t.requirements ? Math.round((t.requirements_covered / t.requirements) * 100) : 0;
    let text =
      `${t.requirements_covered} of ${t.requirements} requirements (${pct}%) have at least one strong match ` +
      `(score ${s.thresholds.strong} or more) and ${t.requirements_uncovered} have none. ` +
      `${t.resumes_with_match} of ${t.resumes} resumes match at least one requirement strongly; ` +
      `${t.resumes_without_match} do not.`;
    const bestCustomer = [...s.by_customer].sort((a, b) => b.coverage_pct - a.coverage_pct)[0];
    const worstCustomer = [...s.by_customer].sort((a, b) => a.coverage_pct - b.coverage_pct)[0];
    if (bestCustomer && worstCustomer && s.by_customer.length > 1) {
      text += ` Best covered customer: ${bestCustomer.name} (${bestCustomer.coverage_pct}%). ` +
        `Weakest: ${worstCustomer.name} (${worstCustomer.coverage_pct}%).`;
    }
    const missing = s.skills.filter((k) => k.supply === 0).slice(0, 3).map((k) => k.skill);
    if (missing.length) {
      text += ` Skills that requirements need but no resume mentions include ${missing.join(', ')}.`;
    }
    return text;
  });

  ngOnInit() {
    this.http.get<Req[]>(`${BASE}/requirements`).subscribe({
      next: (r) => this.reqs.set(r),
      error: () => this.error.set('Could not load requirements. Is the backend running?'),
    });
    this.http.get<ResumeRow[]>(`${BASE}/resumes`).subscribe({
      next: (r) => this.resumes.set(r),
      error: () => this.error.set('Could not load resumes. Is the backend running?'),
    });
  }

  @HostListener('document:keydown.escape')
  onEscape() {
    this.close();
  }

  // ---- helpers used by the template ----
  skillList(s?: string): string[] {
    return (s ?? '').split(',').map((x) => x.trim()).filter((x) => x);
  }
  expRange(min: number, max?: number): string {
    return (max ?? 0) > min ? `${min}-${max}` : `${min}`;
  }
  scoreClass(s: number): string {
    return s >= 70 ? 'good' : s >= 40 ? 'mid' : 'low';
  }
  strong(rows: { score: number }[]): number {
    return rows.filter((r) => r.score >= 70).length;
  }
  fitOf(reqCode: string | undefined, title: string, f: ResumeFitRow): FitContext {
    return { title: `${reqCode ?? ''} ${title}`.trim(), score: f.score, matched: f.matched_skills, missing: f.missing_skills };
  }

  // ---- pop-up window ----
  private push(v: View) {
    this.stack.update((s) => [...s, v]);
  }
  back() {
    this.stack.update((s) => s.slice(0, -1));
  }
  close() {
    this.stack.set([]);
  }
  showFull() {
    this.stack.update((s) => {
      const top = s[s.length - 1];
      return top && top.kind === 'req' ? [...s.slice(0, -1), { ...top, jdOnly: false }] : s;
    });
  }

  openReq(id: number, jdOnly: boolean) {
    this.error.set('');
    this.http.get<Req>(`${BASE}/requirements/${id}`).subscribe({
      next: (r) => this.push({ kind: 'req', req: r, jdOnly }),
      error: () => this.error.set('Could not load this requirement. Install the updated backend main.py.'),
    });
  }

  openResume(id: number, fit: FitContext | null) {
    this.error.set('');
    this.http.get<ResumeRow>(`${BASE}/resumes/${id}`).subscribe({
      next: (r) => this.push({ kind: 'resume', resume: r, fit }),
      error: () => this.error.set('Could not load this resume. Install the updated backend main.py.'),
    });
  }

  validateReq(id: number) {
    this.error.set('');
    this.loading.set(true);
    this.http.get<{ requirement: ReqSummaryHead; results: ResumeFitRow[] }>(`${BASE}/requirements/${id}/fit`).subscribe({
      next: (res) => { this.push({ kind: 'resumeFit', req: res.requirement, rows: res.results }); this.loading.set(false); },
      error: () => { this.error.set('Validation failed. Check the backend terminal.'); this.loading.set(false); },
    });
  }

  validateResume(id: number) {
    this.error.set('');
    this.loading.set(true);
    this.http.get<{ resume: ResumeHead; results: ReqFitRow[] }>(`${BASE}/resumes/${id}/fit`).subscribe({
      next: (res) => { this.push({ kind: 'reqFit', resume: res.resume, rows: res.results }); this.loading.set(false); },
      error: () => { this.error.set('Validation failed. Check the backend terminal.'); this.loading.set(false); },
    });
  }

  // ---- overall summary ----
  openSummary() {
    this.tab.set('summary');
    if (!this.summary()) this.loadSummary();
  }

  loadSummary() {
    this.error.set('');
    this.loading.set(true);
    this.http.get<Summary>(`${BASE}/summary`).subscribe({
      next: (s) => { this.summary.set(s); this.loading.set(false); },
      error: () => { this.error.set('Could not build the summary. Install the updated backend main.py.'); this.loading.set(false); },
    });
  }
}
