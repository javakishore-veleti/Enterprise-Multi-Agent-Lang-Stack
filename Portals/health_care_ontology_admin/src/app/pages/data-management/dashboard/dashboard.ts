import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../../core/api.service';
import { OllamaInstallJob, OllamaStatus } from '../../../core/models';

const POLL_MS = 2000;

@Component({
  selector: 'app-data-management-dashboard',
  imports: [DatePipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Dashboard</h1>
        <p class="page-header__lead">System checks for the middleware. Open a section to load its status.</p>
      </div>
    </header>

    <details class="acc" (toggle)="onToggle($event)">
      <summary>Ollama model</summary>
      <div class="acc__body">
        @if (loading()) {
          <p class="muted">Checking Ollama targets…</p>
        }
        @if (error()) {
          <div class="banner banner--warning" role="alert">{{ error() }}</div>
        }

        @if (status(); as s) {
          <dl class="facts">
            <dt>Deployment</dt><dd>{{ s.deployment }}</dd>
            <dt>Configured model</dt><dd>{{ s.chat_model }}</dd>
            <dt>Embedding model</dt><dd>{{ s.embedding_model }}</dd>
          </dl>

          @if (missingOnReachable()) {
            <div class="banner banner--warning install" role="alert">
              <p>
                <strong>{{ s.chat_model }}</strong> is not installed on a reachable Ollama target.
                The free-text patient agent needs it. Click the button to pull it with the middleware.
              </p>
              <button class="btn btn--primary" type="button" (click)="install()" [disabled]="job()?.status === 'running' || job()?.status === 'queued'">
                Install {{ s.chat_model }}
              </button>
            </div>
          }

          @if (job(); as j) {
            <div class="install-status" aria-live="polite">
              <p>
                {{ j.kind === 'self_test' ? 'Install test' : 'Install' }} status: <strong>{{ j.status }}</strong>
                @for (t of j.targets; track t.url) { @if (t.progress.length) { · {{ t.progress[t.progress.length - 1] }} } }
              </p>
              @if (j.kind === 'self_test' && j.status === 'completed') {
                <p class="ok">The test model answered on every target. It was removed again if the test pulled it.</p>
              }
              @if (j.kind !== 'self_test' && j.status === 'completed') { <p class="ok">Model installed.</p> }
              @if (j.status === 'failed') { <p class="fail">{{ j.error || 'The install failed.' }}</p> }
              @for (t of j.targets; track t.url) {
                @if (t.error) { <p class="fail"><code>{{ t.url }}</code>: {{ t.error }}</p> }
              }
            </div>
          }

          <div class="install">
            <div>
              <strong>Install test</strong>
              <p class="muted">Pulls a small test model ({{ s.test_model }}) if a target lacks it, asks it one question, and removes it again if the test pulled it.</p>
            </div>
            <button class="btn btn--outline" type="button" (click)="selfTest()" [disabled]="job()?.status === 'running' || job()?.status === 'queued'">
              Run install test
            </button>
          </div>

          <table class="targets">
            <thead>
              <tr><th>Target</th><th>Reachable</th><th>Configured model</th><th>Embedding model</th><th>Note</th></tr>
            </thead>
            <tbody>
              @for (t of s.nodes; track t.url) {
                <tr>
                  <td><code>{{ t.url }}</code></td>
                  <td>{{ t.reachable ? 'Yes' : 'No' }}</td>
                  <td>{{ t.reachable ? (t.chat_model_present ? 'Installed' : 'Not installed') : '—' }}</td>
                  <td>{{ t.reachable ? (t.embedding_model_present ? 'Installed' : 'Not installed') : '—' }}</td>
                  <td>{{ t.error ?? '' }}</td>
                </tr>
              } @empty {
                <tr><td colspan="5">No Ollama targets are configured.</td></tr>
              }
            </tbody>
          </table>
          @if (checkedAt(); as at) {
            <p class="muted">Checked {{ at | date: 'medium' }}</p>
          }
        }
        <button class="btn btn--outline" type="button" (click)="refresh()">Refresh</button>
      </div>
    </details>
  `,
  styles: [`
    .acc { background: #ffffff; border: 1px solid #d6e3e1; border-radius: 12px; padding: 14px 18px; margin-top: 16px; }
    .acc summary { cursor: pointer; font-weight: 600; color: #0f3b38; }
    .acc__body { margin-top: 12px; display: grid; gap: 12px; }
    .facts { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; }
    .facts dt { color: #4b6360; }
    .facts dd { margin: 0; }
    .install { display: flex; gap: 12px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
    .install p { margin: 0; }
    .targets { width: 100%; border-collapse: collapse; font-size: 14px; }
    .targets th, .targets td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #e2ebea; }
    .muted { color: #4b6360; margin: 0; }
    .ok { color: #166534; margin: 4px 0 0; }
    .fail { color: #92400e; margin: 4px 0 0; }
  `],
})
export class DataManagementDashboard {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly status = signal<OllamaStatus | null>(null);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  readonly checkedAt = signal<Date | null>(null);
  readonly job = signal<OllamaInstallJob | null>(null);

  /** True when a reachable target lacks the configured model. */
  readonly missingOnReachable = computed(() =>
    (this.status()?.nodes ?? []).some((t) => t.reachable && !t.chat_model_present),
  );

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private loaded = false;

  constructor() {
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  onToggle(event: Event): void {
    const open = (event.target as HTMLDetailsElement).open;
    if (open && !this.loaded) {
      this.refresh();
    }
  }

  refresh(): void {
    this.loaded = true;
    this.loading.set(true);
    this.error.set(null);
    this.api
      .ollamaStatus()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (s) => {
          this.status.set(s);
          this.checkedAt.set(new Date());
          this.loading.set(false);
        },
        error: (e) => {
          this.error.set(ApiService.errorMessage(e, this.api.baseUrl));
          this.loading.set(false);
        },
      });
  }

  install(): void {
    this.error.set(null);
    this.api
      .startOllamaInstall()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (j) => {
          this.job.set(j);
          this.startPolling(j.job_id);
        },
        error: (e) => this.error.set(ApiService.errorMessage(e, this.api.baseUrl)),
      });
  }

  selfTest(): void {
    this.error.set(null);
    this.api
      .startOllamaSelfTest()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (j) => {
          this.job.set(j);
          this.startPolling(j.job_id);
        },
        error: (e) => this.error.set(ApiService.errorMessage(e, this.api.baseUrl)),
      });
  }

  private startPolling(jobId: string): void {
    this.stopPolling();
    this.pollTimer = setInterval(() => this.pollOnce(jobId), POLL_MS);
  }

  private pollOnce(jobId: string): void {
    this.api
      .ollamaInstallJob(jobId)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (j) => {
          this.job.set(j);
          if (j.status === 'completed' || j.status === 'failed') {
            this.stopPolling();
            this.refresh();
          }
        },
        error: (e) => {
          this.stopPolling();
          this.error.set(ApiService.errorMessage(e, this.api.baseUrl));
        },
      });
  }

  private stopPolling(): void {
    if (this.pollTimer !== null) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }
}
