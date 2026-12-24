import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, computed, input, model, signal } from '@angular/core';

import { PatientBatch } from '../core/models';

export const BATCH_PAGE_SIZE = 20;

type ColumnKey = 'name' | 'created' | 'files' | 'size' | 'status';

const COLUMN_LABELS: Record<ColumnKey, string> = {
  name: 'Folder name',
  created: 'Created',
  files: 'Files',
  size: 'Size',
  status: 'Status',
};

/** Human-readable byte count, e.g. 1536 -> "1.5 KB". */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return '0 B';
  }
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / Math.pow(1024, exponent);
  const digits = exponent === 0 || value >= 100 ? 0 : 1;
  return `${value.toFixed(digits)} ${units[exponent]}`;
}

/**
 * Table of patient batch folders with per-column client-side search,
 * 20 rows per page and optional row selection (two-way bound to `selected`).
 */
@Component({
  selector: 'app-batch-table',
  imports: [DatePipe, DecimalPipe],
  template: `
    @if (!items().length) {
      <div class="empty-state">
        <strong>{{ emptyTitle() }}</strong>
        {{ emptyText() }}
      </div>
    } @else {
      <div class="table-wrap">
        <table class="data-table batch-table">
          <thead>
            <tr>
              @if (selectable()) {
                <th scope="col" class="check-col">
                  <input type="checkbox" aria-label="Select all folders on this page"
                         [checked]="pageAllSelected()" [indeterminate]="pageSomeSelected()"
                         [disabled]="!pageRows().length"
                         (change)="togglePage($any($event.target).checked)" />
                </th>
              }
              @for (col of columns; track col) {
                <th scope="col" [class.num]="col === 'files' || col === 'size'">{{ labels[col] }}</th>
              }
            </tr>
            <tr class="filter-row">
              @if (selectable()) {
                <th class="check-col"><span class="sr-only">No filter</span></th>
              }
              @for (col of columns; track col) {
                <th>
                  <input type="search" class="filter-input" [attr.aria-label]="'Search ' + labels[col]"
                         [placeholder]="'Search ' + labels[col].toLowerCase()"
                         [value]="filters()[col]"
                         (input)="setFilter(col, $any($event.target).value)" />
                </th>
              }
            </tr>
          </thead>
          <tbody>
            @for (row of pageRows(); track row.name) {
              <tr [class.is-selected]="isSelected(row.name)">
                @if (selectable()) {
                  <td class="check-col">
                    <input type="checkbox" [attr.aria-label]="'Select ' + row.name"
                           [checked]="isSelected(row.name)"
                           (change)="toggleRow(row.name, $any($event.target).checked)" />
                  </td>
                }
                <td><code class="folder">{{ row.name }}</code></td>
                <td>{{ row.created_at | date: 'medium' }}</td>
                <td class="num">{{ row.file_count | number }}</td>
                <td class="num">{{ formatSize(row.total_bytes) }}</td>
                <td>
                  <span class="badge" [class.badge--warning]="row.status === 'pending'"
                        [class.badge--success]="row.status === 'ingested'">
                    {{ row.status === 'pending' ? 'Pending' : 'Ingested' }}
                  </span>
                </td>
              </tr>
            } @empty {
              <tr>
                <td [attr.colspan]="selectable() ? 7 : 6" class="no-match">
                  No folders match the column filters.
                  <button type="button" class="btn btn--outline btn--small" (click)="clearFilters()">Clear filters</button>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>

      <nav class="pager" aria-label="Pagination">
        <span class="pager__range" aria-live="polite">
          Showing {{ rangeStart() | number }}–{{ rangeEnd() | number }} of {{ filtered().length | number }}
          folder{{ filtered().length === 1 ? '' : 's' }}
          @if (filtered().length !== items().length) { (filtered from {{ items().length | number }}) }
        </span>
        <div class="pager__controls">
          <button type="button" class="btn btn--outline btn--small" (click)="prev()" [disabled]="currentPage() <= 1">
            Previous
          </button>
          <span class="pager__page">Page {{ currentPage() }} of {{ pageCount() }}</span>
          <button type="button" class="btn btn--outline btn--small" (click)="next()"
                  [disabled]="currentPage() >= pageCount()">
            Next
          </button>
        </div>
      </nav>
    }
  `,
  styles: `
    .batch-table th { vertical-align: top; }
    .batch-table thead tr.filter-row th {
      background: #3730a3; text-transform: none; letter-spacing: normal; padding: 8px 10px; font-weight: 400;
    }
    .filter-input {
      width: 100%; min-width: 96px; font: inherit; font-size: 0.85rem; padding: 6px 9px; border-radius: 8px;
      border: 2px solid #a5b4fc; background: #fff; color: #1e1b4b; outline: none;
      &:focus { border-color: #14b8a6; box-shadow: 0 0 0 3px rgba(20, 184, 166, 0.3); }
    }
    .check-col { width: 40px; text-align: center; input { width: 16px; height: 16px; accent-color: #1d4ed8; cursor: pointer; } }
    .batch-table tbody tr.is-selected td { background: #eef2ff; }
    .folder { font-size: 0.85rem; background: #ccfbf1; color: #134e4a; padding: 2px 6px; border-radius: 6px; }
    .no-match { text-align: center; color: #3730a3; padding: 20px; }
    .btn--small { padding: 6px 12px; font-size: 0.85rem; }
    .pager {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;
      margin-top: 14px; color: #3730a3; font-size: 0.9rem;
    }
    .pager__controls { display: flex; align-items: center; gap: 10px; }
    .pager__page { font-weight: 700; color: #1e1b4b; min-width: 110px; text-align: center; }
    .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  `,
})
export class BatchTable {
  readonly items = input.required<PatientBatch[]>();
  readonly selectable = input(false);
  /** Names of the selected folders. Two-way bindable: [(selected)]. */
  readonly selected = model<string[]>([]);
  readonly emptyTitle = input('No folders found');
  readonly emptyText = input('');

  readonly columns: ColumnKey[] = ['name', 'created', 'files', 'size', 'status'];
  readonly labels = COLUMN_LABELS;

  readonly filters = signal<Record<ColumnKey, string>>({
    name: '',
    created: '',
    files: '',
    size: '',
    status: '',
  });
  readonly page = signal(1);

  readonly filtered = computed(() => {
    const f = this.filters();
    const active = (Object.keys(f) as ColumnKey[])
      .map((col) => [col, f[col].trim().toLowerCase()] as const)
      .filter(([, q]) => q.length > 0);
    if (!active.length) {
      return this.items();
    }
    return this.items().filter((row) =>
      active.every(([col, q]) => this.cellText(row, col).toLowerCase().includes(q)),
    );
  });

  readonly pageCount = computed(() => Math.max(1, Math.ceil(this.filtered().length / BATCH_PAGE_SIZE)));
  readonly currentPage = computed(() => Math.min(this.page(), this.pageCount()));
  readonly pageRows = computed(() => {
    const start = (this.currentPage() - 1) * BATCH_PAGE_SIZE;
    return this.filtered().slice(start, start + BATCH_PAGE_SIZE);
  });
  readonly rangeStart = computed(() => (this.filtered().length ? (this.currentPage() - 1) * BATCH_PAGE_SIZE + 1 : 0));
  readonly rangeEnd = computed(() => Math.min(this.currentPage() * BATCH_PAGE_SIZE, this.filtered().length));

  readonly selectedSet = computed(() => new Set(this.selected()));
  readonly pageAllSelected = computed(() => {
    const rows = this.pageRows();
    const set = this.selectedSet();
    return rows.length > 0 && rows.every((r) => set.has(r.name));
  });
  readonly pageSomeSelected = computed(() => {
    const set = this.selectedSet();
    return !this.pageAllSelected() && this.pageRows().some((r) => set.has(r.name));
  });

  isSelected(name: string): boolean {
    return this.selectedSet().has(name);
  }

  formatSize(bytes: number): string {
    return formatBytes(bytes);
  }

  setFilter(col: ColumnKey, value: string): void {
    this.filters.update((f) => ({ ...f, [col]: value }));
    this.page.set(1);
  }

  clearFilters(): void {
    this.filters.set({ name: '', created: '', files: '', size: '', status: '' });
    this.page.set(1);
  }

  prev(): void {
    this.page.set(Math.max(1, this.currentPage() - 1));
  }

  next(): void {
    this.page.set(Math.min(this.pageCount(), this.currentPage() + 1));
  }

  toggleRow(name: string, checked: boolean): void {
    const current = this.selected().filter((n) => n !== name);
    this.selected.set(checked ? [...current, name] : current);
  }

  togglePage(checked: boolean): void {
    const names = this.pageRows().map((r) => r.name);
    const others = this.selected().filter((n) => !names.includes(n));
    this.selected.set(checked ? [...others, ...names] : others);
  }

  private cellText(row: PatientBatch, col: ColumnKey): string {
    switch (col) {
      case 'name':
        return row.name;
      case 'created':
        return new Date(row.created_at).toLocaleString();
      case 'files':
        return String(row.file_count);
      case 'size':
        return formatBytes(row.total_bytes);
      case 'status':
        return row.status;
    }
  }
}
