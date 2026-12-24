export interface HealthResponse {
  status: string;
}

export interface OntologyStats {
  classes: number;
  individuals: number;
  object_properties: number;
  data_properties: number;
}

export interface EmbeddingHealth {
  status: string;
  model: string;
  dimensions: number;
}

export type SyncStatus = 'success' | 'completed_with_errors' | 'error';
export type SyncMode = 'incremental' | 'full';

/** One row of embedding_sync_log.json, as returned by GET /embedding/sync/log. */
export interface SyncRun {
  id: string;
  started_at: string;
  finished_at: string;
  duration_seconds: number;
  mode: SyncMode;
  status: SyncStatus;
  total_documents: number | null;
  processed: number;
  failed: number;
  skipped: number;
  error: string | null;
}

export interface SyncLogResponse {
  runs: SyncRun[];
}

/** Response of POST /embedding/sync. */
export interface SyncRunResponse {
  sync_id: string;
  status: SyncStatus;
  processed: number;
  failed: number;
  skipped: number;
  incremental: boolean;
  duration_seconds: number;
}

/** Response of POST /neo4j/load. */
export interface Neo4jLoadResponse {
  status: string;
  database: string;
  nodes_created: number;
  properties_added: number;
  relationships_created: number;
}

export interface OntologyClass {
  name: string;
  parents: string[];
  description: string;
  instance_count: number;
}

export interface OntologyProperty {
  name: string;
  domain: string[];
  range: string[];
}

/** Response of GET /ontology/model. */
export interface OntologyModel {
  classes: OntologyClass[];
  object_properties: OntologyProperty[];
  data_properties: OntologyProperty[];
  totals: {
    classes: number;
    object_properties: number;
    data_properties: number;
    individuals: number;
  };
}

export interface Patient {
  name: string;
  first_name: string | null;
  last_name: string | null;
  blood_group: string | null;
}

export interface PatientDiagnosis {
  diagnosis_name: string;
  diagnosis_code: string | null;
  diagnosis_title: string | null;
}

export interface PatientDiagnoses {
  patient: string;
  diagnoses: PatientDiagnosis[];
}

export interface PatientTreatment {
  diagnosis: string;
  treatment: string;
}

export interface PatientTreatments {
  patient: string;
  treatments: PatientTreatment[];
}
