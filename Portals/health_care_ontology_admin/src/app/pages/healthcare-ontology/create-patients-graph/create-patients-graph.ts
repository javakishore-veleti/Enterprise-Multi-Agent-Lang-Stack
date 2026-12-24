import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { Subscription, switchMap, timer } from 'rxjs';

import { ApiService } from '../../../core/api.service';
import {
  BatchStatusFilter,
  PatientBatch,
  PatientsDataSettings,
  PopulateFolderResult,
  PopulateJob,
  PopulateJobStatus,
} from '../../../core/models';
import { BatchTable } from '../../../shared/batch-table';
import { PAGE_FORM_STYLES } from '../../../shared/page-form-styles';

const POLL_INTERVAL_MS = 3000;
const TERMINAL_STATUSES: PopulateJobStatus[] = ['completed', 'completed_with_errors', 'failed'];

const JOB_LABELS: Record<PopulateJobStatus, { text: string; css: string }> = {
  queued: { text: 'Queued', css: 'badge--info' },
  running: { text: 'Running', css: 'badge--accent' },
  completed: { text: 'Completed', css: 'badge--success' },
  completed_with_errors: { text: 'Completed with errors', css: 'badge--warning' },
  failed: { text: 'Failed', css: 'badge--warning' },
};

interface Banner {
  kind: 'info' | 'success' | 'warning' | 'danger';
  title: string;
  text: string;
}

@Component({
  selector: 'app-create-patients-graph',
  imports: [BatchTable],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Healthcare Ontology</p>
        <h1>Create Patients Graph</h1>
        <p class="page-header__lead">
          Find the batch folders of generated patients data, select the ones to load, and create the patients graph in Neo4j.
        </p>
      </div>
    </header>

    @if (settings(); as s) {
      <p class="location">Batch location: <code>{{ s.location }}</code></p>
    } @else if (settingsError(); as message) {
      <div class="banner banner--info" role="status">
        <span class="banner__icon" aria-hidden="true">i</span>
        <div><strong>Could not load the batch location</strong><span>{{ message }}</span></div>
      </div>
    }

    <!-- Accordion 1: criteria for batch folders -->
    <details class="accordion" open>
      <summary class="accordion__summary">Criteria for batch folders</summary>
      <div class="accordion__body">
        <form class="criteria" (submit)="$event.preventDefault(); search()">
          <label class="field">
            <span class="field-label">Status</span>
            <select class="text-input" [value]="status()" (change)="status.set($any($event.target).value)">
              <option value="pending">Pending</option>
              <option value="ingested">Ingested</option>
              <option value="all">All</option>
            </select>
          </label>
          <label class="field">
            <span class="field-label">Created from</span>
            <input type="date" class="text-input" [value]="dateFrom()" (input)="dateFrom.set($any($event.target).value)" />
          </label>
          <label class="field">
            <span class="field-label">Created to</span>
            <input type="date" class="text-input" [value]="dateTo()" (input)="dateTo.set($any($event.target).value)" />
          </label>
          <div class="actions">
            <button class="btn btn--primary" type="submit" [disabled]="loading()">
              @if (loading()) { <span class="spinner" aria-hidden="true"></span> Searching… } @else { Search }
            </button>
          </div>
        </form>

        @if (validationError(); as message) {
          <div class="banner banner--warning" role="alert">
            <span class="banner__icon" aria-hidden="true">!</span>
            <div><strong>Check the dates</strong><span>{{ message }}</span></div>
          </div>
        }
      </div>
    </details>

    <!-- Accordion 2: batch folders and graph creation -->
    <details class="accordion" open>
      <summary class="accordion__summary">Batch folders</summary>
      <div class="accordion__body">
        @if (listError(); as message) {
          <div class="banner banner--info" role="status">
            <span class="banner__icon" aria-hidden="true">i</span>
            <div><strong>Could not list batch folders</strong><span>{{ message }}</span></div>
          </div>
        }

        @if (loading() && !items().length) {
          <p class="hint" role="status">Searching batch folders…</p>
        } @else if (searched() && !listError()) {
          <div class="listing__head">
            <p class="hint">
              {{ count() }} folder{{ count() === 1 ? '' : 's' }} matched.
              Tick the folders to load, then press <strong>Create patients graph</strong>.
            </p>
            <div class="actions">
              <span class="selected-count">{{ selected().length }} selected</span>
              <button class="btn btn--primary" type="button" (click)="createGraph()" [disabled]="!canCreate()">
                @if (submitting()) {
                  <span class="spinner" aria-hidden="true"></span> Starting…
                } @else if (isActive()) {
                  <span class="spinner" aria-hidden="true"></span> Creating…
                } @else {
                  Create patients graph
                }
              </button>
            </div>
          </div>

          <app-batch-table
            [items]="items()"
            [selectable]="true"
            [(selected)]="selected"
            emptyTitle="No folders match"
            emptyText="Try a wider date range or set the status to All." />
        }

        @if (startError(); as message) {
          <div class="banner banner--info" role="status">
            <span class="banner__icon" aria-hidden="true">i</span>
            <div><strong>Could not start the populate job</strong><span>{{ message }}</span></div>
          </div>
        }

        @if (banner(); as b) {
          <div class="banner banner--{{ b.kind }}" role="status">
            <span class="banner__icon" aria-hidden="true">{{ b.kind === 'success' ? '✓' : b.kind === 'warning' || b.kind === 'danger' ? '!' : 'i' }}</span>
            <div><strong>{{ b.title }}</strong>@if (b.text) { <span>{{ b.text }}</span> }</div>
          </div>
        }

        @if (job(); as j) {
          <section class="job" aria-live="polite" aria-label="Graph creation job">
            <div class="job-head">
              <p class="hint">Job <code>{{ j.job_id }}</code></p>
              <span class="badge" [class]="'badge ' + jobLabel(j.status).css">{{ jobLabel(j.status).text }}</span>
            </div>
            @if (isActive()) {
              <div class="progress" role="progressbar" aria-label="Creating patients graph"></div>
            }
            @if (jobError(); as message) {
              <div class="banner banner--info" role="status">
                <span class="banner__icon" aria-hidden="true">i</span>
                <div><strong>Lost contact with the job</strong><span>{{ message }}</span></div>
              </div>
            }
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr><th scope="col">Folder</th><th scope="col">Status</th><th scope="col">Message</th></tr>
                </thead>
                <tbody>
                  @for (f of folderRows(); track f.name) {
                    <tr>
                      <td><code>{{ f.name }}</code></td>
                      <td>{{ f.status }}</td>
                      <td>{{ f.message || '—' }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </section>
        }
      </div>
    </details>
  `,
  styles: [
    PAGE_FORM_STYLES,
    `
    .criteria { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)) auto; gap: 14px; align-items: end; }
    .listing__head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }
    .job { display: grid; gap: 12px; }
    @media (max-width: 720px) { .criteria { grid-template-columns: 1fr; } }
  `,
  ],
})
export class CreatePatientsGraph implements OnInit {
  private readonly svc = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  private pollSub: Subscription | null = null;

  readonly settings = signal<PatientsDataSettings | null>(null);
  readonly settingsError = signal<string | null>(null);

  readonly status = signal<BatchStatusFilter>('pending');
  readonly dateFrom = signal('');
  readonly dateTo = signal('');
  readonly validationError = signal<string | null>(null);

  readonly loading = signal(false);
  readonly searched = signal(false);
  readonly listError = signal<string | null>(null);
  readonly items = signal<PatientBatch[]>([]);
  readonly count = signal(0);
  readonly selected = signal<string[]>([]);

  readonly submitting = signal(false);
  readonly startError = signal<string | null>(null);
  readonly job = signal<PopulateJob | null>(null);
  readonly requestedFolders = signal<string[]>([]);
  readonly jobError = signal<string | null>(null);
  readonly banner = signal<Banner | null>(null);

  readonly isActive = computed(() => {
    const j = this.job();
    return this.submitting() || (!!j && !TERMINAL_STATUSES.includes(j.status) && !this.jobError());
  });

  readonly canCreate = computed(() => this.selected().length > 0 && !this.isActive());

  /** Per-folder status: the job's own rows, or the requested folders as queued before the first poll. */
  readonly folderRows = computed<PopulateFolderResult[]>(() => {
    const j = this.job();
    if (!j) {
      return [];
    }
    if (j.folders.length) {
      return j.folders;
    }
    return this.requestedFolders().map((name) => ({ name, status: 'queued', message: null }));
  });

  constructor() {
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  ngOnInit(): void {
    this.loadSettings();
    this.search();
  }

  loadSettings(): void {
    this.svc.v2PatientsSettings().subscribe({
      next: (s) => this.settings.set(s),
      error: (e: unknown) => this.settingsError.set(ApiService.errorMessage(e, this.svc.baseUrl)),
    });
  }

  search(): void {
    const from = this.dateFrom();
    const to = this.dateTo();
    if (from && to && from > to) {
      this.validationError.set('The start date must be on or before the end date.');
      return;
    }
    this.validationError.set(null);
    this.loading.set(true);
    this.listError.set(null);

    this.svc.v2Batches(this.status(), from || undefined, to || undefined).subscribe({
      next: (res) => {
        this.items.set(res.items);
        this.count.set(res.count);
        const names = new Set(res.items.map((i) => i.name));
        this.selected.update((s) => s.filter((n) => names.has(n)));
        this.searched.set(true);
        this.loading.set(false);
      },
      error: (e: unknown) => {
        this.loading.set(false);
        this.searched.set(true);
        this.items.set([]);
        this.count.set(0);
        this.listError.set(ApiService.errorMessage(e, this.svc.baseUrl));
      },
    });
  }

  createGraph(): void {
    if (!this.canCreate()) {
      return;
    }
    const folders = [...this.selected()];
    this.submitting.set(true);
    this.startError.set(null);
    this.jobError.set(null);
    this.banner.set(null);
    this.svc.v2Populate(folders).subscribe({
      next: (snapshot) => {
        this.submitting.set(false);
        this.selected.set([]);
        this.requestedFolders.set(folders);
        this.job.set(snapshot);
        this.banner.set({
          kind: 'info',
          title: 'Graph creation started',
          text: `Loading ${folders.length} folder${folders.length === 1 ? '' : 's'} into Neo4j. Progress refreshes every few seconds.`,
        });
        if (TERMINAL_STATUSES.includes(snapshot.status)) {
          this.onJobFinished(snapshot);
        } else {
          this.startPolling(snapshot.job_id);
        }
      },
      error: (e: unknown) => {
        this.submitting.set(false);
        this.startError.set(ApiService.errorMessage(e, this.svc.baseUrl));
      },
    });
  }

  jobLabel(status: PopulateJobStatus): { text: string; css: string } {
    return JOB_LABELS[status];
  }

  private startPolling(jobId: string): void {
    this.stopPolling();
    this.pollSub = timer(POLL_INTERVAL_MS, POLL_INTERVAL_MS)
      .pipe(switchMap(() => this.svc.v2PopulateJob(jobId)))
      .subscribe({
        next: (snapshot) => {
          this.job.set(snapshot);
          if (TERMINAL_STATUSES.includes(snapshot.status)) {
            this.onJobFinished(snapshot);
          }
        },
        error: (e: unknown) => {
          this.stopPolling();
          this.jobError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        },
      });
  }

  private onJobFinished(snapshot: PopulateJob): void {
    this.stopPolling();
    const kind: Banner['kind'] = snapshot.status === 'completed' ? 'success' : snapshot.status === 'failed' ? 'danger' : 'warning';
    const anyLoaded = snapshot.folders.some((f) => f.status === 'ingested');
    this.banner.set({
      kind,
      title: JOB_LABELS[snapshot.status].text,
      text: anyLoaded ? 'The batch list has been refreshed. Loaded folders no longer appear under pending.' : '',
    });
    this.search();
  }

  private stopPolling(): void {
    this.pollSub?.unsubscribe();
    this.pollSub = null;
  }
}
