import { PatientTimings } from './models';

/** Plain-language names for the agent steps, in the order they run. */
export const STEP_LABELS: Record<string, string> = {
  gate: 'question check',
  plan: 'choosing lookups',
  act: 'reading the record',
  answer: 'writing the answer',
  check: 'checking the answer',
};

/** "Total 10.2 s: question check 2.5 s, choosing lookups 0.0 s, ..." in run order. Null when there are no timings. */
export function formatTimings(t: PatientTimings | null | undefined): string | null {
  if (!t) return null;
  const head = t.total_seconds == null ? 'Total time not recorded' : `Total ${t.total_seconds.toFixed(1)} s`;
  const nodes = Object.entries(t.nodes ?? {}).map(
    ([name, seconds]) => `${STEP_LABELS[name] ?? name} ${seconds.toFixed(1)} s`,
  );
  return nodes.length ? `${head}: ${nodes.join(', ')}` : head;
}

/** What each term in the "Took" line means, for the "?" help. */
export const STEP_MEANINGS: { label: string; meaning: string }[] = [
  { label: 'Total', meaning: 'The full time for one question, from pressing Ask to the answer being ready.' },
  { label: 'question check', meaning: 'The model decides whether your text is a question about this patient. Uses the model.' },
  { label: 'choosing lookups', meaning: 'The agent decides what to read next. Skipped when the stored record already answers the question. Uses the model when it runs.' },
  { label: 'reading the record', meaning: 'Runs the lookup against Neo4j. Does not use the model.' },
  { label: 'writing the answer', meaning: 'The model writes the reply from the facts that were read.' },
  { label: 'checking the answer', meaning: 'The model checks that every fact in the reply appears in the facts that were read.' },
];
