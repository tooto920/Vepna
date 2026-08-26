import type { Course, Exercise, Lesson } from "@/lib/data/types";

/**
 * Deterministic demo catalogue. Fixed values everywhere — no Math.random,
 * no Date.now — so snapshots, tests and screenshots are stable.
 */

export const DEMO_COURSES: Course[] = [
  {
    id: "python",
    name: "Python",
    description:
      "Základy programování od prvního řádku kódu až po vlastní konzolovou aplikaci. Lekce staví postupně: proměnné, podmínky, smyčky, funkce a objekty.",
    progressPercent: 72,
    completedLessonCount: 8,
    lessonCount: 12,
    estimatedCompletion: "~3 týdny",
    difficultyLabel: "Začátečník",
    accentInitial: "P",
  },
  {
    id: "web",
    name: "Web Development",
    description:
      "HTML, CSS a základy JavaScriptu. Studenti vejdou postavit a nasadit vlastní responzivní web s čistým designem.",
    progressPercent: 84,
    completedLessonCount: 10,
    lessonCount: 12,
    estimatedCompletion: "~1 týden",
    difficultyLabel: "Začátečník",
    accentInitial: "W",
  },
  {
    id: "blender3d",
    name: "3D / Blender",
    description:
      "Práce ve Blenderu: modelování, materiály, osvětlení a render. Vhodné jako tvůrčí doplněk informatiky i pro školní projekt.",
    progressPercent: 41,
    completedLessonCount: 4,
    lessonCount: 10,
    estimatedCompletion: "~5 týdnů",
    difficultyLabel: "Střední",
    accentInitial: "3D",
  },
  {
    id: "games",
    name: "Game Development",
    description:
      "Vývoj jednoduchých her: herní smyčka, kolize, skóre a úrovně. Navazuje na kurz Pythonu — první hra na konci semestru.",
    progressPercent: -1,
    completedLessonCount: 0,
    lessonCount: 9,
    estimatedCompletion: "~6 týdnů",
    difficultyLabel: "Střední",
    accentInitial: "G",
  },
];

/* ------------------------------------------------------------- python lessons */

const pythonLessons: Lesson[] = [
  {
    id: "py-01", courseId: "python", order: 1, title: "Úvod do Pythonu",
    durationMin: 15,
    summary: "Co je program, jak spustit první kód a co znamená výstup do konzole.",
    exerciseIds: ["ex-py-01"],
    blocks: [
      { kind: "p", text: "Python je programovací jazyk, který se čte téměř jako angličtina. Na českých školách je nejoblíbenější volbou pro první kontakt s programováním." },
      { kind: "h", text: "První příkaz" },
      { kind: "code", language: "python", code: 'print("Ahoj, Vepna!")' },
      { kind: "p", text: "Funkce print() vypíše text do konzole. Text se píše do uvozovek — počítač pak ví, že jde o zprávu, ne o pokyn." },
      { kind: "tip", text: "V každé lekci můžeš kód upravit a spustit v cvičení pod lekcí. Chyba není problém — jen zpětná vazba." },
    ],
  },
  {
    id: "py-02", courseId: "python", order: 2, title: "Proměnné a datové typy",
    durationMin: 20,
    summary: "Jak si program pamatuje hodnoty: čísla, text a pravdivostní hodnoty.",
    exerciseIds: ["ex-py-02"],
    blocks: [
      { kind: "p", text: "Proměnná je pojmenované místo v paměti. Do ní uložíš hodnotu a později ji přečteš nebo změníš." },
      { kind: "code", language: "python", code: "jmeno = \"Lukáš\"\nvek = 14\nprint(jmeno, vek)" },
      { kind: "list", items: [
        "int — celá čísla (14)",
        "float — desetinná čísla (3.14)",
        "str — text (\"Lukáš\")",
        "bool — True / False",
      ] },
      { kind: "h", text: "Převod typů" },
      { kind: "code", language: "python", code: "rok_narozeni = \"2011\"\nrok = int(rok_narozeni)\nprint(2026 - rok)" },
    ],
  },
  {
    id: "py-03", courseId: "python", order: 3, title: "Podmínky (if / else)",
    durationMin: 25,
    summary: "Rozhodování v programu — kód se vykoná jen za splnění podmínky.",
    exerciseIds: ["ex-py-03"],
    blocks: [
      { kind: "p", text: "Programy nerotují jen odshora dolů. Podmínky umožňují rozhodnutí: pokud platí něco, udělej tohle, jinak udělej tamto." },
      { kind: "code", language: "python", code: "znamka = 1\n\nif znamka == 1:\n    print(\"Výborně!\")\nelse:\n    print(\"Příště to půjde lépe.\")" },
      { kind: "tip", text: "Odsazení v Pythonu není dekorace, ale syntax. Čtyři mezery určují, co patří do větve if." },
    ],
  },
  {
    id: "py-04", courseId: "python", order: 4, title: "Funkce",
    durationMin: 30,
    summary: "Opakovaně použitelné bloky kódu s parametry a návratovou hodnotou.",
    exerciseIds: ["ex-py-04"],
    blocks: [
      { kind: "p", text: "Funkce je pojmenovaný balíček příkazů. Napíšeš ho jednou a používáš opakovaně — stejně jako vzoreček v matematice." },
      { kind: "h", text: "Definice a volání" },
      { kind: "code", language: "python", code: "def obvod_obdelniku(a, b):\n    return 2 * (a + b)\n\nvysledek = obvod_obdelniku(3, 5)\nprint(vysledek)  # 16" },
      { kind: "list", items: [
        "def zavádí novou funkci",
        "parametry jsou vstupy funkce",
        "return předá výsledek ven",
        "funkce bez return vrací None",
      ] },
      { kind: "tip", text: "Název funkce piš malými písmeny s podtržítky: spocitej_obvod(). Kód se tak čte jako věta." },
    ],
  },
  {
    id: "py-05", courseId: "python", order: 5, title: "Smyčky (for / while)",
    durationMin: 25,
    summary: "Opakování příkazů bez kopírování kódu.",
    exerciseIds: [],
    blocks: [
      { kind: "p", text: "Smyčka opakuje blok kódu. for zná počet opakování předem, while opakuje, dokud platí podmínka." },
      { kind: "code", language: "python", code: "for i in range(3):\n    print(\"Opakování\", i)" },
    ],
  },
  {
    id: "py-06", courseId: "python", order: 6, title: "Seznamy",
    durationMin: 30,
    summary: "Uchování více hodnot pod jednou proměnnou a práce s nimi.",
    exerciseIds: [], blocks: [{ kind: "p", text: "Seznam je řazená kolekce hodnot." }, { kind: "code", language: "python", code: "zaci = [\"Ana\", \"Ben\", \"Cilka\"]\nprint(len(zaci))" }],
  },
  {
    id: "py-07", courseId: "python", order: 7, title: "Slovníky",
    durationMin: 25,
    summary: "Dvojice klíč → hodnota pro přehledné ukládání dat.",
    exerciseIds: [], blocks: [{ kind: "p", text: "Slovník najde hodnotu podle klíče, jako slovník význam podle slova." }, { kind: "code", language: "python", code: "telefon = {\"Ana\": 111, \"Ben\": 222}\nprint(telefon[\"Ana\"])" }],
  },
  {
    id: "py-08", courseId: "python", order: 8, title: "Řetězce a formátování",
    durationMin: 20,
    summary: "Práce s textem: spojování, metody a f-strings.",
    exerciseIds: [], blocks: [{ kind: "p", text: "f-string vloží hodnotu proměnné přímo do textu." }, { kind: "code", language: "python", code: "jmeno = \"Lukáš\"\nprint(f\"Ahoj, {jmeno}!\")" }],
  },
  {
    id: "py-09", courseId: "python", order: 9, title: "Chyby a výjimky",
    durationMin: 30,
    summary: "Program se nezhroutí — chyby se odchytávají a ošetřují.",
    exerciseIds: [], blocks: [{ kind: "p", text: "try/except zachytí chybu a program pokračuje." }, { kind: "code", language: "python", code: "try:\n    cislo = int(input())\nexcept ValueError:\n    print(\"To není číslo.\")" }],
  },
  {
    id: "py-10", courseId: "python", order: 10, title: "Práce se soubory",
    durationMin: 30,
    summary: "Uložení a čtení dat ze souboru.",
    exerciseIds: [], blocks: [{ kind: "p", text: "Data mohou žít i po skončení programu — v souboru." }, { kind: "code", language: "python", code: "with open(\"zapis.txt\", \"w\") as f:\n    f.write(\"Ahoj\")" }],
  },
  {
    id: "py-11", courseId: "python", order: 11, title: "OOP — základy",
    durationMin: 40,
    summary: "Třídy a objekty: šablona a její konkrétní instance.",
    exerciseIds: [], blocks: [{ kind: "p", text: "Třída je výkres, objekt je postavený dům." }, { kind: "code", language: "python", code: "class Zak:\n    def __init__(self, jmeno):\n        self.jmeno = jmeno" }],
  },
  {
    id: "py-12", courseId: "python", order: 12, title: "Závěrečný projekt",
    durationMin: 60,
    summary: "Vlastní konzolová aplikace — kvíz nebo evidence známek.",
    exerciseIds: [], blocks: [{ kind: "p", text: "Shrnutí celého kurzu ve vlastním projektu." }],
  },
];

/* ---------------------------------------------------------------- web lessons */

const webLessons: Lesson[] = [
  { id: "web-01", courseId: "web", order: 1, title: "Jak funguje web", durationMin: 15, summary: "Prohlížeč, server a HTML.", exerciseIds: [], blocks: [] },
  { id: "web-02", courseId: "web", order: 2, title: "HTML — struktura stránky", durationMin: 20, summary: "Značky, nadpisy, odstavce.", exerciseIds: [], blocks: [] },
  { id: "web-03", courseId: "web", order: 3, title: "Odkazy a obrázky", durationMin: 15, summary: "Propojení stránek.", exerciseIds: [], blocks: [] },
  { id: "web-04", courseId: "web", order: 4, title: "CSS — barvy a písma", durationMin: 25, summary: "První styl stránky.", exerciseIds: [], blocks: [] },
  { id: "web-05", courseId: "web", order: 5, title: "Box model", durationMin: 25, summary: "Okraje, odsazení, rámečky.", exerciseIds: [], blocks: [] },
  { id: "web-06", courseId: "web", order: 6, title: "Flexbox", durationMin: 30, summary: "Rozvržení v řádcích.", exerciseIds: [], blocks: [] },
  { id: "web-07", courseId: "web", order: 7, title: "Responzivní design", durationMin: 30, summary: "Stránka pro mobil i monitor.", exerciseIds: [], blocks: [] },
  { id: "web-08", courseId: "web", order: 8, title: "JavaScript — úvod", durationMin: 30, summary: "Interaktivita na stránce.", exerciseIds: ["ex-web-01"], blocks: [] },
  { id: "web-09", courseId: "web", order: 9, title: "Události a tlačítka", durationMin: 25, summary: "Reakce na kliknutí.", exerciseIds: [], blocks: [] },
  { id: "web-10", courseId: "web", order: 10, title: "Vlastní web — projekt", durationMin: 60, summary: "Osobní stránka od A do Z.", exerciseIds: [], blocks: [] },
  { id: "web-11", courseId: "web", order: 11, title: "Přístupnost", durationMin: 20, summary: "Web pro všechny uživatele.", exerciseIds: [], blocks: [] },
  { id: "web-12", courseId: "web", order: 12, title: "Nasazení webu", durationMin: 20, summary: "Publikace na internetu.", exerciseIds: [], blocks: [] },
];

/* ------------------------------------------------------------ blender lessons */

const blenderLessons: Lesson[] = [
  { id: "b3d-01", courseId: "blender3d", order: 1, title: "Prostředí Blenderu", durationMin: 20, summary: "Navigace a základní operace.", exerciseIds: [], blocks: [] },
  { id: "b3d-02", courseId: "blender3d", order: 2, title: "Modelování — základy", durationMin: 35, summary: "Mesh, vertexy, extrude.", exerciseIds: [], blocks: [] },
  { id: "b3d-03", courseId: "blender3d", order: 3, title: "Modifikátory", durationMin: 30, summary: "Subdivision a mirror.", exerciseIds: [], blocks: [] },
  { id: "b3d-04", courseId: "blender3d", order: 4, title: "Materiály", durationMin: 30, summary: "Barvy a povrchy.", exerciseIds: [], blocks: [] },
  { id: "b3d-05", courseId: "blender3d", order: 5, title: "Textury", durationMin: 35, summary: "Obrazové mapy na modelech.", exerciseIds: [], blocks: [] },
  { id: "b3d-06", courseId: "blender3d", order: 6, title: "Osvětlení", durationMin: 25, summary: "Světla a stíny.", exerciseIds: [], blocks: [] },
  { id: "b3d-07", courseId: "blender3d", order: 7, title: "Kamera a kompozice", durationMin: 25, summary: "Snímání scény.", exerciseIds: [], blocks: [] },
  { id: "b3d-08", courseId: "blender3d", order: 8, title: "Render", durationMin: 30, summary: "Výstup finálního obrázku.", exerciseIds: [], blocks: [] },
  { id: "b3d-09", courseId: "blender3d", order: 9, title: "Animace — úvod", durationMin: 40, summary: "Klíčové snímky.", exerciseIds: [], blocks: [] },
  { id: "b3d-10", courseId: "blender3d", order: 10, title: "Vlastní scéna", durationMin: 60, summary: "Projekt podle zadání.", exerciseIds: [], blocks: [] },
];

/* ------------------------------------------------------------- games lessons */

const gamesLessons: Lesson[] = [
  { id: "gm-01", courseId: "games", order: 1, title: "Co dělá hru hrou?", durationMin: 15, summary: "Herní smyčka a pravidla.", exerciseIds: [], blocks: [] },
  { id: "gm-02", courseId: "games", order: 2, title: "Pygame — okno hry", durationMin: 30, summary: "První herní okénko.", exerciseIds: [], blocks: [] },
  { id: "gm-03", courseId: "games", order: 3, title: "Hráč a pohyb", durationMin: 30, summary: "Ovládání klávesnicí.", exerciseIds: [], blocks: [] },
  { id: "gm-04", courseId: "games", order: 4, title: "Kolize", durationMin: 35, summary: "Detekce průniků objektů.", exerciseIds: [], blocks: [] },
  { id: "gm-05", courseId: "games", order: 5, title: "Skóre a životy", durationMin: 25, summary: "Herní stav.", exerciseIds: [], blocks: [] },
  { id: "gm-06", courseId: "games", order: 6, title: "Nepřátelé", durationMin: 35, summary: "Pohybující se překážky.", exerciseIds: [], blocks: [] },
  { id: "gm-07", courseId: "games", order: 7, title: "Úrovně", durationMin: 35, summary: "Postupná obtížnost.", exerciseIds: [], blocks: [] },
  { id: "gm-08", courseId: "games", order: 8, title: "Zvuk a efekty", durationMin: 25, summary: "Audio v hudbě hry.", exerciseIds: [], blocks: [] },
  { id: "gm-09", courseId: "games", order: 9, title: "Hotová hra", durationMin: 60, summary: "Dokončení a sdílení hry.", exerciseIds: [], blocks: [] },
];

export const DEMO_LESSONS_BY_COURSE: Record<string, Lesson[]> = {
  python: pythonLessons,
  web: webLessons,
  blender3d: blenderLessons,
  games: gamesLessons,
};

/* ------------------------------------------------------------------ exercises */

export const DEMO_EXERCISES: Exercise[] = [
  {
    id: "ex-py-01", courseId: "python", courseName: "Python",
    title: "První výpis do konzole",
    description: [
      "Napiš program, který vypíše přesně tento text:",
      "Ahoj, Vepna!",
      "Použij funkci print() a nezapomeň na uvozovky.",
    ],
    difficulty: "lehka", estimatedMinutes: 5, language: "python",
    starterCode: '# Napiš svůj kód zde\n',
    expectedOutput: "ahoj, vepna!",
    hints: [
      "Funkce se jmenuje print a za ni patří závorky.",
      "Text musí být v uvozovkách: \"…\"",
      "Celý příkaz: print(\"Ahoj, Vepna!\")",
    ],
  },
  {
    id: "ex-py-02", courseId: "python", courseName: "Python",
    title: "Jméno a věk v proměnných",
    description: [
      "Vytvoř proměnnou jmeno s hodnotou \"Lukáš\" a proměnnou vek s hodnotou 14.",
      "Poté obě proměnné vypiš funkcí print() oddělené mezerou.",
      "Očekávaný výstup: Lukáš 14",
    ],
    difficulty: "lehka", estimatedMinutes: 7, language: "python",
    starterCode: "# Vytvoř proměnné a vypiš je\n",
    expectedOutput: "lukáš 14",
    hints: [
      "Textové hodnoty se píší do uvozovek, čísla ne.",
      "print() umí přijmout více hodnot oddělených čárkou.",
      'Řešení: jmeno = "Lukáš"; vek = 14; print(jmeno, vek)',
    ],
  },
  {
    id: "ex-py-03", courseId: "python", courseName: "Python",
    title: "Známka a podmínka",
    description: [
      "Máš proměnnou znamka s hodnotou 1.",
      "Napiš podmínku, která při známce 1 vypíše Výborně! a jinak Nic moc.",
      "Nezapomeň na odsazení čtyřmi mezerami.",
    ],
    difficulty: "stredni", estimatedMinutes: 10, language: "python",
    starterCode: "znamka = 1\n# Dokonči podmínku\n",
    expectedOutput: "výborně!",
    hints: [
      "Porovnání se píše dvěma rovnítky: ==",
      "Větev else nemá žádnou podmínku.",
      "Odsazený blok pod if musí obsahovat print(\"Výborně!\")",
    ],
  },
  {
    id: "ex-py-04", courseId: "python", courseName: "Python",
    title: "Funkce obvod obdélníku",
    description: [
      "Definuj funkci obvod_obdelniku(a, b), která vrátí obvod obdélníku.",
      "Zavolej ji s hodnotami 3 a 5 a výsledek vypiš.",
      "Očekávaný výstup: 16",
    ],
    difficulty: "stredni", estimatedMinutes: 12, language: "python",
    starterCode: "# Definuj funkci a použij ji\n",
    expectedOutput: "16",
    hints: [
      "Obvod obdélníku je 2 · (a + b).",
      "return pošle výsledek ven z funkce.",
      "print(obvod_obdelniku(3, 5)) vypíše 16.",
    ],
  },
  {
    id: "ex-web-01", courseId: "web", courseName: "Web Development",
    title: "Nadpis a odstavec",
    description: [
      "Vytvoř HTML s nadpisem úrovně 1 obsahujícím text Moje stránka.",
      "Pod nadpis přidej odstavec s textem První pokus s HTML.",
    ],
    difficulty: "lehka", estimatedMinutes: 6, language: "html",
    starterCode: "<!-- Dokonči stránku -->\n",
    expectedOutput: "<h1>moje stránka</h1><p>první pokus s html</p>",
    hints: [
      "Nadpis úrovně 1 je značka <h1>.",
      "Odstavec se píše značkou <p>.",
      "Značky se uzavírají lomítkem: </h1>.",
    ],
  },
];
