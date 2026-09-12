export interface TutorContext {
  studentName: string;
  lessonTitle: string;
  currentCode: string;
}

export interface TutorReply {
  text: string;
  suggestedAction?: string;
}

export interface TutorProvider {
  reply(message: string, context: TutorContext): Promise<TutorReply>;
}

class DemoTutorProvider implements TutorProvider {
  async reply(message: string, context: TutorContext): Promise<TutorReply> {
    await new Promise((resolve) => setTimeout(resolve, 420));
    const asksForSolution = /řešení|hotov|napiš.*kód/i.test(message);
    if (asksForSolution) {
      return {
        text: `Hotové řešení ti zatím neprozradím. V lekci „${context.lessonTitle}“ zkus nejdřív najít místo, kde funkce předává výsledek zpět. Které klíčové slovo k tomu Python používá?`,
        suggestedAction: "Zvýraznit relevantní řádek",
      };
    }
    return {
      text: `Jsi blízko, ${context.studentName}. Funkce už má správné parametry. Teď ověř, jestli výsledek opravdu vracíš, nebo ho pouze vypisuješ. Co se stane s hodnotou po skončení funkce?`,
      suggestedAction: "Ukázat menší nápovědu",
    };
  }
}

let provider: TutorProvider | undefined;

/**
 * UI depends only on this contract. A future API/Ollama implementation can
 * replace the factory without changing tutor components or exposing a local
 * model directly to the browser.
 */
export function getTutorProvider(): TutorProvider {
  provider ??= new DemoTutorProvider();
  return provider;
}
