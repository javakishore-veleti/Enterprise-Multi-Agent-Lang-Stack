import { DecimalPipe } from '@angular/common';
import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { Subscription, switchMap, timer } from 'rxjs';

import { ApiService } from '../../../core/api.service';
import {
  GenerationCriteriaOptions,
  GenerationGroup,
  GenerationGroupKey,
  GenerationJob,
  GenerationJobStatus,
  GenerationRequest,
} from '../../../core/models';
import { PAGE_FORM_STYLES } from '../../../shared/page-form-styles';

const POLL_INTERVAL_MS = 3000;
const DEFAULT_RECORD_COUNT = 1000;
const REQUIRED_GROUPS: GenerationGroupKey[] = ['departments', 'treatments', 'record_types'];
const TERMINAL_STATUSES: GenerationJobStatus[] = ['completed', 'failed'];

type Selections = Record<GenerationGroupKey, string[]>;

const EMPTY_SELECTIONS: Selections = { departments: [], treatments: [], record_types: [], lab_tests: [] };

const JOB_LABELS: Record<GenerationJobStatus, { text: string; css: string }> = {
  queued: { text: 'Queued', css: 'badge--info' },
  running: { text: 'Running', css: 'badge--accent' },
  completed: { text: 'Completed', css: 'badge--success' },
  failed: { text: 'Failed', css: 'badge--warning' },
};

@Component({
  selector: 'app-generate-patients-data',
  imports: [DecimalPipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Healthcare Ontology</p>
        <h1>Generate Patients Data</h1>
        <p class="page-header__lead">
          Choose the criteria taken from the OWL file and how many patient records to create. The records are written
          as a new batch folder, ready to be loaded into the patients graph.
        </p>
      </div>
    </header>

    @if (optionsError(); as message) {
      <div class="banner banner--info" role="status">
        <span class="banner__icon" aria-hidden="true">i</span>
        <div>
          <strong>Could not load the criteria from the OWL file</strong>
          <span>{{ message }}</span>
        </div>
      </div>
    }

    <details class="accordion" open>
      <summary class="accordion__summary">Generation criteria</summary>
      <div class="accordion__body">
        @if (loadingOptions()) {
          <p class="hint" role="status">Loading criteria from the OWL file…</p>
        }

        @if (options(); as o) {
          <p class="hint">Criteria source: <code>{{ o.owl_file }}</code></p>

          @for (group of o.groups; track group.key) {
            <fieldset class="group" [disabled]="isActive()">
              <legend class="group__legend">
                {{ group.label }}
                <span class="selected-count">{{ selectedCount(group.key) }} of {{ group.options.length }}</span>
                @if (REQUIRED_GROUPS.includes(group.key)) { <span class="group__required">required</span> }
              </legend>
              <div class="group__actions">
                <button class="btn btn--outline btn--small" type="button" (click)="selectAll(group)">Select all</button>
                <button class="btn btn--outline btn--small" type="button" (click)="clear(group.key)">Clear</button>
              </div>
              <div class="options">
                @for (opt of group.options; track opt.name) {
                  <label class="option">
                    <input type="checkbox" [checked]="isChecked(group.key, opt.name)"
                           (change)="toggle(group.key, opt.name, $any($event.target).checked)" />
                    <span>{{ opt.label }}</span>
                  </label>
                } @empty {
                  <p class="hint">This group has no options in the OWL file.</p>
                }
              </div>
            </fieldset>
          }

          <div class="field count">
            <label for="record-count" class="field-label">Number of patient records</label>
            <input id="record-count" type="number" class="text-input count__input" inputmode="numeric"
                   min="1" [max]="o.limits.max_records" step="1"
                   [value]="recordText()" [disabled]="isActive()"
                   (input)="recordText.set($any($event.target).value)" />
            <p class="hint">Written in files of up to {{ o.limits.records_per_file | number }} records.</p>
            @if (countError(); as message) {
              <p class="field-error" role="alert">{{ message }}</p>
            }
          </div>

          @if (startError(); as message) {
            <div class="banner banner--info" role="status">
              <span class="banner__icon" aria-hidden="true">i</span>
              <div>
                <strong>Could not start the generation job</strong>
                <span>{{ message }}</span>
              </div>
            </div>
          }

          <div class="actions">
            <button class="btn btn--primary" type="button" (click)="generate()" [disabled]="!canGenerate()">
              @if (submitting()) {
                <span class="spinner" aria-hidden="true"></span> Starting…
              } @else if (isActive()) {
                <span class="spinner" aria-hidden="true"></span> Generating…
              } @else {
                Generate patients data
              }
            </button>
            @if (!canGenerate() && !isActive()) {
              <span class="hint">Tick at least one department, treatment and record type, and enter a valid count.</span>
            }
          </div>
        }
      </div>
    </details>

    @if (job(); as j) {
      <details class="accordion" open>
        <summary class="accordion__summary">Generation job</summary>
        <div class="accordion__body" aria-live="polite">
          <div class="job-head">
            <p class="hint">Job <code>{{ j.job_id }}</code></p>
            <span class="badge" [class]="'badge ' + jobLabel(j.status).css">{{ jobLabel(j.status).text }}</span>
          </div>

          <div class="meter" role="progressbar" aria-label="Records written"
               aria-valuemin="0" aria-valuemax="100" [attr.aria-valuenow]="progress()">
            <div class="meter__fill" [style.width.%]="progress()"></div>
          </div>
          <p class="hint">
            {{ j.records_written | number }} of {{ j.record_count | number }} records written
            · {{ j.files_written | number }} file{{ j.files_written === 1 ? '' : 's' }}
          </p>

          <dl class="facts">
            <div><dt>Batch folder</dt><dd>@if (j.folder) { <code>{{ j.folder }}</code> } @else { —  }</dd></div>
            <div><dt>Criteria file</dt><dd>@if (j.criteria_file) { <code>{{ j.criteria_file }}</code> } @else { — }</dd></div>
          </dl>

          @if (j.status === 'completed') {
            <div class="banner banner--success" role="status">
              <span class="banner__icon" aria-hidden="true">✓</span>
              <div>
                <strong>Patients data generated</strong>
                <span>{{ j.records_written | number }} records were written to batch {{ j.batch_name ?? j.folder ?? '' }}.</span>
              </div>
            </div>
          }
          @if (j.status === 'failed') {
            <div class="banner banner--warning" role="status">
              <span class="banner__icon" aria-hidden="true">!</span>
              <div>
                <strong>Generation failed</strong>
                <span>{{ j.error || 'The job stopped without an error message.' }}</span>
              </div>
            </div>
          }
          @if (jobError(); as message) {
            <div class="banner banner--info" role="status">
              <span class="banner__icon" aria-hidden="true">i</span>
              <div>
                <strong>Lost contact with the job</strong>
                <span>{{ message }}</span>
              </div>
            </div>
          }
        </div>
      </details>
    }
  `,
  styles: [
    PAGE_FORM_STYLES,
    `
    .group {
      border: 1px solid #c7d2fe; border-radius: 10px; padding: 12px 14px 14px; margin: 0; min-width: 0;
      display: grid; gap: 10px;
      &:disabled { opacity: 0.75; }
    }
    .group__legend { font-weight: 700; color: #1e1b4b; padding: 0 6px; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .group__required {
      font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.08em; color: #fff; background: #0f766e;
      padding: 2px 8px; border-radius: 999px;
    }
    .group__actions { display: flex; gap: 8px; }
    .options {
      display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 6px 14px;
      max-height: 240px; overflow-y: auto; padding: 4px 2px;
    }
    .option { display: flex; align-items: flex-start; gap: 8px; color: #1e1b4b; font-size: 0.93rem; cursor: pointer; }
    .option input { width: 16px; height: 16px; margin-top: 3px; accent-color: #1d4ed8; cursor: pointer; flex: none; }
    .count { max-width: 360px; }
    .count__input { font-variant-numeric: tabular-nums; }
    .meter { height: 10px; border-radius: 999px; background: #c7d2fe; overflow: hidden; }
    .meter__fill {
      height: 100%; border-radius: 999px; background: linear-gradient(90deg, #14b8a6, #1d4ed8);
      transition: width 0.4s ease;
    }
  `,
  ],
})
export class GeneratePatientsData implements OnInit {
  private readonly svc = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  private pollSub: Subscription | null = null;

  protected readonly REQUIRED_GROUPS = REQUIRED_GROUPS;

  readonly options = signal<GenerationCriteriaOptions | null>(null);
  readonly loadingOptions = signal(false);
  readonly optionsError = signal<string | null>(null);

  readonly selections = signal<Selections>({ ...EMPTY_SELECTIONS });
  /** Kept as text so an empty or partial entry does not turn into NaN. */
  readonly recordText = signal(String(DEFAULT_RECORD_COUNT));

  readonly submitting = signal(false);
  readonly startError = signal<string | null>(null);
  readonly job = signal<GenerationJob | null>(null);
  readonly jobError = signal<string | null>(null);

  readonly countError = computed<string | null>(() => {
    const text = this.recordText().trim();
    if (!/^\d+$/.test(text)) {
      return 'Enter a whole number of records.';
    }
    const count = Number(text);
    if (count < 1) {
      return 'Enter at least 1 record.';
    }
    const max = this.options()?.limits.max_records;
    if (max !== undefined && count > max) {
      return `Enter no more than ${max.toLocaleString()} records.`;
    }
    return null;
  });

  readonly isActive = computed(() => {
    const j = this.job();
    return this.submitting() || (!!j && !TERMINAL_STATUSES.includes(j.status) && !this.jobError());
  });

  readonly canGenerate = computed(() => {
    if (!this.options() || this.isActive() || this.countError()) {
      return false;
    }
    const s = this.selections();
    return REQUIRED_GROUPS.every((key) => s[key].length > 0);
  });

  readonly progress = computed(() => {
    const j = this.job();
    if (!j || j.record_count <= 0) {
      return 0;
    }
    if (j.status === 'completed') {
      return 100;
    }
    return Math.min(100, Math.round((j.records_written / j.record_count) * 100));
  });

  constructor() {
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  ngOnInit(): void {
    this.loadOptions();
  }

  loadOptions(): void {
    this.loadingOptions.set(true);
    this.optionsError.set(null);
    this.svc.v2GenerationCriteriaOptions().subscribe({
      next: (o) => {
        this.options.set(o);
        this.loadingOptions.set(false);
      },
      error: (e: unknown) => {
        this.loadingOptions.set(false);
        this.optionsError.set(ApiService.errorMessage(e, this.svc.baseUrl));
      },
    });
  }

  isChecked(key: GenerationGroupKey, name: string): boolean {
    return this.selections()[key].includes(name);
  }

  selectedCount(key: GenerationGroupKey): number {
    return this.selections()[key].length;
  }

  toggle(key: GenerationGroupKey, name: string, checked: boolean): void {
    this.selections.update((s) => {
      const others = s[key].filter((n) => n !== name);
      return { ...s, [key]: checked ? [...others, name] : others };
    });
  }

  selectAll(group: GenerationGroup): void {
    this.selections.update((s) => ({ ...s, [group.key]: group.options.map((o) => o.name) }));
  }

  clear(key: GenerationGroupKey): void {
    this.selections.update((s) => ({ ...s, [key]: [] }));
  }

  generate(): void {
    if (!this.canGenerate()) {
      return;
    }
    const s = this.selections();
    const body: GenerationRequest = {
      record_count: Number(this.recordText().trim()),
      departments: [...s.departments],
      treatments: [...s.treatments],
      record_types: [...s.record_types],
      lab_tests: [...s.lab_tests],
    };
    this.submitting.set(true);
    this.startError.set(null);
    this.jobError.set(null);
    this.svc.v2GeneratePatients(body).subscribe({
      next: (snapshot) => {
        this.submitting.set(false);
        this.job.set(snapshot);
        if (TERMINAL_STATUSES.includes(snapshot.status)) {
          this.stopPolling();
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

  jobLabel(status: GenerationJobStatus): { text: string; css: string } {
    return JOB_LABELS[status];
  }

  private startPolling(jobId: string): void {
    this.stopPolling();
    this.pollSub = timer(POLL_INTERVAL_MS, POLL_INTERVAL_MS)
      .pipe(switchMap(() => this.svc.v2GenerateJob(jobId)))
      .subscribe({
        next: (snapshot) => {
          this.job.set(snapshot);
          if (TERMINAL_STATUSES.includes(snapshot.status)) {
            this.stopPolling();
          }
        },
        error: (e: unknown) => {
          this.stopPolling();
          this.jobError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        },
      });
  }

  private stopPolling(): void {
    this.pollSub?.unsubscribe();
    this.pollSub = null;
  }
}
