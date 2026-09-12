import { describe, expect, it } from "vitest";
import { getTutorProvider } from "@/lib/ai/tutor-provider";

describe("demo tutor provider contract", () => {
  it("returns a pedagogical hint without coupling the caller to an AI backend", async () => {
    const reply = await getTutorProvider().reply("Nerozumím návratové hodnotě", {
      studentName: "Eliško",
      lessonTitle: "Funkce",
      currentCode: "def secti(a, b):\n    a + b",
    });

    expect(reply.text).toContain("Eliško");
    expect(reply.text).not.toContain("def secti(a, b): return a + b");
  });

  it("does not reveal a full solution when directly asked for one", async () => {
    const reply = await getTutorProvider().reply("Napiš mi hotové řešení", {
      studentName: "Eliško",
      lessonTitle: "Funkce",
      currentCode: "",
    });

    expect(reply.text).toContain("neprozradím");
    expect(reply.suggestedAction).toBeDefined();
  });
});
