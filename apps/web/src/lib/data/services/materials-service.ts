import { DEMO_MATERIALS } from "@/lib/data/demo/school";
import type { Material, MaterialKind } from "@/lib/data/types";
import { DataServiceError, simulateLoad, type LoadScenario } from "@/lib/data/service-utils";

/**
 * Materials service. Real object storage (S3/MinIO) does not exist yet —
 * uploads are simulated with a latency + failure path and appended to an
 * in-memory list so the flow is fully demonstrable and testable.
 */

/** Module-scoped so uploads survive route navigation within one server process. */
const materials: Material[] = [...DEMO_MATERIALS];

export async function getMaterials(scenario: LoadScenario = "ok"): Promise<Material[]> {
  return simulateLoad(scenario, () => [...materials]);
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
  // Two-step latency mirrors a real presigned-URL upload.
  await new Promise((r) => setTimeout(r, 600));
  if (input.fail) throw new DataServiceError("Nahrávání se nepodařilo.");
  await new Promise((r) => setTimeout(r, 400));

  const material: Material = {
    id: `up-${materials.length + 1}-${input.kind}`,
    title: input.title,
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
