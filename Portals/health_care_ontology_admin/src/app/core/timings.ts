import { PatientTimings } from './models';

/** "Took 12.3 s: plan 4.1 s, answer 3.0 s" (nodes largest first). Null when there are no timings. */
export function formatTimings(t: PatientTimings | null | undefined): string | null {
  if (!t) return null;
  const head = t.total_seconds == null ? 'Took time not recorded' : `Took ${t.total_seconds.toFixed(1)} s`;
  const nodes = Object.entries(t.nodes ?? {})
    .sort((a, b) => b[1] - a[1])
    .map(([name, seconds]) => `${name} ${seconds.toFixed(1)} s`);
  return nodes.length ? `${head}: ${nodes.join(', ')}` : head;
}
