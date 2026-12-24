import { Component, OnInit, inject, signal } from '@angular/core';

import { ApiService } from '../../../core/api.service';
import { BatchStatusFilter, PatientBatch } from '../../../core/models';
import { BatchTable } from '../../../shared/batch-table';

@Component({
  selector: 'app-batches-by-date',
  imports: [BatchTable],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Patients</p>
        <h1>Multi-Million Patients Staging Datasets</h1>
        <p class="page-header__lead">
          Find batch folders by the date they were created, and see whether each one is still pending or already ingested.
        </p>
      </div>
    </header>

    <section class="card card--teal criteria" aria-labelledby="criteria-title">
      <h2 id="criteria-title" class="card-title">Search criteria</h2>
      <form class="criteria__form" (submit)="$event.preventDefault(); search()">
        <label class="field">
          <span class="field-label">Created from</span>
          <input type="date" class="text-input" [value]="dateFrom()"
                 (input)="dateFrom.set($any($event.target).value)" />
        </label>
        <label class="field">
          <span class="field-label">Created to</span>
          <input type="date" class="text-input" [value]="dateTo()"
                 (input)="dateTo.set($any($event.target).value)" />
        </label>
        <label class="field">
          <span class="field-label">Status</span>
          <select class="text-input" [value]="status()" (change)="status.set($any($event.target).value)">
            <option value="all">All</option>
            <option value="pending">Pending</option>
            <option value="ingested">Ingested</option>
          </select>
        </label>
        <div class="criteria__buttons">
          <button class="btn btn--primary" type="submit" [disabled]="loading()">
            @if (loading()) { <span class="spinner" aria-hidden="true"></span> Searching… } @else { Search }
          </button>
          <button class="btn btn--outline" type="button" (click)="reset()" [disabled]="loading()">Reset</button>
        </div>
      </form>

      @if (validationError(); as message) {
        <div class="banner banner--warning criteria__error" role="alert">
          <span class="banner__icon" aria-hidden="true">!</span>
          <div><strong>Check the dates</strong><span>{{ message }}</span></div>
        </div>
      }
    </section>

    @if (searchError(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div><strong>Search failed</strong><span>{{ message }}</span></div>
      </div>
    }

    <section class="card card--blue results" aria-labelledby="results-title">
      <div class="results__head">
        <div>
          <h2 id="results-title" class="card-title">Matching folders</h2>
          @if (location(); as loc) {
            <p class="card-subtitle">Searched <code>{{ loc }}</code>. {{ count() }} folder{{ count() === 1 ? '' : 's' }} matched.</p>
          }
        </div>
      </div>

      @if (!searched() && !loading()) {
        <div class="empty-state">
          <strong>No search yet</strong>
          Choose a date range and status, then press Search.
        </div>
      } @else if (loading() && !items().length) {
        <p class="card-subtitle">Searching batch folders…</p>
      } @else if (searched() && !searchError()) {
        <app-batch-table
          [items]="items()"
          [selectable]="true"
          [(selected)]="selected"
          emptyTitle="No folders match"
          emptyText="Try a wider date range or set the status to All." />
      }
    </section>
  `,
  styles: `
    code { background: #ccfbf1; color: #134e4a; padding: 1px 6px; border-radius: 6px; font-size: 0.88em; word-break: break-all; }
    .criteria { margin-bottom: 20px; }
    .criteria__form {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)) auto; gap: 14px; align-items: end;
    }
    .field { display: grid; gap: 6px; }
    .field-label { font-weight: 700; color: #1e1b4b; font-size: 0.9rem; }
    .text-input {
      font: inherit; padding: 10px 12px; border-radius: 10px; border: 2px solid #5eead4; outline: none;
      color: #1e1b4b; background: #fff; width: 100%;
      &:focus { border-color: #0f766e; box-shadow: 0 0 0 3px rgba(20, 184, 166, 0.3); }
    }
    .criteria__buttons { display: flex; gap: 10px; }
    .criteria__error { margin-top: 16px; margin-bottom: 0; }
    .results__head { margin-bottom: 16px; }
    @media (max-width: 720px) { .criteria__form { grid-template-columns: 1fr; } }
  `,
})
export class BatchesByDate implements OnInit {
  private readonly svc = inject(ApiService);

  readonly dateFrom = signal('');
  readonly dateTo = signal('');
  readonly status = signal<BatchStatusFilter>('all');

  readonly loading = signal(false);
  readonly selected = signal<string[]>([]);
  readonly searched = signal(false);
  readonly searchError = signal<string | null>(null);
  readonly validationError = signal<string | null>(null);
  readonly location = signal<string | null>(null);
  readonly count = signal(0);
  readonly items = signal<PatientBatch[]>([]);

  ngOnInit(): void {
    this.search();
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
    this.searchError.set(null);

    this.svc.v2Batches(this.status(), from || undefined, to || undefined).subscribe({
      next: (res) => {
        this.items.set(res.items);
        this.count.set(res.count);
        this.location.set(res.location);
        this.searched.set(true);
        this.loading.set(false);
      },
      error: (e: unknown) => {
        this.searchError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.searched.set(true);
        this.items.set([]);
        this.loading.set(false);
      },
    });
  }

  reset(): void {
    this.dateFrom.set('');
    this.dateTo.set('');
    this.status.set('all');
    this.validationError.set(null);
    this.search();
  }
}
