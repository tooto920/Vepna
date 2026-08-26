/**
 * Service-layer contract shared by all data services.
 *
 * `scenario` drives the UI states deterministically:
 *   "ok"    → normal demo dataset
 *   "empty" → valid, but zero rows (empty-state demos)
 *   "error" → throws DataServiceError (error-state demos)
 *
 * Later each function body becomes one fetch call; signatures stay.
 */
export type LoadScenario = "ok" | "empty" | "error";

/** Simulated network latency — long enough to show skeletons, short enough to demo. */
const LATENCY_MS = 350;

export class DataServiceError extends Error {
  constructor(message = "Nepodařilo se načíst data.") {
    super(message);
    this.name = "DataServiceError";
  }
}

export function parseScenario(value: string | string[] | undefined): LoadScenario {
  const v = Array.isArray(value) ? value[0] : value;
  return v === "empty" || v === "error" ? v : "ok";
}

export async function simulateLoad<T>(
  scenario: LoadScenario,
  produce: () => T,
): Promise<T> {
  await new Promise((resolve) => setTimeout(resolve, LATENCY_MS));
  if (scenario === "error") throw new DataServiceError();
  return produce();
}
