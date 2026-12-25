import { Routes } from '@angular/router';
import type { SidebarItem } from './layout/section-layout';

/** Data Management: database administration and the ontology itself. */
const DATA_MANAGEMENT_NAV: SidebarItem[] = [
  { label: 'Dashboard', route: 'dashboard', hint: 'Ollama model status and install' },
  {
    label: 'Systems Administration',
    hint: 'Local services such as Ollama',
    children: [
      { label: 'Ollama Server', route: 'ollama-server', hint: 'Check and start each Ollama server' },
    ],
  },
  {
    label: 'DB Administration',
    hint: 'Indexes, schemas and Neo4j queries',
    children: [
      { label: 'Embeddings Sync', route: 'embeddings-sync', hint: 'Vector index for concepts' },
      { label: 'Patient Schemas', route: 'patient-schemas', hint: 'Multi-million patient Neo4j schemas' },
      { label: 'Patient Schema', route: 'patient-schema', hint: 'Labels, properties and relationships in Neo4j' },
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
];

/** Patients: the sample OWL patients and the multi-million batches. */
const PATIENTS_NAV: SidebarItem[] = [
  {
    label: 'OWL Patients Data',
    hint: 'Sample patients from the OWL file',
    children: [
      { label: 'Neo4j Graph Load', route: 'neo4j-load', hint: 'Load sample OWL individuals into Neo4j' },
      { label: 'Patient Data', route: 'patient-data', hint: 'Patients, diagnoses and treatments' },
    ],
  },
  {
    label: 'Multi-Million Patients Data',
    hint: 'Generate, stage and load large batches',
    children: [
      { label: 'Generate Patients Data', route: 'generate-patients-data', hint: 'Criteria from the OWL' },
      { label: 'Create Patients Graph', route: 'create-patients-graph', hint: 'Batches and criteria' },
      { label: 'Multi-Million Patients Search', route: 'multi-million-search', hint: 'Search the Neo4j patient graph' },
      { label: 'Populate', route: 'populate', hint: 'Load staged patient batches into Neo4j' },
      { label: 'Multi-Million Patients Staging Datasets', route: 'multi-million-staging-datasets', hint: 'Staged batch folders, filtered by date' },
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
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
      {
        path: 'dashboard',
        title: 'Dashboard · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/dashboard/dashboard').then((m) => m.DataManagementDashboard),
      },
      {
        path: 'ollama-server',
        title: 'Ollama Server · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/ollama-server/ollama-server').then((m) => m.OllamaServerPage),
      },
      {
        path: 'embeddings-sync',
        title: 'Embeddings Sync · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/embeddings-sync/embeddings-sync').then((m) => m.EmbeddingsSync),
      },
      {
        path: 'patient-schema',
        title: 'Patient Schema · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/patient-schema/patient-schema').then((m) => m.PatientSchema),
      },
      {
        path: 'patient-schemas',
        title: 'Patient Schemas · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/patient-schemas/patient-schemas').then((m) => m.PatientSchemas),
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
    ],
  },
  {
    path: 'patients',
    loadComponent: sectionLayout,
    data: { title: 'Patients', items: PATIENTS_NAV },
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'patient-data' },
      {
        path: 'patient-data',
        title: 'Patient Data · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/patient-data/patient-data').then((m) => m.PatientData),
      },
      {
        path: 'neo4j-load',
        title: 'Neo4j Graph Load · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/data-management/neo4j-load/neo4j-load').then((m) => m.Neo4jLoad),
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
        path: 'multi-million-search/:patientId/chats',
        title: 'Chat history · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/patient-chats/patient-chats').then((m) => m.PatientChats),
      },
      {
        path: 'multi-million-search/:patientId',
        title: 'Patient details · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/multi-million-patient-details/multi-million-patient-details').then(
            (m) => m.MultiMillionPatientDetails,
          ),
      },
      {
        path: 'multi-million-search',
        title: 'Multi-Million Patients Search · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/multi-million-search/multi-million-search').then(
            (m) => m.MultiMillionSearch,
          ),
      },
      {
        path: 'populate',
        title: 'Populate · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/populate/populate').then((m) => m.Populate),
      },
      {
        path: 'multi-million-staging-datasets',
        title: 'Multi-Million Patients Staging Datasets · Healthcare Ontology Admin',
        loadComponent: () =>
          import('./pages/healthcare-ontology/batches-by-date/batches-by-date').then((m) => m.BatchesByDate),
      },
    ],
  },
  // Old links keep working. Patient pages moved from Data Management and Healthcare Ontology to Patients.
  { path: 'data-management/patient-data', redirectTo: 'patients/patient-data' },
  { path: 'data-management/neo4j-load', redirectTo: 'patients/neo4j-load' },
  { path: 'data-management/generate-patients-data', redirectTo: 'patients/generate-patients-data' },
  { path: 'data-management/create-patients-graph', redirectTo: 'patients/create-patients-graph' },
  { path: 'data-management/populate', redirectTo: 'patients/populate' },
  { path: 'data-management/batches-by-date', redirectTo: 'patients/multi-million-staging-datasets' },
  { path: 'patients/batches-by-date', redirectTo: 'patients/multi-million-staging-datasets' },
  { path: 'healthcare-ontology', pathMatch: 'full', redirectTo: 'data-management/knowledge-base' },
  { path: 'healthcare-ontology/knowledge-base', redirectTo: 'data-management/knowledge-base' },
  { path: 'healthcare-ontology/:page', redirectTo: 'patients/:page' },
  { path: '**', redirectTo: 'dashboard' },
];
