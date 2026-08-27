import { describe, expect, it } from "vitest";
import { getCourses, getStudentProgress } from "@/lib/data/services/learning-service";
import { getMaterials } from "@/lib/data/services/materials-service";
import { DataServiceError } from "@/lib/data/service-utils";

describe("demo data services", () => {
  it("honours the empty scenario for collection and aggregate loaders", async () => {
    await expect(getCourses("empty")).resolves.toEqual([]);
    await expect(getMaterials("empty")).resolves.toEqual([]);
    await expect(getStudentProgress("empty")).resolves.toMatchObject({
      overallPercent: 0,
      totalLessons: 0,
      skills: [],
    });
  });

  it("preserves the explicit error scenario", async () => {
    await expect(getCourses("error")).rejects.toBeInstanceOf(DataServiceError);
  });
});
