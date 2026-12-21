import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { Api, PipelineReport } from '../../api';

@Component({
  selector: 'app-pipeline',
  template: `
    <div class="page-head"><div><div class="eyebrow">RECRUITMENT WORKSPACE</div><h1>Pipeline</h1>
      <p class="subhead">Track match stages and outcomes across open requirements.</p></div>
      <div class="actions"><button class="secondary" (click)="refresh()">↻ Refresh report</button><button class="primary" (click)="exportCsv()">↓ Export pipeline CSV</button></div>
    </div>
    @if (error()) { <div class="error">{{ error() }}</div> }
    @if (report(); as r) {
      <section class="metrics">
        <article><small>Open requirements</small><strong>{{ r.open_requirements }}</strong></article>
        <article><small>Candidate profiles</small><strong>{{ r.candidate_profiles }}</strong></article>
        <article><small>Pairs evaluated</small><strong>{{ r.pairs_evaluated }}</strong></article>
        <article><small>Shortlisted</small><strong>{{ r.shortlisted }}</strong></article>
        <article><small>Vendor submissions</small><strong>{{ r.submitted }}</strong></article>
        <article><small>Interviews</small><strong>{{ r.interviews }}</strong></article>
        <article><small>Selected / placed</small><strong>{{ r.selected }}</strong></article>
        <article><small>Average score</small><strong>{{ r.average_score }}%</strong></article>
      </section>
      <section class="grid">
        <article class="panel"><div class="panel-head"><div><h2>Pipeline stages</h2><p>Current status for saved candidate and requirement pairs</p></div></div>
          @for (stage of r.stages; track stage.key) {
            <div class="stage-row"><span>{{ stage.label }}</span><div class="bar"><i [style.width.%]="width(stage.count)"></i></div><b>{{ stage.count }}</b></div>
          }
        </article>
        <article class="panel workload"><div class="panel-head"><div><h2>Recruiter workload</h2><p>Age is estimated from the latest match update</p></div></div>
          <div class="work-stat"><span>Average days in current stage</span><b>{{ r.average_days_in_stage }}</b></div>
          <div class="work-stat"><span>Pairs awaiting review</span><b>{{ awaiting(r) }}</b></div>
          <p class="note">Stage age is unavailable for pairs without an update timestamp.</p>
        </article>
      </section>
      <section class="panel req-panel"><div class="panel-head"><div><h2>Results by requirement</h2><p>Open requirements and their candidate outcomes</p></div></div>
        <div class="table-scroll"><table><thead><tr><th>Requirement</th><th>Pairs evaluated</th><th>Shortlisted</th><th>Submitted / offered</th><th>Interviews</th><th>Selected</th><th>Rejected</th><th>Average score</th></tr></thead>
          <tbody>@for (item of r.requirements; track item.requirement_id) {
            <tr><td><b>{{ item.title }}</b><small>{{ item.customer || 'No customer' }} · {{ item.req_id || ('REQ-' + item.requirement_id) }}</small></td>
              <td>{{ item.pairs }}</td><td>{{ item.shortlisted }}</td><td>{{ item.submitted }}</td><td>{{ item.interviews }}</td><td>{{ item.selected }}</td><td>{{ item.rejected }}</td><td>{{ item.average_score }}%</td></tr>
          } @empty { <tr><td colspan="8" class="empty">No open requirements yet.</td></tr> }</tbody>
        </table></div>
      </section>
    } @else if (!error()) { <p class="loading">Loading pipeline report…</p> }
  `,
  styles: `
    :host { display:block; color:#172b4d; }.page-head { display:flex; justify-content:space-between; align-items:center; gap:16px; margin-bottom:18px; }
    .eyebrow { color:#d71920; font-size:10px; letter-spacing:1.3px; font-weight:800; }.page-head h1 { margin:4px 0; font-size:26px; }
    .subhead,.panel-head p { color:#788397; font-size:12px; margin:0; }.actions { display:flex; gap:8px; }
    button { border:0; border-radius:8px; padding:10px 13px; font-size:11px; font-weight:700; cursor:pointer; }.primary { color:#fff; background:#d71920; }.secondary { color:#34465d; background:#eef2f6; }
    .metrics { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; margin-bottom:14px; }.metrics article,.panel { background:#fff; border:1px solid #e5eaf0; border-radius:11px; padding:14px; }
    .metrics small { display:block; color:#7b8798; font-size:10px; }.metrics strong { display:block; margin-top:7px; font-size:23px; }
    .grid { display:grid; grid-template-columns:1.25fr 1fr; gap:13px; margin-bottom:14px; }.panel-head { margin-bottom:13px; }.panel-head h2 { font-size:15px; margin:0 0 4px; }
    .stage-row { display:grid; grid-template-columns:130px 1fr 34px; align-items:center; gap:9px; margin:11px 0; font-size:10px; color:#52647a; }
    .bar { height:8px; background:#edf1f5; border-radius:20px; overflow:hidden; }.bar i { height:100%; display:block; background:#33469b; border-radius:20px; }
    .stage-row b { text-align:right; color:#26364b; }.work-stat { display:flex; justify-content:space-between; padding:14px 0; border-bottom:1px solid #edf1f5; color:#66758a; font-size:11px; }.work-stat b { color:#27374d; font-size:15px; }
    .note,.loading { color:#8692a3; font-size:10px; }.req-panel { padding:0; overflow:hidden; }.req-panel .panel-head { padding:15px 16px 0; }.table-scroll { overflow:auto; }table { border-collapse:collapse; width:100%; min-width:760px; text-align:left; }
    th,td { padding:10px 12px; border-bottom:1px solid #edf1f5; font-size:10px; }th { color:#7b8798; background:#fafbfd; font-weight:700; }td { color:#4d5d72; }td:first-child b,td:first-child small { display:block; }td:first-child small { margin-top:4px; color:#8894a5; }
    .empty { text-align:center; padding:24px; }.error { color:#a32129; background:#fff1f1; padding:10px; margin-bottom:12px; border-radius:8px; font-size:12px; }
    @media(max-width:850px) { .metrics { grid-template-columns:repeat(2,minmax(0,1fr)); }.grid { grid-template-columns:1fr; } }
    @media(max-width:600px) { .page-head { align-items:flex-start; flex-direction:column; }.actions { width:100%; flex-wrap:wrap; } }
  `,
})
export class Pipeline implements OnInit {
  private api = inject(Api);
  report = signal<PipelineReport | null>(null);
  error = signal('');
  maxStage = computed(() => Math.max(1, ...(this.report()?.stages.map(stage => stage.count) || [1])));

  ngOnInit() { this.refresh(); }
  refresh() {
    this.error.set('');
    this.api.getPipelineReport().subscribe({
      next: report => this.report.set(report),
      error: error => this.error.set(error?.error?.detail || 'Could not load pipeline report. Confirm the backend is running.'),
    });
  }
  width(count: number) { return count / this.maxStage() * 100; }
  awaiting(report: PipelineReport) { return report.stages.filter(stage => ['pending', 'screening', 'on_hold'].includes(stage.key)).reduce((sum, stage) => sum + stage.count, 0); }
  exportCsv() { this.api.exportPipelineReport().subscribe(blob => this.save(blob)); }
  private save(blob: Blob) {
    const url = URL.createObjectURL(blob); const link = document.createElement('a');
    link.href = url; link.download = 'talentflow-pipeline.csv'; link.click(); URL.revokeObjectURL(url);
  }
}
