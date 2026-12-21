import { Component, inject, signal, computed, OnInit } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Api, Customer, CustomerRequirement } from '../../api';

@Component({
  selector: 'app-customers',
  imports: [RouterLink],
  template: `
    <h2>Customer name</h2>

    <section class="strip-box">
      <div class="strip" #strip>
        <button class="ccard" [class.sel]="selected() === ''" (click)="pick('')">
          <b>All customers</b>
          <span class="link">{{ total() }} Requirement{{ total() === 1 ? '' : 's' }} ›</span>
        </button>
        @for (c of customers(); track c.name) {
          <button class="ccard" [class.sel]="selected() === c.name" (click)="pick(c.name)">
            <b [title]="c.name">{{ c.name }}</b>
            <span class="link">{{ c.requirements }} Requirement{{ c.requirements === 1 ? '' : 's' }} ›</span>
          </button>
        }
      </div>
      <button class="next" (click)="scroll(strip)" aria-label="Scroll customers">›</button>
    </section>

    @if (error()) { <p class="err">{{ error() }}</p> }

    @if (!customers().length && !error()) {
      <p class="hint">No customers yet. Add requirements with a customer name on the Requirements page.</p>
    }

    @if (customers().length) {
      <div class="listhead">
        <h3>{{ selected() || 'All customers' }}</h3>
        <span class="hint">{{ items().length }} requirement{{ items().length === 1 ? '' : 's' }}</span>
      </div>

      @for (r of items(); track r.id) {
        <article class="job">
          <div class="top">
            <h4>{{ r.title }}</h4>
            <span class="cust">{{ r.customer }}</span>
          </div>
          <div class="meta">
            {{ r.experience_years }} Yrs · {{ r.location || 'Any location' }} · {{ r.openings }} opening{{ r.openings === 1 ? '' : 's' }}
          </div>
          <div class="skills">
            @for (s of skillList(r.skills); track s) { <span class="chip">{{ s }}</span> }
          </div>
          <div class="foot">
            <span class="hint">
              {{ r.candidates }} candidate{{ r.candidates === 1 ? '' : 's' }} matched · {{ r.shortlisted }} shortlisted
              @if (r.best_score !== null) { · best {{ r.best_score }}% }
            </span>
            <a class="btn" routerLink="/matches" [queryParams]="{ requirement: r.id }">View matches</a>
          </div>
        </article>
      }
    }
  `,
  styles: `
    .strip-box { position:relative; background:#ebecf2; border-radius:16px; padding:22px 22px; margin-bottom:24px; }
    .strip { display:flex; gap:16px; overflow-x:auto; scroll-snap-type:x proximity; padding:4px 40px 4px 2px; scrollbar-width:none; }
    .strip::-webkit-scrollbar { display:none; }
    .ccard { flex:0 0 230px; scroll-snap-align:start; text-align:left; background:#fff; border:2px solid transparent;
             border-radius:14px; padding:18px 20px; cursor:pointer; display:flex; flex-direction:column; gap:12px;
             font-family:inherit; box-shadow:0 1px 3px rgba(0,0,0,.05); }
    .ccard:hover { box-shadow:0 4px 12px rgba(0,0,0,.1); }
    .ccard.sel { border-color:#d71920; }
    .ccard b { font-size:18px; color:#111827; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .ccard .link { color:#d71920; font-size:14px; font-weight:600; }
    .next { position:absolute; right:12px; top:50%; transform:translateY(-50%); width:34px; height:34px;
            border-radius:50%; border:1px solid #d1d5db; background:#fff; cursor:pointer; font-size:20px; line-height:1; color:#6b7280; }
    .next:hover { color:#d71920; border-color:#d71920; }
    .listhead { display:flex; align-items:baseline; gap:12px; margin-bottom:12px; }
    .listhead h3 { margin:0; font-size:20px; }
    .hint { color:#64748b; font-size:13px; }
    .err { color:#b91c1c; }
    .job { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:18px 20px; margin-bottom:14px; }
    .job:hover { box-shadow:0 4px 14px rgba(0,0,0,.08); }
    .top { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; }
    .top h4 { margin:0; font-size:18px; }
    .cust { background:#fde8e8; color:#9b1c1c; border-radius:10px; padding:2px 10px; font-size:12px; white-space:nowrap; }
    .meta { color:#475569; font-size:14px; margin:8px 0; }
    .chip { display:inline-block; padding:3px 10px; margin:2px 6px 2px 0; border-radius:12px; font-size:12px; background:#f3f4f6; color:#374151; }
    .foot { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:10px;
            border-top:1px solid #f1f1f1; padding-top:10px; flex-wrap:wrap; }
    .btn { padding:7px 16px; background:#d71920; color:#fff; border-radius:18px; text-decoration:none; font-weight:600; font-size:13px; }
    .btn:hover { background:#b3131a; }
  `,
})
export class Customers implements OnInit {
  private api = inject(Api);

  customers = signal<Customer[]>([]);
  items = signal<CustomerRequirement[]>([]);
  selected = signal('');
  error = signal('');
  total = computed(() => this.customers().reduce((sum, c) => sum + c.requirements, 0));

  ngOnInit() {
    this.api.getCustomers().subscribe({
      next: (c) => {
        this.customers.set(c);
        this.pick('');
      },
      error: () => this.error.set('Could not load customers. Is the backend running?'),
    });
  }

  pick(name: string) {
    this.selected.set(name);
    this.api.getCustomerRequirements(name).subscribe({
      next: (r) => {
        this.items.set(r);
        this.error.set('');
      },
      error: () => this.error.set('Could not load requirements. Check the backend terminal.'),
    });
  }

  skillList(skills: string) {
    return (skills || '').split(',').map((s) => s.trim()).filter(Boolean);
  }

  scroll(el: HTMLElement) {
    el.scrollBy({ left: 320, behavior: 'smooth' });
  }
}
