"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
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
import { Button } from "@/components/ui/button";
import { Card, CardHeader, EmptyState, ErrorState, InboxIcon, Label, SkeletonCard } from "@/components/ui";

const ROLE_LABELS: Record<ApiActor["role"], string> = {
  STUDENT: "Student",
  TEACHER: "Učitel",
  SCHOOL_ADMIN: "Správce školy",
  PLATFORM_ADMIN: "Platformní správce",
};

function getErrorMessage(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Data se nepodařilo načíst. Zkuste to prosím znovu.";
}

export function LearnView() {
  const [actor, setActor] = useState<ApiActor | null>(null);
  const [organization, setOrganization] = useState<ApiOrganization | null>(null);
  const [classes, setClasses] = useState<ApiClass[]>([]);
  const [courses, setCourses] = useState<ApiCourse[]>([]);
  const [selectedClassId, setSelectedClassId] = useState<string | null>(null);
  const [selectedCourseId, setSelectedCourseId] = useState<string | null>(null);
  const [students, setStudents] = useState<ApiStudent[]>([]);
  const [assignments, setAssignments] = useState<ApiAssignment[]>([]);
  const [lessons, setLessons] = useState<ApiLesson[]>([]);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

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
      setError(getErrorMessage(requestError));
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
      apiClient.getAssignments(selectedClassId),
    ])
      .then(([nextStudents, nextAssignments]) => {
        if (!current) return;
        setStudents(nextStudents);
        setAssignments(nextAssignments);
      })
      .catch((requestError: unknown) => {
        if (current) setDetailError(getErrorMessage(requestError));
      })
      .finally(() => {
        if (current) setDetailLoading(false);
      });
    return () => {
      current = false;
    };
  }, [selectedClassId]);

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
        if (current) setDetailError(getErrorMessage(requestError));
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
    const unauthorized = error === "Neplatné přihlašovací údaje.";
    return (
      <div className="container-page py-12">
        <ErrorState
          title={unauthorized ? "Přihlášení je potřeba" : "Výuku se nepodařilo načíst"}
          description={unauthorized ? "Přihlaste se účtem své školy a zkuste to znovu." : error}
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

  return (
    <div className="container-page py-10 md:py-14">
      <header className="border-b border-line pb-8">
        <p className="text-caption font-semibold uppercase tracking-wider text-accent-700">
          {ROLE_LABELS[actor.role]} · {organization.name}
        </p>
        <h1 className="mt-3 text-h1 font-semibold text-ink-900">Výukový prostor</h1>
        <p className="mt-3 max-w-2xl text-body text-ink-600">
          Třídy, lekce a úlohy načtené z databáze školy. Přístup je omezený podle
          vaší role a členství.
        </p>
      </header>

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
            {detailError ? <div className="mt-6"><ErrorState description={detailError} /></div> : null}
            {!detailError && !selectedClassId ? <div className="mt-6"><EmptyState title="Vyberte třídu" description="Po výběru třídy se zobrazí její úlohy a studenti." icon={<InboxIcon />} /></div> : null}
            {!detailError && selectedClassId && !detailLoading && assignments.length === 0 ? <div className="mt-6"><EmptyState title="Zatím bez úloh" description="Úlohy se objeví po přiřazení lekce ke třídě." icon={<InboxIcon />} /></div> : null}
            {detailLoading ? <div className="mt-6"><SkeletonCard lines={4} /></div> : null}
            {!detailError && !detailLoading && assignments.length > 0 ? (
              <div className="mt-6 flex flex-col gap-4">
                {assignments.map((assignment) => (
                  <AssignmentCard key={assignment.id} assignment={assignment} isStudent={isStudent} />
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

function AssignmentCard({ assignment, isStudent }: { assignment: ApiAssignment; isStudent: boolean }) {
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
      setSubmission(await apiClient.submit(assignment.id, code));
    } catch (requestError) {
      setError(getErrorMessage(requestError));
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
      setError(getErrorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <article className="rounded-md border border-line bg-surface-muted p-5">
      <p className="text-caption font-semibold uppercase tracking-wider text-accent-700">{assignment.lesson_title}</p>
      <h3 className="mt-2 text-h3 font-semibold text-ink-900">{assignment.title}</h3>
      <p className="mt-2 text-body-sm text-ink-600">{assignment.instructions || "Bez doplňujících instrukcí."}</p>
      {assignment.due_at ? <p className="mt-2 text-caption text-ink-500">Termín: {new Date(assignment.due_at).toLocaleString("cs-CZ")}</p> : null}
      {isStudent ? (
        <div className="mt-5">
          <Label htmlFor={`submission-${assignment.id}`}>Vaše řešení</Label>
          <textarea id={`submission-${assignment.id}`} value={code} onChange={(event) => setCode(event.target.value)} maxLength={65536} rows={6} className="mt-2 w-full rounded-sm border border-line-strong bg-surface p-3 font-mono text-body-sm text-ink-900 outline-none focus:border-accent-700" placeholder="Napište kód…" />
          {error ? <p role="alert" className="mt-2 text-caption font-medium text-danger">{error}</p> : null}
          <div className="mt-3 flex items-center gap-3">
            <Button type="button" onClick={() => void handleSubmit()} loading={loading}>Odevzdat řešení</Button>
            {submission ? <span role="status" className="text-body-sm text-success">Odevzdání č. {submission.attempt_no} přijato</span> : null}
          </div>
        </div>
      ) : (
        <div className="mt-5">
          <Button type="button" variant="secondary" onClick={() => void loadSubmissions()} loading={loading}>Načíst odevzdání</Button>
          {error ? <p role="alert" className="mt-2 text-caption font-medium text-danger">{error}</p> : null}
          {submissions.length > 0 ? <ul className="mt-4 divide-y divide-line">{submissions.map((item) => <li key={item.id} className="flex items-center justify-between py-2 text-body-sm"><span className="font-medium text-ink-900">{item.student_name}</span><span className="text-ink-600">Pokus {item.attempt_no} · {item.status}</span></li>)}</ul> : null}
        </div>
      )}
    </article>
  );
}
