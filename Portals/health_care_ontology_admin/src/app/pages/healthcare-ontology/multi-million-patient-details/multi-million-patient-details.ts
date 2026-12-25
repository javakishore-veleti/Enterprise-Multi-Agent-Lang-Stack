import { Component, OnInit, inject, input, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../../core/api.service';
import {
  Neo4jPatientDetail,
  PatientAgentAnswer,
  PatientAnswer,
  PatientQuestionId,
} from '../../../core/models';

@Component({
  selector: 'app-multi-million-patient-details',
  imports: [RouterLink],
  template: `
    <header class="page-header">
      <div>
        <p class="eyebrow">Patients</p>
        <h1>Patient {{ patientId() }}</h1>
        <p class="page-header__lead">Stored fields and diagnoses for this patient in the Neo4j graph.</p>
      </div>
      <a class="btn btn--outline" routerLink="/patients/multi-million-search">Back to search</a>
    </header>

    @if (loading()) {
      <p class="card-subtitle">Loading patient…</p>
    } @else if (error(); as message) {
      <div class="banner banner--info" role="status">
        <span class="banner__icon" aria-hidden="true">i</span>
        <div><strong>Patient not available</strong><span>{{ message }}</span></div>
      </div>
    } @else if (detail(); as d) {
      <section class="card card--teal" aria-labelledby="fields-title">
        <h2 id="fields-title" class="card-title">Details</h2>
        <dl class="facts">
          @for (f of fields; track f.key) {
            <div><dt>{{ f.label }}</dt><dd>{{ d[f.key] || '—' }}</dd></div>
          }
        </dl>
      </section>

      <details class="card card--indigo ask">
        <summary class="card-title">Ask about this patient</summary>
        <p class="card-subtitle">Pick a question. The answer is built from this patient's records in Neo4j, and the query used is shown with it.</p>
        <div class="ask__buttons">
          @for (q of questions; track q.id) {
            <button class="btn btn--outline" type="button" [disabled]="asking()" (click)="ask(q.id)">{{ q.label }}</button>
          }
        </div>
        @if (asking()) {
          <p class="card-subtitle">Reading the graph…</p>
        } @else if (askError(); as message) {
          <div class="banner banner--info" role="status"><span class="banner__icon" aria-hidden="true">i</span><div><strong>Could not answer</strong><span>{{ message }}</span></div></div>
        } @else if (answer(); as a) {
          <div class="answer" aria-live="polite">
            <p class="answer__question">{{ a.question }}</p>
            <p class="answer__text">{{ a.answer }}</p>
            @if (a.rows.length) {
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr>@for (k of columnsOf(a.rows); track k) { <th scope="col">{{ k }}</th> }</tr></thead>
                  <tbody>
                    @for (row of a.rows; track $index) {
                      <tr>@for (k of columnsOf(a.rows); track k) { <td>{{ row[k] ?? '—' }}</td> }</tr>
                    }
                  </tbody>
                </table>
              </div>
            }
            <details class="answer__query">
              <summary>Show the query</summary>
              <code>{{ a.cypher }}</code>
            </details>
          </div>
        }

        <form class="agent" (submit)="askFree($event)">
          <label class="agent__label" for="agent-q">Or ask your own question</label>
          <div class="agent__row">
            <input id="agent-q" type="text" maxlength="500" placeholder="e.g. Which department was this patient admitted to?"
                   [value]="freeQuestion()" (input)="freeQuestion.set($any($event.target).value)" />
            <button class="btn btn--primary" type="submit" [disabled]="asking() || !freeQuestion().trim()">Ask the agent</button>
          </div>
          <div class="agent__examples" aria-label="Example questions">
            <span class="agent__examples-label">Try:</span>
            @for (ex of examples; track ex) {
              <button class="chip" type="button" [disabled]="asking()" (click)="useExample(ex)">{{ ex }}</button>
            }
          </div>
        </form>

        @if (agentAnswer(); as g) {
          <div class="answer answer--agent" aria-live="polite">
            <p class="answer__question">{{ g.question }}</p>
            <p class="answer__text">{{ g.answer }}</p>
            <p class="answer__meta">
              @if (g.rejected) { The agent could not write a safe query. } @else { Agent steps: {{ g.attempts }} }
              @if (g.supported === true) { · Checked against the records }
              @if (g.supported === false) { · The check could not confirm this answer }
            </p>
            @if (g.steps?.length) {
              <ol class="steps">@for (st of g.steps ?? []; track st.step) { <li>Step {{ st.step }}: {{ st.tool }} ({{ st.summary }})</li> }</ol>
            }
            @if (g.rows.length) {
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr>@for (k of columnsOf(g.rows); track k) { <th scope="col">{{ k }}</th> }</tr></thead>
                  <tbody>
                    @for (row of g.rows; track $index) {
                      <tr>@for (k of columnsOf(g.rows); track k) { <td>{{ row[k] ?? '—' }}</td> }</tr>
                    }
                  </tbody>
                </table>
              </div>
            }
            @if (g.cypher) {
              <details class="answer__query">
                <summary>Show the query and steps</summary>
                <code>{{ g.cypher }}</code>
                <ol class="steps">@for (t of g.trace; track $index) { <li>{{ t }}</li> }</ol>
              </details>
            }
          </div>
        }
      </details>

      <details class="card card--blue how">
        <summary class="card-title">How the agent works</summary>
        <p class="card-subtitle">Free-text questions use the v2 agent. The model picks one tool per step, the schema is read from Neo4j, and the answer is checked against the records before it is shown. The five steps below show how each step works. Only steps 2 and 5 use the LLM.</p>
        <ol class="flow" aria-label="Agent steps">
          <li class="flow__step flow__step--neo4j">
            <strong>1 Ground</strong>
            <span class="flow__obj"><b>Objective:</b> give the model the real facts it cannot know. For the app, that means this patient's stored values and the ontology names that match the question. For the patient data, it means the answer is grounded in what is stored, not guessed. Why: the model cannot know that "high blood pressure" is stored as "Hypertension" unless we tell it.</span>
            <span class="flow__io"><b>Input:</b> the patient ID from the page and the user's question.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> reads the patient's stored values from Neo4j. Embeds the question with the embedding model, then ranks the concept vectors in the index by similarity. That index is created on the Data Management &gt; Patient Schemas page, and the v2 embedding sync fills it with the concepts from the OWL file.</span>
            <span class="flow__io"><b>Output:</b> the patient's stored values and the five closest concept names with scores. Step 2 reads this output.</span>
            <span class="flow__note"><b>Note:</b> the concept index schema is created on Data Management &gt; Patient Schemas. If the sync has not run, the concept list is empty and the query is written from the patient values alone. If the embedding model fails, the agent continues and records it in the trace.</span>
            <em>Neo4j + embedding model, no chat LLM</em>
          </li>
          <li class="flow__step flow__step--llm">
            <strong>2 Generate</strong>
            <span class="flow__obj"><b>Objective:</b> turn the question into one read-only Cypher query for this patient's records. Cypher is Neo4j's query language, similar in role to SQL, and it is written as text that the database can run. For the app, the model acts as a translator. For the patient data, the facts still come from Neo4j. Why: a question in plain words cannot be run against the graph until it becomes a query.</span>
            <span class="flow__io"><b>Input:</b> the user's question (the same one step 1 embedded) and the Ground output. On a retry only, also the rule that step 3 rejected the previous query for.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> the prompt combines the schema, the rules, the Ground output, and the question. The LLM writes one read-only Cypher query that uses the $patient_id parameter. The LLM does not write the answer here.</span>
            <span class="flow__io"><b>Output:</b> one Cypher query text. It is a MATCH query that filters on $patient_id and returns at most 50 rows. It goes to step 3 Validate.</span>
            <span class="flow__note"><b>Purpose:</b> turn the question into one database query. The model translates the question into a query. Neo4j supplies the facts, so the model never invents them.</span>
            <span class="flow__note"><b>Schema location:</b> there is no schema object in Neo4j or in a data file. The schema is a text constant named SCHEMA in the middleware code (services/patient_agent.py), typed by hand and matched to the loader (services/patient_loader.py). It is not read from the OWL file or pySHACL. The planned fix is to ask Neo4j for its labels, properties and relationships each time the agent runs, instead of keeping a copy in the code.</span>
            <em>LLM</em>
          </li>
          <li class="flow__step flow__step--rules">
            <strong>3 Validate</strong>
            <span class="flow__obj"><b>Objective:</b> stop unsafe or malformed queries before they reach the database. For the app, this keeps the agent read-only and scoped to one patient. For the patient data, a query that reads another patient or writes anything is blocked. Why: an invalid query would either change data or return the wrong patient's records.</span>
            <span class="flow__io"><b>Input:</b> the Cypher query from step 2.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> rules check the query. They reject any write or procedure keyword, any query that does not start with MATCH, OPTIONAL MATCH or WITH, any query that does not filter on $patient_id, any label or relationship that is not in the schema, and any property the label does not have. A rejected query goes back to step 2 with the reason, up to three attempts. A LIMIT of 50 is added when missing.</span>
            <span class="flow__io"><b>Output:</b> the query, approved, or a rejection reason that goes back to step 2.</span>
            <span class="flow__note"><b>Note:</b> rejects any write or procedure keyword, a missing patient filter, a label or relationship outside the schema, and a property the label does not have. It checks structure and names only, not meaning. A query can pass and still answer the wrong question.</span>
            <em>Rules, no model</em>
          </li>
          <li class="flow__step flow__step--neo4j">
            <strong>4 Execute</strong>
            <span class="flow__obj"><b>Objective:</b> read this patient's records from Neo4j and return them. For the app, this is the only step that touches the database. For the patient data, the stored records are the single source of truth. Why: the answer must come from the records, not from the model's memory.</span>
            <span class="flow__io"><b>Input:</b> the approved Cypher query.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> Neo4j runs the query with the patient ID as its only parameter. The result is capped at 50 rows.</span>
            <span class="flow__io"><b>Output:</b> the returned rows.</span>
            <span class="flow__note"><b>Note:</b> the patient ID is set from the page URL, never by the model. Only reads run. The result is capped at 50 rows.</span>
            <em>Neo4j</em>
          </li>
          <li class="flow__step flow__step--llm">
            <strong>5 Answer</strong>
            <span class="flow__obj"><b>Objective:</b> turn the returned rows into a short plain-language answer. For the app, this is what the user reads first. For the patient data, the rows stay on the page so the answer can be checked. Why: raw rows are hard to read, and a sentence is easier to act on.</span>
            <span class="flow__io"><b>Input:</b> the user's question and up to 20 of the returned rows.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> the prompt asks the LLM for a 1 to 3 sentence answer that uses only those rows. A null value is reported as not recorded.</span>
            <span class="flow__io"><b>Output:</b> the answer text. The page also shows the rows, the query and the steps.</span>
            <span class="flow__note"><b>Note:</b> the answer uses at most 20 rows. The model is told to say when a value is not recorded. Answer wording can be wrong even when the rows are right.</span>
            <em>LLM</em>
          </li>
        </ol>
        <p class="how__owl"><strong>Where the OWL is used:</strong> the OWL file (healthcare_ontology_multi_million.owl) defines the 75 ontology concepts. The embedding sync turns them into the concept vectors that step 1 searches. The agent never reads the OWL file directly while answering. The OWL also supplies the generation criteria options on the Generate Patients Data page.</p>
      </details>

      <section class="card card--blue diagnoses" aria-labelledby="dx-title">
        <h2 id="dx-title" class="card-title">Diagnoses</h2>
        @if (!d.diagnoses.length) {
          <p class="card-subtitle">No diagnoses recorded.</p>
        } @else {
          <ul class="plain">
            @for (dx of d.diagnoses; track $index) {
              <li><strong>{{ dx.name || '—' }}</strong> {{ dx.code ? '(' + dx.code + ')' : '' }}</li>
            }
          </ul>
        }
      </section>
    }
  `,
  styles: `
    .facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; margin: 8px 0 0; }
    .facts div { display: grid; gap: 2px; }
    .facts dt { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.08em; color: #0f766e; font-weight: 700; }
    .facts dd { margin: 0; color: #1e1b4b; }
    .diagnoses { margin-top: 16px; }
    .plain { margin: 0; padding-left: 18px; }
    .how { margin-top: 16px; }
    .how summary { cursor: pointer; }
    .flow { list-style: none; padding: 0; margin: 12px 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px; counter-reset: none; }
    .flow__step { display: grid; gap: 4px; padding: 10px 12px; border-radius: 10px; border: 2px solid; font-size: 0.85rem; background: #fff; }
    .flow__step strong { color: #1e1b4b; }
    .flow__step span { color: #334155; }
    .flow__io { display: block; margin-top: 4px; }
    .flow__obj { display: block; margin-top: 4px; font-size: 0.82rem; color: #1e1b4b; background: rgba(255, 255, 255, 0.6); border-radius: 6px; padding: 4px 6px; }
    .flow__io b { color: #1e1b4b; }
    .flow__note { display: block; margin-top: 4px; font-size: 0.8rem; color: #475569; font-style: italic; }
    .flow__note b { font-style: normal; color: #334155; }
    .flow__step em { font-style: normal; font-size: 0.75rem; font-weight: 700; padding: 2px 8px; border-radius: 999px; justify-self: start; }
    .flow__step--llm { border-color: #7c3aed; } .flow__step--llm em { background: #ede9fe; color: #5b21b6; }
    .flow__step--neo4j { border-color: #0f766e; } .flow__step--neo4j em { background: #ccfbf1; color: #134e4a; }
    .flow__step--owl { border-color: #b45309; } .flow__step--owl em { background: #fef3c7; color: #92400e; }
    .flow__step--rules { border-color: #475569; } .flow__step--rules em { background: #e2e8f0; color: #334155; }
    .how__owl { font-size: 0.88rem; color: #1e1b4b; margin: 8px 0 0; }
    .ask { margin-top: 16px; }
    .ask summary { cursor: pointer; }
    .ask__buttons { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
    .answer { border-left: 3px solid #0f766e; padding: 8px 12px; background: #f0fdfa; border-radius: 8px; }
    .answer__question { margin: 0 0 4px; font-weight: 700; color: #134e4a; }
    .answer__text { margin: 0 0 8px; color: #1e1b4b; }
    .answer__query summary { cursor: pointer; font-size: 0.85rem; color: #0f766e; }
    .agent { margin-top: 14px; display: grid; gap: 6px; }
    .agent__label { font-weight: 700; color: #312e81; font-size: 0.9rem; }
    .agent__row { display: flex; gap: 8px; }
    .agent__examples { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 4px; }
    .agent__examples-label { font-size: 0.8rem; color: #475569; font-weight: 700; }
    .chip { font: inherit; font-size: 0.8rem; padding: 4px 10px; border-radius: 999px; border: 1px solid #5eead4; background: #f0fdfa; color: #134e4a; cursor: pointer; }
    .chip:hover:not(:disabled) { background: #ccfbf1; }
    .chip:disabled { opacity: 0.5; cursor: default; }
    .agent__row input { flex: 1; font: inherit; padding: 8px 12px; border-radius: 8px; border: 1px solid #cbd5e1; }
    .answer--agent { margin-top: 12px; }
    .answer__meta { margin: 0 0 8px; font-size: 0.85rem; color: #475569; }
    .steps { margin: 6px 0 0; padding-left: 18px; font-size: 0.8rem; }
    .answer .table-wrap { margin: 8px 0; overflow-x: auto; }
    .answer .data-table th, .answer .data-table td { font-size: 0.82rem; }
    .answer__query code { display: block; margin-top: 6px; white-space: pre-wrap; word-break: break-all; font-size: 0.8rem; }
  `,
})
export class MultiMillionPatientDetails implements OnInit {
  private readonly svc = inject(ApiService);

  /** Bound from the :patientId route parameter. */
  readonly patientId = input.required<string>();

  readonly questions: { id: PatientQuestionId; label: string }[] = [
    { id: 'summary', label: 'Summarise this patient' },
    { id: 'diagnoses', label: 'List diagnoses' },
    { id: 'treatment', label: 'What treatment was recorded?' },
  ];
  readonly asking = signal(false);
  readonly freeQuestion = signal('');
  readonly agentAnswer = signal<PatientAgentAnswer | null>(null);
  readonly askError = signal<string | null>(null);
  readonly answer = signal<PatientAnswer | null>(null);

  readonly loading = signal(true);
  readonly error = signal<string | null>(null);
  readonly detail = signal<Neo4jPatientDetail | null>(null);

  readonly fields: { key: keyof Neo4jPatientDetail; label: string }[] = [
    { key: 'patient_id', label: 'Patient ID' },
    { key: 'first_name', label: 'First name' },
    { key: 'last_name', label: 'Last name' },
    { key: 'date_of_birth', label: 'Date of birth' },
    { key: 'gender', label: 'Gender' },
    { key: 'branch_code', label: 'Branch' },
    { key: 'admitted_on', label: 'Admitted on' },
    { key: 'department', label: 'Department' },
    { key: 'treatment', label: 'Treatment' },
    { key: 'record_type', label: 'Record type' },
  ];

  readonly examples: string[] = [
    'What diagnoses does this patient have?',
    'Which department was this patient treated in?',
    'What treatment was recorded?',
    'Which branch is this patient at?',
    'When was this patient admitted?',
    'What is the record type and gender?',
    'Summarise this patient in one sentence.',
  ];

  useExample(text: string): void {
    this.freeQuestion.set(text);
    this.runAgent(text);
  }

  askFree(event: Event): void {
    event.preventDefault();
    this.runAgent(this.freeQuestion().trim());
  }

  private runAgent(q: string): void {
    if (!q) return;
    this.freeQuestion.set(q);
    this.asking.set(true);
    this.askError.set(null);
    this.answer.set(null);
    this.agentAnswer.set(null);
    this.svc.askPatientAgentV2(this.patientId(), q).subscribe({
      next: (a) => {
        this.agentAnswer.set(a);
        this.asking.set(false);
      },
      error: (e: unknown) => {
        this.askError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.asking.set(false);
      },
    });
  }

  columnsOf(rows: Record<string, unknown>[]): string[] {
    return rows.length ? Object.keys(rows[0]) : [];
  }

  ask(questionId: PatientQuestionId): void {
    this.asking.set(true);
    this.askError.set(null);
    this.answer.set(null);
    this.agentAnswer.set(null);
    this.svc.askNeo4jPatient(this.patientId(), questionId).subscribe({
      next: (a) => {
        this.answer.set(a);
        this.asking.set(false);
      },
      error: (e: unknown) => {
        this.askError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.asking.set(false);
      },
    });
  }

  ngOnInit(): void {
    this.svc.getNeo4jPatient(this.patientId()).subscribe({
      next: (d) => {
        this.detail.set(d);
        this.loading.set(false);
      },
      error: (e: unknown) => {
        this.error.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.loading.set(false);
      },
    });
  }
}
