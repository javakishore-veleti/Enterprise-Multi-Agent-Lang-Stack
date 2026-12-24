import { Component, OnInit, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../../core/api.service';
import { Neo4jPatientDetail } from '../../../core/models';

@Component({
  selector: 'app-multi-million-patient-details',
  imports: [RouterLink],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Patients</p>
        <h1>Patient {{ patientId() }}</h1>
        <p class="page-header__lead">Stored fields and diagnoses for this patient in the Neo4j graph.</p>
      </div>
      <a class="btn btn--outline" routerLink="/patients/multi-million-search">Back to search</a>
    </header>

    @if (loading()) {
      <p class="card-subtitle">Loading patient…</p>
    } @else if (error(); as message) {
      <div class="banner banner--info" role="status">
        <span class="banner__icon" aria-hidden="true">i</span>
        <div><strong>Patient not available</strong><span>{{ message }}</span></div>
      </div>
    } @else if (detail(); as d) {
      <section class="card card--teal" aria-labelledby="fields-title">
        <h2 id="fields-title" class="card-title">Details</h2>
        <dl class="facts">
          @for (f of fields; track f.key) {
            <div><dt>{{ f.label }}</dt><dd>{{ d[f.key] || '—' }}</dd></div>
          }
        </dl>
      </section>

      <section class="card card--blue diagnoses" aria-labelledby="dx-title">
        <h2 id="dx-title" class="card-title">Diagnoses</h2>
        @if (!d.diagnoses.length) {
          <p class="card-subtitle">No diagnoses recorded.</p>
        } @else {
          <ul class="plain">
            @for (dx of d.diagnoses; track $index) {
              <li><strong>{{ dx.name || '—' }}</strong> {{ dx.code ? '(' + dx.code + ')' : '' }}</li>
            }
          </ul>
        }
      </section>
    }
  `,
  styles: `
    .facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; margin: 8px 0 0; }
    .facts div { display: grid; gap: 2px; }
    .facts dt { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.08em; color: #0f766e; font-weight: 700; }
    .facts dd { margin: 0; color: #1e1b4b; }
    .diagnoses { margin-top: 16px; }
    .plain { margin: 0; padding-left: 18px; }
  `,
})
export class MultiMillionPatientDetails implements OnInit {
  private readonly svc = inject(ApiService);

  /** Bound from the :patientId route parameter. */
  readonly patientId = input.required<string>();

  readonly loading = signal(true);
  readonly error = signal<string | null>(null);
  readonly detail = signal<Neo4jPatientDetail | null>(null);

  readonly fields: { key: keyof Neo4jPatientDetail; label: string }[] = [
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

  ngOnInit(): void {
    this.svc.getNeo4jPatient(this.patientId()).subscribe({
      next: (d) => {
        this.detail.set(d);
        this.loading.set(false);
      },
      error: (e: unknown) => {
        this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loading.set(false);
      },
    });
  }
}
