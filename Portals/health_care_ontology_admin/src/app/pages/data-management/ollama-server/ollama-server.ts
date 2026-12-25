import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../../core/api.service';
import { OllamaServer } from '../../../core/models';

const POLL_MS = 3000;
const START_TIMEOUT_MS = 60000;
const API_ERROR = 'Could not reach the API. Please try again.';

@Component({
  selector: 'app-ollama-server',
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Systems Administration</p>
        <h1>Ollama Server</h1>
        <p class="page-header__lead">Each Ollama server has its own section. Start one from the middleware if it is not running.</p>
      </div>
    </header>

    @if (loadError()) { <p class="notice">{{ loadError() }}</p> }
    @if (loading() && !servers().length) { <p class="notice">Loading servers.</p> }

    @for (s of servers(); track s.id) {
      <details class="acc" (toggle)="onToggle(s.id, $event)" [open]="expanded()[s.id]">
        <summary>
          {{ s.name }}
          <span class="badge" [class.badge--on]="s.running">{{ s.running ? 'Running' : 'Not running' }}</span>
        </summary>
        <div class="acc__body">
          <dl class="facts">
            <dt>URL</dt><dd>{{ s.url }}</dd>
            <dt>Log</dt><dd>{{ s.log_path }}</dd>
            <dt>Start script</dt><dd>{{ s.script_path }}</dd>
          </dl>

          <p><strong>Models on this server</strong></p>
          @if (s.models.length) {
            <ul>@for (m of s.models; track m) { <li>{{ m }}</li> }</ul>
          } @else {
            <p class="muted">{{ s.running ? 'No models installed.' : 'Not running, so no models are listed.' }}</p>
          }

          <div class="actions">
            <button class="btn btn--outline" type="button" [disabled]="busy()[s.id]" (click)="refresh()">Refresh status</button>
            @if (!s.running) {
              <button class="btn btn--primary" type="button" [disabled]="busy()[s.id] || polling()[s.id]" (click)="start(s)">Start Ollama</button>
            }
          </div>

          @if (notes()[s.id]) { <p class="note" aria-live="polite">{{ notes()[s.id] }}</p> }
        </div>
      </details>
    }
  `,
  styles: [`
    .notice, .note { margin: 8px 0; color: #134e4a; }
    .muted { color: #64748b; }
    .badge { margin-left: 10px; padding: 2px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 700; background: #e2e8f0; color: #334155; }
    .badge--on { background: #dcfce7; color: #166534; }
    .facts { display: grid; grid-template-columns: max-content 1fr; gap: 4px 12px; margin: 0 0 10px; font-size: 0.85rem; }
    .facts dt { color: #64748b; }
    .facts dd { margin: 0; word-break: break-all; }
    .actions { display: flex; gap: 8px; margin: 10px 0 4px; }
    .acc__body ul { margin: 4px 0 10px; padding-left: 20px; }
  `],
})
export class OllamaServerPage {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly servers = signal<OllamaServer[]>([]);
  readonly loading = signal(false);
  readonly loadError = signal('');
  readonly busy = signal<Record<string, boolean>>({});
  readonly polling = signal<Record<string, boolean>>({});
  readonly notes = signal<Record<string, string>>({});
  readonly expanded = signal<Record<string, boolean>>({});

  private timers: ReturnType<typeof setTimeout>[] = [];

  constructor() {
    this.destroyRef.onDestroy(() => this.timers.forEach((t) => clearTimeout(t)));
    this.refresh();
  }

  onToggle(id: string, event: Event): void {
    const open = (event.target as HTMLDetailsElement).open;
    this.expanded.update((e) => ({ ...e, [id]: open }));
  }

  refresh(): void {
    this.loading.set(true);
    this.loadError.set('');
    this.api.ollamaServers().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => {
        this.servers.set(res.servers);
        this.loading.set(false);
      },
      error: () => {
        this.loadError.set(API_ERROR);
        this.loading.set(false);
      },
    });
  }

  start(server: OllamaServer): void {
    this.setFlag(this.busy, server.id, true);
    this.api.startOllamaServer(server.id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => {
        this.setFlag(this.busy, server.id, false);
        this.setNote(server.id, res.message);
        if (res.running) {
          this.setNote(server.id, 'Ollama is running.');
          this.refresh();
          return;
        }
        this.setFlag(this.polling, server.id, true);
        this.setNote(server.id, 'Starting Ollama. This can take a few seconds.');
        this.waitUntilRunning(server, Date.now() + START_TIMEOUT_MS);
      },
      error: () => {
        this.setFlag(this.busy, server.id, false);
        this.setNote(server.id, API_ERROR);
      },
    });
  }

  private waitUntilRunning(server: OllamaServer, deadline: number): void {
    const timer = setTimeout(() => {
      this.api.ollamaServers().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
        next: (res) => {
          const now = res.servers.find((s) => s.id === server.id);
          this.servers.set(res.servers);
          if (now?.running) {
            this.setFlag(this.polling, server.id, false);
            this.setNote(server.id, 'Ollama is running.');
            return;
          }
          if (Date.now() >= deadline) {
            this.setFlag(this.polling, server.id, false);
            this.setNote(server.id, `Ollama did not start. Check the log at ${server.log_path}.`);
            return;
          }
          this.waitUntilRunning(server, deadline);
        },
        error: () => {
          this.setFlag(this.polling, server.id, false);
          this.setNote(server.id, API_ERROR);
        },
      });
    }, POLL_MS);
    this.timers.push(timer);
  }

  private setFlag(target: typeof this.busy, id: string, value: boolean): void {
    target.update((m) => ({ ...m, [id]: value }));
  }

  private setNote(id: string, text: string): void {
    this.notes.update((m) => ({ ...m, [id]: text }));
  }
}
