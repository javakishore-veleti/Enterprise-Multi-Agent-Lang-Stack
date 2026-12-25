import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../../core/api.service';
import { PatientNeo4jSchema } from '../../../core/models';

interface LabelRow {
  label: string;
  count: number;
  properties: string[];
}

@Component({
  selector: 'app-patient-schema',
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Patient Schema</h1>
        <p class="page-header__lead">
          Labels, properties and relationship types as they are stored in Neo4j right now.
          The patient agent reads this same schema at run time.
        </p>
      </div>
    </header>

    @if (error(); as e) {
      <div class="banner banner--warning" role="alert">{{ e }}</div>
    }

    <section class="card card--blue" aria-labelledby="labels-title">
      <div class="head">
        <h2 id="labels-title" class="card-title">Node labels</h2>
        <button class="btn btn--outline" type="button" (click)="load()" [disabled]="loading()">Refresh</button>
      </div>
      @if (loading()) {
        <p class="card-subtitle">Reading the schema from Neo4j…</p>
      }
      @if (rows().length) {
        <table class="schema">
          <thead><tr><th>Label</th><th>Nodes</th><th>Properties</th></tr></thead>
          <tbody>
            @for (r of rows(); track r.label) {
              <tr>
                <td><code>{{ r.label }}</code></td>
                <td>{{ r.count }}</td>
                <td>{{ r.properties.length ? r.properties.join(', ') : 'No properties' }}</td>
              </tr>
            }
          </tbody>
        </table>
      } @else if (!loading() && !error()) {
        <p class="card-subtitle">No labels found in the database.</p>
      }
    </section>

    <section class="card card--blue" aria-labelledby="rels-title">
      <h2 id="rels-title" class="card-title">Relationship types</h2>
      @if (schema()?.relationships?.length) {
        <ul class="plain">
          @for (rel of schema()!.relationships; track rel) {
            <li><code>{{ rel }}</code></li>
          }
        </ul>
      } @else if (!loading() && !error()) {
        <p class="card-subtitle">No relationship types found.</p>
      }
    </section>
  `,
  styles: `
    .head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .schema { width: 100%; border-collapse: collapse; font-size: 14px; margin-top: 8px; }
    .schema th, .schema td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #e2ebea; vertical-align: top; }
    .plain { margin: 8px 0 0; padding-left: 18px; }
  `,
})
export class PatientSchema implements OnInit {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly schema = signal<PatientNeo4jSchema | null>(null);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);

  readonly rows = computed<LabelRow[]>(() => {
    const s = this.schema();
    if (!s) {
      return [];
    }
    return Object.keys(s.labels)
      .sort()
      .map((label) => ({ label, count: s.counts?.[label] ?? 0, properties: s.labels[label] ?? [] }));
  });

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.api
      .neo4jSchema()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (s) => {
          this.schema.set(s);
          this.loading.set(false);
        },
        error: (e) => {
          this.error.set(ApiService.errorMessage(e, this.api.baseUrl));
          this.loading.set(false);
        },
      });
  }
}
