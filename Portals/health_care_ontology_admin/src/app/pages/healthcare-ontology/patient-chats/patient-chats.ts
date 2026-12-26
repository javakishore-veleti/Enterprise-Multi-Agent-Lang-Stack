import { Component, OnInit, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../../core/api.service';
import { PatientChatTurn } from '../../../core/models';
import { formatTimings } from '../../../core/timings';

const PAGE_SIZE = 10;

@Component({
  selector: 'app-patient-chats',
  imports: [RouterLink],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Patients</p>
        <h1>Chat history for patient {{ patientId() }}</h1>
        <p class="page-header__lead">Saved questions and replies, newest first. Stored on this machine, 10 at a time.</p>
      </div>
      <a class="btn btn--outline" [routerLink]="['/patients/multi-million-search', patientId()]">Back to patient</a>
    </header>

    @if (error(); as message) {
      <div class="banner banner--info" role="status">
        <span class="banner__icon" aria-hidden="true">i</span>
        <span>{{ message }}</span>
      </div>
    }

    <section class="card">
      @if (loading() && turns().length === 0) {
        <p class="card-subtitle">Loading chats...</p>
      } @else if (turns().length === 0) {
        <p class="muted">No chats yet.</p>
      }
      <ol class="chat-list">
        @for (t of turns(); track t.turn_id) {
          <li class="chat-list__item">
            <p class="answer__meta">{{ t.ts }}</p>
            <p class="answer__question">{{ t.question }}</p>
            <p class="answer__text">{{ t.answer }}</p>
            @if (t.suggestions?.length) {
              <p class="answer__meta">Questions based on this patient's record:</p>
              <ul class="steps">
                @for (s of t.suggestions ?? []; track s) { <li>{{ s }}</li> }
              </ul>
            }
            @if (t.model) { <p class="answer__meta">Model: {{ t.model }}</p> }
            @if (formatTimings(t.timings)) { <p class="answer__meta">{{ formatTimings(t.timings) }}</p> }
            @if (t.steps?.length) {
              <details class="answer__query">
                <summary>Show steps</summary>
                <ol class="steps">
                  @for (s of t.steps ?? []; track s.step) { <li>Step {{ s.step }}: {{ s.tool }} ({{ s.summary }})</li> }
                </ol>
              </details>
            }
          </li>
        }
      </ol>
      @if (turns().length < total()) {
        <button class="btn btn--primary" type="button" [disabled]="loading()" (click)="loadMore()">Load more</button>
      }
    </section>
  `,
  styles: [`
    .chat-list { list-style: none; padding: 0; margin: 0 0 12px; display: grid; gap: 10px; }
    .chat-list__item { border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 12px; background: #fff; }
    .answer__meta { margin: 0 0 8px; font-size: 0.85rem; color: #475569; }
    .answer__question { margin: 0 0 4px; font-weight: 700; color: #134e4a; }
    .answer__text { margin: 0 0 8px; color: #1e1b4b; }
    .steps { margin: 6px 0 0; padding-left: 18px; font-size: 0.8rem; }
  `],
})
export class PatientChats implements OnInit {
  private readonly svc = inject(ApiService);

  /** Bound from the :patientId route parameter. */
  readonly patientId = input.required<string>();
  readonly formatTimings = formatTimings;
  readonly turns = signal<PatientChatTurn[]>([]);
  readonly total = signal(0);
  readonly loading = signal(true);
  readonly error = signal<string | null>(null);

  ngOnInit(): void {
    this.fetch(0, true);
  }

  loadMore(): void {
    this.fetch(this.turns().length, false);
  }

  private fetch(offset: number, reset: boolean): void {
    this.loading.set(true);
    this.error.set(null);
    this.svc.patientChats(this.patientId(), PAGE_SIZE, offset).subscribe({
      next: (page) => {
        this.total.set(page.total_turns);
        this.turns.set(reset ? page.turns : [...this.turns(), ...page.turns]);
        this.loading.set(false);
      },
      error: (e: unknown) => {
        this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loading.set(false);
      },
    });
  }
}
