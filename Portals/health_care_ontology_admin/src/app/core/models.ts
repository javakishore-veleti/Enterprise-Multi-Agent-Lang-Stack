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

// ----- v2: Neo4j schemas (/v2/neo4j/schemas/{schema_key}) -------------------

/** schema_key values accepted by the v2 schema endpoints. */
export type Neo4jSchemaKey = 'multi_million_patients' | 'multi_million_ontology_embeddings';

/** Response of GET status and POST upsert under /v2/neo4j/schemas/{schema_key}. */
export interface Neo4jSchemaStatus {
  schema_key: string;
  schema_name: string;
  created: boolean;
  version: number | null;
  updated_at: string | null;
  missing: string[];
}

// ----- v2: patient batches (/v2/patients-data) ------------------------------

export type PatientsStorageType = 'local' | 's3' | 'azure_blob';

/** Response of GET and PUT /v2/patients-data/settings. */
export interface PatientsDataSettings {
  location: string;
  storage_type: PatientsStorageType;
}

export type BatchStatus = 'pending' | 'ingested';
export type BatchStatusFilter = BatchStatus | 'all';

/** One batch folder (YYYY-MM-DD-HH-MM-SS) found in the source location. */
export interface PatientBatch {
  name: string;
  created_at: string;
  file_count: number;
  total_bytes: number;
  location: string;
  status: BatchStatus;
}

/** Response of GET /v2/patients-data/batches. */
export interface PatientBatchesResponse {
  location: string;
  count: number;
  items: PatientBatch[];
}

export type PopulateJobStatus = 'queued' | 'running' | 'completed' | 'completed_with_errors' | 'failed';

export interface PopulateFolderResult {
  name: string;
  status: string;
  message: string | null;
}

/** Response of POST /v2/patients-data/populate (202) and GET /v2/patients-data/populate/jobs/{job_id}. */
export interface PopulateJob {
  job_id: string;
  status: PopulateJobStatus;
  location: string;
  started_at: string | null;
  finished_at: string | null;
  folders: PopulateFolderResult[];
}

// ----- v2: embeddings ------------------------------------------------------

/** Response of GET /v2/embedding/status. */
export interface EmbeddingStatusV2 {
  owl_file: string;
  label: string;
  vector_index: string;
  concept_count: number;
  embedded_count: number;
}

/** Response of GET /v2/neo4j/schema: labels with their properties, relationship types, and node counts. */
export interface PatientNeo4jSchema {
  labels: Record<string, string[]>;
  relationships: string[];
  counts: Record<string, number>;
}

/** Response of POST /v2/embedding/sync. */
export interface EmbeddingSyncV2Response {
  status: string;
  processed: number;
  failed: number;
  skipped: number;
  duration_seconds: number;
  started_at: string;
}

// ----- v2: multi-million patient generation (/v2/generation, /v2/patients-data/generate)

/** Criteria groups returned by GET /v2/generation/criteria-options. */
export type GenerationGroupKey = 'departments' | 'treatments' | 'record_types' | 'lab_tests';

export interface GenerationOption {
  name: string;
  label: string;
}

export interface GenerationGroup {
  key: GenerationGroupKey;
  label: string;
  options: GenerationOption[];
}

/** Response of GET /v2/generation/criteria-options. */
export interface GenerationCriteriaOptions {
  owl_file: string;
  groups: GenerationGroup[];
  limits: {
    max_records: number;
    records_per_file: number;
  };
}

/** Body of POST /v2/patients-data/generate. */
export interface GenerationRequest {
  record_count: number;
  departments: string[];
  treatments: string[];
  record_types: string[];
  lab_tests: string[];
}

export type GenerationJobStatus = 'queued' | 'running' | 'completed' | 'failed';

/** Response of POST /v2/patients-data/generate (202) and GET /v2/patients-data/generate/jobs/{job_id}. */
export interface GenerationJob {
  job_id: string;
  status: GenerationJobStatus;
  record_count: number;
  records_written: number;
  files_written: number;
  batch_name: string | null;
  folder: string | null;
  criteria_file: string | null;
  started_at: string;
  finished_at: string | null;
  error: string | null;
}

export interface PatientSearchResponse {
  criteria_applied: boolean;
  total_matches: number;
  returned: number;
  default_rows: number;
  refine_required: boolean;
  items: Patient[];
}

export interface PatientSearchCriteria {
  name: string;
  blood_group: string;
  diagnosis: string;
}

export interface Neo4jPatientRowBase {
  patient_id: string | null;
  first_name: string | null;
  last_name: string | null;
  date_of_birth: string | null;
  gender: string | null;
  branch_code: string | null;
  admitted_on: string | null;
  department: string | null;
  treatment: string | null;
  record_type: string | null;
  diagnosis_code: string | null;
  diagnosis_name: string | null;
}

export interface Neo4jPatientRow extends Neo4jPatientRowBase {}

export interface Neo4jPatientSearchResponse {
  max_rows: number;
  returned: number;
  truncated: boolean;
  items: Neo4jPatientRow[];
}

export interface Neo4jPatientCriteria {
  patient_id: string;
  name: string;
  branch_code: string;
  gender: string;
  department: string;
  treatment: string;
  diagnosis: string;
}

export interface Neo4jPatientDetail extends Neo4jPatientRowBase {
  diagnoses: { code: string | null; name: string | null }[];
}

export type PatientQuestionId = 'summary' | 'diagnoses' | 'treatment';

export interface PatientAnswer {
  question_id: PatientQuestionId;
  question: string;
  answer: string;
  rows: Record<string, unknown>[];
  cypher: string;
}

/** One Ollama server the middleware checks (local, a node, or a dedicated server). */
export interface OllamaTargetStatus {
  url: string;
  reachable: boolean;
  models: string[];
  chat_model_present: boolean;
  embedding_model_present: boolean;
  error?: string | null;
}

/** GET /v2/system/ollama/status */
export interface OllamaStatus {
  deployment: string;
  note?: string | null;
  chat_model: string;
  embedding_model: string;
  test_model: string;
  nodes: OllamaTargetStatus[];
  all_ready: boolean;
}

/** One target's progress inside an install job. */
export interface OllamaInstallTarget {
  url: string;
  status: string;
  progress: string[];
  error?: string | null;
  /** Set by the self-test: the text the test model replied with. */
  generated?: string | null;
}

/** POST /v2/system/ollama/install and GET /v2/system/ollama/jobs/{job_id} */
export interface OllamaInstallJob {
  job_id: string;
  kind?: 'install' | 'self_test';
  model: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  targets: OllamaInstallTarget[];
  error?: string | null;
}

export interface PatientAgentAnswer {
  question: string;
  answer: string;
  cypher: string | null;
  rows: Record<string, unknown>[];
  attempts: number;
  trace: string[];
  rejected: boolean;
  input_rejected?: boolean;
  suggestions?: string[];
  gate?: { mode: 'llm' | 'rules'; is_question: boolean | null; reason: string; fallback: boolean } | null;
  supported?: boolean | null;
  draft_answer?: string | null;
  steps?: { step: number; tool: string; args: Record<string, unknown>; summary: string }[];
  answer_id?: string | null;
  prompt_versions?: { plan?: string; cypher?: string; answer?: string; check?: string } | null;
  turn_id?: string | null;
  model?: string | null;
  timings?: PatientTimings | null;
  history_error?: string;
}

/** GET /v2/system/ollama/chat-models: chat-capable models only, and the server default. */
export interface ChatModels {
  default: string;
  models: string[];
}

/** Seconds for the whole run and for each graph node it ran (gate, plan, act, answer, check, ...). */
export interface PatientTimings {
  total_seconds: number | null;
  nodes: Record<string, number>;
}

/** One saved question and reply, as returned by GET /v2/neo4j/patients/{id}/chats. */
/** One model and prompt size from scripts/bench_gate.py. */
export interface GateBenchmarkMiss {
  text: string;
  expected: boolean;
  got: boolean | string;
}

export interface GateBenchmarkRow {
  model: string;
  prompt: string;
  correct: number;
  total: number;
  mean_seconds: number;
  p90_seconds: number;
  parse_failures: number;
  misses: GateBenchmarkMiss[];
}

export interface GateBenchmark {
  generated_at: string;
  cases: { text: string; is_question: boolean }[];
  rows: GateBenchmarkRow[];
}

export interface PatientChatTurn {
  turn_id: string;
  ts: string;
  question: string;
  answer: string;
  answer_id?: string | null;
  supported?: boolean | null;
  input_rejected?: boolean;
  gate?: { mode: 'llm' | 'rules'; is_question: boolean | null; reason: string; fallback: boolean } | null;
  steps?: { step: number; tool: string; args?: Record<string, unknown>; summary: string }[] | null;
  suggestions?: string[] | null;
  model?: string | null;
  timings?: PatientTimings | null;
}

export interface PatientChatPage {
  patient_id: string;
  total_turns: number;
  limit: number;
  offset: number;
  turns: PatientChatTurn[];
}

/** POST /v2/feedback body: the answer the user rated and what produced it. */
export interface AnswerFeedbackRequest {
  answer_id: string;
  patient_id: string;
  question: string;
  answer: string;
  rating: 'up' | 'down';
  comment?: string;
  prompt_versions?: { plan?: string; cypher?: string; answer?: string; check?: string } | null;
  model?: string;
}

/** One entry of GET /v2/system/ollama/servers */
export interface OllamaServer {
  id: string;
  name: string;
  url: string;
  running: boolean;
  models: string[];
  log_path: string;
  script_path: string;
}

export interface OllamaServersResponse {
  servers: OllamaServer[];
}

/** POST /v2/system/ollama/servers/{id}/start (202) */
export interface OllamaServerStart {
  started: boolean;
  running: boolean;
  message: string;
}
