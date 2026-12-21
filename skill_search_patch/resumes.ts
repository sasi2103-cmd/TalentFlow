import { Component, inject, signal, OnInit } from '@angular/core';
import {
  Api,
  Resume,
  CandidateProfile,
  CandidateProfileSearchParams,
} from '../../api';

@Component({
  selector: 'app-resumes',
  template: `
    <h2>Candidate Profiles</h2>

    <section class="box">
      <h3>Skill-wise candidate search</h3>
      <p class="hint">
        Search exact skill names from the stored primary and secondary skills.
        Enter multiple skills separated by commas, for example: CAN, AUTOSAR or PLC, CODESYS.
      </p>

      <div class="filters">
        <label class="wide">
          Skills
          <input
            type="text"
            [value]="skillQuery()"
            (input)="skillQuery.set(inputValue($event))"
            placeholder="Enter skills: Python, CAN, PLC..."
            (keyup.enter)="search()"
          />
        </label>

        <label>
          Match
          <select [value]="matchMode()" (change)="matchMode.set(selectValue($event)); search()">
            <option value="any">Any skill</option>
            <option value="all">All skills</option>
          </select>
        </label>

        <label>
          Domain / Category
          <select [value]="category()" (change)="category.set(selectValue($event)); search()">
            <option value="">All domains</option>
            @for (c of categories(); track c) {
              <option [value]="c">{{ c }}</option>
            }
          </select>
        </label>

        <label>
          Min experience
          <input type="number" min="0" step="0.5" [value]="minExperience()"
            (input)="minExperience.set(inputValue($event))" placeholder="Min years" />
        </label>

        <label>
          Max experience
          <input type="number" min="0" step="0.5" [value]="maxExperience()"
            (input)="maxExperience.set(inputValue($event))" placeholder="Max years" />
        </label>

        <label>
          Sort by
          <select [value]="sortBy()" (change)="sortBy.set(selectValue($event)); search()">
            <option value="name">Candidate name</option>
            <option value="experience_years">Experience</option>
            <option value="uploaded_at">Upload date</option>
          </select>
        </label>

        <label>
          Order
          <select [value]="sortOrder()" (change)="sortOrder.set(selectValue($event)); search()">
            <option value="asc">Ascending</option>
            <option value="desc">Descending</option>
          </select>
        </label>
      </div>

      <div class="actions">
        <button class="primary" (click)="search()" [disabled]="searchBusy()">Search candidates</button>
        <button class="secondary" (click)="resetSearch()" [disabled]="searchBusy()">Reset</button>
        @if (searchBusy()) { <span class="hint">Searching…</span> }
      </div>
      @if (searchError()) { <p class="err">{{ searchError() }}</p> }
    </section>

    <section class="results">
      <div class="results-heading">
        <h3>Search results</h3>
        <span class="count">{{ total() }} candidate(s)</span>
      </div>

      @if (!searchBusy() && profiles().length === 0) {
        <p class="empty">No candidate profiles found for the selected search criteria.</p>
      }

      @if (profiles().length > 0) {
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Candidate</th>
                <th>Experience</th>
                <th>Primary skill</th>
                <th>Secondary skills</th>
                <th>Domain / Category</th>
                <th>Matched skills</th>
                <th>Contact</th>
                <th>Resume file</th>
              </tr>
            </thead>
            <tbody>
              @for (p of profiles(); track p.id) {
                <tr>
                  <td><strong>{{ p.name || 'Not available' }}</strong></td>
                  <td>{{ p.experience_years ?? 0 }} yrs</td>
                  <td>{{ p.primary_skill || 'Not classified' }}</td>
                  <td>{{ p.secondary_skills.join(', ') || '—' }}</td>
                  <td>{{ p.category || 'Unclassified' }}</td>
                  <td>
                    @if (p.matching_skills.length) {
                      <span class="match">{{ p.matching_skills.join(', ') }}</span>
                    } @else {
                      <span class="muted">—</span>
                    }
                  </td>
                  <td>
                    <div>{{ p.email || '—' }}</div>
                    <div class="muted">{{ p.phone || '' }}</div>
                  </td>
                  <td class="file-cell">{{ p.filename }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>

        <div class="pagination">
          <span>Page {{ page() }} of {{ totalPages() }}</span>
          <div>
            <button class="secondary" (click)="changePage(page() - 1)" [disabled]="page() <= 1 || searchBusy()">Previous</button>
            <button class="secondary" (click)="changePage(page() + 1)" [disabled]="page() >= totalPages() || searchBusy()">Next</button>
          </div>
          <label>
            Rows
            <select [value]="pageSize()" (change)="pageSize.set(NumberValue($event)); search(1)">
              <option value="10">10</option>
              <option value="20">20</option>
              <option value="50">50</option>
              <option value="100">100</option>
            </select>
          </label>
        </div>
      }
    </section>

    <section class="box upload-box">
      <h3>Upload resumes</h3>
      <p class="hint">PDF, DOCX or TXT. You can select several files at once.</p>
      <input type="file" multiple accept=".pdf,.docx,.txt" (change)="onFiles($event)" />
      @if (busy()) { <p>Uploading…</p> }
      @if (message()) { <p class="success">{{ message() }}</p> }
      @for (e of errors(); track e) { <p class="err">{{ e }}</p> }
    </section>

    <section class="results">
      <h3>Uploaded resumes ({{ items().length }})</h3>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Name</th><th>Email</th><th>Phone</th><th>Exp (yrs)</th><th>File</th><th></th></tr>
          </thead>
          <tbody>
            @for (r of items(); track r.id) {
              <tr>
                <td>{{ r.name }}</td>
                <td>{{ r.email }}</td>
                <td>{{ r.phone }}</td>
                <td>{{ r.experience_years }}</td>
                <td class="muted">{{ r.filename }}</td>
                <td><button class="link" (click)="remove(r)">Delete</button></td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </section>
  `,
  styles: `
    :host { display:block; color:#172033; }
    h2 { margin:0 0 18px; }
    h3 { margin:0 0 12px; }
    .box, .results { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:20px; }
    .filters { display:grid; grid-template-columns:repeat(4,minmax(150px,1fr)); gap:12px; }
    label { display:flex; flex-direction:column; gap:6px; font-size:13px; font-weight:600; color:#334155; }
    label.wide { grid-column:span 2; }
    input, select { width:100%; min-height:38px; box-sizing:border-box; border:1px solid #cbd5e1; border-radius:7px; padding:8px 10px; background:#fff; color:#0f172a; font:inherit; }
    .actions { display:flex; align-items:center; gap:10px; margin-top:14px; }
    button { border:0; border-radius:7px; padding:9px 13px; cursor:pointer; font-weight:600; }
    button:disabled { opacity:.45; cursor:not-allowed; }
    .primary { background:#1d4ed8; color:white; }
    .secondary { background:#eef2f7; color:#334155; margin-right:6px; }
    .results-heading, .pagination { display:flex; align-items:center; justify-content:space-between; gap:12px; }
    .count { color:#475569; font-size:13px; }
    .table-wrap { overflow-x:auto; }
    table { width:100%; border-collapse:collapse; background:#fff; min-width:950px; }
    th, td { text-align:left; vertical-align:top; padding:10px 9px; border-bottom:1px solid #e5e7eb; font-size:13px; }
    th { background:#f8fafc; color:#475569; white-space:nowrap; }
    .hint, .muted { color:#64748b; font-size:13px; }
    .err { color:#b91c1c; font-size:13px; }
    .success { color:#047857; font-size:13px; }
    .match { display:inline-block; color:#065f46; background:#d1fae5; padding:3px 6px; border-radius:5px; }
    .empty { color:#64748b; padding:18px 4px; }
    .pagination { margin-top:14px; color:#475569; font-size:13px; }
    .pagination label { flex-direction:row; align-items:center; }
    .pagination select { width:76px; }
    .upload-box { margin-top:20px; }
    .link { background:none; color:#b91c1c; padding:0; }
    .file-cell { max-width:220px; overflow-wrap:anywhere; }
    @media (max-width:900px) { .filters { grid-template-columns:repeat(2,minmax(130px,1fr)); } }
    @media (max-width:560px) { .filters { grid-template-columns:1fr; } label.wide { grid-column:span 1; } .pagination { align-items:flex-start; flex-direction:column; } }
  `,
})
export class Resumes implements OnInit {
  private api = inject(Api);

  items = signal<Resume[]>([]);
  profiles = signal<CandidateProfile[]>([]);
  categories = signal<string[]>([]);
  total = signal(0);
  page = signal(1);
  pageSize = signal(20);
  totalPages = signal(1);

  skillQuery = signal('');
  matchMode = signal<'any' | 'all'>('any');
  category = signal('');
  minExperience = signal('');
  maxExperience = signal('');
  sortBy = signal<'name' | 'experience_years' | 'uploaded_at'>('name');
  sortOrder = signal<'asc' | 'desc'>('asc');

  message = signal('');
  errors = signal<string[]>([]);
  busy = signal(false);
  searchBusy = signal(false);
  searchError = signal('');

  ngOnInit() {
    this.load();
    this.search(1);
  }

  inputValue(event: Event): string {
    return (event.target as HTMLInputElement).value;
  }

  selectValue(event: Event): string {
    return (event.target as HTMLSelectElement).value;
  }

  NumberValue(event: Event): number {
    return Number((event.target as HTMLSelectElement).value);
  }

  load() {
    this.api.getResumes().subscribe({
      next: (r) => this.items.set(r),
      error: () => this.message.set('Could not load resumes. Is the backend running?'),
    });
  }

  search(targetPage = 1) {
    const min = this.minExperience().trim();
    const max = this.maxExperience().trim();
    const params: CandidateProfileSearchParams = {
      q: this.skillQuery().trim(),
      match_mode: this.matchMode(),
      category: this.category(),
      min_experience: min === '' ? null : Number(min),
      max_experience: max === '' ? null : Number(max),
      page: targetPage,
      page_size: this.pageSize(),
      sort_by: this.sortBy(),
      sort_order: this.sortOrder(),
    };
    this.searchBusy.set(true);
    this.searchError.set('');
    this.api.searchProfiles(params).subscribe({
      next: (result) => {
        this.profiles.set(result.items || []);
        this.categories.set(result.categories || []);
        this.total.set(result.total || 0);
        this.page.set(result.page || targetPage);
        this.totalPages.set(Math.max(1, result.total_pages || 1));
        this.searchBusy.set(false);
      },
      error: (error) => {
        this.searchError.set(error?.error?.detail || 'Candidate search failed. Check that the backend is running and updated.');
        this.searchBusy.set(false);
      },
    });
  }

  changePage(nextPage: number) {
    if (nextPage < 1 || nextPage > this.totalPages()) return;
    this.search(nextPage);
  }

  resetSearch() {
    this.skillQuery.set('');
    this.matchMode.set('any');
    this.category.set('');
    this.minExperience.set('');
    this.maxExperience.set('');
    this.sortBy.set('name');
    this.sortOrder.set('asc');
    this.pageSize.set(20);
    this.search(1);
  }

  onFiles(ev: Event) {
    const input = ev.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (!files.length) return;
    this.busy.set(true);
    this.message.set('');
    this.errors.set([]);
    this.api.uploadResumes(files).subscribe({
      next: (res) => {
        this.message.set(`${res.added} resume(s) added.`);
        this.errors.set(res.errors);
        this.busy.set(false);
        input.value = '';
        this.load();
        this.search(1);
      },
      error: () => {
        this.message.set('Upload failed. Is the backend running?');
        this.busy.set(false);
      },
    });
  }

  remove(r: Resume) {
    if (!confirm(`Delete ${r.name}?`)) return;
    this.api.deleteResume(r.id).subscribe({
      next: () => {
        this.load();
        this.search(1);
      },
      error: () => this.message.set(`Could not delete ${r.name}.`),
    });
  }
}
