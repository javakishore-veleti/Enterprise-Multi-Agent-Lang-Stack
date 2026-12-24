import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, input, output, signal } from '@angular/core';

import { ApiService } from '../core/api.service';
import { Neo4jSchemaKey, Neo4jSchemaStatus } from '../core/models';

/**
 * Shows whether a Neo4j schema exists. When it does not, the accordion stays
 * open with a "Create schema" button (upsert). When it does, it collapses to a
 * compact success row with the version and last update time.
 */
@Component({
  selector: 'app-patient-schema-accordion',
  imports: [DatePipe],
  template: `
    @if (loading() && !status()) {
      <div class="schema-state" role="status">
        <span class="spinner-dark" aria-hidden="true"></span>
        Checking {{ title() }}…
      </div>
    } @else if (error(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div>
          <strong>Could not check {{ title() }}</strong>
          <span>{{ message }}</span>
        </div>
      </div>
    }

    @if (status(); as s) {
      @if (!s.created) {
        <details class="schema schema--pending" open>
          <summary class="schema__summary">
            <span class="schema__badge schema__badge--pending">Not created</span>
            <span class="schema__title">{{ title() }}</span>
          </summary>
          <div class="schema__body">
            <p class="schema__desc">{{ description() }}</p>
            @if (s.missing.length) {
              <p class="schema__missing">Missing: <code>{{ s.missing.join(', ') }}</code></p>
            }
            <div class="schema__actions">
              <button class="btn btn--primary" type="button" (click)="create()" [disabled]="busy()">
                @if (busy()) {
                  <span class="spinner" aria-hidden="true"></span> Creating…
                } @else {
                  Create schema
                }
              </button>
            </div>
            @if (busy()) {
              <div class="progress" role="progressbar" [attr.aria-label]="'Creating ' + title()"></div>
            }
          </div>
        </details>
      } @else {
        <details class="schema schema--created">
          <summary class="schema__summary">
            <span class="schema__badge">Created</span>
            <span class="schema__title">{{ title() }}</span>
            <span class="schema__meta">v{{ s.version ?? '—' }}</span>
          </summary>
          <div class="schema__body">
            <p class="schema__desc">
              Schema <code>{{ s.schema_name }}</code> is in place
              @if (s.version !== null) { (version {{ s.version }}) }
              @if (s.updated_at; as at) {
                , last updated {{ at | date: 'medium' }}.
              } @else {
                .
              }
            </p>
          </div>
        </details>
      }
    }
  `,
  styles: `
    :host { display: block; }
    .schema {
      border-radius: 12px; border: 2px solid #6366f1; background: #fff; margin-bottom: 16px;
      &--pending { border-color: #b45309; border-left-width: 6px; }
      &--created { border-color: #047857; border-left-width: 6px; }
    }
    .schema__summary {
      display: flex; align-items: center; gap: 12px; padding: 12px 16px; cursor: pointer;
      list-style: none; color: #1e1b4b; font-weight: 700;
      &::-webkit-details-marker { display: none; }
      &:focus-visible { outline: 3px solid #14b8a6; outline-offset: 2px; border-radius: 8px; }
    }
    .schema__badge {
      font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.08em; color: #fff;
      background: #047857; padding: 3px 10px; border-radius: 999px; white-space: nowrap;
      &--pending { background: #b45309; }
    }
    .schema__title { flex: 1; font-size: 0.98rem; }
    .schema__meta { font-size: 0.85rem; color: #3730a3; font-weight: 700; }
    .schema__body { padding: 0 16px 16px; display: grid; gap: 10px; }
    .schema__desc { color: #3730a3; line-height: 1.5; font-size: 0.93rem; }
    .schema__desc code, .schema__missing code { background: #fae8ff; color: #3730a3; padding: 1px 6px; border-radius: 6px; }
    .schema__missing { color: #78350f; font-size: 0.9rem; }
    .schema__actions { display: flex; }
    .schema-state { display: flex; align-items: center; gap: 10px; color: #3730a3; margin-bottom: 16px; }
    .spinner-dark {
      width: 16px; height: 16px; border-radius: 50%; border: 3px solid #c7d2fe; border-top-color: #1d4ed8;
      animation: spin 0.8s linear infinite; display: inline-block;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
  `,
})
export class PatientSchemaAccordion implements OnInit {
  private readonly svc = inject(ApiService);

  /** schema_key understood by the v2 schema endpoints. */
  readonly schemaKey = input.required<Neo4jSchemaKey>();
  readonly title = input.required<string>();
  readonly description = input<string>('');

  /** Emits the latest schema status after each load or create. */
  readonly stateChange = output<Neo4jSchemaStatus>();

  readonly status = signal<Neo4jSchemaStatus | null>(null);
  readonly loading = signal(false);
  readonly busy = signal(false);
  readonly error = signal<string | null>(null);

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.svc.v2NeoSchemaStatus(this.schemaKey()).subscribe({
      next: (s) => this.accept(s),
      error: (e: unknown) => {
        this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loading.set(false);
      },
    });
  }

  create(): void {
    this.busy.set(true);
    this.error.set(null);
    this.svc.v2NeoSchemaUpsert(this.schemaKey()).subscribe({
      next: (s) => {
        this.busy.set(false);
        this.accept(s);
      },
      error: (e: unknown) => {
        this.busy.set(false);
        this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
      },
    });
  }

  private accept(s: Neo4jSchemaStatus): void {
    this.status.set(s);
    this.loading.set(false);
    this.stateChange.emit(s);
  }
}
