import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Api, Match, Requirement, Resume } from '../../api';
import { catchError, forkJoin, of } from 'rxjs';

interface RequirementOption {
  id: number;
  code: string;
  title: string;
  customer: string;
  location: string;
  experience: number;
}
interface CandidateRow {
  id: number;
  name: string;
  email: string;
  phone: string;
  experience: number;
  matches: Record<number, Match>;
  bestMatch: Match | null;
  selectedMatch: Match | null;
}

@Component({
  selector: 'app-matches',
  imports: [FormsModule, DecimalPipe],
  styleUrls: ['./matches.css', './matches-drawer.css'],
  template: `
    <main class="match-workspace">
      <header class="page-heading">
        <div>
          <div class="eyebrow">RECRUITMENT INTELLIGENCE</div>
          <h1>Match Results</h1>
          <p>Find and evaluate candidates across customer requirements.</p>
        </div>
        <div class="heading-actions">
          <span class="saved-indicator"><i></i> Saved matching results</span>
          @if (requirementFilter() !== 'all') {
            <button class="btn btn-primary" (click)="runSelectedRequirement()" [disabled]="loading() || running()">
              {{ running() ? 'Running matching…' : '▶ Run matching' }}
            </button>
          }
          <button class="btn btn-secondary" (click)="refresh()" [disabled]="loading() || running()">↻ Refresh</button>
          <button class="btn btn-primary" (click)="exportCsv()" [disabled]="!filteredCandidates().length">↓ Export CSV</button>
        </div>
      </header>

      <section class="summary-cards">
        <article class="summary-card"><span class="summary-icon blue">REQ</span><div><small>Customer requirements</small><strong>{{ requirements().length }}</strong><span>Across all customers</span></div></article>
        <article class="summary-card"><span class="summary-icon teal">CV</span><div><small>Candidate profiles</small><strong>{{ candidates().length }}</strong><span>Unique resume profiles</span></div></article>
        <article class="summary-card"><span class="summary-icon green">OK</span><div><small>Strong matches</small><strong>{{ strongCount() }}</strong><span>80%+ best match</span></div></article>
        <article class="summary-card"><span class="summary-icon amber">!</span><div><small>Needs review</small><strong>{{ reviewCount() }}</strong><span>50-79% best match</span></div></article>
      </section>

      @if (error()) { <div class="error-banner">{{ error() }}</div> }

      <section class="filter-panel">
        <label class="filter-control search-control"><span>Search</span><input aria-label="Search candidate" placeholder="Search candidate, email or skill" [ngModel]="candidateQuery()" (ngModelChange)="candidateQuery.set($event);page.set(1)"/></label>
        <label class="filter-control"><span class="field-label">Customer</span><select [ngModel]="customerFilter()" (ngModelChange)="customerFilter.set($event);page.set(1)"><option value="all">All customers</option>@for (customer of customers(); track customer) {<option [value]="customer">{{ customer }}</option>}</select></label>
        <label class="filter-control requirement-control"><span class="field-label">Requirement / SOW</span><select [ngModel]="requirementFilter()" (ngModelChange)="requirementFilter.set($event);page.set(1)"><option value="all">Best match across all requirements</option>@for (req of filteredRequirementOptions(); track req.id) {<option [value]="req.id">{{ req.code }} · {{ req.title }}</option>}</select></label>
        <label class="filter-control score-control"><span class="field-label">Minimum score</span><select [ngModel]="scoreFilter()" (ngModelChange)="scoreFilter.set($event);page.set(1)"><option value="0">Any score</option><option value="50">50% and above</option><option value="65">65% and above</option><option value="80">80% and above</option></select></label>
        <label class="check-control"><input type="checkbox" [ngModel]="hideBelow50()" (ngModelChange)="hideBelow50.set($event);page.set(1)"/> Hide candidates below 50%</label>
        <button class="clear-button" (click)="clearFilters()">Clear filters</button>
      </section>

      <section class="result-toolbar">
        <div class="legend">
          <span><i class="legend-dot strong"></i> Strong 80%+</span>
          <span><i class="legend-dot potential"></i> Potential 65-79%</span>
          <span><i class="legend-dot partial"></i> Partial 50-64%</span>
          <span><i class="legend-dot low"></i> Low below 50%</span>
          <span><i class="legend-gap"></i> Mandatory skill gap</span>
        </div>
        <div class="result-count">{{ filteredCandidates().length }} candidates found</div>
      </section>

      <section class="results-heading">
        <div>
          <h2>{{ requirementHeading() }}</h2>
          <p>{{ requirementSubheading() }}</p>
          @if (requirementFilter() !== 'all' && !hasSavedResultsForSelectedRequirement()) {
            <p class="muted">No saved evaluations exist for this requirement yet. All candidate profiles are listed below. Select Run matching to evaluate them.</p>
          }
        </div>
        <span class="ranking-note">{{ requirementFilter() === 'all' ? 'Ranked by best available match' : 'Ranked for this requirement' }}</span>
      </section>

      @if (loading()) {
        <section class="empty-state">Loading candidate matching results…</section>
      } @else if (!requirements().length) {
        <section class="empty-state"><b>No requirements found</b><p>Add customer requirements to begin matching.</p></section>
      } @else if (!candidates().length) {
        <section class="empty-state"><b>No candidate profiles found</b><p>Upload candidate resumes and run matching.</p></section>
      } @else {
        <section class="candidate-results" [class.drawer-visible]="selectedMatch() !== null || selectedCandidateId() !== null">
          <div class="candidate-table-card">
            <div class="table-scroll">
              <table class="candidate-table">
                <thead>
                  <tr>
                    <th class="candidate-column">Candidate</th>
                    <th class="experience-column">Experience</th>
                    <th class="best-role-column">Best matching requirement</th>
                    <th class="score-column">Match score</th>
                    <th class="skills-column">Primary skill assessment</th>
                    <th class="status-column">Recruiter status</th>
                    <th class="action-column">Action</th>
                  </tr>
                </thead>
                <tbody>
                  @for (candidate of pagedCandidates(); track candidate.id) {
                    <tr [class.selected-row]="selectedCandidateId()===candidate.id">
                      <td class="candidate-column">
                        <button class="candidate-identity" (click)="selectCandidate(candidate)">
                          <span class="avatar">{{ initials(candidate.name) }}</span>
                          <span class="identity-copy"><b>{{ candidate.name }}</b><small>{{ candidate.email || 'Email not available' }}</small><em>View profile ></em></span>
                        </button>
                      </td>
                      <td class="experience-cell">{{ candidate.experience || '-' }} <small>yrs</small></td>
                      <td class="role-cell">
                        @if (candidate.selectedMatch; as match) {
                          <b>{{ requirementTitle(match.requirement_id) }}</b>
                          <small>{{ requirementCustomer(match.requirement_id) }} · {{ requirementCode(match.requirement_id) }}</small>
                        } @else { <span class="muted">No saved match for this filter</span> }
                      </td>
                      <td class="score-cell">
                        @if (candidate.selectedMatch; as match) {
                          <strong class="score-pill" [class]="fitClass(match.score)">{{ match.score | number:'1.1-1' }}%</strong>
                          <small>{{ fitLabel(match.score) }}</small>
                        } @else { <span class="not-run">Not run</span> }
                      </td>
                      <td class="skills-cell">
                        @if (candidate.selectedMatch; as match) {
                          <div class="skill-summary"><span class="matched-count">OK {{ match.matched_skills.length }} matched</span><span class="missing-count">! {{ match.missing_skills.length }} missing</span></div>
                          @if (hasGap(match)) { <span class="mandatory-warning">Mandatory skills need review</span> }
                          @else { <span class="mandatory-ok">No recorded mandatory skill gaps</span> }
                        } @else { <span class="muted">No result available</span> }
                      </td>
                      <td class="status-cell">@if (candidate.selectedMatch; as match) {<span class="status-tag" [class]="statusClass(match.status)">{{ match.status || 'pending' }}</span>} @else {<span class="muted">-</span>}</td>
                      <td class="action-cell"><button class="view-button" [disabled]="!candidate.selectedMatch" (click)="openCandidate(candidate)">Evaluate <span>></span></button></td>
                    </tr>
                  } @empty {
                    <tr><td class="no-results" colspan="7">
                      @if (requirementFilter() !== 'all' && !hasSavedResultsForSelectedRequirement() && scoreFilter() === '0' && !hideBelow50()) {
                        No candidate profiles are available to display.
                      } @else {
                        No candidates match these filters. Try clearing the score or search filters.
                      }
                    </td></tr>
                  }
                </tbody>
              </table>
            </div>
            <footer class="table-footer">
              <span>Showing {{ pageStart() }}-{{ pageEnd() }} of {{ filteredCandidates().length }} candidates</span>
              <div class="pagination"><label>Rows <select [ngModel]="pageSize()" (ngModelChange)="pageSize.set(+$event);page.set(1)"><option [ngValue]="10">10</option><option [ngValue]="20">20</option><option [ngValue]="50">50</option></select></label><button (click)="previousPage()" [disabled]="page()===1"><</button><b>{{ page() }} / {{ totalPages() }}</b><button (click)="nextPage()" [disabled]="page()>=totalPages()">></button></div>
            </footer>
          </div>

          @if (selectedMatch(); as match) {
            <aside class="evaluation-drawer">
              <div class="drawer-heading"><div><small>CANDIDATE EVALUATION</small><h2>{{ selectedCandidateName() }}</h2><p>{{ selectedCandidateEmail() }}</p></div><button class="close-button" (click)="closeDrawer()">×</button></div>
              <div class="drawer-score"><div><small>OVERALL MATCH</small><strong>{{ match.score | number:'1.1-1' }}%</strong><span class="score-pill" [class]="fitClass(match.score)">{{ fitLabel(match.score) }}</span></div><div class="gate-box" [class]="eligibilityClass(match)"><small>Mandatory gate</small><b>{{ eligibilityLabel(match) }}</b></div></div>
              <section class="drawer-section"><small class="section-label">REQUIREMENT</small><h3>{{ requirementTitle(match.requirement_id) }}</h3><p>{{ requirementCustomer(match.requirement_id) }} · {{ requirementCode(match.requirement_id) }}</p></section>
              <section class="drawer-section"><div class="section-heading"><h3>Primary skill assessment</h3><b>{{ mandatoryPercent(match) }}%</b></div><div class="progress-track"><i [style.width.%]="mandatoryPercent(match)"></i></div><div class="skill-chips">@for (skill of match.matched_skills; track skill) {<span class="skill-chip matched">OK {{ skill }}</span>} @for (skill of match.missing_skills; track skill) {<span class="skill-chip missing">! {{ skill }}</span>}</div></section>
              <section class="drawer-section"><div class="section-heading"><h3>Resume evidence</h3></div>@if (skillEvidence(match).length) {@for (item of skillEvidence(match); track item.skill) {<div class="evidence-item"><b>{{ item.skill }}</b><span>{{ item.evidence || 'Evidence excerpt unavailable' }}</span></div>}} @else {<p class="muted">Detailed evidence is not included in the current API response. No evidence has been fabricated.</p>}</section>
              <section class="drawer-section"><div class="section-heading"><h3>Scoring factors</h3></div>@for (factor of factorEntries(match); track factor.key) {<div class="factor-row"><span>{{ factor.label }}</span><b>{{ factor.value | number:'1.0-1' }}%</b></div>} @empty {<div class="factor-row"><span>Mandatory skills</span><b>{{ match.skill_score | number:'1.0-1' }}%</b></div><div class="factor-row"><span>Experience</span><b>{{ match.exp_score | number:'1.0-1' }}%</b></div><div class="factor-row"><span>Location</span><b>{{ match.loc_score | number:'1.0-1' }}%</b></div>}</section>
              <section class="drawer-section"><h3>Recruiter notes</h3><textarea rows="3" [ngModel]="noteDraft()" (ngModelChange)="noteDraft.set($event)" placeholder="Add recruiter notes…"></textarea><button class="save-note" (click)="saveNotes(match)">Save notes</button></section>
              <footer class="drawer-actions"><button class="shortlist-button" (click)="updateStatus(match,'shortlisted')">OK Shortlist</button><button class="review-button" (click)="updateStatus(match,'pending')">Needs review</button><button class="reject-button" (click)="updateStatus(match,'rejected')">× Reject</button></footer>
            </aside>
          } @else if (selectedCandidateId() !== null) {
            <aside class="evaluation-drawer"><div class="drawer-heading"><div><small>CANDIDATE PROFILE</small><h2>{{ selectedCandidateName() }}</h2><p>{{ selectedCandidateEmail() }}</p></div><button class="close-button" (click)="closeDrawer()">×</button></div><p class="muted">Select an available result to inspect its evaluation.</p>@for (m of selectedCandidateMatches(); track m.id) {<button class="match-link" (click)="selectMatch(m)"><span><b>{{ requirementTitle(m.requirement_id) }}</b><small>{{ requirementCustomer(m.requirement_id) }}</small></span><strong>{{ m.score | number:'1.1-1' }}%</strong></button>}</aside>
          }
        </section>
      }
      <p class="page-disclaimer">AI-assisted scores are decision-support indicators. Recruiters must validate resume evidence and assess candidates fairly.</p>
    </main>
  `
})
export class Matches implements OnInit {
  private api = inject(Api);
  requirements = signal<RequirementOption[]>([]);
  candidates = signal<CandidateRow[]>([]);
  loading = signal(false);
  running = signal(false);
  error = signal('');
  candidateQuery = signal('');
  customerFilter = signal('all');
  requirementFilter = signal('all');
  scoreFilter = signal('0');
  hideBelow50 = signal(false);
  selectedCandidateId = signal<number | null>(null);
  selectedMatch = signal<Match | null>(null);
  noteDraft = signal('');
  page = signal(1);
  pageSize = signal(10);

  customers = computed(() => [...new Set(this.requirements().map(r => r.customer).filter(Boolean))].sort());
  filteredRequirementOptions = computed(() => this.requirements().filter(r => this.customerFilter() === 'all' || r.customer === this.customerFilter()));
  filteredCandidates = computed(() => {
    const query = this.candidateQuery().trim().toLowerCase();
    const minimum = Number(this.scoreFilter()) || 0;
    const reqId = this.requirementFilter() === 'all' ? null : Number(this.requirementFilter());
    return this.candidates().map(candidate => {
      const available = Object.values(candidate.matches);
      const selected = reqId === null
        ? (available.length ? available.reduce((best, item) => item.score > best.score ? item : best) : null)
        : candidate.matches[reqId] ?? null;
      return { ...candidate, selectedMatch: selected };
    }).filter(candidate => {
      const skillText = Object.values(candidate.matches).flatMap(m => [...(m.matched_skills ?? []), ...(m.missing_skills ?? [])]).join(' ');
      const textMatch = !query || `${candidate.name} ${candidate.email} ${skillText}`.toLowerCase().includes(query);
      const score = candidate.selectedMatch?.score ?? 0;
      const isUnscoredForSelectedRequirement =
        reqId !== null && candidate.selectedMatch === null && minimum === 0 && !this.hideBelow50();
      const scoreMatch = candidate.selectedMatch !== null
        ? score >= minimum
        : isUnscoredForSelectedRequirement;
      const hideMatch = !this.hideBelow50() || (candidate.selectedMatch !== null && score >= 50);
      return textMatch && scoreMatch && hideMatch;
    }).sort((a, b) => (b.selectedMatch?.score ?? -1) - (a.selectedMatch?.score ?? -1));
  });
  pagedCandidates = computed(() => { const start = (this.page() - 1) * this.pageSize(); return this.filteredCandidates().slice(start, start + this.pageSize()); });
  totalPages = computed(() => Math.max(1, Math.ceil(this.filteredCandidates().length / this.pageSize())));
  pageStart = computed(() => this.filteredCandidates().length ? (this.page() - 1) * this.pageSize() + 1 : 0);
  pageEnd = computed(() => Math.min(this.page() * this.pageSize(), this.filteredCandidates().length));
  strongCount = computed(() => this.candidates().filter(c => (c.bestMatch?.score ?? 0) >= 80).length);
  reviewCount = computed(() => this.candidates().filter(c => (c.bestMatch?.score ?? 0) >= 50 && (c.bestMatch?.score ?? 0) < 80).length);

  ngOnInit(): void { this.refresh(); }

  refresh(): void {
    this.loading.set(true); this.error.set('');
    this.api.getRequirements().subscribe({
      next: (requirements: Requirement[]) => {
        const active = requirements.filter(r => Number.isFinite(Number(r.id)));
        if (!active.length) { this.requirements.set([]); this.candidates.set([]); this.loading.set(false); return; }
        const calls = [this.api.getResumes().pipe(catchError(() => of([] as Resume[]))), ...active.map(r => this.api.getMatches(Number(r.id)).pipe(catchError(() => of([] as Match[]))))];
        forkJoin(calls).subscribe({
          next: results => {
            const resumes = (results[0] as Resume[]) || [];
            const matchSets = results.slice(1) as Match[][];
            const options = active.map(r => ({ id: Number(r.id), code: String((r as any).req_id ?? `REQ-${r.id}`), title: r.title || `Requirement ${r.id}`, customer: String((r as any).customer ?? ''), location: String((r as any).location ?? ''), experience: Number((r as any).experience_years ?? 0) }));
            const map = new Map<number, CandidateRow>();
            resumes.forEach(r => map.set(Number(r.id), { id: Number(r.id), name: r.name || r.filename || `Candidate ${r.id}`, email: r.email || '', phone: r.phone || '', experience: Number(r.experience_years || 0), matches: {}, bestMatch: null, selectedMatch: null }));
            matchSets.forEach(rows => rows.forEach(match => {
              const id = Number(match.resume_id);
              if (!map.has(id)) map.set(id, { id, name: match.candidate || `Candidate ${id}`, email: match.email || '', phone: match.phone || '', experience: Number(match.resume_experience || 0), matches: {}, bestMatch: null, selectedMatch: null });
              const candidate = map.get(id)!;
              candidate.matches[match.requirement_id] = match;
              if (!candidate.bestMatch || match.score > candidate.bestMatch.score) candidate.bestMatch = match;
            }));
            this.requirements.set(options);
            this.candidates.set([...map.values()].sort((a, b) => a.name.localeCompare(b.name)));
            this.loading.set(false); this.page.set(1);
            const selected = this.selectedMatch();
            if (selected) this.selectedMatch.set(map.get(selected.resume_id)?.matches[selected.requirement_id] ?? null);
          },
          error: e => { this.loading.set(false); this.error.set(e?.error?.detail || 'Unable to load matching results.'); }
        });
      },
      error: e => { this.loading.set(false); this.error.set(e?.error?.detail || 'Unable to load requirements.'); }
    });
  }

  hasSavedResultsForSelectedRequirement(): boolean {
    const id = this.requirementFilter() === 'all' ? null : Number(this.requirementFilter());
    return id !== null && this.candidates().some(candidate => !!candidate.matches[id]);
  }

  runSelectedRequirement(): void {
    const requirementId = this.requirementFilter() === 'all' ? null : Number(this.requirementFilter());
    if (requirementId === null || !Number.isFinite(requirementId)) {
      this.error.set('Select a requirement before running matching.');
      return;
    }
    this.running.set(true);
    this.error.set('');
    this.api.runMatching(requirementId).subscribe({
      next: () => {
        this.running.set(false);
        this.refresh();
      },
      error: e => {
        this.running.set(false);
        this.error.set(e?.error?.detail || 'Unable to run matching for this requirement.');
      }
    });
  }

  clearFilters(): void { this.candidateQuery.set(''); this.customerFilter.set('all'); this.requirementFilter.set('all'); this.scoreFilter.set('0'); this.hideBelow50.set(false); this.page.set(1); }
  initials(name: string): string { return name.trim().split(/\s+/).slice(0, 2).map(p => p[0]?.toUpperCase() ?? '').join('') || 'C'; }
  fitClass(score: number): string { return score >= 80 ? 'fit-strong' : score >= 65 ? 'fit-potential' : score >= 50 ? 'fit-partial' : 'fit-low'; }
  fitLabel(score: number): string { return score >= 80 ? 'Strong fit' : score >= 65 ? 'Potential fit' : score >= 50 ? 'Partial fit' : 'Low fit'; }
  hasGap(match: Match): boolean { return (match.missing_skills.length) > 0 || (match as any).match_details?.must_have_pass === false; }
  eligibility(match: Match): string { const d = (match as any).match_details; if (d?.eligibility_status) return String(d.eligibility_status); if (d?.must_have_pass === true) return 'eligible'; if ((match.matched_skills.length) > 0) return 'review'; return (match.missing_skills.length) > 0 ? 'not_eligible' : 'review'; }
  eligibilityLabel(match: Match): string { const value = this.eligibility(match); return value === 'eligible' ? 'Eligible' : value === 'not_eligible' ? 'Not eligible' : 'Review'; }
  eligibilityClass(match: Match): string { return this.eligibility(match).replace('_', '-'); }
  mandatoryPercent(match: Match): number { const total = (match.matched_skills.length) + (match.missing_skills.length); return total ? Math.round((match.matched_skills.length / total) * 100) : 0; }
  requirementTitle(id: number): string { return this.requirements().find(r => r.id === id)?.title ?? `Requirement ${id}`; }
  requirementCustomer(id: number): string { return this.requirements().find(r => r.id === id)?.customer ?? 'Customer not assigned'; }
  requirementCode(id: number): string { return this.requirements().find(r => r.id === id)?.code ?? `REQ-${id}`; }
  requirementHeading(): string { return this.requirementFilter() === 'all' ? 'Candidates ranked by best match' : this.requirementTitle(Number(this.requirementFilter())); }
  requirementSubheading(): string { return this.requirementFilter() === 'all' ? 'Best saved candidate score across all customer requirements' : `${this.requirementCustomer(Number(this.requirementFilter()))} · Requirement-specific candidate results`; }
  selectCandidate(candidate: CandidateRow): void { this.selectedCandidateId.set(candidate.id); this.selectedMatch.set(null); }
  openCandidate(candidate: CandidateRow): void { this.selectedCandidateId.set(candidate.id); this.selectedMatch.set(candidate.selectedMatch); this.noteDraft.set(candidate.selectedMatch?.notes ?? ''); }
  selectMatch(match: Match): void { this.selectedMatch.set(match); this.noteDraft.set(match.notes ?? ''); }
  closeDrawer(): void { this.selectedCandidateId.set(null); this.selectedMatch.set(null); }
  selectedCandidate(): CandidateRow | null { const id = this.selectedCandidateId(); return id === null ? null : this.candidates().find(c => c.id === id) ?? null; }
  selectedCandidateName(): string { return this.selectedCandidate()?.name ?? 'Candidate'; }
  selectedCandidateEmail(): string { return this.selectedCandidate()?.email ?? ''; }
  selectedCandidateMatches(): Match[] { const c = this.selectedCandidate(); return c ? Object.values(c.matches).sort((a, b) => b.score - a.score) : []; }
  skillEvidence(match: Match): { skill: string; evidence: string | null }[] { const evidence = (match as any).match_details?.skill_evidence; return Array.isArray(evidence) ? evidence : []; }
  factorEntries(match: Match): { key: string; label: string; value: number }[] { const factors = (match as any).match_details?.factor_scores ?? {}; return Object.entries(factors).map(([key, value]) => ({ key, label: key.replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase()), value: Number(value) })).filter(x => Number.isFinite(x.value)); }
  statusClass(status: string): string { const s = String(status || 'pending').toLowerCase(); return s === 'shortlisted' ? 'status-shortlisted' : s === 'rejected' ? 'status-rejected' : 'status-pending'; }
  updateStatus(match: Match, status: 'shortlisted' | 'pending' | 'rejected'): void { this.api.updateMatch(match.id, { status }).subscribe({ next: () => { this.selectedMatch.set({ ...match, status }); this.refresh(); }, error: e => this.error.set(e?.error?.detail || 'Unable to update recruiter status.') }); }
  saveNotes(match: Match): void { this.api.updateMatch(match.id, { notes: this.noteDraft() }).subscribe({ next: () => { this.selectedMatch.set({ ...match, notes: this.noteDraft() }); this.refresh(); }, error: e => this.error.set(e?.error?.detail || 'Unable to save recruiter notes.') }); }
  previousPage(): void { this.page.set(Math.max(1, this.page() - 1)); }
  nextPage(): void { this.page.set(Math.min(this.totalPages(), this.page() + 1)); }
  exportCsv(): void {
    const rows = this.filteredCandidates(), quote = (value: unknown) => `"${String(value ?? '').replace(/"/g, '""')}"`;
    const lines = [['Candidate', 'Email', 'Experience', 'Best requirement', 'Customer', 'Score', 'Matched primary skills', 'Missing primary skills', 'Recruiter status'].map(quote).join(','), ...rows.map(c => { const m = c.selectedMatch; return [c.name, c.email, c.experience, m ? this.requirementTitle(m.requirement_id) : '', m ? this.requirementCustomer(m.requirement_id) : '', m?.score ?? '', m?.matched_skills?.join('; ') ?? '', m?.missing_skills?.join('; ') ?? '', m?.status ?? ''].map(quote).join(','); })];
    const blob = new Blob([lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'talentflow-candidate-match-results.csv'; anchor.click(); URL.revokeObjectURL(url);
  }
}
