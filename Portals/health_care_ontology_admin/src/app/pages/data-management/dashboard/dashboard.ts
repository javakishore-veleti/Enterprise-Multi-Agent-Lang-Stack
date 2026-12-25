import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { ApiService } from '../../../core/api.service';
import { OllamaInstallJob, OllamaStatus } from '../../../core/models';

const POLL_MS = 2000;

@Component({
  selector: 'app-data-management-dashboard',
  imports: [DatePipe, RouterLink],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Data Management</p>
        <h1>Dashboard</h1>
        <p class="page-header__lead">System checks for the middleware. Open a section to load its status.</p>
      </div>
    </header>

    <details class="acc" (toggle)="onToggle($event)">
      <summary>Ollama model</summary>
      <div class="acc__body">
        <div class="why">
          <strong>Why we need this</strong>
          <ul>
            <li>
              The free-text patient agent and the concept search run on Ollama models. If the chat model is missing, those questions fail at run time. To reach it:
              <ul>
                <li>Open <a routerLink="/patients/multi-million-search">Multi-Million Patients Search</a>.</li>
                <li>Click View on a patient. That opens the patient details page, which has its own patient ID.</li>
                <li>Use "Ask about this patient" on that page. This is where the embedding model runs (the concept search step) and the chat model writes the answer.</li>
              </ul>
            </li>
            <li>The embedding model turns text into vectors for concept search. Without it, grounding and document linking cannot run.</li>
            <li>The deployment setting says where the models should live (this machine, each node, or a dedicated server), so the table shows what is actually there.</li>
            <li>Install pulls the configured model through the middleware (the FastAPI API in <code>health_care_ontology_app</code>, at <code>/v2/system/ollama/install</code>), so no terminal is needed.</li>
            <li>The install test checks that a target can load a model and answer, which catches a broken or partly downloaded model before a real request does. It removes the test model afterwards if it pulled it.</li>
          </ul>
        </div>
        @if (loading()) {
          <p class="muted">Checking Ollama targets…</p>
        }
        @if (error()) {
          <div class="banner banner--warning" role="alert">{{ error() }}</div>
        }

        @if (status(); as s) {
          <dl class="facts">
            <dt>Deployment</dt><dd>{{ s.deployment }}</dd>
            <dt>Configured model</dt><dd>{{ s.chat_model }}</dd>
            <dt>Embedding model</dt><dd>{{ s.embedding_model }}</dd>
          </dl>

          @if (missingOnReachable()) {
            <div class="banner banner--warning install" role="alert">
              <p>
                <strong>{{ s.chat_model }}</strong> is not installed on a reachable Ollama target.
                The free-text patient agent needs it. Click the button to pull it with the middleware.
              </p>
              <button class="btn btn--primary" type="button" (click)="install()" [disabled]="job()?.status === 'running' || job()?.status === 'queued'">
                Install {{ s.chat_model }}
              </button>
            </div>
          }

          @if (job(); as j) {
            @if (j.kind !== 'self_test') {
              <div class="install-status" aria-live="polite">
                <p>Install status: <strong>{{ j.status }}</strong>
                  @for (t of j.targets; track t.url) { @if (t.progress.length) { · {{ t.progress[t.progress.length - 1] }} } }
                </p>
                @if (j.status === 'completed') { <p class="ok">Model installed.</p> }
                @if (j.status === 'failed') { <p class="fail">{{ j.error || 'The install failed.' }}</p> }
              </div>
            }
          }

          <section class="test-box" [class.test-box--running]="testRunning()" [class.test-box--done]="testDone()" [class.test-box--failed]="testFailed()">
            <div class="test-box__head">
              <div>
                <strong>Install test</strong>
                <p class="muted">Pulls a small test model ({{ s.test_model }}) if a target lacks it, asks it one question, and removes it again if the test pulled it.</p>
              </div>
              <button class="btn btn--outline" type="button" (click)="selfTest()" [disabled]="testRunning()">
                Run install test
              </button>
            </div>
            @if (selfTestJob(); as t) {
              <div class="test-box__status" aria-live="polite">
                <p>
                  Install test status: <strong>{{ t.status }}</strong>
                  @for (tg of t.targets; track tg.url) { @if (tg.progress.length) { · {{ tg.progress[tg.progress.length - 1] }} } }
                </p>
                @if (t.status === 'completed') {
                  <p class="ok">The test model answered on every target. It was removed again if the test pulled it.</p>
                }
                @if (t.status === 'failed') { <p class="fail">{{ t.error || 'The install test failed.' }}</p> }
                @for (tg of t.targets; track tg.url) {
                  @if (tg.error) { <p class="fail"><code>{{ tg.url }}</code>: {{ tg.error }}</p> }
                }
              </div>
            }
          </section>

          <table class="targets">
            <thead>
              <tr><th>Target</th><th>Reachable</th><th>Configured model</th><th>Embedding model</th><th>Note</th></tr>
            </thead>
            <tbody>
              @for (t of s.nodes; track t.url) {
                <tr>
                  <td><code>{{ t.url }}</code></td>
                  <td>{{ t.reachable ? 'Yes' : 'No' }}</td>
                  <td>{{ t.reachable ? (t.chat_model_present ? 'Installed' : 'Not installed') : '—' }}</td>
                  <td>{{ t.reachable ? (t.embedding_model_present ? 'Installed' : 'Not installed') : '—' }}</td>
                  <td>{{ t.error ?? '' }}</td>
                </tr>
              } @empty {
                <tr><td colspan="5">No Ollama targets are configured.</td></tr>
              }
            </tbody>
          </table>
          @if (checkedAt(); as at) {
            <p class="muted">Checked {{ at | date: 'medium' }}</p>
          }
        }
        <button class="btn btn--outline" type="button" (click)="refresh()">Refresh</button>
      </div>
    </details>

    <details class="acc">
      <summary>About the codebase agents</summary>
      <div class="acc__body">
        <p class="muted">Two generations of agents live in this codebase. Version 1 is the first multi-agent route and the first patient question agent. Version 2 is the patient question agent that the patient details page uses now.</p>

        <h3 class="agents-title">Version 1 agents</h3>
        <div class="table-wrap">
          <table class="agents">
            <thead>
              <tr><th>Agent</th><th>What it does</th><th>Models and tools</th><th>Embeddings and indexes</th><th>Databases and APIs</th><th>Guardrails</th></tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>Multi-agent planner</strong> (<code>/agent/query</code>)</td>
                <td>Chooses the route: SPARQL, Cypher, or ontology only.</td>
                <td>Ollama chat model (JSON), with a keyword fallback if the model fails.</td>
                <td>None.</td>
                <td>None.</td>
                <td>Input check before the run.</td>
              </tr>
              <tr>
                <td><strong>Ontology retrieval</strong></td>
                <td>Finds the ontology concepts that match the question.</td>
                <td>Hybrid retrieval: vector, keyword and neighbourhood results, merged by reciprocal rank fusion.</td>
                <td>Ollama embedding model (nomic-embed-text). Neo4j vector index <code>ontology_embeddings</code>.</td>
                <td>Neo4j, and the OWL file.</td>
                <td>Embedding calls are recorded against the daily cost budget.</td>
              </tr>
              <tr>
                <td><strong>Query generator</strong></td>
                <td>Writes one SPARQL or Cypher query from the question and the matched concepts.</td>
                <td>Ollama chat model.</td>
                <td>None.</td>
                <td>The OWL file (RDFLib) or Neo4j.</td>
                <td>None.</td>
              </tr>
              <tr>
                <td><strong>Validation</strong></td>
                <td>Checks the query is read-only, uses known names, and is limited. Retries with the reason.</td>
                <td>Rules only, no model.</td>
                <td>None.</td>
                <td>None.</td>
                <td>Query validators (SPARQL and Cypher).</td>
              </tr>
              <tr>
                <td><strong>Human gate</strong></td>
                <td>Pauses before running the query until a person approves it.</td>
                <td>None.</td>
                <td>None.</td>
                <td>In-process checkpoint (LangGraph MemorySaver), lost on restart.</td>
                <td>Approval step.</td>
              </tr>
              <tr>
                <td><strong>Execution</strong></td>
                <td>Runs the approved query.</td>
                <td>None.</td>
                <td>None.</td>
                <td>RDFLib over the OWL file, or Neo4j.</td>
                <td>Read-only.</td>
              </tr>
              <tr>
                <td><strong>Response</strong></td>
                <td>Writes the final answer, with a plain fallback if the model fails. Saves the turn to memory.</td>
                <td>Ollama chat model.</td>
                <td>None.</td>
                <td>Neo4j session memory (AgentSession and AgentTurn).</td>
                <td>Output check on the answer.</td>
              </tr>
              <tr>
                <td><strong>Patient question agent v1</strong> (kept as a reference)</td>
                <td>Five fixed steps for free-text questions about one patient: Ground, Generate, Validate, Execute, Answer.</td>
                <td>Ollama chat model (JSON and text).</td>
                <td>Ollama embedding model for concept search. Neo4j vector index <code>multi_million_ontology_concept_embeddings</code>.</td>
                <td>Neo4j.</td>
                <td>Query validation rules. Patient ID bound to the URL.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <h3 class="agents-title">Version 2 agents</h3>
        <div class="table-wrap">
          <table class="agents">
            <thead>
              <tr><th>Agent</th><th>What it does</th><th>Models and tools</th><th>Embeddings and indexes</th><th>Databases and APIs</th><th>Guardrails</th></tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>Patient question agent v2</strong> (<code>agent-v2-ask</code>)</td>
                <td>Reads the patient record once, then picks one tool per step (up to four steps), writes the answer, and checks it against the records.</td>
                <td>Ollama chat model for the tool choice, the Cypher writer, the answer and the check. Tools: patient facts and diagnosis lookup (Neo4j), concept search, and run Cypher.</td>
                <td>Ollama embedding model for concept search. Neo4j vector index <code>multi_million_ontology_concept_embeddings</code>.</td>
                <td>Neo4j, with the schema read from Neo4j at run time (cached five minutes).</td>
                <td>Read-only queries bound to the patient ID. Schema-checked Cypher. An answer the check cannot support is replaced.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <h3 class="agents-title">Patient question agent v2: architecture</h3>
        <figure class="agent-figure">
          <img src="diagrams/patient-agent-v2.svg" alt="Patient question agent v2: read the record, plan, act with one tool per step, answer, then check. Supported answers are shown; unsupported ones are replaced." />
        </figure>

        <div class="table-wrap">
          <table class="agents">
            <thead>
              <tr><th>Step</th><th>Type</th><th>Input</th><th>What happens</th><th>Output</th><th>Data source</th></tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>0 Input check (rules)</strong></td>
                <td>Deterministic. Rules on the text; no model. Default for the first accordion.</td>
                <td>The question as typed.</td>
                <td>Accepts a question (a question mark, a question word such as what or which, or a request word such as tell, list or summarise). Anything else, such as Great, gets a request for a question, and no step runs.</td>
                <td>Accepted question, or a reply asking for one with up to ten questions from the record.</td>
                <td>None.</td>
              </tr>
              <tr>
                <td><strong>0 Input check (LLM gate, optional)</strong></td>
                <td>Agentic. The chat model answers yes or no (JSON). Used when llm_gate is true, from the second accordion on the patient page.</td>
                <td>The question as typed.</td>
                <td>The model decides whether the text asks for anything about the patient, however it is phrased. Text that asks for nothing, such as a greeting, gets a request for a question, and no step runs.</td>
                <td>Accepted question, or a reply with up to ten questions from the record. Also records the gate verdict and reason.</td>
                <td>None. If the model call fails, the question goes through (fail open).</td>
              </tr>
              <tr>
                <td><strong>1 Read record</strong></td>
                <td>Deterministic. One fixed Cypher query; no model.</td>
                <td>Patient ID from the page URL.</td>
                <td>Reads treatment, department, record type, gender, admission date, branch and diagnoses for this patient.</td>
                <td>One record, kept for the later steps.</td>
                <td>Neo4j nodes Patient, Branch, Diagnosis.</td>
              </tr>
              <tr>
                <td><strong>2 Plan</strong></td>
                <td>Agentic. The LLM chat model chooses the next step (JSON output), within a limit of four steps.</td>
                <td>The question, the schema read from Neo4j, and the results so far.</td>
                <td>The model names one tool and its arguments. An unknown tool, a repeat of an earlier call, or a diagnosis search term that is not in the question ends the loop. At most four steps.</td>
                <td>Tool name and arguments.</td>
                <td>None. The model sees the prompt only, not the database.</td>
              </tr>
              <tr>
                <td><strong>3a Diagnosis lookup</strong></td>
                <td>Deterministic. Fixed Cypher; no model.</td>
                <td>A search term from the plan.</td>
                <td>Matches this patient's diagnoses whose name contains the term, or whose code equals it.</td>
                <td>Matching diagnoses.</td>
                <td>Neo4j, through HAS_DIAGNOSIS.</td>
              </tr>
              <tr>
                <td><strong>3b Concept search</strong></td>
                <td>Embedding model, then deterministic vector search. No chat model.</td>
                <td>The question text.</td>
                <td>The question becomes a vector of 768 numbers (nomic-embed-text). Neo4j returns the five concepts whose vectors are closest by cosine score.</td>
                <td>Five concept names with scores.</td>
                <td>Neo4j vector index multi_million_ontology_concept_embeddings.</td>
              </tr>
              <tr>
                <td><strong>3c Run Cypher</strong></td>
                <td>LLM writes the query; code checks it; Neo4j runs it.</td>
                <td>The question, the schema, and an optional hint from the plan.</td>
                <td>The model writes one read-only query. Code rejects write keywords, a missing patient filter, and unknown names. Up to two tries. The query runs with the patient ID.</td>
                <td>Up to 50 rows.</td>
                <td>Neo4j.</td>
              </tr>
              <tr>
                <td><strong>4 Answer</strong></td>
                <td>LLM (chat model).</td>
                <td>The question and the observations.</td>
                <td>Drafts a 1 to 3 sentence answer using only the observations.</td>
                <td>Draft answer.</td>
                <td>None.</td>
              </tr>
              <tr>
                <td><strong>5 Check</strong></td>
                <td>LLM (chat model, JSON output).</td>
                <td>The draft and the observations.</td>
                <td>Says whether every fact in the draft appears in the observations, with a reason. If not, the answer is replaced.</td>
                <td>Final answer, or the "could not confirm" message.</td>
                <td>None.</td>
              </tr>
            </tbody>
          </table>
        </div>

        <h3 class="agents-title">What a concept is, and how the concept index is built</h3>
        <ul class="agents-notes">
          <li>A concept is one class in the multi-million ontology file (healthcare_ontology_multi_million.owl). The page says the file defines 75 concepts.</li>
          <li>The Embeddings Sync page, section Multi-million concept index, runs the sync. It embeds each class's text with nomic-embed-text and stores it as a MultiMillionOntologyConcept node with an embedding property.</li>
          <li>The sync also creates the vector index multi_million_ontology_concept_embeddings (768 dimensions, cosine). Concept search reads from that index.</li>
          <li>Concept search always runs the same steps. Run Cypher is different: the model writes its query each time.</li>
          <li>No MCP server is used in any of these steps. The vector search runs inside Neo4j.</li>
        </ul>

        <h3 class="agents-title">LangGraph</h3>
        <p class="muted">LangGraph is the library that runs each agent as a graph: named steps (nodes) connected by edges, with a shared state that every step reads and updates. It is used in three graphs in this codebase.</p>
        <ul class="agents-notes">
          <li><strong>Multi-agent route</strong> (<code>agents/graph.py</code>, version 1): planner, ontology, query, validation, human gate, execution, response. Validation can send the query back to the query step for another try. The human gate pauses the graph until a person approves or rejects the query, then the run resumes. Failed or rejected runs end at their own finish nodes.</li>
          <li><strong>Patient question agent v1</strong> (<code>services/patient_agent.py</code>): ground, generate, validate, execute, answer. Validation can send the query back to generate, up to three attempts.</li>
          <li><strong>Patient question agent v2</strong> (<code>services/patient_agent_v2.py</code>): input check (rules, or the LLM gate when requested), plan, act, answer, check. Plan and act repeat, up to four steps, then the answer is drafted and checked.</li>
          <li><strong>Why LangGraph:</strong> each step returns only what it changes, the routing is explicit, the retry and loop paths are visible in the code, and the human pause is built in.</li>
          <li><strong>Where its state lives:</strong> the human gate's checkpoint is in memory (MemorySaver), so paused runs are lost on restart. The patient agents keep their state only during one request.</li>
        </ul>

        <h3 class="agents-title">Not agents</h3>
        <ul class="agents-notes">
          <li>Fixed patient questions (summary, diagnoses, treatment) are query templates on Neo4j. No model is used.</li>
          <li>Populate and patient-data generation are batch jobs that write to Neo4j. No model is used.</li>
          <li>The Ollama install and install test manage models. They do not answer questions.</li>
        </ul>

        <h3 class="agents-title">Not used by the code</h3>
        <ul class="agents-notes">
          <li>MCP servers: none.</li>
          <li>Hosted model APIs (OpenAI, Anthropic): none. The only outside service is optional LangSmith tracing.</li>
          <li>Qdrant: the container runs, but no code calls it. Vectors are stored in Neo4j.</li>
        </ul>
      </div>
    </details>
  `,
  styles: [`
    .acc { background: #ffffff; border: 1px solid #d6e3e1; border-radius: 12px; padding: 14px 18px; margin-top: 16px; }
    .acc summary { cursor: pointer; font-weight: 600; color: #0f3b38; }
    .acc__body { margin-top: 12px; display: grid; gap: 12px; }
    .why { background: #f4f8f7; border-radius: 10px; padding: 10px 14px; font-size: 14px; color: #1f3b38; }
    .why ul { margin: 6px 0 0; padding-left: 20px; display: grid; gap: 4px; }
    .why ul ul { margin-top: 4px; }
    .agents-title { font-size: 15px; margin: 12px 0 4px; color: #0f3b38; }
    .table-wrap { overflow-x: auto; }
    .agents { width: 100%; border-collapse: collapse; font-size: 13px; min-width: 900px; }
    .agents th, .agents td { text-align: left; vertical-align: top; padding: 6px 8px; border-bottom: 1px solid #e2ebea; }
    .agents th { background: #f4f8f7; color: #0f3b38; }
    .agent-figure { margin: 4px 0 12px; background: #ffffff; border: 1px solid #d6e3e1; border-radius: 10px; padding: 12px; overflow-x: auto; }
    .agent-figure img { display: block; width: 100%; max-width: 1100px; height: auto; }
    .agents-notes { margin: 0; padding-left: 20px; display: grid; gap: 4px; font-size: 14px; }
    .facts { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; }
    .facts dt { color: #4b6360; }
    .facts dd { margin: 0; }
    .install { display: flex; gap: 12px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
    .install p { margin: 0; }
    .test-box { border: 2px solid #d6e3e1; border-radius: 10px; padding: 12px 14px; display: grid; gap: 10px; }
    .test-box--running { border-color: #dc2626; }
    .test-box--done { border-color: #16a34a; }
    .test-box--failed { border-color: #d97706; }
    .test-box__head { display: flex; gap: 12px; align-items: center; justify-content: space-between; flex-wrap: wrap; }
    .test-box__head p { margin: 2px 0 0; }
    .test-box__status p { margin: 0; }
    .targets { width: 100%; border-collapse: collapse; font-size: 14px; }
    .targets th, .targets td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #e2ebea; }
    .muted { color: #4b6360; margin: 0; }
    .ok { color: #166534; margin: 4px 0 0; }
    .fail { color: #92400e; margin: 4px 0 0; }
  `],
})
export class DataManagementDashboard {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly status = signal<OllamaStatus | null>(null);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  readonly checkedAt = signal<Date | null>(null);
  readonly job = signal<OllamaInstallJob | null>(null);
  readonly selfTestJob = signal<OllamaInstallJob | null>(null);
  readonly testRunning = computed(() => {
    const st = this.selfTestJob()?.status;
    return st === 'running' || st === 'queued';
  });
  readonly testDone = computed(() => this.selfTestJob()?.status === 'completed');
  readonly testFailed = computed(() => this.selfTestJob()?.status === 'failed');

  /** True when a reachable target lacks the configured model. */
  readonly missingOnReachable = computed(() =>
    (this.status()?.nodes ?? []).some((t) => t.reachable && !t.chat_model_present),
  );

  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private loaded = false;

  constructor() {
    this.destroyRef.onDestroy(() => this.stopPolling());
  }

  onToggle(event: Event): void {
    const open = (event.target as HTMLDetailsElement).open;
    if (open && !this.loaded) {
      this.refresh();
    }
  }

  refresh(): void {
    this.loaded = true;
    this.loading.set(true);
    this.error.set(null);
    this.api
      .ollamaStatus()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (s) => {
          this.status.set(s);
          this.checkedAt.set(new Date());
          this.loading.set(false);
        },
        error: (e) => {
          this.error.set(ApiService.errorMessage(e, this.api.baseUrl));
          this.loading.set(false);
        },
      });
  }

  install(): void {
    this.error.set(null);
    this.api
      .startOllamaInstall()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (j) => {
          this.job.set(j);
          this.startPolling(j.job_id);
        },
        error: (e) => this.error.set(ApiService.errorMessage(e, this.api.baseUrl)),
      });
  }

  selfTest(): void {
    this.error.set(null);
    this.api
      .startOllamaSelfTest()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (j) => {
          this.selfTestJob.set(j);
          this.startPolling(j.job_id);
        },
        error: (e) => this.error.set(ApiService.errorMessage(e, this.api.baseUrl)),
      });
  }

  private startPolling(jobId: string): void {
    this.stopPolling();
    this.pollTimer = setInterval(() => this.pollOnce(jobId), POLL_MS);
  }

  private pollOnce(jobId: string): void {
    this.api
      .ollamaInstallJob(jobId)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (j) => {
          if (j.kind === 'self_test') {
            this.selfTestJob.set(j);
          } else {
            this.job.set(j);
          }
          if (j.status === 'completed' || j.status === 'failed') {
            this.stopPolling();
            this.refresh();
          }
        },
        error: (e) => {
          this.stopPolling();
          this.error.set(ApiService.errorMessage(e, this.api.baseUrl));
        },
      });
  }

  private stopPolling(): void {
    if (this.pollTimer !== null) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }
}
