import { Routes } from '@angular/router';
import type { SidebarItem } from './layout/section-layout';

const DATA_MANAGEMENT_NAV: SidebarItem[] = [
  { label: 'Embeddings Sync', route: 'embeddings-sync', hint: 'Vector index for concepts' },
  { label: 'Neo4j Graph Load', route: 'neo4j-load', hint: 'Ontology individuals and relations' },
  { label: 'Patient Schemas', route: 'patient-schemas', hint: 'Multi-million patient Neo4j schemas' },
  { label: 'Patients Schema Neo4j queries', route: 'patient-schema-queries', hint: 'Read-only Cypher checks' },
];

const HEALTHCARE_ONTOLOGY_NAV: SidebarItem[] = [
  { label: 'Knowledge Base', route: 'knowledge-base', hint: 'Classes, properties and model' },
  { label: 'Patient Data', route: 'patient-data', hint: 'Patients, diagnoses and treatments' },
  { label: 'Populate', route: 'populate', hint: 'Ingest staged patient batches into Neo4j' },
  { label: 'Batches by Date', route: 'batches-by-date', hint: 'Find batch folders by date range' },
  {
    label: 'Multi-Million Patients',
    hint: 'Generate and load patient batches',
    children: [
      { label: 'Generate Patients Data', route: 'generate-patients-data', hint: 'Criteria from the OWL' },
      { label: 'Create Patients Graph', route: 'create-patients-graph', hint: 'Batches and criteria' },
    ],
  },
];

const sectionLayout = () =>
  import('./layout/section-layout').then((m) => m.SectionLayout);

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  {
    path: 'dashboard',
    title: 'Dashboard · Healthcare Ontology Admin',
    loadComponent: () => import('./pages/dashboard/dashboard').then((m) => m.Dashboard),
  },
  {
    path: 'data-management',
    loadComponent: sectionLayout,
    data: { title: 'Data Management', items: DATA_MANAGEMENT_NAV },
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'embeddings-sync' },
      {
        path: 'embeddings-sync',
        title: 'Embeddings Sync · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/embeddings-sync/embeddings-sync').then(
            (m) => m.EmbeddingsSync,
          ),
      },
      {
        path: 'patient-schemas',
        title: 'Patient Schemas · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/patient-schemas/patient-schemas').then(
            (m) => m.PatientSchemas,
          ),
      },
      {
        path: 'patient-schema-queries',
        title: 'Patients Schema Neo4j queries · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/patient-schema-queries/patient-schema-queries').then(
            (m) => m.PatientSchemaQueries,
          ),
      },
      {
        path: 'neo4j-load',
        title: 'Neo4j Graph Load · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/neo4j-load/neo4j-load').then((m) => m.Neo4jLoad),
      },
    ],
  },
  {
    path: 'healthcare-ontology',
    loadComponent: sectionLayout,
    data: { title: 'Healthcare Ontology', items: HEALTHCARE_ONTOLOGY_NAV },
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'knowledge-base' },
      {
        path: 'knowledge-base',
        title: 'Knowledge Base · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/knowledge-base/ontology').then((m) => m.OntologyPage),
      },
      {
        path: 'patient-data',
        title: 'Patient Data · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/patient-data/patient-data').then((m) => m.PatientData),
      },
      {
        path: 'populate',
        title: 'Populate · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/populate/populate').then((m) => m.Populate),
      },
      {
        path: 'batches-by-date',
        title: 'Batches by Date · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/batches-by-date/batches-by-date').then((m) => m.BatchesByDate),
      },
      {
        path: 'generate-patients-data',
        title: 'Generate Patients Data · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/generate-patients-data/generate-patients-data').then(
            (m) => m.GeneratePatientsData,
          ),
      },
      {
        path: 'create-patients-graph',
        title: 'Create Patients Graph · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/create-patients-graph/create-patients-graph').then(
            (m) => m.CreatePatientsGraph,
          ),
      },
    ],
  },
  { path: '**', redirectTo: 'dashboard' },
];
