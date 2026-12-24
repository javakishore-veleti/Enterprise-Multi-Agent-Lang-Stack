import { DecimalPipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';

import { ApiService } from '../../../core/api.service';
import { OntologyClass, OntologyModel, OntologyProperty } from '../../../core/models';

type Tab = 'classes' | 'object' | 'data';

@Component({
  selector: 'app-ontology-page',
  imports: [DecimalPipe],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Healthcare Ontology</h1>
        <p class="page-header__lead">
          The OWL model behind the graph: classes and how they nest, the relationships between them, and the data each one holds.
        </p>
      </div>
      <button class="btn btn--accent" type="button" (click)="load()" [disabled]="loading()">Refresh</button>
    </header>

    @if (error(); as message) {
      <div class="banner banner--danger" role="alert">
        <span class="banner__icon" aria-hidden="true">!</span>
        <div><strong>Could not load the ontology</strong><span>{{ message }}</span></div>
      </div>
    }

    @if (model(); as m) {
      <section class="kpis" aria-label="Ontology totals">
        <div class="kpi-tile kpi-tile--a"><span>Classes</span><strong>{{ m.totals.classes | number }}</strong></div>
        <div class="kpi-tile kpi-tile--b"><span>Object properties</span><strong>{{ m.totals.object_properties | number }}</strong></div>
        <div class="kpi-tile kpi-tile--c"><span>Data properties</span><strong>{{ m.totals.data_properties | number }}</strong></div>
        <div class="kpi-tile kpi-tile--d"><span>Individuals</span><strong>{{ m.totals.individuals | number }}</strong></div>
      </section>

      <section class="card card--teal panel">
        <div class="toolbar">
          <div class="tabs" role="tablist" aria-label="Ontology sections">
            <button role="tab" type="button" [class.is-active]="tab() === 'classes'" [attr.aria-selected]="tab() === 'classes'" (click)="tab.set('classes')">
              Classes <span class="count">{{ m.classes.length | number }}</span>
            </button>
            <button role="tab" type="button" [class.is-active]="tab() === 'object'" [attr.aria-selected]="tab() === 'object'" (click)="tab.set('object')">
              Object properties <span class="count">{{ m.object_properties.length | number }}</span>
            </button>
            <button role="tab" type="button" [class.is-active]="tab() === 'data'" [attr.aria-selected]="tab() === 'data'" (click)="tab.set('data')">
              Data properties <span class="count">{{ m.data_properties.length | number }}</span>
            </button>
          </div>
          <label class="search">
            <span class="sr-only">Filter by name</span>
            <input type="search" placeholder="Filter by name…" [value]="query()" (input)="query.set($any($event.target).value)" />
          </label>
        </div>

        @if (tab() === 'classes') {
          @if (filteredClasses().length) {
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th scope="col">Class</th>
                    <th scope="col">Parent</th>
                    <th scope="col">Description</th>
                    <th scope="col" class="num">Instances</th>
                  </tr>
                </thead>
                <tbody>
                  @for (c of filteredClasses(); track c.name) {
                    <tr>
                      <td><strong>{{ c.name }}</strong></td>
                      <td>@for (p of c.parents; track p) { <span class="chip">{{ p }}</span> } @empty { <span class="muted">root</span> }</td>
                      <td class="desc">{{ c.description || '—' }}</td>
                      <td class="num">{{ c.instance_count | number }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="empty-state"><strong>No classes match “{{ query() }}”</strong>Try a different name.</div>
          }
        }

        @if (tab() === 'object') {
          @if (filteredObject().length) {
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th scope="col">Relationship</th><th scope="col">From (domain)</th><th scope="col">To (range)</th></tr></thead>
                <tbody>
                  @for (p of filteredObject(); track p.name) {
                    <tr>
                      <td><strong>{{ p.name }}</strong></td>
                      <td>@for (d of p.domain; track d) { <span class="chip">{{ d }}</span> } @empty { <span class="muted">any</span> }</td>
                      <td>@for (r of p.range; track r) { <span class="chip chip--alt">{{ r }}</span> } @empty { <span class="muted">any</span> }</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="empty-state"><strong>No relationships match “{{ query() }}”</strong>Try a different name.</div>
          }
        }

        @if (tab() === 'data') {
          @if (filteredData().length) {
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th scope="col">Property</th><th scope="col">Belongs to</th><th scope="col">Value type</th></tr></thead>
                <tbody>
                  @for (p of filteredData(); track p.name) {
                    <tr>
                      <td><strong>{{ p.name }}</strong></td>
                      <td>@for (d of p.domain; track d) { <span class="chip">{{ d }}</span> } @empty { <span class="muted">any</span> }</td>
                      <td>@for (r of p.range; track r) { <span class="chip chip--alt">{{ r }}</span> } @empty { <span class="muted">any</span> }</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="empty-state"><strong>No data properties match “{{ query() }}”</strong>Try a different name.</div>
          }
        }
      </section>
    } @else if (loading()) {
      <div class="card card--blue"><p class="card-subtitle">Loading the ontology…</p></div>
    }
  `,
  styles: `
    .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 20px; }
    .kpi-tile { border-radius: 14px; padding: 16px 18px; color: #fff; box-shadow: 0 10px 24px rgba(30, 27, 75, 0.25);
      span { display: block; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; opacity: 0.9; }
      strong { display: block; font-size: 1.8rem; font-weight: 800; margin-top: 4px; }
      &--a { background: linear-gradient(135deg, #0f766e, #0d9488); }
      &--b { background: linear-gradient(135deg, #a21caf, #c026d3); }
      &--c { background: linear-gradient(135deg, #b45309, #d97706); }
      &--d { background: linear-gradient(135deg, #7e22ce, #9333ea); }
    }
    .panel { padding-top: 18px; }
    .toolbar { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center; margin-bottom: 16px; }
    .tabs { display: flex; flex-wrap: wrap; gap: 8px; }
    .tabs button {
      font: inherit; font-weight: 700; cursor: pointer; padding: 9px 14px; border-radius: 10px;
      border: 2px solid #5eead4; background: #fff; color: #134e4a;
      &.is-active { background: #0f766e; color: #fff; border-color: #0f766e; }
      &:focus-visible { outline: 3px solid #5eead4; outline-offset: 2px; }
    }
    .count { display: inline-block; margin-left: 6px; padding: 1px 8px; border-radius: 999px; background: rgba(15, 118, 110, 0.15); font-size: 0.8rem; }
    .tabs button.is-active .count { background: rgba(255, 255, 255, 0.25); }
    .search input {
      font: inherit; padding: 10px 14px; border-radius: 10px; min-width: 240px;
      border: 2px solid #5eead4; outline: none;
      &:focus { border-color: #0f766e; box-shadow: 0 0 0 3px rgba(20, 184, 166, 0.3); }
    }
    .chip { display: inline-block; margin: 2px 4px 2px 0; padding: 2px 9px; border-radius: 8px; background: #ccfbf1; color: #134e4a; font-weight: 600; font-size: 0.85rem; }
    .chip--alt { background: #fae8ff; color: #701a75; }
    .muted { color: var(--c-ink-soft); font-style: italic; }
    .desc { max-width: 420px; font-size: 0.88rem; line-height: 1.4; }
    .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  `,
})
export class OntologyPage implements OnInit {
  private readonly svc = inject(ApiService);

  readonly model = signal<OntologyModel | null>(null);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  readonly tab = signal<Tab>('classes');
  readonly query = signal('');

  readonly filteredClasses = computed<OntologyClass[]>(() => {
    const q = this.query().trim().toLowerCase();
    return (this.model()?.classes ?? []).filter(
      (c) => !q || c.name.toLowerCase().includes(q) || c.parents.some((p) => p.toLowerCase().includes(q)),
    );
  });

  readonly filteredObject = computed<OntologyProperty[]>(() => this.filterProps(this.model()?.object_properties ?? []));
  readonly filteredData = computed<OntologyProperty[]>(() => this.filterProps(this.model()?.data_properties ?? []));

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.svc.ontologyModel().subscribe({
      next: (m) => {
        this.model.set(m);
        this.loading.set(false);
      },
      error: (e: unknown) => {
        this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loading.set(false);
      },
    });
  }

  private filterProps(list: OntologyProperty[]): OntologyProperty[] {
    const q = this.query().trim().toLowerCase();
    return list.filter(
      (p) =>
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.domain.some((d) => d.toLowerCase().includes(q)) ||
        p.range.some((r) => r.toLowerCase().includes(q)),
    );
  }
}
