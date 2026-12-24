import { DatePipe } from '@angular/common';
import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { Subscription, switchMap, timer } from 'rxjs';

import { ApiService } from '../../../core/api.service';
import {
  PatientBatch,
  PatientsDataSettings,
  PatientsStorageType,
  PopulateJob,
  PopulateJobStatus,
} from '../../../core/models';
import { BatchTable } from '../../../shared/batch-table';

type BannerKind = 'info' | 'success' | 'warning' | 'danger';

interface Banner {
  kind: BannerKind;
  title: string;
  text: string;
}

const POLL_INTERVAL_MS = 3000;
const TERMINAL_STATUSES: PopulateJobStatus[] = ['completed', 'completed_with_errors', 'failed'];

const STORAGE_LABELS: Record<PatientsStorageType, string> = {
  local: 'Local folder',
  s3: 'AWS S3',
  azure_blob: 'Azure Blob Storage',
};

const JOB_LABELS: Record<PopulateJobStatus, { text: string; css: string }> = {
  queued: { text: 'Queued', css: 'badge--info' },
  running: { text: 'Running', css: 'badge--accent' },
  completed: { text: 'Completed', css: 'badge--success' },
  completed_with_errors: { text: 'Completed with errors', css: 'badge--warning' },
  failed: { text: 'Failed', css: 'badge--danger' },
};

@Component({
  selector: 'app-populate',
  imports: [BatchTable, DatePipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Healthcare Ontology</p>
        <h1>Populate</h1>
        <p class="page-header__lead">
          Ingest staged patient batches into Neo4j. Each batch is a folder that the pipeline has not ingested yet.
        </p>
      </div>
      <button class="btn btn--accent" type="button" (click)="loadBatches()" [disabled]="loadingList()">Refresh</button>
    </header>

    @if (banner(); as b) {
      <div class="banner banner--{{ b.kind }}" [attr.role]="b.kind === 'danger' ? 'alert' : 'status'">
        <span class="banner__icon" aria-hidden="true">{{ b.kind === 'success' ? '✓' : b.kind === 'danger' ? '!' : 'i' }}</span>
        <div>
          <strong>{{ b.title }}</strong>
          @if (b.text) { <span>{{ b.text }}</span> }
        </div>
      </div>
    }

    <div class="layout">
      <!-- Source location -->
      <section class="card card--teal" aria-labelledby="source-title">
        <h2 id="source-title" class="card-title">Source location</h2>
        @if (settings(); as s) {
          <dl class="facts">
            <div><dt>Current location</dt><dd><code>{{ s.location }}</code></dd></div>
            <div><dt>Storage type</dt><dd><span class="badge badge--indigo">{{ storageLabel(s.storage_type) }}</span></dd></div>
          </dl>
        } @else if (loadingSettings()) {
          <p class="card-subtitle">Loading source settings…</p>
        }

        <form class="override" (submit)="$event.preventDefault(); saveSettings()">
          <label for="location-input" class="field-label">Override location</label>
          <input id="location-input" type="text" class="text-input"
                 placeholder="/absolute/local/folder, s3://bucket/prefix or azure://container/prefix"
                 [value]="locationDraft()" (input)="locationDraft.set($any($event.target).value)"
                 [disabled]="saving()" autocomplete="off" />
          <button class="btn btn--primary" type="submit" [disabled]="!canSave()">
            @if (saving()) { <span class="spinner" aria-hidden="true"></span> Saving… } @else { Save location }
          </button>
        </form>
        <p class="card-subtitle hint">
          Default: <code>~/runtime_data/Enterprise_AI_HealthCare_Ontology_App/Datasets/Raw/Patients_Data/Staging_Location</code>.
          Enter another folder, an S3 prefix or an Azure Blob container prefix to use it instead.
        </p>
      </section>

      <!-- Job panel -->
      @if (job(); as j) {
        <section class="card card--indigo job" aria-live="polite" aria-labelledby="job-title">
          <div class="job__head">
            <h2 id="job-title" class="card-title">Populate job</h2>
            <span class="badge" [class]="'badge ' + jobLabel(j.status).css">{{ jobLabel(j.status).text }}</span>
          </div>
          <p class="card-subtitle">
            Job <code>{{ j.job_id }}</code>
            @if (j.started_at) { · started {{ j.started_at | date: 'medium' }} }
            @if (j.finished_at) { · finished {{ j.finished_at | date: 'medium' }} }
          </p>
          @if (isActive()) {
            <div class="progress" role="progressbar" aria-label="Populate in progress"></div>
          }
          @if (jobError(); as message) {
            <div class="banner banner--danger" role="alert">
              <span class="banner__icon" aria-hidden="true">!</span>
              <div><strong>Lost contact with the job</strong><span>{{ message }}</span></div>
            </div>
          }
          @if (j.folders.length) {
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr><th scope="col">Folder</th><th scope="col">Status</th><th scope="col">Message</th></tr>
                </thead>
                <tbody>
                  @for (f of j.folders; track f.name) {
                    <tr>
                      <td><code class="folder">{{ f.name }}</code></td>
                      <td>{{ f.status }}</td>
                      <td>{{ f.message || '—' }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          }
        </section>
      }
    </div>

    <!-- Listing -->
    <section class="card card--blue listing" aria-labelledby="listing-title">
      <div class="listing__head">
        <div>
          <h2 id="listing-title" class="card-title">Batches not yet ingested</h2>
          <p class="card-subtitle">
            Tick the folders to ingest, then press <strong>Populate selected</strong>.
            @if (listing(); as l) { {{ l.count }} pending at <code>{{ l.location }}</code>. }
          </p>
        </div>
        <div class="listing__actions">
          <span class="selected-count">{{ selected().length }} selected</span>
          <button class="btn btn--primary" type="button" (click)="populate()" [disabled]="!canPopulate()">
            @if (submitting()) { <span class="spinner" aria-hidden="true"></span> Starting… }
            @else if (isActive()) { <span class="spinner" aria-hidden="true"></span> Populating… }
            @else { Populate selected }
          </button>
        </div>
      </div>

      @if (listError(); as message) {
        <div class="banner banner--danger" role="alert">
          <span class="banner__icon" aria-hidden="true">!</span>
          <div><strong>Could not list batches</strong><span>{{ message }}</span></div>
        </div>
      }

      @if (loadingList() && !items().length) {
        <p class="card-subtitle">Loading batches…</p>
      } @else if (!listError()) {
        <app-batch-table
          [items]="items()"
          [selectable]="true"
          [(selected)]="selected"
          emptyTitle="No pending batches"
          emptyText="Every batch folder at this location has been ingested, or the location holds none yet." />
      }
    </section>
  `,
  styles: `
    .layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; align-items: start; margin-bottom: 20px; }
    .facts { display: grid; gap: 10px; margin: 0 0 16px; }
    .facts div { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
    .facts dt { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.08em; color: #0f766e; font-weight: 700; min-width: 140px; }
    .facts dd { margin: 0; color: #1e1b4b; }
    code { background: #ccfbf1; color: #134e4a; padding: 1px 6px; border-radius: 6px; font-size: 0.88em; word-break: break-all; }
    .override { display: grid; gap: 8px; margin-top: 8px; }
    .field-label { font-weight: 700; color: #1e1b4b; font-size: 0.92rem; }
    .text-input {
      font: inherit; padding: 10px 14px; border-radius: 10px; border: 2px solid #5eead4; outline: none; color: #1e1b4b;
      &:focus { border-color: #0f766e; box-shadow: 0 0 0 3px rgba(20, 184, 166, 0.3); }
      &:disabled { opacity: 0.6; }
    }
    .override .btn { justify-self: start; }
    .hint { margin-top: 14px; font-size: 0.85rem; }
    .job { display: grid; gap: 12px; align-content: start; }
    .job__head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .folder { font-size: 0.85rem; background: #e0e7ff; color: #312e81; padding: 2px 6px; border-radius: 6px; }
    .listing__head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 16px; margin-bottom: 16px; }
    .listing__actions { display: flex; align-items: center; gap: 12px; }
    .selected-count { font-weight: 700; color: #312e81; background: #e0e7ff; padding: 4px 12px; border-radius: 999px; font-size: 0.85rem; }
    @media (max-width: 900px) { .layout { grid-template-columns: 1fr; } }
  `,
})
export class Populate implements OnInit {
  private readonly svc = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  private pollSub: Subscription | null = null;

  readonly settings = signal<PatientsDataSettings | null>(null);
  readonly loadingSettings = signal(false);
  readonly locationDraft = signal('');
  readonly saving = signal(false);

  readonly listing = signal<{ location: string; count: number } | null>(null);
  readonly items = signal<PatientBatch[]>([]);
  readonly loadingList = signal(false);
  readonly listError = signal<string | null>(null);
  readonly selected = signal<string[]>([]);

  readonly submitting = signal(false);
  readonly job = signal<PopulateJob | null>(null);
  readonly jobError = signal<string | null>(null);

  readonly banner = signal<Banner | null>(null);

  readonly isActive = computed(() => {
    const j = this.job();
    return this.submitting() || (!!j && !TERMINAL_STATUSES.includes(j.status) && !this.jobError());
  });

  readonly canPopulate = computed(() => this.selected().length > 0 && !this.isActive());

  readonly canSave = computed(() => {
    const draft = this.locationDraft().trim();
    return !this.saving() && draft.length > 0 && draft !== (this.settings()?.location ?? '');
  });

  constructor() {
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  ngOnInit(): void {
    this.loadSettings();
    this.loadBatches();
  }

  loadSettings(): void {
    this.loadingSettings.set(true);
    this.svc.v2PatientsSettings().subscribe({
      next: (s) => {
        this.settings.set(s);
        this.locationDraft.set(s.location);
        this.loadingSettings.set(false);
      },
      error: (e: unknown) => {
        this.loadingSettings.set(false);
        this.showError('Could not load the source location', e);
      },
    });
  }

  saveSettings(): void {
    if (!this.canSave()) {
      return;
    }
    this.saving.set(true);
    this.svc.v2SavePatientsSettings(this.locationDraft().trim()).subscribe({
      next: (s) => {
        this.settings.set(s);
        this.locationDraft.set(s.location);
        this.saving.set(false);
        this.selected.set([]);
        this.banner.set({ kind: 'success', title: 'Source location saved', text: `Now reading batches from ${s.location}.` });
        this.loadBatches();
      },
      error: (e: unknown) => {
        this.saving.set(false);
        this.showError('Could not save the source location', e);
      },
    });
  }

  loadBatches(): void {
    this.loadingList.set(true);
    this.listError.set(null);
    this.svc.v2Batches('pending').subscribe({
      next: (res) => {
        this.items.set(res.items);
        this.listing.set({ location: res.location, count: res.count });
        const names = new Set(res.items.map((i) => i.name));
        this.selected.update((s) => s.filter((n) => names.has(n)));
        this.loadingList.set(false);
      },
      error: (e: unknown) => {
        this.loadingList.set(false);
        this.listError.set(ApiService.errorMessage(e, this.svc.baseUrl));
      },
    });
  }

  populate(): void {
    if (!this.canPopulate()) {
      return;
    }
    const folders = [...this.selected()];
    this.submitting.set(true);
    this.jobError.set(null);
    this.banner.set(null);
    this.svc.v2Populate(folders).subscribe({
      next: (snapshot) => {
        this.submitting.set(false);
        this.selected.set([]);
        this.job.set(snapshot);
        this.banner.set({
          kind: 'info',
          title: 'Populate started',
          text: `Ingesting ${folders.length} folder${folders.length === 1 ? '' : 's'} into Neo4j. Progress refreshes every few seconds.`,
        });
        if (TERMINAL_STATUSES.includes(snapshot.status)) {
          this.onJobFinished(snapshot);
        } else {
          this.startPolling(snapshot.job_id);
        }
      },
      error: (e: unknown) => {
        this.submitting.set(false);
        this.showError('Could not start the populate job', e);
      },
    });
  }

  jobLabel(status: PopulateJobStatus): { text: string; css: string } {
    return JOB_LABELS[status];
  }

  storageLabel(type: PatientsStorageType): string {
    return STORAGE_LABELS[type] ?? type;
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
    const kind: BannerKind = snapshot.status === 'completed' ? 'success' : snapshot.status === 'failed' ? 'danger' : 'warning';
    const anyIngested = snapshot.folders.some((f) => f.status === 'ingested');
    this.banner.set({
      kind,
      title: JOB_LABELS[snapshot.status].text,
      text: anyIngested ? 'The batch list has been refreshed. Ingested folders no longer appear under pending.' : '',
    });
    this.loadBatches();
  }

  private stopPolling(): void {
    this.pollSub?.unsubscribe();
    this.pollSub = null;
  }

  private showError(title: string, e: unknown): void {
    this.banner.set({ kind: 'danger', title, text: ApiService.errorMessage(e, this.svc.baseUrl) });
  }
}
