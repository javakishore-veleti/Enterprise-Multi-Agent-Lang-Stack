import { DecimalPipe } from '@angular/common';
import { Component, computed, inject, signal } from '@angular/core';

import { ApiService } from '../../../core/api.service';
import {
  Neo4jPatientCriteria,
  Neo4jPatientDetail,
  Neo4jPatientRow,
  Neo4jPatientSearchResponse,
} from '../../../core/models';

const PAGE_SIZE = 20;

type ColumnKey = keyof Neo4jPatientRow;

@Component({
  selector: 'app-multi-million-search',
  imports: [DecimalPipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Patients</p>
        <h1>Multi-Million Patients Search</h1>
        <p class="page-header__lead">
          Search the Patient graph in Neo4j. Results show up to 1,000 rows. Each column can be searched and sorted.
        </p>
      </div>
    </header>

    <details class="card card--teal criteria" open>
      <summary class="card-title">Search criteria</summary>
      <div class="criteria__fields">
        @for (f of fields; track f.key) {
          <label>
            <span>{{ f.label }}</span>
            <input type="search" [placeholder]="f.hint" [value]="criteria()[f.key]"
                   (input)="setCriterion(f.key, $any($event.target).value)" (keydown.enter)="search()" />
          </label>
        }
      </div>
      <div class="criteria__actions">
        <button class="btn btn--primary" type="button" (click)="search()" [disabled]="loading()">Search Neo4j</button>
        <button class="btn btn--outline" type="button" (click)="clear()" [disabled]="loading()">Clear</button>
      </div>
      @if (formError(); as message) {
        <p class="card-subtitle">{{ message }}</p>
      }
    </details>

    @if (error(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div><strong>Search failed</strong><span>{{ message }}</span></div>
      </div>
    }

    @if (loading()) {
      <p class="card-subtitle">Searching Neo4j…</p>
    }

    @if (result(); as r) {
      @if (r.truncated) {
        <div class="banner banner--info" role="status">
          <span class="banner__icon" aria-hidden="true">i</span>
          <div><strong>Showing the first {{ r.max_rows | number }} rows</strong><span>More patients match. Add criteria to narrow the search.</span></div>
        </div>
      }

      <section class="card card--blue results" aria-labelledby="results-title">
        <div class="results__head">
          <h2 id="results-title" class="card-title">Results</h2>
          <span class="count">{{ viewRows().length | number }} of {{ r.returned | number }} rows</span>
        </div>

        @if (!r.items.length) {
          <div class="empty-state"><strong>No patients match</strong> Try different criteria.</div>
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
                  <th scope="col"><span class="sr-only">Details</span></th>
                </tr>
                <tr class="filter-row">
                  @for (col of columns; track col.key) {
                    <th scope="col">
                      <input type="search" class="col-search" [attr.aria-label]="'Search ' + col.label"
                             [placeholder]="'Search ' + col.label.toLowerCase()"
                             [value]="colFilters()[col.key]"
                             (input)="setColFilter(col.key, $any($event.target).value)" />
                    </th>
                  }
                  <th scope="col"></th>
                </tr>
              </thead>
              <tbody>
                @for (row of pageItems(); track $index) {
                  <tr [class.is-active]="selectedId() === row.patient_id">
                    @for (col of columns; track col.key) {
                      <td>{{ row[col.key] || '—' }}</td>
                    }
                    <td>
                      <button class="btn btn--outline" type="button" [disabled]="!row.patient_id"
                              (click)="openPatient(row.patient_id!)">View</button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>

          <nav class="pager" aria-label="Result pages">
            <button class="btn btn--outline" type="button" (click)="setPage(page() - 1)" [disabled]="page() <= 1">Previous</button>
            <span>Page {{ page() }} of {{ pageCount() }}</span>
            <button class="btn btn--outline" type="button" (click)="setPage(page() + 1)" [disabled]="page() >= pageCount()">Next</button>
          </nav>
        }
      </section>
    }

    @if (selectedId(); as id) {
      <section class="card card--teal detail" aria-live="polite" aria-labelledby="detail-title">
        <div class="results__head">
          <h2 id="detail-title" class="card-title">Patient {{ id }}</h2>
          <button class="btn btn--outline" type="button" (click)="closeDetail()">Close</button>
        </div>
        @if (detailLoading()) {
          <p class="card-subtitle">Loading patient…</p>
        } @else if (detailError(); as message) {
          <div class="banner banner--info" role="status"><span class="banner__icon" aria-hidden="true">i</span><div><strong>Details unavailable</strong><span>{{ message }}</span></div></div>
        } @else if (detail(); as d) {
          <dl class="facts">
            @for (f of detailFields; track f.key) {
              <div><dt>{{ f.label }}</dt><dd>{{ d[f.key] || '—' }}</dd></div>
            }
          </dl>
          <h3>Diagnoses</h3>
          @if (!d.diagnoses.length) {
            <p class="card-subtitle">No diagnoses recorded.</p>
          } @else {
            <ul class="plain">
              @for (dx of d.diagnoses; track $index) {
                <li><strong>{{ dx.name || '—' }}</strong> {{ dx.code ? '(' + dx.code + ')' : '' }}</li>
              }
            </ul>
          }
        }
      </section>
    }
  `,
  styles: [`
    .criteria { margin-bottom: 16px; }
    .criteria summary { cursor: pointer; }
    .criteria__fields { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
    .criteria__fields label { display: grid; gap: 4px; font-size: 0.85rem; }
    .criteria__actions { display: flex; gap: 8px; margin-top: 12px; }
    .results { margin-top: 16px; }
    .results__head { display: flex; justify-content: space-between; align-items: baseline; }
    .pager { display: flex; align-items: center; justify-content: flex-end; gap: 12px; margin-top: 12px; }
    .sort { all: unset; cursor: pointer; font-weight: 700; white-space: nowrap; }
    .sort:focus-visible { outline: 2px solid #0f766e; outline-offset: 2px; }
    .filter-row th { padding-top: 4px; }
    .col-search { width: 100%; box-sizing: border-box; padding: 4px 8px; font: inherit; font-size: 0.82rem; border: 1px solid #cbd5e1; border-radius: 6px; }
    .detail { margin-top: 16px; }
    .facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 10px; margin: 12px 0 16px; }
    .facts div { display: grid; gap: 2px; }
    .facts dt { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.08em; color: #0f766e; font-weight: 700; }
    .facts dd { margin: 0; color: #1e1b4b; }
    .plain { margin: 0 0 12px; padding-left: 18px; }
    tr.is-active td { background: #eef2ff; }
    @media (max-width: 900px) { .criteria__fields { grid-template-columns: 1fr 1fr; } }
  `],
})
export class MultiMillionSearch {
  private readonly svc = inject(ApiService);

  readonly fields: { key: keyof Neo4jPatientCriteria; label: string; hint: string }[] = [
    { key: 'patient_id', label: 'Patient ID', hint: 'e.g. P000123' },
    { key: 'name', label: 'Patient name', hint: 'First or last name' },
    { key: 'branch_code', label: 'Branch code', hint: 'Exact code, e.g. BR01' },
    { key: 'gender', label: 'Gender', hint: 'e.g. Female' },
    { key: 'department', label: 'Department', hint: 'Part of the name' },
    { key: 'treatment', label: 'Treatment', hint: 'Part of the name' },
    { key: 'diagnosis', label: 'Diagnosis', hint: 'Name or code' },
  ];

  readonly columns: { key: ColumnKey; label: string }[] = [
    { key: 'patient_id', label: 'Patient ID' },
    { key: 'first_name', label: 'First name' },
    { key: 'last_name', label: 'Last name' },
    { key: 'date_of_birth', label: 'Date of birth' },
    { key: 'gender', label: 'Gender' },
    { key: 'branch_code', label: 'Branch' },
    { key: 'admitted_on', label: 'Admitted on' },
    { key: 'department', label: 'Department' },
    { key: 'treatment', label: 'Treatment' },
    { key: 'record_type', label: 'Record type' },
    { key: 'diagnosis_code', label: 'Diagnosis code' },
    { key: 'diagnosis_name', label: 'Diagnosis' },
  ];

  readonly criteria = signal<Neo4jPatientCriteria>({
    patient_id: '', name: '', branch_code: '', gender: '', department: '', treatment: '', diagnosis: '',
  });
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  readonly formError = signal<string | null>(null);
  readonly result = signal<Neo4jPatientSearchResponse | null>(null);

  readonly colFilters = signal<Record<ColumnKey, string>>(
    Object.fromEntries(this.columns.map((c) => [c.key, ''])) as Record<ColumnKey, string>,
  );
  readonly sortKey = signal<ColumnKey | null>(null);
  readonly sortDir = signal<'asc' | 'desc'>('asc');

  readonly viewRows = computed(() => {
    const filters = this.colFilters();
    const rows = (this.result()?.items ?? []).filter((row) =>
      this.columns.every((c) => this.text(row, c.key).includes(filters[c.key].trim().toLowerCase())),
    );
    const key = this.sortKey();
    if (!key) return rows;
    const dir = this.sortDir() === 'asc' ? 1 : -1;
    return [...rows].sort((a, b) => this.text(a, key).localeCompare(this.text(b, key)) * dir);
  });

  readonly page = signal(1);
  readonly pageCount = computed(() => Math.max(1, Math.ceil(this.viewRows().length / PAGE_SIZE)));
  readonly pageItems = computed(() => {
    const start = (this.page() - 1) * PAGE_SIZE;
    return this.viewRows().slice(start, start + PAGE_SIZE);
  });

  readonly selectedId = signal<string | null>(null);
  readonly detail = signal<Neo4jPatientDetail | null>(null);
  readonly detailLoading = signal(false);
  readonly detailError = signal<string | null>(null);

  readonly detailFields: { key: keyof Neo4jPatientDetail; label: string }[] = [
    { key: 'patient_id', label: 'Patient ID' },
    { key: 'first_name', label: 'First name' },
    { key: 'last_name', label: 'Last name' },
    { key: 'date_of_birth', label: 'Date of birth' },
    { key: 'gender', label: 'Gender' },
    { key: 'branch_code', label: 'Branch' },
    { key: 'admitted_on', label: 'Admitted on' },
    { key: 'department', label: 'Department' },
    { key: 'treatment', label: 'Treatment' },
    { key: 'record_type', label: 'Record type' },
  ];

  openPatient(patientId: string): void {
    this.selectedId.set(patientId);
    this.detail.set(null);
    this.detailError.set(null);
    this.detailLoading.set(true);
    this.svc.getNeo4jPatient(patientId).subscribe({
      next: (d) => {
        if (this.selectedId() !== patientId) return;
        this.detail.set(d);
        this.detailLoading.set(false);
      },
      error: (e: unknown) => {
        if (this.selectedId() !== patientId) return;
        this.detailError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.detailLoading.set(false);
      },
    });
  }

  closeDetail(): void {
    this.selectedId.set(null);
    this.detail.set(null);
  }

  setCriterion(key: keyof Neo4jPatientCriteria, value: string): void {
    this.criteria.update((c) => ({ ...c, [key]: value }));
  }

  search(): void {
    const c = this.criteria();
    if (!Object.values(c).some((v) => v.trim())) {
      this.formError.set('Add at least one search criterion.');
      return;
    }
    this.formError.set(null);
    this.loading.set(true);
    this.error.set(null);
    this.page.set(1);
    this.svc.searchNeo4jPatients(c).subscribe({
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
    this.criteria.set({ patient_id: '', name: '', branch_code: '', gender: '', department: '', treatment: '', diagnosis: '' });
    this.formError.set(null);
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

  setPage(page: number): void {
    this.page.set(Math.min(Math.max(1, page), this.pageCount()));
  }

  private text(row: Neo4jPatientRow, key: ColumnKey): string {
    return String(row[key] ?? '').toLowerCase();
  }
}
