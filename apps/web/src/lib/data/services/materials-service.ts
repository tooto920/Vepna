import { DEMO_MATERIALS } from "@/lib/data/demo/school";
import { MATERIAL_KIND_META, type Material, type MaterialKind } from "@/lib/data/types";
import { DataServiceError, simulateLoad, type LoadScenario } from "@/lib/data/service-utils";

/**
 * Materials service. Real object storage (S3/MinIO) does not exist yet —
 * uploads are simulated with a latency + failure path and appended to an
 * in-memory list so the flow is fully demonstrable and testable.
 */

/** Module-scoped so uploads survive route navigation within one server process. */
const materials: Material[] = [...DEMO_MATERIALS];

export async function getMaterials(scenario: LoadScenario = "ok"): Promise<Material[]> {
  return simulateLoad(scenario, () => (scenario === "empty" ? [] : structuredClone(materials)));
}

export interface UploadInput {
  title: string;
  kind: MaterialKind;
  sizeBytes: number;
  authorName: string;
  courseName: string;
  sharedWith: string;
  /** Deterministic knob for demos/tests: force the failure path. */
  fail?: boolean;
}

export async function uploadMaterial(input: UploadInput): Promise<Material> {
  const title = input.title.trim();
  if (!title || title.length > 200) throw new DataServiceError("Neplatný název materiálu.");
  if (!(input.kind in MATERIAL_KIND_META)) throw new DataServiceError("Neplatný typ materiálu.");
  if (!Number.isFinite(input.sizeBytes) || input.sizeBytes < 0 || input.sizeBytes > 100 * 1024 * 1024) {
    throw new DataServiceError("Neplatná velikost materiálu.");
  }
  // Two-step latency mirrors a real presigned-URL upload.
  await new Promise((r) => setTimeout(r, 600));
  if (input.fail) throw new DataServiceError("Nahrávání se nepodařilo.");
  await new Promise((r) => setTimeout(r, 400));

  const material: Material = {
    id: `up-${materials.length + 1}-${input.kind}`,
    title,
    kind: input.kind,
    sizeBytes: input.sizeBytes,
    uploadedAtIso: new Date().toISOString().slice(0, 10),
    authorName: input.authorName,
    courseName: input.courseName || "Bez kurzu",
    sharedWith: input.sharedWith || "Všichni žáci",
  };
  materials.unshift(material);
  return material;
}
