import { Component, inject, signal, computed, OnInit } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Api, Requirement } from '../../api';

@Component({
  selector: 'app-requirements',
  imports: [FormsModule],
  template: `
    <h2>Requirements</h2>

    <section class="box">
      <h3>Add a single requirement</h3>
      <form (ngSubmit)="save()">
        <input name="customer" [(ngModel)]="form.customer" list="customer-list" placeholder="Customer name" />
        <datalist id="customer-list">
          @for (c of customerNames(); track c) { <option [value]="c"></option> }
        </datalist>
        <input name="title" [(ngModel)]="form.title" placeholder="Job title" />
        <input name="skills" [(ngModel)]="form.skills" placeholder="Skills (comma separated)" />
        <input name="exp" type="number" [(ngModel)]="form.experience_years" placeholder="Years of experience" min="0" />
        <input name="loc" [(ngModel)]="form.location" placeholder="Location" />
        <input name="open" type="number" [(ngModel)]="form.openings" placeholder="Openings" min="1" />
        <button type="submit" [disabled]="saving()">{{ saving() ? 'Saving…' : 'Save' }}</button>
      </form>
      @if (formMessage()) { <p [class.err]="formError()">{{ formMessage() }}</p> }
    </section>

    <section class="box">
      <h3>Bulk upload (.xlsx or .csv)</h3>
      <p class="hint">Columns: customer, title, skills, experience_years, location, openings</p>
      <input type="file" accept=".csv,.xlsx" (change)="onFile($event)" />
      @if (message()) { <p>{{ message() }}</p> }
      @for (e of errors(); track e) { <p class="err">{{ e }}</p> }
    </section>

    <h3>Existing requirements ({{ items().length }})</h3>
    <table>
      <thead>
        <tr><th>Customer</th><th>Title</th><th>Skills</th><th>Exp</th><th>Location</th><th>Openings</th></tr>
      </thead>
      <tbody>
        @for (r of items(); track $index) {
          <tr>
            <td>
              <input class="cell" [value]="r.customer || ''" placeholder="Assign customer"
                     list="customer-list" (change)="setCustomer(r, $any($event.target).value)" />
            </td>
            <td>{{ r.title }}</td>
            <td>{{ r.skills }}</td>
            <td>{{ r.experience_years }}</td>
            <td>{{ r.location }}</td>
            <td>{{ r.openings }}</td>
          </tr>
        }
      </tbody>
    </table>
  `,
  styles: `
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:20px; }
    form { display:grid; gap:8px; }
    input { padding:8px; border:1px solid #cbd5e1; border-radius:6px; }
    button { padding:8px 14px; background:#d71920; color:#fff; border:0; border-radius:6px; cursor:pointer; }
    button:disabled { opacity:.5; }
    table { width:100%; border-collapse:collapse; background:#fff; }
    th, td { text-align:left; padding:8px; border-bottom:1px solid #e5e7eb; }
    input.cell { width:150px; padding:5px 8px; font-size:13px; }
    .hint { color:#64748b; font-size:13px; }
    .err { color:#b91c1c; font-size:13px; }
  `,
})
export class Requirements implements OnInit {
  private api = inject(Api);
  items = signal<Requirement[]>([]);
  message = signal('');
  errors = signal<string[]>([]);
  saving = signal(false);
  formMessage = signal('');
  formError = signal(false);
  form: Requirement = { customer: '', title: '', skills: '', experience_years: 0, location: '', openings: 1 };

  customerNames = computed(() =>
    [...new Set(this.items().map((r) => (r.customer ?? '').trim()).filter(Boolean))].sort(),
  );

  ngOnInit() {
    this.load();
  }

  load() {
    this.api.getRequirements().subscribe({
      next: (r) => this.items.set(r),
      error: () => this.message.set('Could not load requirements. Is the backend running?'),
    });
  }

  save() {
    const title = (this.form.title ?? '').trim();
    if (!title) {
      this.formError.set(true);
      this.formMessage.set('Job title is required.');
      return;
    }
    const body: Requirement = {
      customer: (this.form.customer ?? '').trim(),
      title,
      skills: (this.form.skills ?? '').trim(),
      experience_years: Number(this.form.experience_years) || 0,
      location: (this.form.location ?? '').trim(),
      openings: Number(this.form.openings) || 1,
    };
    this.saving.set(true);
    this.api.createRequirement(body).subscribe({
      next: () => {
        this.saving.set(false);
        this.formError.set(false);
        this.formMessage.set('Requirement saved.');
        this.form = { customer: '', title: '', skills: '', experience_years: 0, location: '', openings: 1 };
        this.load();
      },
      error: (e) => {
        this.saving.set(false);
        this.formError.set(true);
        this.formMessage.set(`Save failed (${e.status || 'no connection'}). Check the backend terminal.`);
      },
    });
  }

  setCustomer(r: Requirement, value: string) {
    if (!r.id) return;
    this.api.setRequirementCustomer(r.id, value).subscribe({
      next: () => this.load(),
      error: () => this.message.set('Could not save the customer. Check the backend terminal.'),
    });
  }

  onFile(ev: Event) {
    const file = (ev.target as HTMLInputElement).files?.[0];
    if (!file) return;
    this.api.uploadRequirements(file).subscribe({
      next: (res) => {
        this.message.set(`${res.added} requirement(s) added.`);
        this.errors.set(res.errors);
        this.load();
      },
      error: (e) => this.message.set(e.error?.detail ?? 'Upload failed'),
    });
  }
}
