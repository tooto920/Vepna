"use client";

import { useCallback, useDeferredValue, useEffect, useState } from "react";
import Link from "next/link";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type {
  ApiActor,
  ApiClassInsights,
  ApiClassSubmission,
  ApiStudentProgress,
} from "@/lib/api-client";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  InboxIcon,
  Label,
  ProgressBar,
  SkeletonCard,
} from "@/components/ui";

interface ProgressOverviewProps {
  role: ApiActor["role"];
  classId: string | null;
  refreshKey: number;
}

function formatScore(value: number | null): string {
  return value === null ? "—" : `${value} %`;
}

function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleString("cs-CZ") : "Bez termínu";
}

function stateLabel(state: string): string {
  return {
    NOT_SUBMITTED: "Neodevzdáno",
    SUBMITTED: "Čeká na hodnocení",
    GRADED: "Ohodnoceno",
    RETURNED: "Vráceno k doplnění",
  }[state] ?? state;
}

function errorMessage(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Přehled se nepodařilo načíst. Zkuste to prosím znovu.";
}

function Metric({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <div className="rounded-sm border border-line bg-surface-muted p-4">
      <p className="text-caption font-medium text-ink-600">{label}</p>
      <p className="mt-2 text-h2 font-semibold tabular-nums text-ink-900">{value}</p>
      <p className="mt-1 text-caption text-ink-500">{detail}</p>
    </div>
  );
}

export function ProgressOverview({ role, classId, refreshKey }: ProgressOverviewProps) {
  if (role === "STUDENT") return <StudentProgress refreshKey={refreshKey} />;
  if (role === "TEACHER" || role === "SCHOOL_ADMIN") {
    return <TeacherInsights classId={classId} refreshKey={refreshKey} />;
  }
  return null;
}

function StudentProgress({ refreshKey }: { refreshKey: number }) {
  const [data, setData] = useState<ApiStudentProgress | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiClient.getMyProgress());
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  if (loading) {
    return (
      <section aria-label="Načítání studijního pokroku" className="mt-8 grid gap-4 md:grid-cols-2">
        <SkeletonCard lines={2} />
        <SkeletonCard lines={2} />
      </section>
    );
  }
  if (error) {
    return (
      <section className="mt-8">
        <ErrorState title="Pokrok se nepodařilo načíst" description={error} onRetry={() => void load()} />
      </section>
    );
  }
  if (!data) return null;
  const { summary } = data;

  return (
    <section className="mt-8" aria-labelledby="student-progress-title" data-testid="student-progress">
      <Card>
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <CardHeader
            title={<span id="student-progress-title">Můj studijní pokrok</span>}
            description="Dokončení počítá úlohy s alespoň jedním odevzdáním. Hodnocení sledujeme zvlášť."
          />
          <div className="w-full max-w-md">
            <ProgressBar percent={summary.completion_percent} label="Celkové dokončení úloh" />
          </div>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Metric
            label="Odevzdáno"
            value={`${summary.submitted_assignments}/${summary.total_assignments}`}
            detail={`${summary.missing_assignments} zbývá odevzdat`}
          />
          <Metric
            label="Ohodnoceno"
            value={String(summary.graded_assignments)}
            detail={`${summary.awaiting_grading} čeká na učitele`}
          />
          <Metric
            label="Průměr výsledků"
            value={formatScore(summary.average_score_percent)}
            detail="Jen z ohodnocených posledních pokusů"
          />
          <Metric
            label="K doplnění"
            value={String(summary.returned_assignments)}
            detail="Vrácené poslední pokusy"
          />
        </div>
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <Card>
          <CardHeader title="Co je další" description="Nejbližší neodevzdaná nebo vrácená úloha." />
          {data.next_assignment ? (
            <div className="mt-5 rounded-sm border border-line bg-surface-muted p-4">
              <Badge tone={data.next_assignment.state === "RETURNED" ? "warning" : "neutral"}>
                {stateLabel(data.next_assignment.state)}
              </Badge>
              <h3 className="mt-3 font-semibold text-ink-900">{data.next_assignment.title}</h3>
              <p className="mt-1 text-body-sm text-ink-600">
                {data.next_assignment.course_title} · {data.next_assignment.lesson_title}
              </p>
              <p className="mt-2 text-caption text-ink-500">
                {formatDate(data.next_assignment.due_at)}
              </p>
              <Link
                href={`#assignment-${encodeURIComponent(data.next_assignment.assignment_id)}`}
                className="mt-4 inline-flex min-h-11 items-center text-body-sm font-semibold text-accent-700 underline underline-offset-4"
              >
                Otevřít úlohu
              </Link>
            </div>
          ) : (
            <div className="mt-5">
              <EmptyState
                title="Vše je odevzdané"
                description="Nemáte žádnou publikovanou úlohu, která by čekala na odevzdání nebo doplnění."
                icon={<InboxIcon />}
              />
            </div>
          )}
        </Card>

        <Card>
          <CardHeader title="Pokrok v kurzech" description="Souhrn publikovaných úloh v každém kurzu." />
          {data.courses.length === 0 ? (
            <div className="mt-5">
              <EmptyState title="Zatím bez dat" description="Pokrok se zobrazí po publikování první úlohy." icon={<InboxIcon />} />
            </div>
          ) : (
            <ul className="mt-5 divide-y divide-line">
              {data.courses.map((course) => (
                <li key={course.course_id} className="py-4 first:pt-0 last:pb-0">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="font-medium text-ink-900">{course.course_title}</span>
                    <span className="text-caption text-ink-500">
                      {course.submitted_assignments}/{course.total_assignments} úloh
                    </span>
                  </div>
                  <ProgressBar
                    percent={course.completion_percent}
                    label={`Dokončení kurzu ${course.course_title}`}
                    size="sm"
                    className="mt-3"
                  />
                </li>
              ))}
            </ul>
          )}
          {data.courses_truncated ? <p className="mt-4 text-caption text-ink-500">Zobrazeno prvních 200 kurzů. Souhrn nahoře zahrnuje všechna data.</p> : null}
        </Card>
      </div>

      <Card className="mt-6" padding="none">
        <div className="p-6">
          <CardHeader title="Poslední výsledky" description="Nejnovější hodnocení vašich posledních pokusů." />
        </div>
        {data.recent_results.length === 0 ? (
          <div className="px-6 pb-6">
            <EmptyState title="Zatím bez hodnocení" description="Výsledky se objeví, až učitel ohodnotí odevzdání." icon={<InboxIcon />} />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] border-t border-line text-left text-body-sm">
              <thead className="bg-surface-muted text-caption text-ink-600">
                <tr>
                  <th scope="col" className="px-6 py-3 font-medium">Úloha</th>
                  <th scope="col" className="px-4 py-3 font-medium">Kurz</th>
                  <th scope="col" className="px-4 py-3 font-medium">Výsledek</th>
                  <th scope="col" className="px-6 py-3 font-medium">Zpětná vazba</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.recent_results.map((result) => (
                  <tr key={result.assignment_id}>
                    <th scope="row" className="px-6 py-4 font-medium text-ink-900">{result.title}</th>
                    <td className="px-4 py-4 text-ink-600">{result.course_title}</td>
                    <td className="px-4 py-4 font-semibold tabular-nums text-ink-900">{formatScore(result.score_percent)}</td>
                    <td className="max-w-sm px-6 py-4 text-ink-600">{result.feedback ?? "Bez slovní zpětné vazby"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </section>
  );
}

function TeacherInsights({ classId, refreshKey }: { classId: string | null; refreshKey: number }) {
  const [insights, setInsights] = useState<ApiClassInsights | null>(null);
  const [submissions, setSubmissions] = useState<ApiClassSubmission[]>([]);
  const [loading, setLoading] = useState(false);
  const [submissionsLoading, setSubmissionsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<"" | "SUBMITTED" | "GRADED" | "RETURNED">("");
  const [courseId, setCourseId] = useState("");
  const [assignmentId, setAssignmentId] = useState("");
  const [sort, setSort] = useState<"NEWEST" | "OLDEST" | "STUDENT" | "SCORE">("NEWEST");
  const deferredSearch = useDeferredValue(search.trim());

  const loadInsights = useCallback(async () => {
    if (!classId) {
      setInsights(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      setInsights(await apiClient.getClassInsights(classId));
    } catch (requestError) {
      setError(errorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }, [classId]);

  useEffect(() => {
    void loadInsights();
  }, [loadInsights, refreshKey]);

  useEffect(() => {
    if (!classId) {
      setSubmissions([]);
      return;
    }
    let current = true;
    setSubmissionsLoading(true);
    void apiClient
      .getClassSubmissions(classId, {
        q: deferredSearch || undefined,
        courseId: courseId || undefined,
        assignmentId: assignmentId || undefined,
        status: status || undefined,
        sort,
        limit: 50,
      })
      .then((items) => {
        if (current) setSubmissions(items);
      })
      .catch((requestError: unknown) => {
        if (current) setError(errorMessage(requestError));
      })
      .finally(() => {
        if (current) setSubmissionsLoading(false);
      });
    return () => {
      current = false;
    };
  }, [assignmentId, classId, courseId, deferredSearch, refreshKey, sort, status]);

  if (!classId) return null;
  if (loading && !insights) {
    return (
      <section aria-label="Načítání přehledu třídy" className="mt-8 grid gap-4 md:grid-cols-2">
        <SkeletonCard lines={2} />
        <SkeletonCard lines={2} />
      </section>
    );
  }
  if (error && !insights) {
    return (
      <section className="mt-8">
        <ErrorState title="Přehled třídy se nepodařilo načíst" description={error} onRetry={() => void loadInsights()} />
      </section>
    );
  }
  if (!insights) return null;

  return (
    <section className="mt-8" aria-labelledby="class-insights-title" data-testid="class-insights">
      <Card>
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <CardHeader
            title={<span id="class-insights-title">Přehled třídy {insights.class_name}</span>}
            description="Aktivní studenti a jejich poslední pokusy v publikovaných úlohách."
          />
          <div className="w-full max-w-md">
            <ProgressBar percent={insights.completion_percent} label={`Dokončení třídy ${insights.class_name}`} />
          </div>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Metric label="Studenti" value={String(insights.student_count)} detail={`${insights.published_assignment_count} publikovaných úloh`} />
          <Metric label="Odevzdáno" value={String(insights.submitted_assignments)} detail={`${insights.expected_submissions} očekávaných · ${insights.missing_assignments} chybí`} />
          <Metric label="K hodnocení" value={String(insights.awaiting_grading)} detail="Poslední pokusy čekající na kontrolu" />
          <Metric label="Průměr" value={formatScore(insights.average_score_percent)} detail={`${insights.graded_assignments} ohodnocených pokusů`} />
        </div>
      </Card>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card padding="none">
          <div className="p-6"><CardHeader title="Úlohy" description="Dokončení a stav hodnocení po jednotlivých úlohách." /></div>
          {insights.assignments.length === 0 ? (
            <div className="px-6 pb-6"><EmptyState title="Zatím bez publikovaných úloh" description="Přehled se naplní po publikování první úlohy." icon={<InboxIcon />} /></div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[600px] border-t border-line text-left text-body-sm">
                <thead className="bg-surface-muted text-caption text-ink-600"><tr><th scope="col" className="px-6 py-3 font-medium">Úloha</th><th scope="col" className="px-4 py-3 font-medium">Dokončení</th><th scope="col" className="px-6 py-3 font-medium">Stav</th></tr></thead>
                <tbody className="divide-y divide-line">
                  {insights.assignments.map((assignment) => (
                    <tr key={assignment.assignment_id}>
                      <th scope="row" className="px-6 py-4"><span className="block font-medium text-ink-900">{assignment.title}</span><span className="text-caption font-normal text-ink-500">{assignment.course_title}</span></th>
                      <td className="min-w-48 px-4 py-4"><ProgressBar percent={assignment.completion_percent} label={`Dokončení úlohy ${assignment.title}`} size="sm" /></td>
                      <td className="px-6 py-4 text-ink-600">{assignment.grading_backlog} k hodnocení · {assignment.missing_count} chybí</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card padding="none">
          <div className="p-6"><CardHeader title="Studenti" description="Souhrn bez zpřístupnění soukromých dat jiné třídy." /></div>
          {insights.students.length === 0 ? (
            <div className="px-6 pb-6"><EmptyState title="Třída nemá aktivní studenty" description="Přidejte studenty do třídy, aby bylo možné sledovat pokrok." icon={<InboxIcon />} /></div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] border-t border-line text-left text-body-sm">
                <thead className="bg-surface-muted text-caption text-ink-600"><tr><th scope="col" className="px-6 py-3 font-medium">Student</th><th scope="col" className="px-4 py-3 font-medium">Dokončení</th><th scope="col" className="px-6 py-3 font-medium">Průměr</th></tr></thead>
                <tbody className="divide-y divide-line">
                  {insights.students.map((student) => (
                    <tr key={student.student_user_id}>
                      <th scope="row" className="px-6 py-4 font-medium text-ink-900">{student.student_name}</th>
                      <td className="min-w-48 px-4 py-4"><ProgressBar percent={student.completion_percent} label={`Dokončení studenta ${student.student_name}`} size="sm" /></td>
                      <td className="px-6 py-4 font-medium tabular-nums text-ink-700">{formatScore(student.average_score_percent)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <Card className="mt-6" padding="none">
        <div className="p-6">
          <CardHeader title="Poslední odevzdání" description="Vyhledávání a řazení probíhá na serveru a vrací nejvýše 50 výsledků." />
          <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_12rem_12rem_12rem_12rem]">
            <div>
              <Label htmlFor="submission-search">Student nebo úloha</Label>
              <input id="submission-search" type="search" maxLength={100} value={search} onChange={(event) => setSearch(event.target.value)} className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900 outline-none focus:border-accent-700" placeholder="Hledat…" />
            </div>
            <div>
              <Label htmlFor="submission-course">Kurz</Label>
              <select id="submission-course" value={courseId} onChange={(event) => { setCourseId(event.target.value); setAssignmentId(""); }} className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900">
                <option value="">Všechny kurzy</option>
                {insights.courses.map((course) => <option key={course.course_id} value={course.course_id}>{course.course_title}</option>)}
              </select>
            </div>
            <div>
              <Label htmlFor="submission-assignment">Úloha</Label>
              <select id="submission-assignment" value={assignmentId} onChange={(event) => setAssignmentId(event.target.value)} className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900">
                <option value="">Všechny úlohy</option>
                {insights.assignments.filter((assignment) => !courseId || assignment.course_id === courseId).map((assignment) => <option key={assignment.assignment_id} value={assignment.assignment_id}>{assignment.title}</option>)}
              </select>
            </div>
            <div>
              <Label htmlFor="submission-status">Stav</Label>
              <select id="submission-status" value={status} onChange={(event) => setStatus(event.target.value as typeof status)} className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900">
                <option value="">Všechny stavy</option><option value="SUBMITTED">K hodnocení</option><option value="GRADED">Ohodnoceno</option><option value="RETURNED">Vráceno</option>
              </select>
            </div>
            <div>
              <Label htmlFor="submission-sort">Řazení</Label>
              <select id="submission-sort" value={sort} onChange={(event) => setSort(event.target.value as typeof sort)} className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900">
                <option value="NEWEST">Nejnovější</option><option value="OLDEST">Nejstarší</option><option value="STUDENT">Podle studenta</option><option value="SCORE">Podle výsledku</option>
              </select>
            </div>
          </div>
        </div>
        {submissionsLoading ? (
          <div className="border-t border-line p-6" aria-live="polite"><SkeletonCard lines={3} /></div>
        ) : submissions.length === 0 ? (
          <div className="border-t border-line p-6"><EmptyState title="Žádná odpovídající odevzdání" description="Změňte filtr, nebo vyčkejte na první odevzdání studentů." icon={<InboxIcon />} /></div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] border-t border-line text-left text-body-sm">
              <thead className="bg-surface-muted text-caption text-ink-600"><tr><th scope="col" className="px-6 py-3 font-medium">Student</th><th scope="col" className="px-4 py-3 font-medium">Úloha</th><th scope="col" className="px-4 py-3 font-medium">Stav</th><th scope="col" className="px-4 py-3 font-medium">Výsledek</th><th scope="col" className="px-6 py-3 font-medium">Odevzdáno</th></tr></thead>
              <tbody className="divide-y divide-line">
                {submissions.map((submission) => (
                  <tr key={submission.submission_id}>
                    <th scope="row" className="px-6 py-4 font-medium text-ink-900">{submission.student_name}</th>
                    <td className="px-4 py-4"><span className="block text-ink-900">{submission.assignment_title}</span><span className="text-caption text-ink-500">{submission.course_title}</span></td>
                    <td className="px-4 py-4"><Badge tone={submission.status === "GRADED" ? "success" : submission.status === "RETURNED" ? "warning" : "neutral"}>{stateLabel(submission.status)}</Badge></td>
                    <td className="px-4 py-4 font-medium tabular-nums text-ink-700">{formatScore(submission.score_percent)}</td>
                    <td className="px-6 py-4 text-ink-600">{formatDate(submission.submitted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {error ? <div className="border-t border-line p-6"><p role="alert" className="text-body-sm text-danger">{error}</p><Button type="button" variant="secondary" size="sm" className="mt-3" onClick={() => void loadInsights()}>Zkusit znovu</Button></div> : null}
      </Card>
      {insights.courses_truncated || insights.assignments_truncated || insights.students_truncated ? (
        <p className="mt-4 text-caption text-ink-500">
          Detailní seznamy jsou omezené na prvních 200 položek; souhrnné hodnoty zahrnují celou autorizovanou třídu.
        </p>
      ) : null}
    </section>
  );
}
