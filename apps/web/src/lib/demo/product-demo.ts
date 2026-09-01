export type DemoRole = "student" | "teacher" | "admin";

export interface DemoAccount {
  role: DemoRole;
  label: string;
  name: string;
  initials: string;
  context: string;
  headline: string;
  subline: string;
  metrics: { label: string; value: string; detail: string; tone?: "positive" | "warning" }[];
}

export const DEMO_ACCOUNTS: Record<DemoRole, DemoAccount> = {
  student: {
    role: "student",
    label: "Student",
    name: "Eliška Novotná",
    initials: "EN",
    context: "8.B · ZŠ Komenského, Brno",
    headline: "Dobré odpoledne, Eliško.",
    subline: "Python ti jde. Dnes navážeme funkcemi a jedním krátkým procvičením.",
    metrics: [
      { label: "Týdenní série", value: "12 dní", detail: "+3 dny tento týden", tone: "positive" },
      { label: "Dokončeno", value: "34 / 48", detail: "71 % kurzu" },
      { label: "Úspěšnost", value: "86 %", detail: "+7 % od ledna", tone: "positive" },
    ],
  },
  teacher: {
    role: "teacher",
    label: "Učitel",
    name: "Mgr. Petra Svobodová",
    initials: "PS",
    context: "Informatika · 8.B a 9.A",
    headline: "Třída 8.B drží tempo.",
    subline: "Tři odevzdání čekají na kontrolu, pět studentů potřebuje podporu u cyklů.",
    metrics: [
      { label: "Aktivní tento týden", value: "27 / 29", detail: "93 % třídy", tone: "positive" },
      { label: "Čeká na kontrolu", value: "3", detail: "nejstarší 42 min", tone: "warning" },
      { label: "Průměrný pokrok", value: "74 %", detail: "+6 % za měsíc", tone: "positive" },
    ],
  },
  admin: {
    role: "admin",
    label: "Vedení školy",
    name: "RNDr. Jan Dvořák",
    initials: "JD",
    context: "Ředitel · ZŠ Komenského, Brno",
    headline: "Výuka je stabilní napříč školou.",
    subline: "Zapojení roste třetí měsíc. Kapacita licence vystačí pro plánované deváté třídy.",
    metrics: [
      { label: "Aktivní studenti", value: "184", detail: "z 212 celkem", tone: "positive" },
      { label: "Využití licence", value: "76 %", detail: "66 míst volných" },
      { label: "Dokončené lekce", value: "1 428", detail: "+18 % za měsíc", tone: "positive" },
    ],
  },
};

export const WEEKLY_ACTIVITY = [42, 58, 51, 68, 63, 76, 72, 84, 79, 88, 86, 93];

export const STUDENT_ASSIGNMENTS = [
  { title: "Funkce a návratové hodnoty", course: "Python · 8.B", due: "Dnes, 18:00", status: "Rozpracováno" },
  { title: "Responzivní vizitka", course: "Web · 8.B", due: "Pátek", status: "Nové" },
  { title: "Datový kvíz", course: "Python · 8.B", due: "20. března", status: "Naplánováno" },
];

export const TEACHER_SUBMISSIONS = [
  { student: "Adam Král", task: "Cyklus for v praxi", time: "před 8 min", score: "92 %" },
  { student: "Tereza Veselá", task: "Seznam nákupů", time: "před 17 min", score: "Čeká" },
  { student: "Matěj Urban", task: "Vlastní funkce", time: "před 42 min", score: "78 %" },
  { student: "Sára Jelínková", task: "Cyklus for v praxi", time: "před 1 h", score: "88 %" },
];

export const CLASS_PROGRESS = [
  { name: "8.B", students: 29, progress: 74, activity: "93 %" },
  { name: "9.A", students: 26, progress: 81, activity: "88 %" },
  { name: "7.C", students: 24, progress: 62, activity: "79 %" },
  { name: "6.A", students: 27, progress: 48, activity: "71 %" },
];

export const NOTIFICATIONS = [
  { title: "8.B dokončila milník", detail: "80 % třídy zvládlo práci se seznamy.", time: "před 14 min" },
  { title: "Nová aktivita učitele", detail: "Petr Kadlec publikoval kurz Základy webu.", time: "před 2 h" },
  { title: "Týdenní report je připraven", detail: "Zapojení školy vzrostlo o 4,2 %.", time: "včera" },
];
