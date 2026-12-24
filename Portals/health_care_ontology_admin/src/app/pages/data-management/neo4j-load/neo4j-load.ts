import { DecimalPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';

import { ApiService } from '../../../core/api.service';
import { Neo4jLoadResponse } from '../../../core/models';

type BannerKind = 'info' | 'success' | 'danger';

interface Banner {
  kind: BannerKind;
  title: string;
  text: string;
}

@Component({
  selector: 'app-neo4j-load',
  imports: [DecimalPipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Neo4j Graph Load</h1>
        <p class="page-header__lead">
          Write the ontology's individuals and their relationships into Neo4j as a native property graph.
        </p>
      </div>
    </header>

    @if (banner(); as b) {
      <div class="banner banner--{{ b.kind }}" [attr.role]="b.kind === 'danger' ? 'alert' : 'status'">
        <span class="banner__icon" aria-hidden="true">{{ b.kind === 'success' ? '✓' : b.kind === 'danger' ? '!' : 'i' }}</span>
        <div>
          <strong>{{ b.title }}</strong>
          <span>{{ b.text }}</span>
        </div>
      </div>
    }

    <div class="layout">
      <section class="card card--indigo" aria-labelledby="what-title">
        <h2 id="what-title" class="card-title">What this writes</h2>
        <ul class="facts">
          <li><strong>Nodes:</strong> one per OWL individual, labelled with its class (for example <code>Patient</code>, <code>Doctor</code>).</li>
          <li><strong>Properties:</strong> data properties are stored on each node as text.</li>
          <li><strong>Relationships:</strong> one per object property, typed by its name in upper case (for example <code>HASDIAGNOSIS</code>).</li>
          <li><strong>Existing data:</strong> the load uses MERGE, so re-running it updates matching nodes instead of duplicating them. Nothing is deleted.</li>
        </ul>
        <p class="card-subtitle target">
          Target database: <strong>{{ result()?.database ?? 'neo4j' }}</strong>
        </p>
      </section>

      <section class="card card--teal run" aria-labelledby="run-title">
        <h2 id="run-title" class="card-title">Run the load</h2>
        <p class="card-subtitle">
          This writes to your Neo4j database and can take a while on large ontologies. Keep this page open until it finishes.
        </p>

        @if (!confirming() && !running()) {
          <button class="btn btn--primary run__button" type="button" (click)="confirming.set(true)">
            Load graph into Neo4j
          </button>
        }

        @if (confirming() && !running()) {
          <div class="confirm" role="group" aria-label="Confirm graph load">
            <strong>Write the ontology graph to Neo4j now?</strong>
            <span>Existing matching nodes will be updated, not deleted.</span>
            <div class="confirm__actions">
              <button class="btn btn--accent" type="button" (click)="runLoad()">Yes, load the graph</button>
              <button class="btn btn--outline" type="button" (click)="confirming.set(false)">Cancel</button>
            </div>
          </div>
        }

        @if (running()) {
          <button class="btn btn--primary run__button" type="button" disabled>
            <span class="spinner" aria-hidden="true"></span> Loading…
          </button>
          <div class="progress" role="progressbar" aria-label="Graph load in progress"></div>
        }
      </section>
    </div>

    @if (result(); as r) {
      <section class="card card--success results" aria-labelledby="results-title">
        <h2 id="results-title" class="card-title">Last load result</h2>
        <dl class="stats">
          <div><dt>Nodes created</dt><dd>{{ r.nodes_created | number }}</dd></div>
          <div><dt>Properties written</dt><dd>{{ r.properties_added | number }}</dd></div>
          <div><dt>Relationships</dt><dd>{{ r.relationships_created | number }}</dd></div>
        </dl>
        <p class="card-subtitle">Loaded into database <strong>{{ r.database }}</strong> at {{ loadedAt() }}.</p>
      </section>
    }
  `,
  styles: `
    .layout { display: grid; grid-template-columns: 1fr minmax(280px, 380px); gap: 20px; align-items: start; }
    .facts { margin: 12px 0 0; padding-left: 18px; display: grid; gap: 8px; color: var(--c-ink); line-height: 1.5; }
    .facts code { background: #e0e7ff; padding: 1px 6px; border-radius: 6px; color: var(--c-indigo-800); font-size: 0.9em; }
    .target { margin-top: 14px; }
    .run { display: flex; flex-direction: column; gap: 16px; }
    .run__button { justify-content: center; width: 100%; }
    .confirm {
      display: grid; gap: 8px; padding: 16px; border-radius: 12px;
      border: 2px solid var(--c-warning); background: #fef3c7; color: #78350f;
      strong { color: #78350f; }
    }
    .confirm__actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 6px; }
    .results { margin-top: 20px; }
    .stats {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 0 0 14px;
      div { background: linear-gradient(135deg, #047857, #0d9488); color: #fff; border-radius: 12px; padding: 14px; }
      dt { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; color: #d1fae5; }
      dd { margin: 4px 0 0; font-size: 1.6rem; font-weight: 800; }
    }
    @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
  `,
})
export class Neo4jLoad {
  private readonly svc = inject(ApiService);

  readonly confirming = signal(false);
  readonly running = signal(false);
  readonly result = signal<Neo4jLoadResponse | null>(null);
  readonly loadedAt = signal('');
  readonly banner = signal<Banner | null>(null);

  runLoad(): void {
    this.confirming.set(false);
    this.running.set(true);
    this.banner.set({
      kind: 'info',
      title: 'Graph load in progress',
      text: 'Writing ontology individuals and relationships into Neo4j.',
    });

    this.svc.loadNeo4jGraph().subscribe({
      next: (res) => {
        this.result.set(res);
        this.loadedAt.set(new Date().toLocaleTimeString());
        this.banner.set({
          kind: 'success',
          title: 'Graph load completed',
          text: `${res.nodes_created} nodes, ${res.relationships_created} relationships and ${res.properties_added} properties written.`,
        });
        this.running.set(false);
      },
      error: (e: unknown) => {
        this.banner.set({
          kind: 'danger',
          title: 'Graph load failed',
          text: ApiService.errorMessage(e, this.svc.baseUrl),
        });
        this.running.set(false);
      },
    });
  }
}
