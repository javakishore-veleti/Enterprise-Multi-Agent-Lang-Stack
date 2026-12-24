import { Routes } from '@angular/router';
import type { SidebarItem } from './layout/section-layout';

/** One left navigation for everything under Data Management, in groups. */
const DATA_MANAGEMENT_NAV: SidebarItem[] = [
  {
    label: 'DB Administration',
    hint: 'Indexes, schemas and Neo4j loads',
    children: [
      { label: 'Embeddings Sync', route: 'embeddings-sync', hint: 'Vector index for concepts' },
      { label: 'Patient Schemas', route: 'patient-schemas', hint: 'Multi-million patient Neo4j schemas' },
      { label: 'Patients Schema Neo4j queries', route: 'patient-schema-queries', hint: 'Read-only Cypher checks' },
    ],
  },
  {
    label: 'Knowledge Base',
    hint: 'Ontology classes and properties',
    children: [
      { label: 'Knowledge Base', route: 'knowledge-base', hint: 'Classes, properties and model' },
    ],
  },
  {
    label: 'Patients Data',
    hint: 'Patient records and batches',
    children: [
      {
        label: 'Patients Data',
        hint: 'Sample and staged patient data',
        children: [
          { label: 'Patient Data', route: 'patient-data', hint: 'Patients, diagnoses and treatments' },
          { label: 'Neo4j Graph Load', route: 'neo4j-load', hint: 'Load sample OWL individuals into Neo4j' },
          { label: 'Populate', route: 'populate', hint: 'Load staged patient batches into Neo4j' },
          { label: 'Batches by Date', route: 'batches-by-date', hint: 'Find batch folders by date range' },
        ],
      },
      {
        label: 'Multi-Million Patients',
        hint: 'Generate and load large batches',
        children: [
          { label: 'Generate Patients Data', route: 'generate-patients-data', hint: 'Criteria from the OWL' },
          { label: 'Create Patients Graph', route: 'create-patients-graph', hint: 'Batches and criteria' },
        ],
      },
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
        path: 'neo4j-load',
        title: 'Neo4j Graph Load · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/neo4j-load/neo4j-load').then((m) => m.Neo4jLoad),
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
    ],
  },
  // Old Healthcare Ontology links keep working and open the same pages under Data Management.
  { path: 'healthcare-ontology', pathMatch: 'full', redirectTo: 'data-management/knowledge-base' },
  { path: 'healthcare-ontology/:page', redirectTo: 'data-management/:page' },
  { path: '**', redirectTo: 'dashboard' },
];
