/**
 * Pure status-page helpers (unit-tested without network access).
 *
 * Consumes ONLY the two endpoints the API actually exposes today:
 *   GET /healthz → 200 {"status":"ok"}
 *   GET /readyz  → 200 {"status":"ok","database":true} | 503 degraded
 */

export type DependencyState = "checking" | "up" | "down";

export type OverallState = "ok" | "degraded" | "down" | "checking";

/** Parse the readyz payload; `null` means "could not determine". */
export function parseReadyPayload(payload: unknown): boolean | null {
  if (
    typeof payload === "object" &&
    payload !== null &&
    "database" in payload
  ) {
    const value = (payload as { database: unknown }).database;
    if (typeof value === "boolean") return value;
  }
  return null;
}

/**
 * Aggregate per-dependency states into one headline.
 * Rules: any down → at best "down"; partial availability → "degraded";
 * everything confirmed up → "ok"; nothing confirmed yet → "checking".
 */
export function aggregateState(states: DependencyState[]): OverallState {
  if (states.length === 0) return "checking";
  if (states.every((state) => state === "checking")) return "checking";
  if (states.every((state) => state === "up")) return "ok";
  if (states.every((state) => state === "down")) return "down";
  return "degraded";
}

/** Czech label for an overall state — visible text, never colour alone. */
export const OVERALL_LABELS: Record<OverallState, string> = {
  checking: "Probíhá kontrola…",
  ok: "Vše funguje",
  degraded: "Částečný výpadek",
  down: "Nedostupné",
};

export const DEPENDENCY_LABELS: Record<DependencyState, string> = {
  checking: "Kontroluji…",
  up: "Funkční",
  down: "Nedostupná",
};
