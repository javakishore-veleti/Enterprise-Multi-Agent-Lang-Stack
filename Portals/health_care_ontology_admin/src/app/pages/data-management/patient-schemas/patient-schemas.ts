import { Component, signal } from '@angular/core';

import { PatientSchemaAccordion } from '../../../shared/patient-schema-accordion';
import { SCHEMA_QUERY_GROUPS, SchemaQueryGroup } from './schema-queries';

@Component({
  selector: 'app-patient-schemas',
  imports: [PatientSchemaAccordion],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Patient Schemas</h1>
        <p class="page-header__lead">
          Create the Neo4j schemas for the multi-million patient deployment, and check them with read-only queries.
          Creating a schema is safe to repeat.
        </p>
      </div>
    </header>

    <div class="ps-layout">
      <nav class="ps-toc" aria-label="Patients Schema table of contents">
        <p class="ps-toc__title">Patients Schema</p>
        <ol>
          <li><a href="#schemas">Schemas</a></li>
          @for (group of groups; track group.id) {
            <li><a href="#{{ group.id }}">{{ group.title }}</a></li>
          }
        </ol>
      </nav>

      <div class="ps-content">
        <section id="schemas" class="ps-section">
          <h2>Schemas</h2>
          <p class="ps-section__intro">Each card shows whether its schema exists in Neo4j.</p>
          <app-patient-schema-accordion
            [schemaKey]="'multi_million_patients'"
            title="Create Neo4j Multi-Million Patients schema"
            description="Constraints and indexes for Patient and Branch nodes, used by the multi-million patient load." />
          <app-patient-schema-accordion
            [schemaKey]="'multi_million_ontology_embeddings'"
            title="Create Neo4j Multi-Million Patients OWL Embeddings VectorDB schema"
            description="MultiMillionOntologyConcept constraint and its embedding vector index, built from the OWL concepts without patient data." />
        </section>

        @for (group of groups; track group.id) {
          <section [id]="group.id" class="ps-section">
            <h2>Neo4j queries: {{ group.title }}</h2>
            <p class="ps-section__intro">{{ group.intro }}</p>

            @for (q of group.queries; track q.title) {
              <details class="ps-query">
                <summary>{{ q.title }}</summary>
                <p class="ps-query__purpose">{{ q.purpose }}</p>
                <pre class="ps-query__code"><code>{{ q.cypher }}</code></pre>
                <button class="btn btn--outline ps-query__copy" type="button" (click)="copy(q.title, q.cypher)">
                  {{ copied() === q.title ? 'Copied' : 'Copy query' }}
                </button>
              </details>
            }
          </section>
        }
      </div>
    </div>
  `,
  styles: [`
    .ps-layout {
      display: grid;
      grid-template-columns: 240px minmax(0, 1fr);
      gap: 24px;
      align-items: start;
    }
    .ps-toc {
      position: sticky;
      top: 16px;
      background: #ffffff;
      border: 1px solid #c7d2fe;
      border-top: 3px solid #1e40af;
      border-radius: 8px;
      padding: 16px;
    }
    .ps-toc__title {
      margin: 0 0 8px;
      font-weight: 700;
      color: #1e3a8a;
    }
    .ps-toc ol {
      margin: 0;
      padding-left: 18px;
      display: grid;
      gap: 8px;
    }
    .ps-toc a {
      color: #1e40af;
      text-decoration: none;
    }
    .ps-toc a:hover { text-decoration: underline; }
    .ps-section { margin-bottom: 32px; scroll-margin-top: 16px; }
    .ps-section h2 {
      font-size: 1.15rem;
      margin: 0 0 4px;
      color: #1e3a8a;
    }
    .ps-section__intro {
      margin: 0 0 12px;
      color: #334155;
    }
    .ps-query {
      border: 1px solid #c7d2fe;
      border-radius: 8px;
      background: #ffffff;
      margin-bottom: 10px;
      padding: 10px 14px;
    }
    .ps-query summary {
      cursor: pointer;
      font-weight: 600;
      color: #1e3a8a;
    }
    .ps-query__purpose { margin: 8px 0; color: #334155; }
    .ps-query__code {
      background: #eef2ff;
      border-radius: 6px;
      padding: 10px 12px;
      overflow-x: auto;
      font-size: 0.85rem;
    }
    .ps-query__copy { margin-top: 8px; }
    @media (max-width: 900px) {
      .ps-layout { grid-template-columns: 1fr; }
      .ps-toc { position: static; }
    }
  `],
})
export class PatientSchemas {
  readonly groups: SchemaQueryGroup[] = SCHEMA_QUERY_GROUPS;
  readonly copied = signal<string | null>(null);

  copy(title: string, text: string): void {
    navigator.clipboard?.writeText(text);
    this.copied.set(title);
  }
}
