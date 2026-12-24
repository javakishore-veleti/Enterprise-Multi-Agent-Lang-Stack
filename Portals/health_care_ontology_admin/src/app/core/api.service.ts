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
  PatientTreatments,
  SyncRunResponse,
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
