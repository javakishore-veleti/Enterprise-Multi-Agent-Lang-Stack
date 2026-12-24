import { DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { ApiService } from '../../../core/api.service';
import { Patient, PatientDiagnoses, PatientSearchResponse, PatientTreatments } from '../../../core/models';

const PAGE_SIZE = 20;

type ColumnKey = 'name' | 'record' | 'blood_group';

@Component({
  selector: 'app-patient-data',
  imports: [DecimalPipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Patients</p>
        <h1>Patient Data</h1>
        <p class="page-header__lead">
          Sample patients from the OWL file. The list shows the first 100 patients. To see more, narrow the search.
        </p>
      </div>
    </header>

    <section class="card card--teal criteria" aria-labelledby="criteria-title">
      <h2 id="criteria-title" class="card-title">Search criteria</h2>
      <div class="criteria__fields">
        <label>
          <span>Patient name</span>
          <input type="search" placeholder="e.g. John" [value]="name()"
                 (input)="name.set($any($event.target).value)" (keydown.enter)="search()" />
        </label>
        <label>
          <span>Blood group</span>
          <input type="search" placeholder="e.g. A+" [value]="bloodGroup()"
                 (input)="bloodGroup.set($any($event.target).value)" (keydown.enter)="search()" />
        </label>
        <label>
          <span>Diagnosis</span>
          <input type="search" placeholder="Name or code, e.g. I10" [value]="diagnosis()"
                 (input)="diagnosis.set($any($event.target).value)" (keydown.enter)="search()" />
        </label>
      </div>
      <div class="criteria__actions">
        <button class="btn btn--primary" type="button" (click)="search()" [disabled]="loading()">Search</button>
        <button class="btn btn--outline" type="button" (click)="clear()" [disabled]="loading()">Clear</button>
      </div>
    </section>

    @if (error(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div><strong>Could not load patients</strong><span>{{ message }}</span></div>
      </div>
    }

    @if (result(); as r) {
      @if (r.refine_required) {
        <div class="banner banner--info" role="status">
          <span class="banner__icon" aria-hidden="true">i</span>
          <div>
            <strong>{{ r.total_matches | number }} patients match</strong>
            <span>Only the first {{ r.default_rows }} are listed. Add criteria to narrow the list.</span>
          </div>
        </div>
      }

      <section class="card card--blue results" aria-labelledby="results-title">
        <div class="results__head">
          <h2 id="results-title" class="card-title">Patients</h2>
          <span class="count">
            @if (r.criteria_applied) { {{ r.total_matches | number }} matches } @else { Latest {{ r.returned | number }} }
          </span>
        </div>

        @if (!r.items.length) {
          <div class="empty-state">
            <strong>No patients match</strong>
            Try a different name, blood group or diagnosis.
          </div>
        } @else {
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  @for (col of columns; track col.key) {
                    <th scope="col" [attr.aria-sort]="ariaSort(col.key)">
                      <button type="button" class="sort" (click)="sortBy(col.key)">
                        {{ col.label }} <span aria-hidden="true">{{ sortIndicator(col.key) }}</span>
                      </button>
                    </th>
                  }
                  <th scope="col"><span class="sr-only">Action</span></th>
                </tr>
                <tr class="filter-row">
                  @for (col of columns; track col.key) {
                    <th scope="col">
                      <input type="search" class="col-search" [attr.aria-label]="'Search ' + col.label"
                             placeholder="Search {{ col.label.toLowerCase() }}"
                             [value]="colFilters()[col.key]"
                             (input)="setColFilter(col.key, $any($event.target).value)" />
                    </th>
                  }
                  <th scope="col"></th>
                </tr>
              </thead>
              <tbody>
                @for (p of pageItems(); track p.name) {
                  <tr [class.is-active]="selected() === p.name">
                    <td>{{ fullName(p) }}</td>
                    <td>{{ p.name }}</td>
                    <td>{{ p.blood_group || '—' }}</td>
                    <td><button class="btn btn--outline" type="button" (click)="select(p.name)">View</button></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>

          <nav class="pager" aria-label="Patient list pages">
            <button class="btn btn--outline" type="button" (click)="setPage(page() - 1)" [disabled]="page() <= 1">Previous</button>
            <span>Page {{ page() }} of {{ pageCount() }} · {{ viewRows().length | number }} rows</span>
            <button class="btn btn--outline" type="button" (click)="setPage(page() + 1)" [disabled]="page() >= pageCount()">Next</button>
          </nav>
        }
      </section>
    }

    @if (loading()) {
      <p class="card-subtitle">Searching patients…</p>
    }

    @if (selected(); as name) {
      <details class="card card--blue detail" open>
        <summary class="card-title">Diagnoses and treatments: {{ name }}</summary>
        @if (detailLoading()) {
          <p class="card-subtitle">Loading…</p>
        } @else if (detailError(); as message) {
          <div class="banner banner--info" role="status"><span class="banner__icon" aria-hidden="true">i</span><div><strong>Details unavailable</strong><span>{{ message }}</span></div></div>
        } @else {
          <h3>Diagnoses</h3>
          @if (!diagnoses()?.diagnoses?.length) {
            <p class="card-subtitle">No diagnoses recorded.</p>
          } @else {
            <ul class="plain">
              @for (d of diagnoses()!.diagnoses; track $index) {
                <li><strong>{{ d.diagnosis_name }}</strong> {{ d.diagnosis_code ? '(' + d.diagnosis_code + ')' : '' }}</li>
              }
            </ul>
          }
          <h3>Treatments</h3>
          @if (!treatments()?.treatments?.length) {
            <p class="card-subtitle">No treatments recorded.</p>
          } @else {
            <ul class="plain">
              @for (t of treatments()!.treatments; track $index) {
                <li><strong>{{ t.treatment }}</strong> for {{ t.diagnosis }}</li>
              }
            </ul>
          }
        }
      </details>
    }
  `,
  styles: [`
    .criteria__fields { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
    .criteria__fields label { display: grid; gap: 4px; font-size: 0.85rem; }
    .criteria__actions { display: flex; gap: 8px; margin-top: 12px; }
    .results { margin-top: 16px; }
    .results__head { display: flex; justify-content: space-between; align-items: baseline; }
    .pager { display: flex; align-items: center; justify-content: flex-end; gap: 12px; margin-top: 12px; }
    .detail { margin-top: 16px; }
    .plain { margin: 0 0 12px; padding-left: 18px; }
    tr.is-active td { background: #eef2ff; }
    .sort { all: unset; cursor: pointer; font-weight: 700; }
    .sort:focus-visible { outline: 2px solid #0f766e; outline-offset: 2px; }
    .filter-row th { padding-top: 4px; }
    .col-search { width: 100%; box-sizing: border-box; padding: 4px 8px; font: inherit; font-size: 0.82rem; border: 1px solid #cbd5e1; border-radius: 6px; }
    @media (max-width: 800px) { .criteria__fields { grid-template-columns: 1fr; } }
  `],
})
export class PatientData implements OnInit {
  private readonly svc = inject(ApiService);
  private detailToken = 0;

  readonly name = signal('');
  readonly bloodGroup = signal('');
  readonly diagnosis = signal('');
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  readonly result = signal<PatientSearchResponse | null>(null);

  readonly columns: { key: ColumnKey; label: string }[] = [
    { key: 'name', label: 'Name' },
    { key: 'record', label: 'Record' },
    { key: 'blood_group', label: 'Blood group' },
  ];
  readonly colFilters = signal<Record<ColumnKey, string>>({ name: '', record: '', blood_group: '' });
  readonly sortKey = signal<ColumnKey | null>(null);
  readonly sortDir = signal<'asc' | 'desc'>('asc');

  /** Rows after the per-column search and the sort, before paging. */
  readonly viewRows = computed(() => {
    const filters = this.colFilters();
    const rows = (this.result()?.items ?? []).filter((p) =>
      this.cellText(p, 'name').includes(filters.name.trim().toLowerCase()) &&
      this.cellText(p, 'record').includes(filters.record.trim().toLowerCase()) &&
      this.cellText(p, 'blood_group').includes(filters.blood_group.trim().toLowerCase()),
    );
    const key = this.sortKey();
    if (!key) return rows;
    const dir = this.sortDir() === 'asc' ? 1 : -1;
    return [...rows].sort((a, b) => this.cellText(a, key).localeCompare(this.cellText(b, key)) * dir);
  });

  readonly page = signal(1);
  readonly pageCount = computed(() => Math.max(1, Math.ceil(this.viewRows().length / PAGE_SIZE)));
  readonly pageItems = computed(() => {
    const start = (this.page() - 1) * PAGE_SIZE;
    return this.viewRows().slice(start, start + PAGE_SIZE);
  });

  readonly selected = signal<string | null>(null);
  readonly detailLoading = signal(false);
  readonly detailError = signal<string | null>(null);
  readonly diagnoses = signal<PatientDiagnoses | null>(null);
  readonly treatments = signal<PatientTreatments | null>(null);

  ngOnInit(): void {
    this.search();
  }

  search(): void {
    this.loading.set(true);
    this.error.set(null);
    this.page.set(1);
    this.svc
      .searchPatients({ name: this.name(), blood_group: this.bloodGroup(), diagnosis: this.diagnosis() })
      .subscribe({
        next: (r) => {
          this.result.set(r);
          this.loading.set(false);
        },
        error: (e: unknown) => {
          this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
          this.loading.set(false);
        },
      });
  }

  clear(): void {
    this.name.set('');
    this.bloodGroup.set('');
    this.diagnosis.set('');
    this.search();
  }

  setPage(page: number): void {
    this.page.set(Math.min(Math.max(1, page), this.pageCount()));
  }

  select(name: string): void {
    this.selected.set(name);
    const token = ++this.detailToken;
    this.detailLoading.set(true);
    this.detailError.set(null);
    forkJoin({
      diagnoses: this.svc.patientDiagnoses(name),
      treatments: this.svc.patientTreatments(name),
    }).subscribe({
      next: ({ diagnoses, treatments }) => {
        if (token !== this.detailToken) return;
        this.diagnoses.set(diagnoses);
        this.treatments.set(treatments);
        this.detailLoading.set(false);
      },
      error: (e: unknown) => {
        if (token !== this.detailToken) return;
        this.detailError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.detailLoading.set(false);
      },
    });
  }

  setColFilter(key: ColumnKey, value: string): void {
    this.colFilters.update((f) => ({ ...f, [key]: value }));
    this.page.set(1);
  }

  sortBy(key: ColumnKey): void {
    if (this.sortKey() === key) {
      this.sortDir.update((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      this.sortKey.set(key);
      this.sortDir.set('asc');
    }
    this.page.set(1);
  }

  ariaSort(key: ColumnKey): 'ascending' | 'descending' | 'none' {
    if (this.sortKey() !== key) return 'none';
    return this.sortDir() === 'asc' ? 'ascending' : 'descending';
  }

  sortIndicator(key: ColumnKey): string {
    if (this.sortKey() !== key) return '↕';
    return this.sortDir() === 'asc' ? '▲' : '▼';
  }

  private cellText(p: Patient, key: ColumnKey): string {
    const value = key === 'name' ? this.fullName(p) : key === 'record' ? p.name : p.blood_group || '';
    return value.toLowerCase();
  }

  fullName(p: Patient): string {
    const full = [p.first_name, p.last_name].filter(Boolean).join(' ');
    return full || p.name;
  }
}
