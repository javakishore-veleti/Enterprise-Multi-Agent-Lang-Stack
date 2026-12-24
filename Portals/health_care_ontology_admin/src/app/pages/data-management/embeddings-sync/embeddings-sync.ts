import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';

import { ApiService } from '../../../core/api.service';
import { SyncMode, SyncRun, SyncRunResponse } from '../../../core/models';
import { PatientSchemaAccordion } from '../../../shared/patient-schema-accordion';
import { SyncStatusBadge } from '../../../shared/sync-status-badge';

type BannerKind = 'info' | 'success' | 'warning' | 'danger';

interface Banner {
  kind: BannerKind;
  title: string;
  text: string;
}

@Component({
  selector: 'app-embeddings-sync',
  imports: [DatePipe, DecimalPipe, SyncStatusBadge, PatientSchemaAccordion],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Embeddings Sync</h1>
        <p class="page-header__lead">
          Embed ontology concepts into the Neo4j vector index so semantic search can find them.
        </p>
      </div>
    </header>

    <div class="schemas">
      <app-patient-schema-accordion
        [schemaKey]="'multi_million_patients'"
        title="Create Neo4j Multi-Millions Patient schema"
        description="Constraints and indexes for Patient and Branch nodes, used by the multi-million patient load." />
      <app-patient-schema-accordion
        [schemaKey]="'multi_million_ontology_embeddings'"
        title="Create Neo4j Multi-Millions Patients OWL Embeddings VectorDB schema"
        description="OntologyConceptV2 constraint and the v2 embedding vector index, a copy of the OWL concept embeddings without patient data." />
    </div>

    @if (banner(); as b) {
      <div class="banner banner--{{ b.kind }}" [attr.role]="b.kind === 'danger' ? 'alert' : 'status'">
        <span class="banner__icon" aria-hidden="true">{{ bannerIcon(b.kind) }}</span>
        <div>
          <strong>{{ b.title }}</strong>
          <span>{{ b.text }}</span>
        </div>
      </div>
    }

    <div class="layout">
      <!-- Left: run controls -->
      <section class="card card--teal run" aria-labelledby="run-title">
        <h2 id="run-title" class="card-title">Run a sync</h2>
        <p class="card-subtitle">
          Choose how much to re-process. Ollama embeds every concept it touches, so a run can take a few minutes.
        </p>

        <fieldset class="modes" [disabled]="running()">
          <legend class="sr-only">Sync mode</legend>

          <label class="mode" [class.is-selected]="mode() === 'incremental'">
            <input type="radio" name="mode" value="incremental"
                   [checked]="mode() === 'incremental'" (change)="mode.set('incremental')" />
            <span>
              <strong>Incremental</strong>
              <small>Embed only concepts that have no vector yet. Recommended for daily use.</small>
            </span>
          </label>

          <label class="mode" [class.is-selected]="mode() === 'full'">
            <input type="radio" name="mode" value="full"
                   [checked]="mode() === 'full'" (change)="mode.set('full')" />
            <span>
              <strong>Full re-embed</strong>
              <small>Rebuild every vector. Use after the ontology or the embedding model changes.</small>
            </span>
          </label>
        </fieldset>

        <button class="btn btn--primary run__button" type="button"
                (click)="startSync()" [disabled]="running()">
          @if (running()) {
            <span class="spinner" aria-hidden="true"></span> Syncing…
          } @else {
            Start {{ mode() === 'full' ? 'full re-embed' : 'incremental sync' }}
          }
        </button>

        @if (running()) {
          <div class="progress" role="progressbar" aria-label="Sync in progress"></div>
          <p class="card-subtitle">Please keep this page open. The history updates when the run finishes.</p>
        }
      </section>

      <!-- Right: history -->
      <section class="card card--blue history" aria-labelledby="history-title">
        <div class="history__head">
          <div>
            <h2 id="history-title" class="card-title">Sync history</h2>
            <p class="card-subtitle">Every embedding sync run, newest first.</p>
          </div>
          <button class="btn btn--outline" type="button" (click)="loadLog()" [disabled]="loadingLog()">
            Refresh
          </button>
        </div>

        <dl class="summary" aria-label="History summary">
          <div><dt>Runs</dt><dd>{{ runs().length | number }}</dd></div>
          <div><dt>Successful</dt><dd>{{ successfulRuns() | number }}</dd></div>
          <div><dt>Concepts embedded</dt><dd>{{ totalProcessed() | number }}</dd></div>
          <div>
            <dt>Last run</dt>
            <dd class="summary__small">
              @if (lastRun(); as r) { {{ r.started_at | date: 'medium' }} } @else { — }
            </dd>
          </div>
        </dl>

        @if (logError(); as message) {
          <div class="banner banner--danger" role="alert">
            <span class="banner__icon" aria-hidden="true">!</span>
            <div><strong>Could not load history</strong><span>{{ message }}</span></div>
          </div>
        }

        @if (loadingLog() && !runs().length) {
          <p class="card-subtitle">Loading history…</p>
        } @else if (!runs().length && !logError()) {
          <div class="empty-state">
            <strong>No syncs recorded yet</strong>
            Start a sync on the left. Every run is saved here, including failed attempts.
          </div>
        } @else if (runs().length) {
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th scope="col">Started</th>
                  <th scope="col">Mode</th>
                  <th scope="col">Status</th>
                  <th scope="col" class="num">Documents</th>
                  <th scope="col" class="num">Embedded</th>
                  <th scope="col" class="num">Skipped</th>
                  <th scope="col" class="num">Failed</th>
                  <th scope="col" class="num">Duration</th>
                </tr>
              </thead>
              <tbody>
                @for (run of runs(); track run.id) {
                  <tr>
                    <td>{{ run.started_at | date: 'medium' }}</td>
                    <td>
                      <span class="mode-pill" [class.mode-pill--full]="run.mode === 'full'">
                        {{ run.mode === 'full' ? 'Full' : 'Incremental' }}
                      </span>
                    </td>
                    <td><app-sync-status-badge [status]="run.status" /></td>
                    <td class="num">{{ (run.total_documents | number) ?? '—' }}</td>
                    <td class="num">{{ run.processed | number }}</td>
                    <td class="num">{{ run.skipped | number }}</td>
                    <td class="num" [class.text-danger]="run.failed > 0">{{ run.failed | number }}</td>
                    <td class="num">{{ formatDuration(run.duration_seconds) }}</td>
                  </tr>
                  @if (run.error) {
                    <tr class="error-row">
                      <td colspan="8">
                        <span class="error-row__label">Error:</span> {{ run.error }}
                      </td>
                    </tr>
                  }
                }
              </tbody>
            </table>
          </div>
        }
      </section>
    </div>
  `,
  styles: `
    .layout { display: grid; grid-template-columns: minmax(280px, 360px) 1fr; gap: 20px; align-items: start; }
    .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
    .run { display: flex; flex-direction: column; gap: 16px; }
    .modes { border: 0; margin: 0; padding: 0; display: grid; gap: 10px; }
    .mode {
      display: flex; gap: 12px; align-items: flex-start; padding: 14px; border-radius: 12px;
      border: 2px solid #a5b4fc; cursor: pointer; transition: border-color 0.15s ease, background 0.15s ease;
      input { margin-top: 4px; accent-color: var(--c-teal-600); width: 18px; height: 18px; }
      strong { display: block; color: var(--c-ink); }
      small { color: var(--c-ink-soft); line-height: 1.4; }
      &.is-selected { border-color: var(--c-teal-600); background: #ccfbf1; }
    }
    .run__button { justify-content: center; width: 100%; }
    .history { min-width: 0; }
    .history__head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; margin-bottom: 16px; }
    .summary {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin: 0 0 18px;
      div { background: linear-gradient(135deg, #7e22ce, #a21caf); color: #fff; border-radius: 12px; padding: 12px 14px; }
      dt { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; color: #c7d2fe; }
      dd { margin: 4px 0 0; font-size: 1.35rem; font-weight: 800; }
      .summary__small { font-size: 0.95rem; font-weight: 700; }
    }
    .mode-pill { font-weight: 700; color: #6b21a8; background: #fae8ff; padding: 3px 10px; border-radius: 8px; font-size: 0.82rem; white-space: nowrap; }
    .mode-pill--full { color: #fff; background: #7e22ce; }
    .text-danger { color: var(--c-danger); font-weight: 700; }
    .error-row td { background: #fee2e2; color: #7f1d1d; font-size: 0.85rem; }
    .error-row__label { font-weight: 800; }
    @media (max-width: 960px) { .layout { grid-template-columns: 1fr; } }
  `,
})
export class EmbeddingsSync implements OnInit {
  private readonly svc = inject(ApiService);

  readonly mode = signal<SyncMode>('incremental');
  readonly running = signal(false);
  readonly loadingLog = signal(false);
  readonly runs = signal<SyncRun[]>([]);
  readonly logError = signal<string | null>(null);
  readonly banner = signal<Banner | null>(null);

  readonly lastRun = computed(() => this.runs()[0] ?? null);
  readonly successfulRuns = computed(() => this.runs().filter((r) => r.status === 'success').length);
  readonly totalProcessed = computed(() => this.runs().reduce((sum, r) => sum + r.processed, 0));

  ngOnInit(): void {
    this.loadLog();
  }

  loadLog(): void {
    this.loadingLog.set(true);
    this.logError.set(null);
    this.svc.syncLog().subscribe({
      next: (res) => {
        this.runs.set(res.runs);
        this.loadingLog.set(false);
      },
      error: (e: unknown) => {
        this.logError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loadingLog.set(false);
      },
    });
  }

  startSync(): void {
    const full = this.mode() === 'full';
    this.running.set(true);
    this.banner.set({
      kind: 'info',
      title: full ? 'Full re-embed in progress' : 'Incremental sync in progress',
      text: 'Ollama is embedding ontology concepts. This can take several minutes; do not close the page.',
    });

    this.svc.runSync(full).subscribe({
      next: (res) => {
        this.banner.set(this.describeResult(res));
        this.running.set(false);
        this.loadLog();
      },
      error: (e: unknown) => {
        this.banner.set({
          kind: 'danger',
          title: 'Sync failed',
          text: ApiService.errorMessage(e, this.svc.baseUrl),
        });
        this.running.set(false);
        this.loadLog();
      },
    });
  }

  bannerIcon(kind: BannerKind): string {
    return { info: 'i', success: '✓', warning: '!', danger: '!' }[kind];
  }

  formatDuration(seconds: number): string {
    if (seconds < 60) {
      return `${seconds.toFixed(1)} s`;
    }
    const minutes = Math.floor(seconds / 60);
    const rest = Math.round(seconds % 60);
    return `${minutes} m ${rest} s`;
  }

  private describeResult(res: SyncRunResponse): Banner {
    const counts = `${res.processed} embedded, ${res.skipped} already up to date, ${res.failed} failed.`;
    if (res.status === 'success') {
      return {
        kind: 'success',
        title: res.incremental ? 'Incremental sync completed' : 'Full re-embed completed',
        text: `${counts} Finished in ${this.formatDuration(res.duration_seconds)}.`,
      };
    }
    return {
      kind: 'warning',
      title: 'Sync completed with errors',
      text: `${counts} Some concepts could not be embedded. Check the API log for details.`,
    };
  }
}
