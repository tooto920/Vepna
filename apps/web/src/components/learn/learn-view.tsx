"use client";

import { FormEvent, useCallback, useDeferredValue, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type {
  ApiActor,
  ApiAssignment,
  ApiClass,
  ApiCourse,
  ApiLesson,
  ApiOrganization,
  ApiStudent,
  ApiSubmission,
} from "@/lib/api-client";
import { AdminActions, TeacherActions } from "@/components/learn/workspace-actions";
import { ProgressOverview } from "@/components/learn/progress-overview";
import { WorkspaceNav } from "@/components/shell/workspace-nav";
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, InboxIcon, Label, SkeletonCard, TextField, buttonStyles } from "@/components/ui";

const ROLE_LABELS: Record<Exclude<ApiActor["role"], null>, string> = {
  STUDENT: "Student",
  TEACHER: "Učitel",
  SCHOOL_ADMIN: "Správce školy",
  PLATFORM_ADMIN: "Platformní správce",
};

interface ViewError {
  message: string;
  status: number | null;
}

function getViewError(error: unknown): ViewError {
  return error instanceof ApiClientError
    ? { message: error.message, status: error.status }
    : { message: "Data se nepodařilo načíst. Zkuste to prosím znovu.", status: null };
}

function initialQueryValue(name: string): string {
  return typeof window === "undefined" ? "" : new URLSearchParams(window.location.search).get(name) ?? "";
}

export function LearnView() {
  const router = useRouter();
  const [actor, setActor] = useState<ApiActor | null>(null);
  const [organization, setOrganization] = useState<ApiOrganization | null>(null);
  const [classes, setClasses] = useState<ApiClass[]>([]);
  const [courses, setCourses] = useState<ApiCourse[]>([]);
  const [selectedClassId, setSelectedClassId] = useState<string | null>(() => initialQueryValue("class") || null);
  const [selectedCourseId, setSelectedCourseId] = useState<string | null>(() => initialQueryValue("course") || null);
  const [students, setStudents] = useState<ApiStudent[]>([]);
  const [assignments, setAssignments] = useState<ApiAssignment[]>([]);
  const [lessons, setLessons] = useState<ApiLesson[]>([]);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<ViewError | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [loggingOut, setLoggingOut] = useState(false);
  const [progressRevision, setProgressRevision] = useState(0);
  const [assignmentSearch, setAssignmentSearch] = useState(() => initialQueryValue("assignment_q"));
  const [assignmentCourseId, setAssignmentCourseId] = useState(() => initialQueryValue("assignment_course"));
  const [assignmentState, setAssignmentState] = useState(() => initialQueryValue("assignment_state"));
  const [assignmentSort, setAssignmentSort] = useState<"DUE" | "NEWEST" | "OLDEST" | "TITLE" | "STATUS">(() => {
    const value = initialQueryValue("assignment_sort");
    return ["NEWEST", "OLDEST", "TITLE", "STATUS"].includes(value)
      ? value as "NEWEST" | "OLDEST" | "TITLE" | "STATUS"
      : "DUE";
  });
  const deferredAssignmentSearch = useDeferredValue(assignmentSearch.trim());

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [nextActor, nextOrganization, nextClasses, nextCourses] = await Promise.all([
        apiClient.getMe(),
        apiClient.getOrganization(),
        apiClient.getClasses(),
        apiClient.getCourses(),
      ]);
      setActor(nextActor);
      setOrganization(nextOrganization);
      setClasses(nextClasses);
      setCourses(nextCourses);
      setSelectedClassId((current) => current && nextClasses.some((item) => item.id === current) ? current : nextClasses[0]?.id ?? null);
      setSelectedCourseId((current) => current && nextCourses.some((item) => item.id === current) ? current : nextCourses[0]?.id ?? null);
    } catch (requestError) {
      setError(getViewError(requestError));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (!selectedClassId) {
      setStudents([]);
      setAssignments([]);
      return;
    }
    let current = true;
    setDetailLoading(true);
    setDetailError(null);
    void Promise.all([
      apiClient.getClassStudents(selectedClassId),
      apiClient.getAssignments(selectedClassId, {
        q: deferredAssignmentSearch || undefined,
        courseId: assignmentCourseId || undefined,
        state: assignmentState
          ? assignmentState as "NOT_SUBMITTED" | "SUBMITTED" | "GRADED" | "RETURNED" | "DRAFT" | "PUBLISHED"
          : undefined,
        sort: assignmentSort,
      }),
    ])
      .then(([nextStudents, nextAssignments]) => {
        if (!current) return;
        setStudents(nextStudents);
        setAssignments(nextAssignments);
      })
      .catch((requestError: unknown) => {
        if (!current) return;
        const nextError = getViewError(requestError);
        if (nextError.status === 401) setError(nextError);
        else setDetailError(nextError.message);
      })
      .finally(() => {
        if (current) setDetailLoading(false);
      });
    return () => {
      current = false;
    };
  }, [assignmentCourseId, assignmentSort, assignmentState, deferredAssignmentSearch, selectedClassId]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const values = {
      class: selectedClassId ?? "",
      course: selectedCourseId ?? "",
      assignment_q: deferredAssignmentSearch,
      assignment_course: assignmentCourseId,
      assignment_state: assignmentState,
      assignment_sort: assignmentSort === "DUE" ? "" : assignmentSort,
    };
    for (const [key, value] of Object.entries(values)) {
      if (value) params.set(key, value);
      else params.delete(key);
    }
    const query = params.toString();
    const nextUrl = `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`;
    window.history.replaceState(window.history.state, "", nextUrl);
  }, [assignmentCourseId, assignmentSort, assignmentState, deferredAssignmentSearch, selectedClassId, selectedCourseId]);

  useEffect(() => {
    if (!selectedCourseId) {
      setLessons([]);
      return;
    }
    let current = true;
    setDetailLoading(true);
    setDetailError(null);
    void apiClient
      .getLessons(selectedCourseId)
      .then((nextLessons) => {
        if (current) setLessons(nextLessons);
      })
      .catch((requestError: unknown) => {
        if (!current) return;
        const nextError = getViewError(requestError);
        if (nextError.status === 401) setError(nextError);
        else setDetailError(nextError.message);
      })
      .finally(() => {
        if (current) setDetailLoading(false);
      });
    return () => {
      current = false;
    };
  }, [selectedCourseId]);

  if (loading) {
    return (
      <div className="container-page py-12">
        <SkeletonCard lines={2} />
        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <SkeletonCard />
          <SkeletonCard />
        </div>
      </div>
    );
  }

  if (error) {
    const unauthorized = error.status === 401;
    return (
      <div className="container-page py-12">
        <ErrorState
          title={unauthorized ? "Přihlášení je potřeba" : "Výuku se nepodařilo načíst"}
          description={
            unauthorized
              ? "Vaše přihlášení chybí nebo vypršelo. Přihlaste se znovu."
              : error.message
          }
          onRetry={unauthorized ? undefined : () => void loadOverview()}
        />
        {unauthorized ? (
          <Link href="/login" className="mt-4 inline-flex text-body-sm font-medium text-accent-700 underline">
            Přejít na přihlášení
          </Link>
        ) : null}
      </div>
    );
  }

  if (!actor || !organization) return null;
  const isStudent = actor.role === "STUDENT";
  const selectedClass = classes.find((item) => item.id === selectedClassId);
  const selectedCourse = courses.find((item) => item.id === selectedCourseId);

  async function refreshRoster() {
    if (!selectedClassId) return;
    setStudents(await apiClient.getClassStudents(selectedClassId));
  }

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await apiClient.logout();
    } finally {
      router.replace("/login?reason=logged-out");
      router.refresh();
    }
  }

  return (
    <div className="container-page py-10 md:py-14">
      <WorkspaceNav active="learn" role={actor.role ?? undefined} platformOperator={actor.platform_operator} />
      <header className="flex flex-col gap-6 border-b border-line pb-8 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-caption font-semibold uppercase tracking-wider text-accent-700">
            {actor.role ? ROLE_LABELS[actor.role] : "Platformový operátor"} · {organization.name}
          </p>
          <h1 className="mt-3 text-h1 font-semibold text-ink-900">Výukový prostor</h1>
          <p className="mt-3 max-w-2xl text-body text-ink-600">
            Třídy, lekce a úlohy načtené z databáze školy. Přístup je omezený podle
            vaší role a členství.
          </p>
          {actor.expires_at ? (
            <p className="mt-3 text-caption text-ink-500">
              Nejpozdější konec přihlášení: {new Date(actor.expires_at).toLocaleString("cs-CZ")}
            </p>
          ) : null}
        </div>
        <Button
          type="button"
          variant="secondary"
          loading={loggingOut}
          onClick={() => void handleLogout()}
        >
          Odhlásit se
        </Button>
      </header>

      {actor.role === "SCHOOL_ADMIN" ? (
        <div className="mt-8">
          <AdminActions
            selectedClassId={selectedClassId}
            students={students}
            onClassCreated={(schoolClass) => {
              setClasses((current) => [...current, schoolClass]);
              setSelectedClassId(schoolClass.id);
            }}
            onRosterChanged={refreshRoster}
          />
        </div>
      ) : null}

      {actor.role === "TEACHER" ? (
        <div className="mt-8">
          <TeacherActions
            selectedClassId={selectedClassId}
            selectedCourseId={selectedCourseId}
            courses={courses}
            lessons={lessons}
            onCourseCreated={(course) => {
              setCourses((current) => [...current, course]);
              setSelectedCourseId(course.id);
              setLessons([]);
            }}
            onLessonCreated={(lesson) => setLessons((current) => [...current, lesson])}
            onAssignmentCreated={(assignment) => setAssignments((current) => [...current, assignment])}
          />
        </div>
      ) : null}

      <ProgressOverview
        role={actor.role}
        classId={selectedClassId}
        refreshKey={progressRevision}
      />

      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <section aria-labelledby="classes-title">
          <Card>
            <CardHeader
              title={<span id="classes-title">{isStudent ? "Moje třída" : "Třídy"}</span>}
              description={isStudent ? "Třída a úkoly, ke kterým máte přístup." : "Jen třídy této organizace."}
            />
            {classes.length === 0 ? (
              <div className="mt-6"><EmptyState title="Zatím bez tříd" description="Správce školy zatím nevytvořil žádnou aktivní třídu." icon={<InboxIcon />} /></div>
            ) : (
              <ul className="mt-5 flex flex-col gap-2" role="list">
                {classes.map((schoolClass) => (
                  <li key={schoolClass.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedClassId(schoolClass.id)}
                      aria-pressed={selectedClassId === schoolClass.id}
                      className={`flex min-h-11 w-full items-center justify-between rounded-sm border px-4 py-3 text-left transition-colors ${selectedClassId === schoolClass.id ? "border-accent-700 bg-accent-50" : "border-line-strong hover:bg-surface-muted"}`}
                    >
                      <span>
                        <span className="block font-medium text-ink-900">{schoolClass.name}</span>
                        <span className="block text-caption text-ink-500">{schoolClass.academic_year}</span>
                      </span>
                      <span className="text-caption text-ink-600">{schoolClass.student_count} žáků</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card className="mt-6">
            <CardHeader title="Lekce" description={selectedCourse?.title ?? "Vyberte kurz"} />
            {courses.length === 0 ? (
              <div className="mt-6"><EmptyState title="Zatím bez kurzů" description="Kurz a jeho lekce se objeví po vytvoření učitelem." icon={<InboxIcon />} /></div>
            ) : (
              <>
                <div className="mt-5 flex flex-wrap gap-2" role="tablist" aria-label="Kurzy">
                  {courses.map((course) => (
                    <button
                      key={course.id}
                      type="button"
                      role="tab"
                      aria-selected={selectedCourseId === course.id}
                      onClick={() => setSelectedCourseId(course.id)}
                      className={`min-h-11 rounded-sm border px-3 text-body-sm font-medium ${selectedCourseId === course.id ? "border-accent-700 bg-accent-50 text-accent-800" : "border-line-strong text-ink-700 hover:bg-surface-muted"}`}
                    >
                      {course.title}
                    </button>
                  ))}
                </div>
                <div className="mt-5 flex flex-col gap-3">
                  {lessons.length === 0 ? <p className="text-body-sm text-ink-500">Tento kurz zatím nemá lekce.</p> : lessons.map((lesson) => (
                    <div key={lesson.id} className="rounded-sm border border-line bg-surface-muted px-4 py-3">
                      <p className="font-medium text-ink-900">{lesson.position}. {lesson.title}</p>
                      <p className="mt-1 text-body-sm text-ink-600">{lesson.summary || "Lekce bez popisu"} · {lesson.estimated_minutes} min</p>
                    </div>
                  ))}
                </div>
              </>
            )}
          </Card>
        </section>

        <section aria-labelledby="assignments-title">
          <Card>
            <CardHeader
              title={<span id="assignments-title">Úlohy a odevzdání</span>}
              description={selectedClass ? `${selectedClass.name} · ${assignments.length} úloh` : "Vyberte třídu"}
            />
            {selectedClassId ? (
              <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                <div>
                  <Label htmlFor="assignment-search">Hledat úlohu</Label>
                  <input
                    id="assignment-search"
                    type="search"
                    maxLength={100}
                    value={assignmentSearch}
                    onChange={(event) => setAssignmentSearch(event.target.value)}
                    className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900 outline-none focus:border-accent-700"
                    placeholder="Název úlohy nebo lekce…"
                  />
                </div>
                <div>
                  <Label htmlFor="assignment-course">Kurz</Label>
                  <select
                    id="assignment-course"
                    value={assignmentCourseId}
                    onChange={(event) => setAssignmentCourseId(event.target.value)}
                    className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900"
                  >
                    <option value="">Všechny kurzy</option>
                    {courses.map((course) => <option key={course.id} value={course.id}>{course.title}</option>)}
                  </select>
                </div>
                <div>
                  <Label htmlFor="assignment-state">Stav</Label>
                  <select
                    id="assignment-state"
                    value={assignmentState}
                    onChange={(event) => setAssignmentState(event.target.value)}
                    className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900"
                  >
                    <option value="">Všechny stavy</option>
                    {isStudent ? (
                      <>
                        <option value="NOT_SUBMITTED">Neodevzdáno</option>
                        <option value="SUBMITTED">Čeká na hodnocení</option>
                        <option value="GRADED">Ohodnoceno</option>
                        <option value="RETURNED">Vráceno</option>
                      </>
                    ) : (
                      <>
                        <option value="DRAFT">Koncepty</option>
                        <option value="PUBLISHED">Publikované</option>
                      </>
                    )}
                  </select>
                </div>
                <div>
                  <Label htmlFor="assignment-sort">Řazení</Label>
                  <select
                    id="assignment-sort"
                    value={assignmentSort}
                    onChange={(event) => setAssignmentSort(event.target.value as typeof assignmentSort)}
                    className="mt-2 h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900"
                  >
                    <option value="DUE">Podle termínu</option>
                    <option value="NEWEST">Nejnovější</option>
                    <option value="OLDEST">Nejstarší</option>
                    <option value="TITLE">Podle názvu</option>
                    <option value="STATUS">Podle stavu</option>
                  </select>
                </div>
              </div>
            ) : null}
            {detailError ? <div className="mt-6"><ErrorState description={detailError} /></div> : null}
            {!detailError && !selectedClassId ? <div className="mt-6"><EmptyState title="Vyberte třídu" description="Po výběru třídy se zobrazí její úlohy a studenti." icon={<InboxIcon />} /></div> : null}
            {!detailError && selectedClassId && !detailLoading && assignments.length === 0 ? <div className="mt-6"><EmptyState title="Zatím bez úloh" description="Úlohy se objeví po přiřazení lekce ke třídě." icon={<InboxIcon />} /></div> : null}
            {detailLoading ? <div className="mt-6"><SkeletonCard lines={4} /></div> : null}
            {!detailError && !detailLoading && assignments.length > 0 ? (
              <div className="mt-6 flex flex-col gap-4">
                {assignments.map((assignment) => (
                  <AssignmentCard
                    key={assignment.id}
                    assignment={assignment}
                    isStudent={isStudent}
                    onPublished={(published) => {
                      setAssignments((current) => current.map((item) => item.id === published.id ? published : item));
                      setProgressRevision((current) => current + 1);
                    }}
                    onProgressChanged={() => setProgressRevision((current) => current + 1)}
                  />
                ))}
              </div>
            ) : null}
          </Card>

          {!isStudent && selectedClassId ? (
            <Card className="mt-6">
              <CardHeader title="Studenti ve třídě" description="Roster je omezený na vaši organizaci a přiřazené třídy." />
              {students.length === 0 ? <div className="mt-6"><EmptyState title="Zatím bez studentů" description="Do této třídy nebyl přidán žádný aktivní student." icon={<InboxIcon />} /></div> : <ul className="mt-5 divide-y divide-line">{students.map((student) => <li key={student.id} className="flex items-center justify-between py-3 text-body-sm"><span className="font-medium text-ink-900">{student.display_name}</span><span className="text-ink-500">{student.email}</span></li>)}</ul>}
            </Card>
          ) : null}
        </section>
      </div>
    </div>
  );
}

function AssignmentCard({
  assignment,
  isStudent,
  onPublished,
  onProgressChanged,
}: {
  assignment: ApiAssignment;
  isStudent: boolean;
  onPublished: (assignment: ApiAssignment) => void;
  onProgressChanged: () => void;
}) {
  const [code, setCode] = useState("");
  const [submission, setSubmission] = useState<ApiSubmission | null>(null);
  const [submissions, setSubmissions] = useState<ApiSubmission[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit() {
    if (!code.trim()) {
      setError("Napište nejdříve řešení.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const created = await apiClient.submit(assignment.id, code);
      setSubmission(created);
      setSubmissions((current) => [...current, created]);
      onProgressChanged();
    } catch (requestError) {
      setError(getViewError(requestError).message);
    } finally {
      setLoading(false);
    }
  }

  async function loadSubmissions() {
    setLoading(true);
    setError(null);
    try {
      setSubmissions(await apiClient.getSubmissions(assignment.id));
    } catch (requestError) {
      setError(getViewError(requestError).message);
    } finally {
      setLoading(false);
    }
  }

  async function publishAssignment() {
    setLoading(true);
    setError(null);
    try {
      onPublished(await apiClient.publishAssignment(assignment.id));
    } catch (requestError) {
      setError(getViewError(requestError).message);
    } finally {
      setLoading(false);
    }
  }

  const latestSubmission = submissions.at(-1) ?? submission ?? assignment.latest_submission;
  const feedbackMessage = latestSubmission?.feedback?.message;

  return (
    <article id={`assignment-${assignment.id}`} className="scroll-mt-24 rounded-md border border-line bg-surface-muted p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-caption font-semibold uppercase tracking-wider text-accent-700">{assignment.lesson_title}</p>
        <Badge tone={assignment.status === "PUBLISHED" ? "success" : "warning"}>
          {assignment.status === "PUBLISHED" ? "Publikováno" : "Koncept"}
        </Badge>
      </div>
      <h3 className="mt-2 text-h3 font-semibold text-ink-900">{assignment.title}</h3>
      <p className="mt-2 text-body-sm text-ink-600">{assignment.instructions || "Bez doplňujících instrukcí."}</p>
      {assignment.due_at ? <p className="mt-2 text-caption text-ink-500">Termín: {new Date(assignment.due_at).toLocaleString("cs-CZ")}</p> : null}
      <Link
        href={`/tutor?assignment=${encodeURIComponent(assignment.id)}`}
        className={buttonStyles({ variant: "ghost", size: "sm", className: "mt-3" })}
      >
        Probrat s AI Tutorem
      </Link>
      {isStudent ? (
        <div className="mt-5">
          <Label htmlFor={`submission-${assignment.id}`}>Vaše řešení</Label>
          <textarea id={`submission-${assignment.id}`} value={code} onChange={(event) => setCode(event.target.value)} maxLength={65536} rows={6} className="mt-2 w-full rounded-sm border border-line-strong bg-surface p-3 font-mono text-body-sm text-ink-900 outline-none focus:border-accent-700" placeholder="Napište kód…" />
          {error ? <p role="alert" className="mt-2 text-caption font-medium text-danger">{error}</p> : null}
          <div className="mt-3 flex items-center gap-3">
            <Button type="button" onClick={() => void handleSubmit()} loading={loading}>Odevzdat řešení</Button>
            {submission ? <span role="status" className="text-body-sm text-success">Odevzdání č. {submission.attempt_no} přijato</span> : null}
          </div>
          {latestSubmission ? (
            <div className="mt-4 rounded-sm border border-line bg-surface p-4" data-testid={`submission-status-${assignment.id}`}>
              <p className="font-medium text-ink-900">Stav: {latestSubmission.status === "GRADED" ? "Ohodnoceno" : latestSubmission.status === "RETURNED" ? "Vráceno k doplnění" : "Odevzdáno"}</p>
              {latestSubmission.score_percent !== null ? <p className="mt-1 text-body-sm text-ink-700">Výsledek: {latestSubmission.score_percent} %</p> : null}
              {typeof feedbackMessage === "string" ? <p className="mt-2 text-body-sm text-ink-600">Zpětná vazba: {feedbackMessage}</p> : null}
            </div>
          ) : null}
        </div>
      ) : (
        <div className="mt-5">
          <div className="flex flex-wrap gap-3">
            {assignment.status === "DRAFT" ? <Button type="button" onClick={() => void publishAssignment()} loading={loading} data-testid={`publish-${assignment.id}`}>Publikovat úlohu</Button> : null}
            <Button type="button" variant="secondary" onClick={() => void loadSubmissions()} loading={loading}>Načíst odevzdání</Button>
          </div>
          {error ? <p role="alert" className="mt-2 text-caption font-medium text-danger">{error}</p> : null}
          {submissions.length > 0 ? <ul className="mt-4 divide-y divide-line">{submissions.map((item) => <li key={item.id} className="py-4"><div className="flex items-center justify-between gap-3 text-body-sm"><span className="font-medium text-ink-900">{item.student_name}</span><span className="text-ink-600">Pokus {item.attempt_no} · {item.status}</span></div><pre className="mt-3 overflow-x-auto rounded-sm bg-ink-900 p-3 text-caption text-white"><code>{item.code}</code></pre><ReviewForm submission={item} onReviewed={(reviewed) => { setSubmissions((current) => current.map((entry) => entry.id === reviewed.id ? reviewed : entry)); onProgressChanged(); }} /></li>)}</ul> : null}
        </div>
      )}
    </article>
  );
}

function ReviewForm({ submission, onReviewed }: { submission: ApiSubmission; onReviewed: (submission: ApiSubmission) => void }) {
  const [status, setStatus] = useState<"GRADED" | "RETURNED">("GRADED");
  const [score, setScore] = useState(submission.score_percent?.toString() ?? "");
  const [feedback, setFeedback] = useState(typeof submission.feedback?.message === "string" ? submission.feedback.message : "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function submitReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setSaved(false);
    try {
      const reviewed = await apiClient.reviewSubmission(submission.id, {
        status,
        score_percent: status === "GRADED" ? Number(score) : null,
        feedback,
      });
      onReviewed(reviewed);
      setSaved(true);
    } catch (requestError) {
      setError(getViewError(requestError).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={submitReview} className="mt-4 grid gap-3 rounded-sm border border-line bg-surface p-4 sm:grid-cols-2" data-testid={`review-${submission.id}`}>
      <div className="space-y-2">
        <Label htmlFor={`review-status-${submission.id}`}>Výsledek kontroly</Label>
        <select id={`review-status-${submission.id}`} value={status} onChange={(event) => setStatus(event.target.value as "GRADED" | "RETURNED")} className="h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body-sm text-ink-900">
          <option value="GRADED">Ohodnotit</option>
          <option value="RETURNED">Vrátit k doplnění</option>
        </select>
      </div>
      <TextField label="Hodnocení v procentech" type="number" min={0} max={100} value={score} onChange={(event) => setScore(event.target.value)} required={status === "GRADED"} disabled={status !== "GRADED"} />
      <div className="space-y-2 sm:col-span-2">
        <Label htmlFor={`review-feedback-${submission.id}`}>Zpětná vazba</Label>
        <textarea id={`review-feedback-${submission.id}`} value={feedback} onChange={(event) => setFeedback(event.target.value)} maxLength={4000} required rows={3} className="w-full rounded-sm border border-line-strong bg-surface p-3 text-body-sm text-ink-900" />
      </div>
      {error ? <p role="alert" className="text-caption font-medium text-danger sm:col-span-2">{error}</p> : null}
      {saved ? <p role="status" className="text-caption font-medium text-success sm:col-span-2">Hodnocení bylo uloženo.</p> : null}
      <Button type="submit" loading={loading} className="sm:col-span-2 sm:justify-self-start">Uložit hodnocení</Button>
    </form>
  );
}
