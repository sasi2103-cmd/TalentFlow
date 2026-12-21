import { Component, OnInit, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { CommonModule } from '@angular/common';

const API = 'http://127.0.0.1:8000/api';
interface Requirement { id: number; title: string; customer?: string; req_id?: string; source_document?: string; skills?: string; }
interface SkillItem { id?: number; skill_name: string; category: string; importance: string; weight: number; minimum_proficiency: number; description: string; synonyms?: string[]; source_evidence?: string; confidence?: number; }
interface Matrix { id?: number; requirement_id: number; version?: number; status: string; provider?: string; model?: string; skills: SkillItem[]; }

@Component({
  selector: 'app-skill-matrix',
  standalone: true,
  imports: [FormsModule, CommonModule],
  template: `
    <section class="page">
      <div class="heading"><div><h1>AI Skill Matrix</h1><p>Generate an evidence-linked skill matrix from an existing TalentFlow requirement.</p></div><span class="status">Phase 1</span></div>
      <div class="panel">
        <label for="req">Select requirement / JD</label>
        <select id="req" [(ngModel)]="selectedId" (change)="loadMatrix()">
          <option [ngValue]="null">Choose a requirement</option>
          @for (r of requirements(); track r.id) { <option [ngValue]="r.id">SOW No: {{r.req_id || 'Not captured'}} | Req No: {{r.id}} — {{r.title}}{{r.customer ? ' · ' + r.customer : ''}}</option> }
        </select>
        <div class="actions"><button class="primary" (click)="generate()" [disabled]="!selectedId || busy()">{{busy() ? 'Analyzing…' : 'Generate skill matrix'}}</button><button (click)="loadMatrix()" [disabled]="!selectedId || busy()">Load latest</button></div>
        @if (message()) { <p class="message">{{message()}}</p> }
      </div>
      @if (matrix(); as m) {
        @if (m.skills.length) {
          <div class="panel">
            <div class="matrix-head"><div><h2>{{selectedTitle()}}</h2><p class="reference-line">{{selectedReference()}}</p><p>Version {{m.version}} · {{m.provider === 'openai' ? 'OpenAI' : 'Local rules'}}{{m.model ? ' · ' + m.model : ''}}</p></div><span class="status" [class.approved]="m.status === 'Approved'">{{m.status}}</span></div>
            <div class="summary"><span><b>{{m.skills.length}}</b> skills</span><span><b>{{mandatoryCount()}}</b> mandatory</span><span><b>{{totalWeight() | number:'1.0-2'}}%</b> total weight</span></div>
            <div class="table-wrap"><table><thead><tr><th>Skill</th><th>Category</th><th>Importance</th><th>Weight %</th><th>Min. level</th><th>JD evidence</th><th></th></tr></thead><tbody>
              @for (s of m.skills; track $index; let i = $index) {
                <tr><td><input [value]="s.skill_name" (input)="change(i,'skill_name',$any($event.target).value)" [disabled]="m.status === 'Approved'"></td>
                <td><input [value]="s.category" (input)="change(i,'category',$any($event.target).value)" [disabled]="m.status === 'Approved'"></td>
                <td><select [value]="s.importance" (change)="change(i,'importance',$any($event.target).value)" [disabled]="m.status === 'Approved'"><option>Mandatory</option><option>Desirable</option></select></td>
                <td><input class="weight" type="number" min="0" max="100" step="0.5" [value]="s.weight" (input)="change(i,'weight',$any($event.target).value)" [disabled]="m.status === 'Approved'"></td>
                <td><select [value]="s.minimum_proficiency" (change)="change(i,'minimum_proficiency',$any($event.target).value)" [disabled]="m.status === 'Approved'">@for (n of levels; track n) {<option [value]="n">{{n}}/5</option>}</select></td>
                <td class="evidence">{{s.source_evidence || 'Not supplied by JD parser'}}</td>
                <td><button class="remove" (click)="remove(i)" [disabled]="m.status === 'Approved'">×</button></td></tr>
              }
            </tbody></table></div>
            @if (m.status !== 'Approved') {
              <div class="actions"><button (click)="addSkill()">+ Add skill</button><button (click)="save()" [disabled]="busy()">Save changes</button><button class="primary" (click)="approve()" [disabled]="busy() || !validWeights()">Approve matrix</button></div>
              <p class="hint" [class.error]="!validWeights()">Weights must total 100%. Current total: {{totalWeight() | number:'1.0-2'}}%.</p>
            } @else { <p class="hint">This approved matrix is locked. Regenerate to create a new version.</p> }
          </div>
        } @else { <div class="panel empty">No matrix generated for this requirement yet. Select Generate skill matrix.</div> }
      }
    </section>
  `,
  styles: [`
    .page{max-width:1200px;margin:0 auto;padding:24px;color:#1f2937}.heading,.matrix-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}h1{margin:0 0 6px;font-size:25px}h2{margin:0 0 5px;font-size:18px}p{margin:0;color:#64748b}.status{border-radius:20px;background:#fff7ed;color:#9a3412;padding:6px 12px;font-size:12px;font-weight:700}.status.approved{background:#dcfce7;color:#166534}.panel{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:20px;margin-top:18px;box-shadow:0 2px 8px #0f172a08}label{display:block;font-weight:650;margin-bottom:8px}select,input{border:1px solid #cbd5e1;border-radius:7px;padding:9px;background:#fff;color:#1f2937;max-width:100%}#req{width:min(100%,680px)}.actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:14px}button{border:1px solid #cbd5e1;background:#fff;border-radius:7px;padding:9px 14px;cursor:pointer;font-weight:600;color:#334155}button:disabled{opacity:.5;cursor:not-allowed}.primary{background:#1d4ed8;color:white;border-color:#1d4ed8}.message{margin-top:12px;color:#0f766e}.matrix-head p{font-size:12px}.matrix-head .reference-line{font-size:13px;font-weight:650;color:#334155;margin:4px 0 3px}.summary{display:flex;gap:24px;padding:14px 0;color:#64748b}.summary b{color:#0f172a}.table-wrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #e2e8f0;vertical-align:top}th{background:#f8fafc;color:#475569;white-space:nowrap}td input{width:130px;min-width:95px;padding:7px}td select{padding:7px}.weight{width:75px!important}.evidence{min-width:220px;max-width:330px;color:#64748b;line-height:1.4}.remove{padding:3px 9px;color:#b91c1c}.hint{margin-top:12px;font-size:12px;color:#64748b}.hint.error{color:#b91c1c}.empty{color:#64748b}.error{color:#b91c1c}@media(max-width:700px){.page{padding:14px}.summary{gap:12px;flex-wrap:wrap}.heading{align-items:center}}
  `]
})
export class SkillMatrix implements OnInit {
  private http = inject(HttpClient);
  requirements = signal<Requirement[]>([]);
  matrix = signal<Matrix | null>(null);
  busy = signal(false);
  message = signal('');
  selectedId: number | null = null;
  levels = [1,2,3,4,5];
  ngOnInit() { this.http.get<Requirement[]>(`${API}/requirements`).subscribe({next:r=>this.requirements.set(r),error:()=>this.message.set('Unable to load requirements. Check that the TalentFlow backend is running.')}); }
  selectedTitle() { return this.requirements().find(r=>r.id===this.selectedId)?.title || 'Skill Matrix'; }
  selectedReference() { const r=this.requirements().find(x=>x.id===this.selectedId); return r ? `SOW No: ${r.req_id || 'Not captured'}  |  Req No: ${r.id}` : ''; }
  loadMatrix() { if (!this.selectedId) { this.matrix.set(null); return; } this.busy.set(true); this.message.set(''); this.http.get<Matrix>(`${API}/skill-matrix/${this.selectedId}`).subscribe({next:m=>{this.matrix.set(m);this.busy.set(false);},error:e=>{this.busy.set(false);this.message.set(e.error?.detail || 'Unable to load matrix.');}}); }
  generate() { if (!this.selectedId) return; this.busy.set(true);this.message.set('Analyzing JD and preparing skill matrix…');this.http.post<Matrix>(`${API}/skill-matrix/analyze/${this.selectedId}`,{}).subscribe({next:m=>{this.matrix.set(m);this.busy.set(false);this.message.set(m.provider==='openai'?'OpenAI analysis completed. Please review every skill and its evidence.':'Draft generated using local skill rules because OPENAI_API_KEY is not configured. Configure the key later to enable OpenAI analysis.');},error:e=>{this.busy.set(false);this.message.set(e.error?.detail || 'JD analysis failed.');}}); }
  change(index:number,key:keyof SkillItem,value:any) { const m=this.matrix();if(!m)return;const items=[...m.skills];const old={...items[index]};if(key==='weight'||key==='minimum_proficiency') (old as any)[key]=Number(value);else (old as any)[key]=value;items[index]=old;this.matrix.set({...m,skills:items}); }
  addSkill(){const m=this.matrix();if(!m)return;this.matrix.set({...m,skills:[...m.skills,{skill_name:'New skill',category:'Technical',importance:'Desirable',weight:0,minimum_proficiency:3,description:'',synonyms:[]}]});}
  remove(i:number){const m=this.matrix();if(!m)return;this.matrix.set({...m,skills:m.skills.filter((_,n)=>n!==i)});}
  totalWeight(){return (this.matrix()?.skills||[]).reduce((a,s)=>a+Number(s.weight||0),0);}
  validWeights(){return Math.abs(this.totalWeight()-100)<0.02 && (this.matrix()?.skills.length||0)>0;}
  mandatoryCount(){return (this.matrix()?.skills||[]).filter(s=>s.importance==='Mandatory').length;}
  save(){const m=this.matrix();if(!m?.id)return;this.busy.set(true);this.http.put<Matrix>(`${API}/skill-matrix/${m.id}`,{skills:m.skills}).subscribe({next:r=>{this.matrix.set(r);this.busy.set(false);this.message.set('Matrix changes saved.');},error:e=>{this.busy.set(false);this.message.set(e.error?.detail||'Unable to save matrix.');}});}
  approve(){const m=this.matrix();if(!m?.id||!this.validWeights())return;this.busy.set(true);this.http.post<Matrix>(`${API}/skill-matrix/${m.id}/approve`,{}).subscribe({next:r=>{this.matrix.set(r);this.busy.set(false);this.message.set('Skill matrix approved and locked.');},error:e=>{this.busy.set(false);this.message.set(e.error?.detail||'Approval failed.');}});}
}
