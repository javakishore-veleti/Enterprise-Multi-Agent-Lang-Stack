import { Component, HostListener, OnInit, inject, input, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { ApiService } from '../../../core/api.service';
import { formatTimings, STEP_MEANINGS } from '../../../core/timings';
import { GateBenchmark } from '../../../core/models';
import {
  AnswerFeedbackRequest,
  ChatModels,
  Neo4jPatientDetail,
  PatientAgentAnswer,
  PatientAnswer,
  PatientChatTurn,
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
      <div class="model-picker">
        <label class="model-picker__label" for="chat-model">Chat model</label>
        <select id="chat-model" (change)="selectedModel.set($any($event.target).value)">
          <option value="" [selected]="selectedModel() === ''">Server default</option>
          @for (m of chatModelList(); track m) {
            <option [value]="m" [selected]="m === selectedModel()">{{ m }}</option>
          }
        </select>
        @if (modelsError()) { <p class="answer__meta">Could not load the model list.</p> }
      </div>

      <details class="card card--blue benchmark">
        <summary class="card-title">Understand Benchmark Setup for this codebase</summary>
        <p class="card-subtitle">
          The question check decides whether typed text is a question about this patient. Each row below is one model and prompt size, tested on the same labelled texts. Run it again with <code>python scripts/bench_gate.py</code> in health_care_ontology_app.
        </p>
        <p class="card-subtitle"><strong>What these numbers cover, and what they do not:</strong></p>
        <ul class="bench-limits">
          <li>The agent is a LangGraph graph of nodes: gate (question check), plan (choosing lookups), act (reading the record), answer (writing the answer), and check (checking the answer).</li>
          <li>Only the question check step is timed. The answer and the answer check are not in this table.</li>
          <li>Each time is the average of 22 short texts, with the model already loaded and one warm-up call excluded.</li>
          <li>A live question can be slower. The first question after switching to a model has to load it into memory, which adds seconds. A live question also uses a longer prompt than these texts.</li>
          <li>The set is small (22 texts), so one miss changes the accuracy noticeably.</li>
        </ul>
        @if (benchmark(); as b) {
          <p class="answer__meta">Generated {{ b.generated_at }}. {{ b.cases.length }} labelled texts: questions should be accepted, the others rejected.</p>
          <div class="table-wrap">
            <table class="bench-table">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Prompt</th>
                  <th>Correct</th>
                  <th>Mean s per call</th>
                  <th>p90 s</th>
                  <th>Missed questions</th>
                  <th>Questions tried</th>
                </tr>
              </thead>
              <tbody>
                @for (r of b.rows; track r.model + r.prompt) {
                  <tr>
                    <td>{{ r.model }}</td>
                    <td>{{ promptLabel(r.prompt) }}</td>
                    <td>{{ r.correct }}/{{ r.total }}</td>
                    <td>{{ r.mean_seconds.toFixed(2) }}</td>
                    <td>{{ r.p90_seconds.toFixed(2) }}</td>
                    <td>
                      @if (r.misses.length === 0) { none } @else {
                        <ul class="bench-misses">
                          @for (m of r.misses; track m.text) {
                            <li>"{{ m.text }}" expected {{ m.expected ? 'accept' : 'reject' }}, got {{ m.got === true ? 'accept' : m.got === false ? 'reject' : m.got }}</li>
                          }
                        </ul>
                      }
                    </td>
                    <td>
                      <details>
                        <summary>{{ b.cases.length }} questions</summary>
                        <ul class="bench-misses">
                          @for (c of b.cases; track c.text) {
                            <li>"{{ c.text }}" should be {{ c.is_question ? 'accepted' : 'rejected' }}</li>
                          }
                        </ul>
                      </details>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else {
          <p class="muted">No benchmark results yet. Run scripts/bench_gate.py to create them.</p>
        }
      </details>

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
            @if (g.suggestions?.length) {
              <p class="answer__meta">Questions based on this patient's record:</p>
              <div class="agent__examples">
                @for (s of g.suggestions ?? []; track s) {
                  <button class="chip" type="button" [disabled]="asking()" (click)="useExample(s)">{{ s }}</button>
                }
              </div>
            }
            <p class="answer__meta">
              @if (g.input_rejected) { Not a question, so no steps ran. } @else if (g.rejected) { The agent could not write a safe query. } @else { Agent steps: {{ g.attempts }} }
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
            @if (g.model) { <p class="answer__meta">Model: {{ g.model }}</p> }
            @if (g.timings) { <p class="answer__meta">{{ formatTimings(g.timings) }}</p> }
            @if (g.cypher) {
              <details class="answer__query">
                <summary>Show the query and steps</summary>
                <code>{{ g.cypher }}</code>
                <ol class="steps">@for (t of g.trace; track $index) { <li>{{ t }}</li> }</ol>
              </details>
            }
            @if (g.answer_id) {
              <div class="feedback" aria-label="Answer feedback">
                <span class="feedback__label">Was this answer helpful?</span>
                <button type="button" class="btn btn--outline" [attr.aria-pressed]="feedbackRating() === 'up'" [disabled]="feedbackDone()" (click)="pickRating('up')">Helpful</button>
                <button type="button" class="btn btn--outline" [attr.aria-pressed]="feedbackRating() === 'down'" [disabled]="feedbackDone()" (click)="pickRating('down')">Not helpful</button>
              </div>
              @if (feedbackRating() && !feedbackDone()) {
                <div class="feedback__comment">
                  <label for="fb-comment">Optional comment (500 characters at most)</label>
                  <textarea id="fb-comment" maxlength="500" rows="2" [value]="feedbackComment()" (input)="feedbackComment.set($any($event.target).value)"></textarea>
                  <button type="button" class="btn btn--primary" [disabled]="feedbackSaving()" (click)="sendFeedback()">Send feedback</button>
                </div>
              }
              @if (feedbackDone()) { <p class="feedback__thanks">Thanks, feedback saved.</p> }
              @if (feedbackError()) { <p class="feedback__error" role="alert">{{ feedbackError() }}</p> }
            }
          </div>
        }
      </details>

      <details class="card card--indigo llm-chat">
        <summary class="card-title">Chat with LLM question check</summary>
        <p class="card-subtitle">Same agent and graph as above. The first node asks the model whether the text is a question about this patient, instead of keyword rules.</p>
        <form class="agent" (submit)="askLlm($event)">
          <label class="agent__label" for="llm-q">Ask your own question</label>
          <div class="agent__row">
            <input id="llm-q" type="text" maxlength="500" placeholder="Type any question about this patient"
                   [value]="llmQuestion()" (input)="llmQuestion.set($any($event.target).value)" />
            <button class="btn btn--primary" type="submit" [disabled]="llmAsking() || !llmQuestion().trim()">Ask the agent</button>
          </div>
        </form>
        @if (llmAsking()) { <p class="muted">Asking the agent...</p> }
        @if (llmError()) { <p class="muted" role="alert">Could not ask the agent. Please try again.</p> }
        @if (llmAnswer(); as g) {
          <div class="answer answer--agent" aria-live="polite">
            <p class="answer__question">{{ g.question }}</p>
            <p class="answer__text">{{ g.answer }}</p>
            @if (g.suggestions?.length) {
              <p class="answer__meta">Questions based on this patient's record:</p>
              <div class="agent__examples">
                @for (s of g.suggestions ?? []; track s) {
                  <button class="chip" type="button" [disabled]="llmAsking()" (click)="askLlmSuggestion(s)">{{ s }}</button>
                }
              </div>
            }
            <p class="answer__meta">
              @if (g.gate?.is_question === false) { The LLM check said this is not a question, so no steps ran. }
              @else if (g.gate?.fallback) { The LLM check did not run, so the question went through. }
              @else if (g.gate) { The LLM check accepted this as a question. }
            </p>
            @if (g.steps?.length) {
              <ol class="steps">@for (st of g.steps ?? []; track st.step) { <li>Step {{ st.step }}: {{ st.tool }} ({{ st.summary }})</li> }</ol>
            }
            @if (g.model) { <p class="answer__meta">Model: {{ g.model }}</p> }
            @if (g.timings) { <p class="answer__meta">{{ formatTimings(g.timings) }}</p> }
            @if (g.trace?.length) {
              <details class="answer__query">
                <summary>Show the trace</summary>
                <ol class="steps">@for (t of g.trace; track $index) { <li>{{ t }}</li> }</ol>
              </details>
            }
          </div>
        }
      </details>

      <details class="card card--blue recent-chats" open>
        <summary class="card-title">Recent chats</summary>
        <p class="card-subtitle">The newest 10 questions for this patient, saved on this machine. Each reply shows how long the run took and the time for each step.</p>
        @if (recentError()) {
          <p class="muted">Could not load chat history.</p>
        } @else if (recentTurns().length === 0) {
          <p class="muted">No chats yet.</p>
        } @else {
          <ol class="recent-list">
            @for (t of recentTurns(); track t.turn_id) {
              <li class="recent-list__item">
                <p class="answer__meta">{{ t.ts }}</p>
                <p class="answer__question">{{ t.question }}</p>
                <p class="answer__text">{{ t.answer }}</p>
                @if (t.model) { <p class="answer__meta">Model: {{ t.model }}</p> }
                @if (formatTimings(t.timings)) {
                  <p class="answer__meta timing-line">
                    {{ formatTimings(t.timings) }}
                    <button type="button" class="term-help" aria-label="What do these terms mean?" title="What do these terms mean?" (click)="termsOpen.set(true)">?</button>
                  </p>
                }
              </li>
            }
          </ol>
        }
        <button class="btn btn--outline" type="button" (click)="openAllChats()">More chats</button>
      </details>

      @if (termsOpen()) {
        <div class="modal-backdrop" (click)="termsOpen.set(false)">
          <div class="modal" role="dialog" aria-modal="true" aria-labelledby="terms-title" (click)="$event.stopPropagation()">
            <div class="modal__head">
              <h3 id="terms-title" class="modal__title">What the timing terms mean</h3>
              <button type="button" class="modal__close" aria-label="Close" (click)="termsOpen.set(false)">×</button>
            </div>
            <dl class="term-list">
              @for (m of stepMeanings; track m.label) {
                <div><dt>{{ m.label }}</dt><dd>{{ m.meaning }}</dd></div>
              }
            </dl>
          </div>
        </div>
      }

      <details class="card card--blue how">
        <summary class="card-title">How the agent works</summary>
        <p class="card-subtitle">Free-text questions use the v2 agent. First, the input must be a question or a request about the patient; anything else gets a request for a question and no step runs. Then the patient's record is read once, the model picks one tool per step, the schema is read from Neo4j, and the answer is checked against the records before it is shown. The five steps below describe that loop. The chat model is used in steps 2, 3 (only when it writes a query), 4 and 5. The embedding model is used only by the concept search tool. The second accordion, Chat with LLM question check, runs the same graph with the model as the first node, so it accepts any phrasing that asks about the patient.</p>
        <ol class="flow" aria-label="Agent steps">
          <li class="flow__step flow__step--neo4j">
            <strong>1 Read the record</strong>
            <span class="flow__obj"><b>Objective:</b> give the agent this patient's stored values before it chooses anything. Why: every later step needs the facts about this patient, and the record is read once here instead of being re-read by each step.</span>
            <span class="flow__io"><b>Input:</b> the patient ID from the page URL.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> runs one fixed Neo4j read for this patient's stored values and diagnoses. This always runs first, for every question.</span>
            <span class="flow__io"><b>Output:</b> the patient's values and diagnoses, kept in the observations that steps 2 to 5 read.</span>
            <span class="flow__note"><b>Note:</b> the patient ID is set from the page URL, never by the model. No model is used in this step.</span>
            <em>Neo4j, no LLM</em>
          </li>
          <li class="flow__step flow__step--llm">
            <strong>2 Choose a tool</strong>
            <span class="flow__obj"><b>Objective:</b> decide which lookup answers the question next, or that enough is known. Why: the model chooses the next lookup from the question and the facts already read, instead of following one fixed path for every question.</span>
            <span class="flow__io"><b>Input:</b> the question, the schema read from Neo4j (labels, relationships and properties), and the observations so far.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> the LLM returns a tool name and its arguments as JSON. The choices are diagnosis lookup, concept search, run Cypher, or finish. An unknown tool, or a repeat of an earlier call, ends the loop.</span>
            <span class="flow__io"><b>Output:</b> one tool choice, passed to step 3. The loop stops after four steps. A diagnosis search term must appear in the question; a term taken from the record ends the loop.</span>
            <span class="flow__note"><b>Note:</b> the model sees only the schema and the observations, not the whole database.</span>
            <em>LLM</em>
          </li>
          <li class="flow__step flow__step--neo4j">
            <strong>3 Run the tool</strong>
            <span class="flow__obj"><b>Objective:</b> fetch the specific facts the question needs. Why: step 1 holds only the stored values, so a question about a diagnosis name or a concept needs a targeted lookup.</span>
            <span class="flow__io"><b>Input:</b> the tool name and its arguments from step 2.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> diagnosis lookup searches this patient's diagnoses by name or code. Concept search embeds the question with the embedding model and ranks the ontology concepts by similarity. Run Cypher asks the LLM for one read-only Cypher query, checks it against the schema, and runs it with the patient ID, with up to two attempts.</span>
            <span class="flow__io"><b>Output:</b> the returned rows or concept names, added to the observations. Step 2 reads them on the next pass.</span>
            <span class="flow__note"><b>Note:</b> a failed tool is recorded as an observation and the loop continues. Only run Cypher writes a query with the LLM.</span>
            <em>Neo4j, embedding model for concept search, LLM only for run Cypher</em>
          </li>
          <li class="flow__step flow__step--llm">
            <strong>4 Answer</strong>
            <span class="flow__obj"><b>Objective:</b> turn the observations into a short plain-language answer. Why: the user reads a sentence first, and the rows stay on the page for checking.</span>
            <span class="flow__io"><b>Input:</b> the question and the observations (up to 20 rows from each tool, within a size limit).</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> the LLM writes a 1 to 3 sentence answer that uses only those observations. A lookup that returned no rows is reported as nothing recorded.</span>
            <span class="flow__io"><b>Output:</b> the draft answer, passed to step 5.</span>
            <span class="flow__note"><b>Note:</b> the answer is a draft until step 5 has checked it.</span>
            <em>LLM</em>
          </li>
          <li class="flow__step flow__step--llm">
            <strong>5 Check</strong>
            <span class="flow__obj"><b>Objective:</b> confirm that every fact in the draft appears in the observations. Why: a fluent answer can still state a fact the records do not hold.</span>
            <span class="flow__io"><b>Input:</b> the draft answer and the observations.</span>
            <span class="flow__io"><b>What happens (middleware Python code):</b> the LLM answers supported or not, with a reason. If not supported, the answer is replaced with "I could not confirm this answer from the patient's records", and the draft is kept in the response.</span>
            <span class="flow__io"><b>Output:</b> the final answer, the check result, and the steps. The page shows the steps under the answer.</span>
            <span class="flow__note"><b>Note:</b> a check that fails to run leaves the answer as drafted and marks it as unchecked.</span>
            <em>LLM</em>
          </li>
        </ol>
        <p class="how__owl"><strong>Where the OWL is used:</strong> the OWL file (healthcare_ontology_multi_million.owl) defines the 75 ontology concepts. The embedding sync turns them into the concept vectors that the concept search in step 3 searches. The agent never reads the OWL file directly while answering. The OWL also supplies the generation criteria options on the Generate Patients Data page.</p>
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
    .llm-chat .answer { margin-top: 10px; }
    .llm-chat .steps { margin-top: 6px; }
    .answer__meta { margin: 0 0 8px; font-size: 0.85rem; color: #475569; }
    .timing-line { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
    .term-help { width: 20px; height: 20px; padding: 0; border: 0; border-radius: 50%; background: #e0e7ff; color: #3730a3; font: inherit; font-weight: 700; font-size: 0.8rem; cursor: pointer; }
    .term-help:hover { background: #c7d2fe; }
    .term-help:focus-visible { outline: 2px solid #4f46e5; outline-offset: 2px; }
    .modal-backdrop { position: fixed; inset: 0; z-index: 1000; display: grid; place-items: center; padding: 16px; background: rgba(15, 23, 42, 0.45); }
    .modal { width: min(520px, 100%); max-height: 85vh; overflow: auto; padding: 18px 20px; background: #fff; border-radius: 14px; box-shadow: 0 20px 50px rgba(15, 23, 42, 0.25); }
    .modal__head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
    .modal__title { margin: 0; font-size: 1.05rem; color: #1e1b4b; }
    .modal__close { width: 32px; height: 32px; border: 0; border-radius: 8px; background: #f1f5f9; color: #334155; font-size: 1.3rem; line-height: 1; cursor: pointer; }
    .modal__close:hover { background: #e2e8f0; }
    .term-list div { margin-bottom: 10px; }
    .term-list dt { font-weight: 700; color: #1e1b4b; }
    .term-list dd { margin: 2px 0 0; color: #475569; font-size: 0.9rem; }
    .recent-list { list-style: none; padding: 0; margin: 0 0 12px; display: grid; gap: 10px; }
    .recent-list__item { border: 1px solid #e2e8f0; border-radius: 10px; padding: 10px 12px; background: #fff; }
    .benchmark { margin: 0 0 14px; }
    .table-wrap { overflow-x: auto; }
    .bench-table { width: 100%; border-collapse: collapse; font-size: 0.85rem; margin-top: 8px; }
    .bench-table th, .bench-table td { text-align: left; vertical-align: top; padding: 6px 8px; border-bottom: 1px solid #e2e8f0; }
    .bench-table th { color: #1e1b4b; background: #f8fafc; white-space: nowrap; }
    .bench-misses { margin: 4px 0 0; padding-left: 16px; color: #475569; }
    .bench-limits { margin: 4px 0 10px; padding-left: 18px; color: #475569; font-size: 0.9rem; }
    .bench-limits li { margin-bottom: 4px; }
    .model-picker { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 0 0 14px; padding: 10px 14px; border: 1px solid #99f6e4; border-radius: 10px; background: #f0fdfa; }
    .model-picker__label { font-weight: 700; color: #134e4a; }
    .model-picker select { min-width: 260px; font: inherit; padding: 7px 10px; color: #1e1b4b; background: #fff; border: 1px solid #5eead4; border-radius: 8px; }
    .model-picker select:focus { outline: 2px solid #0f766e; outline-offset: 1px; }
    .feedback { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 10px; }
    .feedback__label { font-size: 0.85rem; color: #475569; margin-right: 4px; }
    .feedback__comment { display: grid; gap: 6px; margin-top: 8px; max-width: 560px; }
    .feedback__comment label { font-size: 0.85rem; color: #475569; }
    .feedback__comment textarea { width: 100%; font: inherit; padding: 6px 8px; border: 1px solid #cbd5e1; border-radius: 8px; }
    .feedback__comment .btn { justify-self: start; }
    .feedback__thanks { margin: 8px 0 0; color: #166534; font-size: 0.9rem; }
    .feedback__error { margin: 8px 0 0; color: #92400e; font-size: 0.9rem; }
    .steps { margin: 6px 0 0; padding-left: 18px; font-size: 0.8rem; }
    .answer .table-wrap { margin: 8px 0; overflow-x: auto; }
    .answer .data-table th, .answer .data-table td { font-size: 0.82rem; }
    .answer__query code { display: block; margin-top: 6px; white-space: pre-wrap; word-break: break-all; font-size: 0.8rem; }
  `,
})
export class MultiMillionPatientDetails implements OnInit {
  private readonly svc = inject(ApiService);
  private readonly router = inject(Router);
  readonly formatTimings = formatTimings;
  readonly stepMeanings = STEP_MEANINGS;
  readonly benchmark = signal<GateBenchmark | null>(null);

  loadBenchmark(): void {
    this.svc.gateBenchmark().subscribe({
      next: (b) => this.benchmark.set(b),
      error: () => this.benchmark.set(null),
    });
  }

  promptLabel(prompt: string): string {
    return prompt === 'short' ? 'Short prompt' : 'Full prompt (current rules)';
  }
  readonly termsOpen = signal(false);

  @HostListener('document:keydown.escape')
  closeTermsOnEscape(): void {
    this.termsOpen.set(false);
  }
  readonly recentTurns = signal<PatientChatTurn[]>([]);
  readonly recentError = signal(false);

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
  readonly llmQuestion = signal('');
  readonly llmAsking = signal(false);
  readonly llmAnswer = signal<PatientAgentAnswer | null>(null);
  readonly llmError = signal(false);
  readonly feedbackRating = signal<'up' | 'down' | null>(null);
  readonly feedbackComment = signal('');
  readonly feedbackSaving = signal(false);
  readonly feedbackDone = signal(false);
  readonly feedbackError = signal<string | null>(null);
  readonly chatModelList = signal<string[]>([]);
  readonly selectedModel = signal<string>('');
  readonly modelsError = signal(false);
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

  askLlm(event: Event): void {
    event.preventDefault();
    this.runLlm(this.llmQuestion().trim());
  }

  askLlmSuggestion(text: string): void {
    this.llmQuestion.set(text);
    this.runLlm(text);
  }

  private runLlm(q: string): void {
    if (!q) return;
    this.llmAsking.set(true);
    this.llmError.set(false);
    this.llmAnswer.set(null);
    this.svc.askPatientAgentV2(this.patientId(), q, true, this.selectedModel() || undefined).subscribe({
      next: (a) => {
        this.llmAnswer.set(a);
        this.loadRecent();
        this.llmAsking.set(false);
      },
      error: () => {
        this.llmError.set(true);
        this.llmAsking.set(false);
      },
    });
  }

  private runAgent(q: string): void {
    if (!q) return;
    this.freeQuestion.set(q);
    this.asking.set(true);
    this.askError.set(null);
    this.answer.set(null);
    this.agentAnswer.set(null);
    this.resetFeedback();
    this.svc.askPatientAgentV2(this.patientId(), q, false, this.selectedModel() || undefined).subscribe({
      next: (a) => {
        this.agentAnswer.set(a);
        this.loadRecent();
        this.asking.set(false);
      },
      error: (e: unknown) => {
        this.askError.set(ApiService.errorMessage(e, this.svc.baseUrl));
        this.asking.set(false);
      },
    });
  }

  loadRecent(): void {
    this.svc.patientChats(this.patientId(), 10, 0).subscribe({
      next: (page) => {
        this.recentTurns.set(page.turns);
        this.recentError.set(false);
      },
      error: () => this.recentError.set(true),
    });
  }

  openAllChats(): void {
    this.router.navigate(['/patients/multi-million-search', this.patientId(), 'chats']);
  }

  columnsOf(rows: Record<string, unknown>[]): string[] {
    return rows.length ? Object.keys(rows[0]) : [];
  }

  ask(questionId: PatientQuestionId): void {
    this.asking.set(true);
    this.askError.set(null);
    this.answer.set(null);
    this.agentAnswer.set(null);
    this.resetFeedback();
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

  pickRating(rating: 'up' | 'down'): void {
    if (!this.feedbackDone()) {
      this.feedbackRating.set(rating);
    }
  }

  private loadChatModels(): void {
    this.svc.chatModels().subscribe({
      next: (c: ChatModels) => {
        this.chatModelList.set(c.models);
        this.selectedModel.set(c.default);
        this.modelsError.set(false);
      },
      error: () => {
        this.chatModelList.set([]);
        this.selectedModel.set('');
        this.modelsError.set(true);
      },
    });
  }

  sendFeedback(): void {
    const a = this.agentAnswer();
    const rating = this.feedbackRating();
    if (!a || !a.answer_id || !rating || this.feedbackDone() || this.feedbackSaving()) {
      return;
    }
    const body: AnswerFeedbackRequest = {
      answer_id: a.answer_id,
      patient_id: this.patientId(),
      question: a.question,
      answer: a.answer,
      rating,
      comment: this.feedbackComment().trim() || undefined,
      prompt_versions: a.prompt_versions ?? null,
      model: a.model ?? undefined,
    };
    this.feedbackSaving.set(true);
    this.feedbackError.set(null);
    this.svc.submitAnswerFeedback(body).subscribe({
      next: () => {
        this.feedbackSaving.set(false);
        this.feedbackDone.set(true);
      },
      error: () => {
        this.feedbackSaving.set(false);
        this.feedbackError.set('Could not save feedback. Please try again.');
      },
    });
  }

  private resetFeedback(): void {
    this.feedbackRating.set(null);
    this.feedbackComment.set('');
    this.feedbackSaving.set(false);
    this.feedbackDone.set(false);
    this.feedbackError.set(null);
  }

  ngOnInit(): void {
    this.loadBenchmark();
    this.loadRecent();
    this.loadChatModels();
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
