import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Api, Match, Requirement } from '../../api';
import { catchError, forkJoin, of } from 'rxjs';

interface MatrixRequirement {
  id: number;
  code: string;
  title: string;
  customer: string;
  location: string;
  experience: number;
}

interface MatrixCandidate {
  id: number;
  name: string;
  email: string;
  phone: string;
  experience: number;
  matches: Record<number, Match>;
  bestMatch: Match | null;
}

@Component({
  selector: 'app-matches',
  imports: [FormsModule, DecimalPipe],
  template: `
    <main class="workspace">
      <header class="page-head">
        <div>
          <div class="eyebrow">TALENTFLOW / RECRUITMENT INTELLIGENCE</div>
          <h1>Match results</h1>
          <p class="subtitle">Find the strongest candidate-to-role matches across your customers.</p>
        </div>
        <div class="head-actions">
          <span class="sync-state"><i></i> Saved matching results</span>
          <button class="btn btn-light" (click)="refresh()" [disabled]="loading()">
            <span class="btn-icon">↻</span> {{ loading() ? 'Refreshing' : 'Refresh' }}
          </button>
          <button class="btn btn-primary" (click)="exportCsv()" [disabled]="!filteredCandidates().length">↓ Export CSV</button>
        </div>
      </header>

      <section class="metric-grid">
        <article class="metric-card">
          <div class="metric-label">Customer requirements</div>
          <div class="metric-value">{{ requirements().length }}</div>
          <div class="metric-foot">Across all customers</div>
        </article>
        <article class="metric-card">
          <div class="metric-label">Candidate profiles</div>
          <div class="metric-value">{{ candidates().length }}</div>
          <div class="metric-foot">Unique resume profiles</div>
        </article>
        <article class="metric-card">
          <div class="metric-label">Strong matches</div>
          <div class="metric-value">{{ strongMatchCount() }}</div>
          <div class="metric-foot">80%+ overall score</div>
        </article>
        <article class="metric-card">
          <div class="metric-label">Need recruiter review</div>
          <div class="metric-value">{{ reviewCount() }}</div>
          <div class="metric-foot">Potential or partial fit</div>
        </article>
      </section>

      @if (error()) {
        <div class="error-banner"><b>Unable to load results.</b> {{ error() }}</div>
      }

      <section class="filter-panel">
        <div class="search-field">
          <span class="search-icon">⌕</span>
          <input aria-label="Search candidates" [ngModel]="candidateQuery()" (ngModelChange)="candidateQuery.set($event)" placeholder="Search candidate name or email" />
        </div>
        <div class="search-field">
          <span class="search-icon">⌕</span>
          <input aria-label="Search customer requirements" [ngModel]="requirementQuery()" (ngModelChange)="requirementQuery.set($event)" placeholder="Filter customer or job title" />
        </div>
        <select aria-label="Minimum score filter" [ngModel]="scoreFilter()" (ngModelChange)="scoreFilter.set($event)">
          <option value="0">All score ranges</option>
          <option value="50">50% and above</option>
          <option value="65">65% and above</option>
          <option value="80">80% and above</option>
        </select>
        <select aria-label="Other suitable role threshold" [ngModel]="otherThreshold()" (ngModelChange)="otherThreshold.set($event)">
          <option value="50">Other roles: 50%+</option>
          <option value="60">Other roles: 60%+</option>
          <option value="65">Other roles: 65%+</option>
          <option value="70">Other roles: 70%+</option>
          <option value="80">Other roles: 80%+</option>
        </select>
        <label class="toggle-filter">
          <input type="checkbox" [ngModel]="hideNoFits()" (ngModelChange)="hideNoFits.set($event)" />
          <span>Hide below 50%</span>
        </label>
        <button class="clear-btn" (click)="clearFilters()">Clear filters</button>
      </section>

      <section class="legend-row">
        <span><i class="legend-dot strong"></i> Strong <b>80%+</b></span>
        <span><i class="legend-dot potential"></i> Potential <b>65–79%</b></span>
        <span><i class="legend-dot partial"></i> Partial <b>50–64%</b></span>
        <span><i class="legend-dot low"></i> Low <b>below 50%</b></span>
        <span><i class="legend-line"></i> Mandatory skill gap</span>
        <span class="legend-note">Select a score to inspect evidence</span>
      </section>

      @if (loading()) {
        <section class="loading-card"><span class="loader"></span> Building candidate comparison from saved match results…</section>
      } @else if (!requirements().length) {
        <section class="empty-card"><h2>No requirements yet</h2><p>Add customer requirements to start comparing candidate profiles.</p></section>
      } @else if (!candidates().length) {
        <section class="empty-card"><h2>No saved matching results</h2><p>Upload candidate resumes and run matching for your requirements. This screen does not create scores by itself.</p></section>
      } @else {
        <section class="results-heading">
          <div>
            <h2>Candidate comparison</h2>
            <p>{{ filteredCandidates().length }} of {{ candidates().length }} candidates · {{ visibleRequirements().length }} of {{ requirements().length }} requirements</p>
          </div>
          <div class="view-label"><span class="view-icon">▦</span> Multi-requirement matrix</div>
        </section>

        <section class="matrix-layout" [class.with-detail]="selectedMatch() !== null">
          <div class="matrix-card">
            <div class="matrix-scroll">
              <table>
                <thead>
                  <tr>
                    <th class="candidate-head">Candidate profile</th>
                    @for (req of visibleRequirements(); track req.id) {
                      <th class="req-head">
                        <span class="customer-name">{{ req.customer || 'Unassigned customer' }}</span>
                        <strong>{{ req.title }}</strong>
                        <span class="req-code">{{ req.code }}</span>
                        <span class="req-meta">{{ req.experience }}+ yrs · {{ req.location || 'Location flexible' }}</span>
                      </th>
                    }
                    <th class="best-head">Best match</th>
                  </tr>
                </thead>
                <tbody>
                  @for (candidate of filteredCandidates(); track candidate.id) {
                    <tr [class.row-selected]="selectedCandidateId() === candidate.id">
                      <td class="candidate-cell">
                        <button class="candidate-button" (click)="selectCandidate(candidate)">
                          <span class="avatar">{{ initials(candidate.name) }}</span>
                          <span class="candidate-copy">
                            <strong>{{ candidate.name }}</strong>
                            <small>{{ candidate.experience }} years experience</small>
                            <small>{{ candidate.email || 'Email not available' }}</small>
                            <em>{{ selectedCandidateId() === candidate.id ? 'Selected profile' : 'View candidate' }} →</em>
                          </span>
                        </button>
                      </td>
                      @for (req of visibleRequirements(); track req.id) {
                        <td class="score-cell" [class]="scoreCellClass(candidate.matches[req.id])"
                          [class.active-cell]="selectedMatch()?.id === candidate.matches[req.id]?.id"
                          (click)="openMatch(candidate, req.id)" [title]="scoreCellTitle(candidate.matches[req.id])">
                          @if (candidate.matches[req.id]; as match) {
                            <strong>{{ match.score | number:'1.1-1' }}%</strong>
                            <span class="cell-status">{{ eligibilityLabel(match) }}</span>
                            @if (hasMandatoryGap(match)) { <i class="gap-underline"></i> }
                          } @else {
                            <span class="not-run">Not run</span>
                          }
                        </td>
                      }
                      <td class="best-cell">
                        @if (candidate.bestMatch; as best) {
                          <strong>{{ best.score | number:'1.1-1' }}%</strong>
                          <span class="fit-tag" [class]="fitClass(best.score)">{{ fitLabel(best.score) }}</span>
                          <b>{{ requirementTitle(best.requirement_id) }}</b>
                          <small>{{ requirementCustomer(best.requirement_id) }}</small>
                          <small class="gate-label">Mandatory: {{ eligibilityLabel(best) }}</small>
                        } @else {
                          <span class="muted">No saved result</span>
                        }
                      </td>
                    </tr>
                  } @empty {
                    <tr><td class="no-results" [attr.colspan]="visibleRequirements().length + 2">No candidates match the current filters.</td></tr>
                  }
                </tbody>
              </table>
            </div>
            <footer class="matrix-footer">
              <span>Showing {{ filteredCandidates().length }} candidates</span>
              <span>Empty cells indicate matching has not been run or no result is saved for that pair.</span>
            </footer>
          </div>

          @if (selectedMatch(); as match) {
            <aside class="detail-panel">
              <div class="detail-top">
                <div>
                  <span class="panel-eyebrow">MATCH EVALUATION</span>
                  <h2>{{ selectedCandidateName() }}</h2>
                  <p>{{ requirementTitle(match.requirement_id) }}</p>
                </div>
                <button class="close-btn" aria-label="Close evaluation" (click)="closeDetails()">×</button>
              </div>
              <div class="score-summary">
                <div>
                  <span class="panel-eyebrow">OVERALL MATCH</span>
                  <strong>{{ match.score | number:'1.1-1' }}%</strong>
                  <span class="fit-tag" [class]="fitClass(match.score)">{{ fitLabel(match.score) }}</span>
                </div>
                <div class="eligibility-box" [class]="eligibilityClass(match)">
                  <span>Mandatory gate</span>
                  <b>{{ eligibilityLabel(match) }}</b>
                </div>
              </div>
              <section class="detail-section">
                <div class="section-title"><h3>Primary skills</h3><span>{{ match.matched_skills.length }} matched · {{ match.missing_skills.length }} missing</span></div>
                @if (match.matched_skills.length) {
                  <div class="skill-list">
                    @for (skill of match.matched_skills; track skill) { <span class="skill-chip matched">✓ {{ skill }}</span> }
                  </div>
                } @else { <p class="empty-hint">No primary skills matched in the saved result.</p> }
                @if (match.missing_skills.length) {
                  <div class="skill-list missing-list">
                    @for (skill of match.missing_skills; track skill) { <span class="skill-chip missing">! {{ skill }}</span> }
                  </div>
                }
              </section>
              <section class="detail-section">
                <div class="section-title"><h3>Evidence from resume</h3></div>
                @if (skillEvidence(match).length) {
                  @for (item of skillEvidence(match); track item.skill) {
                    <div class="evidence-row"><b>{{ item.skill }}</b><span>{{ item.evidence || 'No evidence excerpt returned' }}</span></div>
                  }
                } @else { <p class="empty-hint">Detailed resume evidence is not available in this response.</p> }
              </section>
              <section class="detail-section">
                <div class="section-title"><h3>Score factors</h3></div>
                @for (factor of factorEntries(match); track factor.key) {
                  <div class="factor-row"><span>{{ factor.label }}</span><b>{{ factor.value | number:'1.0-1' }}%</b></div>
                } @empty { <p class="empty-hint">Factor details are not available.</p> }
              </section>
              <section class="detail-section">
                <div class="section-title"><h3>Recruiter guidance</h3></div>
                @if (recommendations(match).length) {
                  <ul class="recommendation-list">
                    @for (recommendation of recommendations(match); track recommendation) { <li>{{ recommendation }}</li> }
                  </ul>
                } @else { <p class="empty-hint">No additional recommendations returned.</p> }
              </section>
              <div class="recruiter-actions">
                <span class="current-status">Status: <b>{{ match.status }}</b></span>
                <div>
                  <button class="btn btn-shortlist" (click)="updateStatus(match, 'shortlisted')">Shortlist</button>
                  <button class="btn btn-reject" (click)="updateStatus(match, 'rejected')">Reject</button>
                </div>
              </div>
            </aside>
          } @else if (selectedCandidateId() !== null) {
            <aside class="detail-panel profile-panel">
              <div class="detail-top">
                <div><span class="panel-eyebrow">CANDIDATE PROFILE</span><h2>{{ selectedCandidateName() }}</h2><p>Select a scored cell to view a role-specific evaluation.</p></div>
                <button class="close-btn" (click)="closeDetails()">×</button>
              </div>
              <p class="profile-note">This candidate has {{ selectedCandidateMatchCount() }} saved requirement match(es).</p>
              <div class="profile-match-list">
                @for (match of selectedCandidateMatches(); track match.id) {
                  <button (click)="selectSavedMatch(match)">
                    <span><b>{{ requirementTitle(match.requirement_id) }}</b><small>{{ requirementCustomer(match.requirement_id) }}</small></span>
                    <strong>{{ match.score | number:'1.1-1' }}%</strong>
                  </button>
                }
              </div>
            </aside>
          }
        </section>
      }

      <footer class="page-note">AI-assisted scores support recruiter decisions. Always validate skill evidence and conduct appropriate interviews.</footer>
    </main>
  `,
  styleUrl: './matches.css'
})
export class Matches implements OnInit {
  private api = inject(Api);

  requirements = signal<MatrixRequirement[]>([]);
  candidates = signal<MatrixCandidate[]>([]);
  loading = signal(false);
  error = signal('');
  selectedCandidateId = signal<number | null>(null);
  selectedMatch = signal<Match | null>(null);

  candidateQuery = signal('');
  requirementQuery = signal('');
  scoreFilter = signal('0');
  otherThreshold = signal('65');
  hideNoFits = signal(false);

  visibleRequirements = computed(() => {
    const query = this.requirementQuery().trim().toLowerCase();
    return this.requirements().filter(req =>
      !query || `${req.title} ${req.customer} ${req.code}`.toLowerCase().includes(query)
    );
  });

  filteredCandidates = computed(() => {
    const query = this.candidateQuery().trim().toLowerCase();
    const minimum = Number(this.scoreFilter()) || 0;
    return this.candidates()
      .filter(candidate => {
        const textMatch = !query || `${candidate.name} ${candidate.email}`.toLowerCase().includes(query);
        const visibleIds = new Set(this.visibleRequirements().map(req => req.id));
        const scores = Object.entries(candidate.matches)
          .filter(([id]) => visibleIds.has(Number(id)))
          .map(([, match]) => match.score);
        const scoreMatch = scores.some(score => score >= minimum);
        const bestScore = candidate.bestMatch?.score ?? 0;
        const fitMatch = !this.hideNoFits() || bestScore >= 50;
        return textMatch && scoreMatch && fitMatch;
      })
      .sort((a, b) => (b.bestMatch?.score ?? -1) - (a.bestMatch?.score ?? -1));
  });

  strongMatchCount = computed(() =>
    this.candidates().filter(candidate => candidate.bestMatch !== null && candidate.bestMatch.score >= 80).length
  );

  reviewCount = computed(() =>
    this.candidates().filter(candidate => candidate.bestMatch !== null && candidate.bestMatch.score >= 50 && candidate.bestMatch.score < 80).length
  );

  ngOnInit(): void {
    this.refresh();
  }

  refresh(): void {
    this.loading.set(true);
    this.error.set('');
    this.api.getRequirements().subscribe({
      next: (requirements: Requirement[]) => {
        const active = requirements.filter(req => Number.isFinite(Number(req.id)));
        if (!active.length) {
          this.requirements.set([]);
          this.candidates.set([]);
          this.loading.set(false);
          return;
        }

        const requests = active.map(req =>
          this.api.getMatches(Number(req.id)).pipe(catchError(() => of([] as Match[])))
        );

        forkJoin(requests).subscribe({
          next: resultSets => {
            const matrixRequirements: MatrixRequirement[] = active.map(req => ({
              id: Number(req.id),
              code: String((req as any).req_id ?? `REQ-${req.id}`),
              title: req.title || `Requirement ${req.id}`,
              customer: String(req.customer ?? ''),
              location: String(req.location ?? ''),
              experience: Number(req.experience_years ?? 0)
            }));

            const byCandidate = new Map<number, MatrixCandidate>();
            resultSets.forEach((rows, index) => {
              const requirementId = matrixRequirements[index].id;
              rows.forEach(match => {
                const candidateId = Number(match.resume_id);
                if (!byCandidate.has(candidateId)) {
                  byCandidate.set(candidateId, {
                    id: candidateId,
                    name: match.candidate || `Candidate ${candidateId}`,
                    email: match.email || '',
                    phone: match.phone || '',
                    experience: Number(match.resume_experience || 0),
                    matches: {},
                    bestMatch: null
                  });
                }
                const candidate = byCandidate.get(candidateId)!;
                candidate.matches[requirementId] = match;
                if (!candidate.bestMatch || match.score > candidate.bestMatch.score) {
                  candidate.bestMatch = match;
                }
              });
            });

            this.requirements.set(matrixRequirements);
            this.candidates.set([...byCandidate.values()]);
            this.loading.set(false);

            const selectedId = this.selectedCandidateId();
            if (selectedId !== null && !byCandidate.has(selectedId)) {
              this.closeDetails();
            } else if (this.selectedMatch()) {
              const current = this.selectedMatch()!;
              const updated = byCandidate.get(current.resume_id)?.matches[current.requirement_id];
              this.selectedMatch.set(updated ?? null);
            }
          },
          error: err => {
            this.loading.set(false);
            this.error.set(err?.error?.detail || 'Could not assemble candidate match results.');
          }
        });
      },
      error: err => {
        this.loading.set(false);
        this.error.set(err?.error?.detail || 'Could not load requirements.');
      }
    });
  }

  clearFilters(): void {
    this.candidateQuery.set('');
    this.requirementQuery.set('');
    this.scoreFilter.set('0');
    this.otherThreshold.set('65');
    this.hideNoFits.set(false);
  }

  selectCandidate(candidate: MatrixCandidate): void {
    this.selectedCandidateId.set(candidate.id);
    this.selectedMatch.set(candidate.bestMatch);
  }

  openMatch(candidate: MatrixCandidate, requirementId: number): void {
    const match = candidate.matches[requirementId];
    if (!match) return;
    this.selectedCandidateId.set(candidate.id);
    this.selectedMatch.set(match);
  }

  selectSavedMatch(match: Match): void {
    this.selectedMatch.set(match);
  }

  closeDetails(): void {
    this.selectedCandidateId.set(null);
    this.selectedMatch.set(null);
  }

  selectedCandidate(): MatrixCandidate | null {
    const id = this.selectedCandidateId();
    return id === null ? null : this.candidates().find(candidate => candidate.id === id) ?? null;
  }

  selectedCandidateName(): string {
    return this.selectedCandidate()?.name ?? 'Candidate evaluation';
  }

  selectedCandidateMatches(): Match[] {
    const candidate = this.selectedCandidate();
    return candidate ? Object.values(candidate.matches).sort((a, b) => b.score - a.score) : [];
  }

  selectedCandidateMatchCount(): number {
    return this.selectedCandidateMatches().length;
  }

  initials(name: string): string {
    return name.trim().split(/\s+/).slice(0, 2).map(part => part[0]?.toUpperCase() ?? '').join('') || 'C';
  }

  fitClass(score: number): string {
    return score >= 80 ? 'fit-strong' : score >= 65 ? 'fit-potential' : score >= 50 ? 'fit-partial' : 'fit-low';
  }

  fitLabel(score: number): string {
    return score >= 80 ? 'Strong fit' : score >= 65 ? 'Potential fit' : score >= 50 ? 'Partial fit' : 'Low fit';
  }

  scoreCellClass(match?: Match): string {
    if (!match) return 'score-cell fit-missing';
    return `score-cell ${this.fitClass(match.score)}`;
  }

  scoreCellTitle(match?: Match): string {
    if (!match) return 'No saved matching result for this candidate and requirement.';
    return `${match.score.toFixed(1)}% · ${match.missing_skills?.length ?? 0} mandatory skill gap(s). Select to inspect evidence.`;
  }

  hasMandatoryGap(match: Match): boolean {
    const details = (match as any).match_details;
    return details?.must_have_pass === false || (match.missing_skills?.length ?? 0) > 0;
  }

  eligibility(match: Match): string {
    const details = (match as any).match_details;
    if (details?.eligibility_status) return String(details.eligibility_status);
    if (details?.must_have_pass === true) return 'eligible';
    if ((match.matched_skills?.length ?? 0) > 0) return 'review';
    return (match.missing_skills?.length ?? 0) > 0 ? 'not_eligible' : 'review';
  }

  eligibilityLabel(match: Match): string {
    const value = this.eligibility(match);
    return value === 'eligible' ? 'Eligible' : value === 'review' ? 'Review' : 'Not eligible';
  }

  eligibilityClass(match: Match): string {
    return this.eligibility(match).replace('_', '-');
  }

  skillEvidence(match: Match): { skill: string; evidence: string | null }[] {
    const details = (match as any).match_details;
    return Array.isArray(details?.skill_evidence) ? details.skill_evidence : [];
  }

  recommendations(match: Match): string[] {
    const details = (match as any).match_details;
    return Array.isArray(details?.recommendations) ? details.recommendations : [];
  }

  factorEntries(match: Match): { key: string; label: string; value: number }[] {
    const details = (match as any).match_details;
    const factors = details?.factor_scores ?? {};
    return Object.entries(factors)
      .map(([key, value]) => ({
        key,
        label: key.replaceAll('_', ' ').replace(/\b\w/g, char => char.toUpperCase()),
        value: Number(value)
      }))
      .filter(item => Number.isFinite(item.value));
  }

  requirementTitle(id: number): string {
    return this.requirements().find(req => req.id === id)?.title ?? `Requirement ${id}`;
  }

  requirementCustomer(id: number): string {
    return this.requirements().find(req => req.id === id)?.customer ?? 'Customer not assigned';
  }

  updateStatus(match: Match, status: 'shortlisted' | 'rejected'): void {
    this.api.updateMatch(match.id, { status }).subscribe({
      next: () => {
        this.selectedMatch.set({ ...match, status });
        this.refresh();
      },
      error: err => this.error.set(err?.error?.detail || 'Could not update recruiter status.')
    });
  }

  exportCsv(): void {
    const reqs = this.visibleRequirements();
    const rows = this.filteredCandidates();
    const quote = (value: unknown) => `"${String(value ?? '').replace(/"/g, '""')}"`;
    const header = ['Candidate', 'Email', 'Experience', ...reqs.map(req => `${req.customer} - ${req.title}`), 'Best fit', 'Best score', 'Mandatory gate'];
    const lines = [
      header.map(quote).join(','),
      ...rows.map(candidate => {
        const best = candidate.bestMatch;
        return [
          candidate.name,
          candidate.email,
          candidate.experience,
          ...reqs.map(req => candidate.matches[req.id]?.score ?? ''),
          best ? this.requirementTitle(best.requirement_id) : '',
          best?.score ?? '',
          best ? this.eligibilityLabel(best) : ''
        ].map(quote).join(',');
      })
    ];
    const blob = new Blob([lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'talentflow-match-results.csv';
    anchor.click();
    URL.revokeObjectURL(url);
  }
}
