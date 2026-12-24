import { Component } from '@angular/core';

import { PatientSchemaAccordion } from '../../../shared/patient-schema-accordion';

@Component({
  selector: 'app-patient-schemas',
  imports: [PatientSchemaAccordion],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Multi-Million Patients Schema</p>
        <h1>Patient Schemas</h1>
        <p class="page-header__lead">
          Create the Neo4j schemas for the multi-million patient deployment. Creating a schema is safe to repeat.
        </p>
      </div>
    </header>

    <div class="schemas">
      <app-patient-schema-accordion
        [schemaKey]="'multi_million_patients'"
        title="Create Neo4j Multi-Million Patients schema"
        description="Constraints and indexes for Patient and Branch nodes, used by the multi-million patient load." />
      <app-patient-schema-accordion
        [schemaKey]="'multi_million_ontology_embeddings'"
        title="Create Neo4j Multi-Million Patients OWL Embeddings VectorDB schema"
        description="MultiMillionOntologyConcept constraint and its embedding vector index, built from the OWL concepts without patient data." />
    </div>
  `,
})
export class PatientSchemas {}
