import { HttpClient, HttpErrorResponse, HttpHeaders, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_BASE_URL, API_KEY } from './api.tokens';
import {
  EmbeddingHealth,
  HealthResponse,
  OntologyStats,
  SyncLogResponse,
  Neo4jLoadResponse,
  OntologyModel,
  Patient,
  PatientDiagnoses,
  Neo4jPatientCriteria,
  Neo4jPatientDetail,
  PatientAgentAnswer,
  PatientChatPage,
  PatientNeo4jSchema,
  PatientAnswer,
  PatientQuestionId,
  Neo4jPatientSearchResponse,
  PatientSearchCriteria,
  PatientSearchResponse,
  PatientTreatments,
  SyncRunResponse,
  BatchStatusFilter,
  EmbeddingStatusV2,
  EmbeddingSyncV2Response,
  Neo4jSchemaKey,
  Neo4jSchemaStatus,
  PatientBatchesResponse,
  PatientsDataSettings,
  PopulateJob,
  GenerationCriteriaOptions,
  GenerationJob,
  GenerationRequest,
  OllamaInstallJob,
  OllamaServerStart,
  OllamaServersResponse,
  OllamaStatus,
  AnswerFeedbackRequest,
  ChatModels,
  GateBenchmark,
} from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  readonly baseUrl = inject(API_BASE_URL).replace(/\/$/, '');
  private readonly apiKey = inject(API_KEY);

  health(): Observable<HealthResponse> {
    return this.http.get<HealthResponse>(this.url('/health'), this.options());
  }

  stats(): Observable<OntologyStats> {
    return this.http.get<OntologyStats>(this.url('/stats'), this.options());
  }

  embeddingHealth(): Observable<EmbeddingHealth> {
    return this.http.get<EmbeddingHealth>(this.url('/embedding/health'), this.options());
  }

  syncLog(limit = 100): Observable<SyncLogResponse> {
    const params = new HttpParams().set('limit', limit);
    return this.http.get<SyncLogResponse>(this.url('/embedding/sync/log'), this.options(params));
  }

  runSync(force: boolean): Observable<SyncRunResponse> {
    const params = new HttpParams().set('force', force);
    return this.http.post<SyncRunResponse>(this.url('/embedding/sync'), null, this.options(params));
  }

  patients(): Observable<Patient[]> {
    return this.http.get<Patient[]>(this.url('/patients'), this.options());
  }

  patientDiagnoses(name: string): Observable<PatientDiagnoses> {
    return this.http.get<PatientDiagnoses>(this.url(`/patients/${encodeURIComponent(name)}/diagnoses`), this.options());
  }

  patientTreatments(name: string): Observable<PatientTreatments> {
    return this.http.get<PatientTreatments>(this.url(`/patients/${encodeURIComponent(name)}/treatments`), this.options());
  }

  ontologyModel(): Observable<OntologyModel> {
    return this.http.get<OntologyModel>(this.url('/ontology/model'), this.options());
  }

  loadNeo4jGraph(): Observable<Neo4jLoadResponse> {
    return this.http.post<Neo4jLoadResponse>(this.url('/neo4j/load'), null, this.options());
  }

  // ----- v2 endpoints -----------------------------------------------------

  v2NeoSchemaStatus(key: Neo4jSchemaKey): Observable<Neo4jSchemaStatus> {
    return this.http.get<Neo4jSchemaStatus>(this.url(`/v2/neo4j/schemas/${key}/status`), this.options());
  }

  v2NeoSchemaUpsert(key: Neo4jSchemaKey): Observable<Neo4jSchemaStatus> {
    return this.http.post<Neo4jSchemaStatus>(this.url(`/v2/neo4j/schemas/${key}/upsert`), null, this.options());
  }

  v2PatientsSettings(): Observable<PatientsDataSettings> {
    return this.http.get<PatientsDataSettings>(this.url('/v2/patients-data/settings'), this.options());
  }

  v2SavePatientsSettings(location: string): Observable<PatientsDataSettings> {
    return this.http.put<PatientsDataSettings>(this.url('/v2/patients-data/settings'), { location }, this.options());
  }

  v2Batches(status: BatchStatusFilter, dateFrom?: string, dateTo?: string): Observable<PatientBatchesResponse> {
    let params = new HttpParams().set('status', status);
    if (dateFrom) {
      params = params.set('date_from', dateFrom);
    }
    if (dateTo) {
      params = params.set('date_to', dateTo);
    }
    return this.http.get<PatientBatchesResponse>(this.url('/v2/patients-data/batches'), this.options(params));
  }

  v2Populate(folders: string[]): Observable<PopulateJob> {
    return this.http.post<PopulateJob>(this.url('/v2/patients-data/populate'), { folders }, this.options());
  }

  v2PopulateJob(id: string): Observable<PopulateJob> {
    return this.http.get<PopulateJob>(this.url(`/v2/patients-data/populate/jobs/${encodeURIComponent(id)}`), this.options());
  }

  v2EmbeddingStatus(): Observable<EmbeddingStatusV2> {
    return this.http.get<EmbeddingStatusV2>(this.url('/v2/embedding/status'), this.options());
  }

  /** Labels, relationship types and node counts read from the live Neo4j database. */
  neo4jSchema(): Observable<PatientNeo4jSchema> {
    return this.http.get<PatientNeo4jSchema>(this.url('/v2/neo4j/schema'), this.options());
  }

  v2EmbeddingSync(force: boolean): Observable<EmbeddingSyncV2Response> {
    const params = new HttpParams().set('force', force);
    return this.http.post<EmbeddingSyncV2Response>(this.url('/v2/embedding/sync'), null, this.options(params));
  }

  v2GenerationCriteriaOptions(): Observable<GenerationCriteriaOptions> {
    return this.http.get<GenerationCriteriaOptions>(this.url('/v2/generation/criteria-options'), this.options());
  }

  v2GeneratePatients(body: GenerationRequest): Observable<GenerationJob> {
    return this.http.post<GenerationJob>(this.url('/v2/patients-data/generate'), body, this.options());
  }

  v2GenerateJob(id: string): Observable<GenerationJob> {
    return this.http.get<GenerationJob>(this.url(`/v2/patients-data/generate/jobs/${encodeURIComponent(id)}`), this.options());
  }

  /** Searches patients. Without criteria the API returns the first 100 rows. */
  searchPatients(criteria: Partial<PatientSearchCriteria>): Observable<PatientSearchResponse> {
    let params = new HttpParams();
    for (const key of ['name', 'blood_group', 'diagnosis'] as const) {
      const value = criteria[key]?.trim();
      if (value) params = params.set(key, value);
    }
    return this.http.get<PatientSearchResponse>(this.url('/v2/patients/search'), this.options(params));
  }

  /** Searches multi-million Patient nodes in Neo4j. Server caps the result at 1000 rows. */
  searchNeo4jPatients(criteria: Partial<Neo4jPatientCriteria>): Observable<Neo4jPatientSearchResponse> {
    let params = new HttpParams();
    for (const key of ['patient_id', 'name', 'branch_code', 'gender', 'department', 'treatment', 'diagnosis'] as const) {
      const value = criteria[key]?.trim();
      if (value) params = params.set(key, value);
    }
    return this.http.get<Neo4jPatientSearchResponse>(this.url('/v2/neo4j/patients/search'), this.options(params));
  }

  /** One patient from Neo4j with all stored fields and diagnoses. */
  getNeo4jPatient(patientId: string): Observable<Neo4jPatientDetail> {
    return this.http.get<Neo4jPatientDetail>(
      this.url(`/v2/neo4j/patients/${encodeURIComponent(patientId)}`),
      this.options(),
    );
  }

  /** Answers one fixed question about this patient from Neo4j. */
  askNeo4jPatient(patientId: string, questionId: PatientQuestionId): Observable<PatientAnswer> {
    return this.http.post<PatientAnswer>(
      this.url(`/v2/neo4j/patients/${encodeURIComponent(patientId)}/ask`),
      { question_id: questionId },
      this.options(),
    );
  }

  /** Free-text question answered by the v2 agent: the model picks tools, the schema comes from Neo4j, and the answer is checked. */
  /** Saves a thumbs up or down (and an optional comment) for one agent answer. */
  submitAnswerFeedback(body: AnswerFeedbackRequest): Observable<{ id: string }> {
    return this.http.post<{ id: string }>(this.url('/v2/feedback'), body, this.options());
  }

  /** Chat-capable Ollama models and the server default. */
  gateBenchmark(): Observable<GateBenchmark> {
    return this.http.get<GateBenchmark>(this.url('/v2/system/ollama/gate-benchmark'), this.options());
  }

  chatModels(): Observable<ChatModels> {
    return this.http.get<ChatModels>(this.url('/v2/system/ollama/chat-models'), this.options());
  }

  askPatientAgentV2(patientId: string, question: string, llmGate = false, model?: string): Observable<PatientAgentAnswer> {
    return this.http.post<PatientAgentAnswer>(
      this.url(`/v2/neo4j/patients/${encodeURIComponent(patientId)}/agent-v2-ask`),
      { question, llm_gate: llmGate, ...(model ? { model } : {}) },
      this.options(),
    );
  }

  /** Saved questions and replies for one patient, newest first. */
  patientChats(patientId: string, limit = 10, offset = 0): Observable<PatientChatPage> {
    const params = new HttpParams().set('limit', limit).set('offset', offset);
    return this.http.get<PatientChatPage>(
      this.url(`/v2/neo4j/patients/${encodeURIComponent(patientId)}/chats`),
      this.options(params),
    );
  }

  /** Ollama model status on every configured target (local, nodes or a dedicated server). */
  ollamaStatus(): Observable<OllamaStatus> {
    return this.http.get<OllamaStatus>(this.url('/v2/system/ollama/status'), this.options());
  }

  /** Ollama servers the middleware knows about, each with its running state and models. */
  ollamaServers(): Observable<OllamaServersResponse> {
    return this.http.get<OllamaServersResponse>(this.url('/v2/system/ollama/servers'), this.options());
  }

  /** Asks the middleware to start one server with its start script. Returns at once; poll ollamaServers(). */
  startOllamaServer(id: string): Observable<OllamaServerStart> {
    return this.http.post<OllamaServerStart>(
      this.url(`/v2/system/ollama/servers/${encodeURIComponent(id)}/start`),
      null,
      this.options(),
    );
  }

  /** Starts pulling the configured model in the middleware; returns a job to poll. */
  startOllamaInstall(): Observable<OllamaInstallJob> {
    return this.http.post<OllamaInstallJob>(this.url('/v2/system/ollama/install'), null, this.options());
  }

  /** Install check: pulls the small test model where missing, asks it a question, removes it if the test pulled it. */
  startOllamaSelfTest(): Observable<OllamaInstallJob> {
    return this.http.post<OllamaInstallJob>(this.url('/v2/system/ollama/self-test'), null, this.options());
  }

  ollamaInstallJob(jobId: string): Observable<OllamaInstallJob> {
    return this.http.get<OllamaInstallJob>(
      this.url(`/v2/system/ollama/jobs/${encodeURIComponent(jobId)}`),
      this.options(),
    );
  }

  /** Turns an HTTP failure into a message a non-developer can act on. */
  static errorMessage(error: unknown, baseUrl = 'the API'): string {
    if (error instanceof HttpErrorResponse) {
      if (error.status === 0) {
        return `Cannot reach ${baseUrl}. Start the API from health_care_ontology_app/ with: uvicorn api:app --reload --port 8000`;
      }
      if (error.status === 401) {
        return 'The API rejected the request: the API key is missing or invalid.';
      }
      const detail = error.error?.detail;
      if (typeof detail === 'string' && detail.length > 0) {
        return detail;
      }
      return `The API responded with an unexpected error (HTTP ${error.status}).`;
    }
    return 'Something unexpected went wrong. Please try again.';
  }

  private url(path: string): string {
    return `${this.baseUrl}${path}`;
  }

  private options(params?: HttpParams) {
    const headers = this.apiKey ? new HttpHeaders({ 'X-API-Key': this.apiKey }) : undefined;
    return { headers, params };
  }
}
