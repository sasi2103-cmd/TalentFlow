import { Component, inject, signal, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { API_BASE, AuthService, Role } from './auth';

interface UserRow {
  id: number;
  name: string;
  email: string;
  role: Role;
  vendor_id: number | null;
  vendor_name: string | null;
  active: number;
  created_at: string;
  last_login: string | null;
}
interface VendorRow {
  id: number;
  name: string;
  contact_email: string;
  users: number;
}

@Component({
  selector: 'app-users',
  imports: [FormsModule],
  template: `
    <h2>Users and vendors</h2>
    <p class="hint">Create recruiter, admin and vendor accounts. Candidates can register themselves on the sign-in page.</p>
    @if (message()) { <p [class.err]="isError()" class="msg">{{ message() }}</p> }

    <section class="box">
      <h3>Add a user</h3>
      <form class="grid" (ngSubmit)="createUser()">
        <input name="n" placeholder="Full name" [(ngModel)]="form.name" />
        <input name="e" type="email" placeholder="Email" [(ngModel)]="form.email" />
        <input name="p" type="text" placeholder="Temporary password" [(ngModel)]="form.password" />
        <select name="r" [(ngModel)]="form.role">
          <option value="recruiter">Recruiter</option>
          <option value="admin">Admin</option>
          <option value="vendor">Vendor</option>
          <option value="candidate">Candidate</option>
        </select>
        @if (form.role === 'vendor') {
          <select name="v" [(ngModel)]="form.vendor_id">
            <option [ngValue]="null">Choose vendor company...</option>
            @for (v of vendors(); track v.id) { <option [ngValue]="v.id">{{ v.name }}</option> }
          </select>
        }
        <button class="primary" type="submit">Create user</button>
      </form>
    </section>

    <section class="box">
      <h3>Vendor companies</h3>
      <form class="grid" (ngSubmit)="createVendor()">
        <input name="vn" placeholder="Company name" [(ngModel)]="vendorForm.name" />
        <input name="vc" type="email" placeholder="Contact email (optional)" [(ngModel)]="vendorForm.contact_email" />
        <button class="primary" type="submit">Add vendor</button>
      </form>
      <div class="scroll">
        <table>
          <thead><tr><th>Company</th><th>Contact</th><th>Users</th></tr></thead>
          <tbody>
            @for (v of vendors(); track v.id) {
              <tr><td>{{ v.name }}</td><td>{{ v.contact_email }}</td><td>{{ v.users }}</td></tr>
            }
          </tbody>
        </table>
        @if (!vendors().length) { <p class="hint">No vendors yet.</p> }
      </div>
    </section>

    <section class="box">
      <h3>All users ({{ users().length }})</h3>
      <div class="scroll">
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Vendor</th><th>Status</th><th>Last sign-in</th><th></th></tr></thead>
          <tbody>
            @for (u of users(); track u.id) {
              <tr>
                <td>{{ u.name }} @if (u.id === me()) { <span class="tag">you</span> }</td>
                <td>{{ u.email }}</td>
                <td>
                  @if (u.role === 'vendor' || u.id === me()) {
                    {{ u.role }}
                  } @else {
                    <select [ngModel]="u.role" (ngModelChange)="changeRole(u, $event)">
                      <option value="admin">admin</option>
                      <option value="recruiter">recruiter</option>
                      <option value="candidate">candidate</option>
                    </select>
                  }
                </td>
                <td>{{ u.vendor_name }}</td>
                <td><span class="pill" [class.off]="!u.active">{{ u.active ? 'Active' : 'Disabled' }}</span></td>
                <td>{{ u.last_login || 'never' }}</td>
                <td class="actions">
                  <button class="small" (click)="resetPassword(u)">Reset password</button>
                  @if (u.id !== me()) {
                    <button class="small" (click)="toggle(u)">{{ u.active ? 'Disable' : 'Enable' }}</button>
                  }
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </section>
  `,
  styles: `
    .hint { color:#64748b; font-size:13px; margin:4px 0 10px; }
    .msg { font-size:13px; color:#166534; }
    .err { color:#b91c1c; }
    .box { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:16px; margin-bottom:16px; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; margin-bottom:10px; }
    input, select { width:100%; min-width:0; box-sizing:border-box; padding:8px; border:1px solid #cbd5e1; border-radius:6px; }
    .primary { padding:8px 14px; background:#d71920; color:#fff; border:0; border-radius:6px; cursor:pointer; }
    .small { padding:4px 10px; border:1px solid #cbd5e1; background:#fff; border-radius:6px; font-size:12px; cursor:pointer; margin-right:4px; }
    .scroll { overflow:auto; }
    table { width:100%; border-collapse:collapse; }
    th, td { text-align:left; padding:8px; border-bottom:1px solid #e5e7eb; font-size:13px; vertical-align:middle; }
    .actions { white-space:nowrap; }
    .tag { font-size:11px; background:#f1f5f9; border-radius:6px; padding:1px 6px; margin-left:4px; }
    .pill { font-size:12px; background:#dcfce7; color:#166534; border-radius:99px; padding:2px 8px; }
    .pill.off { background:#fee2e2; color:#b91c1c; }
  `,
})
export class Users implements OnInit {
  private http = inject(HttpClient);
  private auth = inject(AuthService);

  users = signal<UserRow[]>([]);
  vendors = signal<VendorRow[]>([]);
  message = signal('');
  isError = signal(false);
  form: { name: string; email: string; password: string; role: Role; vendor_id: number | null } = {
    name: '', email: '', password: '', role: 'recruiter', vendor_id: null,
  };
  vendorForm = { name: '', contact_email: '' };

  me = () => this.auth.user()?.id ?? -1;

  ngOnInit() {
    this.load();
  }

  load() {
    this.http.get<UserRow[]>(`${API_BASE}/admin/users`).subscribe({
      next: (u) => this.users.set(u),
      error: (e) => this.fail(e, 'Could not load users.'),
    });
    this.http.get<VendorRow[]>(`${API_BASE}/admin/vendors`).subscribe({
      next: (v) => this.vendors.set(v),
      error: (e) => this.fail(e, 'Could not load vendors.'),
    });
  }

  private ok(text: string) {
    this.isError.set(false);
    this.message.set(text);
  }
  private fail(e: { error?: { detail?: string } }, fallback: string) {
    this.isError.set(true);
    this.message.set(e.error?.detail ?? fallback);
  }

  createUser() {
    this.http.post(`${API_BASE}/admin/users`, this.form).subscribe({
      next: () => {
        this.ok(`Created ${this.form.email}.`);
        this.form = { name: '', email: '', password: '', role: 'recruiter', vendor_id: null };
        this.load();
      },
      error: (e) => this.fail(e, 'Could not create the user.'),
    });
  }

  createVendor() {
    this.http.post(`${API_BASE}/admin/vendors`, this.vendorForm).subscribe({
      next: () => {
        this.ok(`Added vendor ${this.vendorForm.name}.`);
        this.vendorForm = { name: '', contact_email: '' };
        this.load();
      },
      error: (e) => this.fail(e, 'Could not add the vendor.'),
    });
  }

  private patch(u: UserRow, body: object, done: string) {
    this.http.patch(`${API_BASE}/admin/users/${u.id}`, body).subscribe({
      next: () => { this.ok(done); this.load(); },
      error: (e) => { this.fail(e, 'Could not update the user.'); this.load(); },
    });
  }

  toggle(u: UserRow) {
    this.patch(u, { active: !u.active }, `${u.email} is now ${u.active ? 'disabled' : 'active'}.`);
  }
  changeRole(u: UserRow, role: Role) {
    this.patch(u, { role }, `${u.email} is now ${role}.`);
  }
  resetPassword(u: UserRow) {
    const pw = window.prompt(`New password for ${u.email} (8+ characters, letters and numbers):`);
    if (pw) this.patch(u, { password: pw }, `Password reset for ${u.email}.`);
  }
}
