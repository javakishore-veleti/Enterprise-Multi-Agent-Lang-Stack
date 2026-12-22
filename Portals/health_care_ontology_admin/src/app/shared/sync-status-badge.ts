import { Component, computed, input } from '@angular/core';

import { SyncStatus } from '../core/models';

const LABELS: Record<SyncStatus, { text: string; css: string }> = {
  success: { text: 'Success', css: 'badge--success' },
  completed_with_errors: { text: 'Completed with errors', css: 'badge--warning' },
  error: { text: 'Failed', css: 'badge--danger' },
};

@Component({
  selector: 'app-sync-status-badge',
  template: `<span class="badge" [class]="css()">{{ text() }}</span>`,
})
export class SyncStatusBadge {
  readonly status = input.required<SyncStatus>();
  readonly text = computed(() => LABELS[this.status()].text);
  readonly css = computed(() => `badge ${LABELS[this.status()].css}`);
}
