import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, WritableSignal, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { EmbeddingHealth, HealthResponse, OntologyStats, SyncRun } from '../../core/models';
import { SyncStatusBadge } from '../../shared/sync-status-badge';

interface Loadable<T> {
  loading: boolean;
  data: T | null;
  error: string | null;
}

const pending = <T>(): Loadable<T> => ({ loading: true, data: null, error: null });

@Component({
  selector: 'app-dashboard',
  imports: [RouterLink, DatePipe, DecimalPipe, SyncStatusBadge],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Overview</p>
        <h1>Operations dashboard</h1>
        <p class="page-header__lead">Service health, ontology coverage and recent embedding activity.</p>
      </div>
      <button class="btn btn--accent" type="button" (click)="refresh()" [disabled]="busy()">
        Refresh
      </button>
    </header>

    @if (apiDown(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div>
          <strong>API unavailable</strong>
          <span>{{ message }}</span>
        </div>
      </div>
    }

    <section class="grid grid--kpi" aria-label="Key metrics">
      <article class="card" [class.card--success]="apiHealth().data?.status === 'healthy'" [class.card--danger]="!!apiHealth().error">
        <p class="card-subtitle">API status</p>
        <p class="kpi">
          @if (apiHealth().loading) { Checking… }
          @else if (apiHealth().error) { Offline }
          @else { Healthy }
        </p>
        <p class="card-subtitle">FastAPI service</p>
      </article>

      <article class="card card--blue">
        <p class="card-subtitle">Ontology classes</p>
        <p class="kpi">{{ (stats().data?.classes | number) ?? '—' }}</p>
        <p class="card-subtitle">From healthcare_ontology.owl</p>
      </article>

      <article class="card card--indigo">
        <p class="card-subtitle">Individuals</p>
        <p class="kpi">{{ (stats().data?.individuals | number) ?? '—' }}</p>
        <p class="card-subtitle">Patients, doctors, diagnoses and more</p>
      </article>

      <article class="card card--teal">
        <p class="card-subtitle">Embedding model</p>
        <p class="kpi kpi--small">{{ embedding().data?.model ?? '—' }}</p>
        <p class="card-subtitle">
          @if (embedding().data; as e) { {{ e.dimensions }} dimensions }
          @else if (embedding().error) { Unavailable: start Ollama }
          @else { Checking… }
        </p>
      </article>
    </section>

    <section class="panels">
      <article class="card card--blue">
        <div class="panel-head">
          <div>
            <h2 class="card-title">Last embedding sync</h2>
            <p class="card-subtitle">Most recent run from the sync history.</p>
          </div>
          <a class="btn btn--outline" routerLink="/data-management/embeddings-sync">Open sync</a>
        </div>

        @if (runs().loading) {
          <p class="card-subtitle">Loading history…</p>
        } @else if (latest(); as run) {
          <div class="latest">
            <app-sync-status-badge [status]="run.status" />
            <span class="latest__when">{{ run.started_at | date: 'medium' }}</span>
            <span class="latest__meta">{{ run.processed }} processed · {{ run.skipped }} skipped · {{ run.failed }} failed</span>
          </div>
        } @else {
          <div class="empty-state">
            <strong>No syncs yet</strong>
            Run the first embedding sync to populate the vector index.
          </div>
        }
      </article>

      <article class="card card--indigo">
        <div class="panel-head">
          <div>
            <h2 class="card-title">Recent syncs</h2>
            <p class="card-subtitle">Latest five runs, newest first.</p>
          </div>
        </div>

        @if (recent().length) {
          <ul class="recent">
            @for (run of recent(); track run.id) {
              <li>
                <span>{{ run.started_at | date: 'short' }}</span>
                <app-sync-status-badge [status]="run.status" />
              </li>
            }
          </ul>
        } @else if (!runs().loading) {
          <p class="card-subtitle">Nothing recorded yet.</p>
        }
      </article>
    </section>
  `,
  styles: `
    .kpi { font-size: 1.9rem; font-weight: 800; color: var(--c-brand-800); margin: 6px 0; }
    .kpi--small { font-size: 1.25rem; word-break: break-all; }
    .panels { display: grid; grid-template-columns: 1.3fr 1fr; gap: 20px; margin-top: 20px; }
    .panel-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; margin-bottom: 16px; }
    .latest { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
    .latest__when { font-weight: 700; }
    .latest__meta { color: var(--c-ink-soft); font-size: 0.92rem; }
    .recent { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
    .recent li { display: flex; justify-content: space-between; align-items: center; padding: 10px 12px; border-radius: 10px; background: #eef2ff; }
    .recent span { font-weight: 600; color: var(--c-ink); }
    @media (max-width: 860px) { .panels { grid-template-columns: 1fr; } }
  `,
})
export class Dashboard implements OnInit {
  private readonly svc = inject(ApiService);

  readonly apiHealth = signal<Loadable<HealthResponse>>(pending());
  readonly stats = signal<Loadable<OntologyStats>>(pending());
  readonly embedding = signal<Loadable<EmbeddingHealth>>(pending());
  readonly runs = signal<Loadable<SyncRun[]>>(pending());
  readonly busy = signal(false);

  /** Set only when the API process cannot be reached at all. */
  readonly apiDown = signal<string | null>(null);

  readonly latest = computed(() => this.runs().data?.[0] ?? null);
  readonly recent = computed(() => (this.runs().data ?? []).slice(0, 5));

  ngOnInit(): void {
    this.refresh();
  }

  refresh(): void {
    this.busy.set(true);
    this.apiDown.set(null);
    this.apiHealth.set(pending());
    this.stats.set(pending());
    this.embedding.set(pending());
    this.runs.set(pending());

    this.svc.health().subscribe({
      next: (data) => this.apiHealth.set({ loading: false, data, error: null }),
      error: (e: unknown) => this.fail(this.apiHealth, e),
    });
    this.svc.stats().subscribe({
      next: (data) => this.stats.set({ loading: false, data, error: null }),
      error: (e: unknown) => this.fail(this.stats, e),
    });
    this.svc.embeddingHealth().subscribe({
      next: (data) => this.embedding.set({ loading: false, data, error: null }),
      error: (e: unknown) => this.fail(this.embedding, e),
    });
    this.svc.syncLog().subscribe({
      next: (res) => {
        this.runs.set({ loading: false, data: res.runs, error: null });
        this.busy.set(false);
      },
      error: (e: unknown) => {
        this.fail(this.runs, e);
        this.busy.set(false);
      },
    });
  }

  private fail<T>(target: WritableSignal<Loadable<T>>, e: unknown): void {
    const message = ApiService.errorMessage(e, this.svc.baseUrl);
    target.set({ loading: false, data: null, error: message });
    if (e instanceof HttpErrorResponse && e.status === 0) {
      this.apiDown.set(message);
    }
  }
}
