import { DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { forkJoin } from 'rxjs';

import { ApiService } from '../../../core/api.service';
import {
  Patient,
  PatientDiagnoses,
  PatientTreatments,
} from '../../../core/models';

interface Detail {
  loading: boolean;
  diagnoses: PatientDiagnoses | null;
  treatments: PatientTreatments | null;
  error: string | null;
}

@Component({
  selector: 'app-patient-data',
  imports: [DecimalPipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Healthcare Ontology</p>
        <h1>Patient Data</h1>
        <p class="page-header__lead">
          Patients recorded in the ontology, with the diagnoses and treatments linked to each one.
        </p>
      </div>
      <button class="btn btn--accent" type="button" (click)="loadPatients()" [disabled]="loadingList()">Refresh</button>
    </header>

    @if (listError(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div><strong>Could not load patients</strong><span>{{ message }}</span></div>
      </div>
    }

    <div class="layout">
      <section class="card card--blue list" aria-labelledby="list-title">
        <div class="list__head">
          <h2 id="list-title" class="card-title">Patients</h2>
          <span class="count">{{ filtered().length | number }} of {{ patients().length | number }}</span>
        </div>

        <label class="search">
          <span class="sr-only">Search patients</span>
          <input type="search" placeholder="Search by name or blood group…" [value]="query()"
                 (input)="query.set($any($event.target).value)" />
        </label>

        @if (loadingList()) {
          <p class="card-subtitle">Loading patients…</p>
        } @else if (!filtered().length) {
          <div class="empty-state">
            <strong>{{ patients().length ? 'No patients match your search' : 'No patients found' }}</strong>
            {{ patients().length ? 'Try a different name or blood group.' : 'The ontology has no Patient individuals yet.' }}
          </div>
        } @else {
          <ul class="plist">
            @for (p of filtered(); track p.name) {
              <li>
                <button type="button" class="plist__item" [class.is-active]="selected() === p.name"
                        [attr.aria-pressed]="selected() === p.name" (click)="select(p.name)">
                  <strong>{{ fullName(p) }}</strong>
                  <small>{{ p.name }} · {{ p.blood_group || 'Blood group not recorded' }}</small>
                </button>
              </li>
            }
          </ul>
        }
      </section>

      <section class="card card--teal detail" aria-live="polite">
        @if (!selected()) {
          <div class="empty-state">
            <strong>Select a patient</strong>
            Choose a patient on the left to see their diagnoses and treatments.
          </div>
        } @else {
          @if (selectedPatient(); as p) {
            <h2 class="card-title">{{ fullName(p) }}</h2>
            <p class="card-subtitle">
              Record <code>{{ p.name }}</code> · Blood group
              <span class="badge badge--indigo">{{ p.blood_group || 'Not recorded' }}</span>
            </p>
          }

          @if (detail().loading) {
            <p class="card-subtitle section-gap">Loading diagnoses and treatments…</p>
          } @else if (detail().error; as message) {
            <div class="banner banner--danger section-gap" role="alert">
              <span class="banner__icon" aria-hidden="true">!</span>
              <div><strong>Could not load this patient</strong><span>{{ message }}</span></div>
            </div>
          } @else {
            <h3 class="section-title">Diagnoses</h3>
            @if (detail().diagnoses?.diagnoses?.length) {
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th scope="col">Diagnosis</th><th scope="col">Code</th><th scope="col">Title</th></tr></thead>
                  <tbody>
                    @for (d of detail().diagnoses?.diagnoses ?? []; track d.diagnosis_name) {
                      <tr>
                        <td><strong>{{ d.diagnosis_name }}</strong></td>
                        <td>{{ d.diagnosis_code || '—' }}</td>
                        <td>{{ d.diagnosis_title || '—' }}</td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            } @else {
              <p class="card-subtitle">No diagnoses recorded for this patient.</p>
            }

            <h3 class="section-title">Treatments</h3>
            @if (detail().treatments?.treatments?.length) {
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th scope="col">Treatment</th><th scope="col">For diagnosis</th></tr></thead>
                  <tbody>
                    @for (t of detail().treatments?.treatments ?? []; track t.treatment) {
                      <tr>
                        <td><strong>{{ t.treatment }}</strong></td>
                        <td>{{ t.diagnosis }}</td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            } @else {
              <p class="card-subtitle">No treatments recorded for this patient.</p>
            }
          }
        }
      </section>
    </div>
  `,
  styles: `
    .layout { display: grid; grid-template-columns: minmax(260px, 340px) 1fr; gap: 20px; align-items: start; }
    .list__head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
    .count { font-size: 0.82rem; font-weight: 700; color: #6b21a8; background: #fae8ff; padding: 3px 10px; border-radius: 999px; }
    .search { display: block; margin-bottom: 14px; }
    .search input {
      width: 100%; font: inherit; padding: 10px 14px; border-radius: 10px;
      border: 2px solid #5eead4; outline: none;
      &:focus { border-color: #0f766e; box-shadow: 0 0 0 3px rgba(20, 184, 166, 0.3); }
    }
    .plist { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; max-height: 60vh; overflow-y: auto; }
    .plist__item {
      width: 100%; text-align: left; font: inherit; cursor: pointer; display: flex; flex-direction: column; gap: 2px;
      padding: 11px 12px; border-radius: 10px; border: 2px solid #e9d5ff; background: #fff; color: var(--c-ink);
      strong { font-size: 0.97rem; }
      small { color: var(--c-ink-soft); }
      &:hover { border-color: #c026d3; }
      &.is-active { background: #0f766e; border-color: #0f766e; color: #fff; small { color: #ccfbf1; } }
      &:focus-visible { outline: 3px solid #5eead4; outline-offset: 2px; }
    }
    .detail code { background: #ccfbf1; color: #134e4a; padding: 1px 6px; border-radius: 6px; }
    .section-title { margin: 22px 0 10px; font-size: 1rem; font-weight: 800; color: var(--c-ink); }
    .section-gap { margin-top: 16px; }
    .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
    @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
  `,
})
export class PatientData implements OnInit {
  private readonly svc = inject(ApiService);

  readonly patients = signal<Patient[]>([]);
  readonly loadingList = signal(false);
  readonly listError = signal<string | null>(null);
  readonly query = signal('');
  readonly selected = signal<string | null>(null);
  readonly detail = signal<Detail>({ loading: false, diagnoses: null, treatments: null, error: null });

  readonly filtered = computed(() => {
    const q = this.query().trim().toLowerCase();
    return this.patients().filter(
      (p) =>
        !q ||
        this.fullName(p).toLowerCase().includes(q) ||
        p.name.toLowerCase().includes(q) ||
        (p.blood_group ?? '').toLowerCase().includes(q),
    );
  });

  readonly selectedPatient = computed(() => this.patients().find((p) => p.name === this.selected()) ?? null);

  ngOnInit(): void {
    this.loadPatients();
  }

  loadPatients(): void {
    this.loadingList.set(true);
    this.listError.set(null);
    this.svc.patients().subscribe({
      next: (list) => {
        this.patients.set(list);
        this.loadingList.set(false);
      },
      error: (e: unknown) => {
        this.listError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loadingList.set(false);
      },
    });
  }

  select(name: string): void {
    this.selected.set(name);
    this.detail.set({ loading: true, diagnoses: null, treatments: null, error: null });

    forkJoin({
      diagnoses: this.svc.patientDiagnoses(name),
      treatments: this.svc.patientTreatments(name),
    }).subscribe({
      next: ({ diagnoses, treatments }) => {
        if (this.selected() !== name) return; // user picked another patient meanwhile
        this.detail.set({ loading: false, diagnoses, treatments, error: null });
      },
      error: (e: unknown) => {
        if (this.selected() !== name) return;
        this.detail.set({
          loading: false,
          diagnoses: null,
          treatments: null,
          error: ApiService.errorMessage(e, this.svc.baseUrl),
        });
      },
    });
  }

  fullName(p: Patient): string {
    return [p.first_name, p.last_name].filter(Boolean).join(' ') || p.name;
  }
}
