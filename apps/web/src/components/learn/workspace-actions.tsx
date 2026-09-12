"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { ApiClientError, apiClient } from "@/lib/api-client";
import type {
  ApiAssignment,
  ApiClass,
  ApiCourse,
  ApiLesson,
  ApiOrganizationMember,
  ApiStudent,
  ApiTeacher,
} from "@/lib/api-client";
import { Button, Card, CardHeader, EmptyState, InboxIcon, Label, TextField } from "@/components/ui";

const selectStyles =
  "h-11 w-full rounded-sm border border-line-strong bg-surface px-3 text-body text-ink-900 outline-none focus:border-accent-700";
const textareaStyles =
  "w-full rounded-sm border border-line-strong bg-surface p-3 text-body-sm text-ink-900 outline-none focus:border-accent-700";

function messageFor(error: unknown): string {
  return error instanceof ApiClientError
    ? error.message
    : "Akci se nepodařilo dokončit. Zkuste to prosím znovu.";
}

function FormMessage({ error, success }: { error: string | null; success: string | null }) {
  if (error) return <p role="alert" className="text-body-sm font-medium text-danger">{error}</p>;
  if (success) return <p role="status" className="text-body-sm font-medium text-success">{success}</p>;
  return null;
}

interface AdminActionsProps {
  selectedClassId: string | null;
  students: ApiStudent[];
  onClassCreated: (schoolClass: ApiClass) => void;
  onRosterChanged: () => Promise<void>;
}

export function AdminActions({
  selectedClassId,
  students,
  onClassCreated,
  onRosterChanged,
}: AdminActionsProps) {
  const [members, setMembers] = useState<ApiOrganizationMember[]>([]);
  const [teachers, setTeachers] = useState<ApiTeacher[]>([]);
  const [className, setClassName] = useState("");
  const [academicYear, setAcademicYear] = useState("2026/2027");
  const [studentId, setStudentId] = useState("");
  const [teacherId, setTeacherId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadAdminData = useCallback(async () => {
    try {
      const [nextMembers, nextTeachers] = await Promise.all([
        apiClient.getOrganizationMembers(),
        selectedClassId ? apiClient.getClassTeachers(selectedClassId) : Promise.resolve([]),
      ]);
      setMembers(nextMembers);
      setTeachers(nextTeachers);
    } catch (requestError) {
      setError(messageFor(requestError));
    }
  }, [selectedClassId]);

  useEffect(() => {
    void loadAdminData();
  }, [loadAdminData]);

  const availableStudents = useMemo(
    () => members.filter((item) => item.role === "STUDENT" && !students.some((student) => student.id === item.user_id)),
    [members, students],
  );
  const availableTeachers = useMemo(
    () => members.filter((item) => item.role === "TEACHER" && !teachers.some((teacher) => teacher.id === item.user_id)),
    [members, teachers],
  );

  async function createClass(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await apiClient.createClass({ name: className, academic_year: academicYear });
      onClassCreated(created);
      setClassName("");
      setSuccess(`Třída ${created.name} byla vytvořena.`);
    } catch (requestError) {
      setError(messageFor(requestError));
    } finally {
      setLoading(false);
    }
  }

  async function addStudent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedClassId || !studentId) return;
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const added = await apiClient.addClassStudent(selectedClassId, studentId);
      await onRosterChanged();
      setStudentId("");
      setSuccess(`${added.display_name} byl(a) přidán(a) do třídy.`);
    } catch (requestError) {
      setError(messageFor(requestError));
    } finally {
      setLoading(false);
    }
  }

  async function addTeacher(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedClassId || !teacherId) return;
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const added = await apiClient.addClassTeacher(selectedClassId, teacherId);
      await loadAdminData();
      setTeacherId("");
      setSuccess(`${added.display_name} byl(a) přiřazen(a) ke třídě.`);
    } catch (requestError) {
      setError(messageFor(requestError));
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card data-testid="admin-tools">
      <CardHeader title="Správa školy" description="Vytvořte třídu a přiřaďte existující členy organizace." />
      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <form onSubmit={createClass} className="space-y-4" data-testid="create-class-form">
          <h3 className="font-semibold text-ink-900">Nová třída</h3>
          <TextField label="Název třídy" value={className} onChange={(event) => setClassName(event.target.value)} required maxLength={120} placeholder="Například 2.B" />
          <TextField label="Školní rok" value={academicYear} onChange={(event) => setAcademicYear(event.target.value)} required pattern="\d{4}/\d{4}" maxLength={9} />
          <Button type="submit" loading={loading}>Vytvořit třídu</Button>
        </form>

        <form onSubmit={addStudent} className="space-y-4">
          <h3 className="font-semibold text-ink-900">Přidat studenta</h3>
          <div className="space-y-2">
            <Label htmlFor="admin-student">Student</Label>
            <select id="admin-student" value={studentId} onChange={(event) => setStudentId(event.target.value)} className={selectStyles} disabled={!selectedClassId || availableStudents.length === 0} required>
              <option value="">Vyberte studenta</option>
              {availableStudents.map((member) => <option key={member.user_id} value={member.user_id}>{member.display_name}</option>)}
            </select>
          </div>
          <Button type="submit" variant="secondary" loading={loading} disabled={!selectedClassId || !studentId}>Přidat do třídy</Button>
        </form>

        <form onSubmit={addTeacher} className="space-y-4">
          <h3 className="font-semibold text-ink-900">Přiřadit učitele</h3>
          <div className="space-y-2">
            <Label htmlFor="admin-teacher">Učitel</Label>
            <select id="admin-teacher" value={teacherId} onChange={(event) => setTeacherId(event.target.value)} className={selectStyles} disabled={!selectedClassId || availableTeachers.length === 0} required>
              <option value="">Vyberte učitele</option>
              {availableTeachers.map((member) => <option key={member.user_id} value={member.user_id}>{member.display_name}</option>)}
            </select>
          </div>
          <Button type="submit" variant="secondary" loading={loading} disabled={!selectedClassId || !teacherId}>Přiřadit ke třídě</Button>
        </form>
      </div>
      <div className="mt-5"><FormMessage error={error} success={success} /></div>
      {selectedClassId && teachers.length > 0 ? (
        <p className="mt-4 text-caption text-ink-500">Přiřazení učitelé: {teachers.map((teacher) => teacher.display_name).join(", ")}</p>
      ) : null}
    </Card>
  );
}

interface TeacherActionsProps {
  selectedClassId: string | null;
  selectedCourseId: string | null;
  courses: ApiCourse[];
  lessons: ApiLesson[];
  onCourseCreated: (course: ApiCourse) => void;
  onLessonCreated: (lesson: ApiLesson) => void;
  onAssignmentCreated: (assignment: ApiAssignment) => void;
}

export function TeacherActions({
  selectedClassId,
  selectedCourseId,
  courses,
  lessons,
  onCourseCreated,
  onLessonCreated,
  onAssignmentCreated,
}: TeacherActionsProps) {
  const [courseTitle, setCourseTitle] = useState("");
  const [courseDescription, setCourseDescription] = useState("");
  const [lessonTitle, setLessonTitle] = useState("");
  const [lessonSummary, setLessonSummary] = useState("");
  const [lessonMinutes, setLessonMinutes] = useState("30");
  const [assignmentTitle, setAssignmentTitle] = useState("");
  const [assignmentInstructions, setAssignmentInstructions] = useState("");
  const [assignmentLessonId, setAssignmentLessonId] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  async function run(action: () => Promise<string>) {
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      setSuccess(await action());
    } catch (requestError) {
      setError(messageFor(requestError));
    } finally {
      setLoading(false);
    }
  }

  function createCourse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(async () => {
      const created = await apiClient.createCourse({ title: courseTitle, description: courseDescription });
      onCourseCreated(created);
      setCourseTitle("");
      setCourseDescription("");
      return `Kurz ${created.title} byl vytvořen.`;
    });
  }

  function createLesson(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedCourseId) return;
    void run(async () => {
      const created = await apiClient.createLesson(selectedCourseId, {
        position: Math.max(0, ...lessons.map((lesson) => lesson.position)) + 1,
        title: lessonTitle,
        summary: lessonSummary,
        content: { blocks: [{ kind: "text", text: lessonSummary }] },
        estimated_minutes: Number(lessonMinutes),
      });
      onLessonCreated(created);
      setLessonTitle("");
      setLessonSummary("");
      return `Lekce ${created.title} byla vytvořena.`;
    });
  }

  function createAssignment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedClassId || !assignmentLessonId) return;
    void run(async () => {
      const created = await apiClient.createAssignment(selectedClassId, {
        lesson_id: assignmentLessonId,
        title: assignmentTitle,
        instructions: assignmentInstructions,
        due_at: dueAt ? new Date(dueAt).toISOString() : null,
      });
      onAssignmentCreated(created);
      setAssignmentTitle("");
      setAssignmentInstructions("");
      setDueAt("");
      return `Koncept úlohy ${created.title} byl uložen. Zkontrolujte jej a publikujte.`;
    });
  }

  return (
    <Card data-testid="teacher-tools">
      <CardHeader title="Příprava výuky" description="Vytvořte kurz, lekci a koncept úlohy. Student ji uvidí až po publikaci." />
      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <form onSubmit={createCourse} className="space-y-4" data-testid="create-course-form">
          <h3 className="font-semibold text-ink-900">1. Kurz</h3>
          <TextField label="Název kurzu" value={courseTitle} onChange={(event) => setCourseTitle(event.target.value)} required maxLength={200} />
          <TextField label="Popis" value={courseDescription} onChange={(event) => setCourseDescription(event.target.value)} maxLength={2000} />
          <Button type="submit" loading={loading}>Vytvořit kurz</Button>
        </form>

        <form onSubmit={createLesson} className="space-y-4" data-testid="create-lesson-form">
          <h3 className="font-semibold text-ink-900">2. Lekce</h3>
          <p className="text-caption text-ink-500">{courses.find((course) => course.id === selectedCourseId)?.title ?? "Nejdříve vyberte kurz."}</p>
          <TextField label="Název lekce" value={lessonTitle} onChange={(event) => setLessonTitle(event.target.value)} required maxLength={200} disabled={!selectedCourseId} />
          <TextField label="Shrnutí" value={lessonSummary} onChange={(event) => setLessonSummary(event.target.value)} maxLength={1000} disabled={!selectedCourseId} />
          <TextField label="Délka v minutách" type="number" min={1} max={600} value={lessonMinutes} onChange={(event) => setLessonMinutes(event.target.value)} required disabled={!selectedCourseId} />
          <Button type="submit" loading={loading} disabled={!selectedCourseId}>Vytvořit lekci</Button>
        </form>

        <form onSubmit={createAssignment} className="space-y-4" data-testid="create-assignment-form">
          <h3 className="font-semibold text-ink-900">3. Úloha</h3>
          <div className="space-y-2">
            <Label htmlFor="assignment-lesson">Lekce</Label>
            <select id="assignment-lesson" value={assignmentLessonId} onChange={(event) => setAssignmentLessonId(event.target.value)} className={selectStyles} required disabled={!selectedClassId || lessons.length === 0}>
              <option value="">Vyberte lekci</option>
              {lessons.map((lesson) => <option key={lesson.id} value={lesson.id}>{lesson.position}. {lesson.title}</option>)}
            </select>
          </div>
          <TextField label="Název úlohy" value={assignmentTitle} onChange={(event) => setAssignmentTitle(event.target.value)} required maxLength={200} disabled={!selectedClassId} />
          <div className="space-y-2">
            <Label htmlFor="assignment-instructions">Zadání</Label>
            <textarea id="assignment-instructions" value={assignmentInstructions} onChange={(event) => setAssignmentInstructions(event.target.value)} maxLength={4000} rows={4} className={textareaStyles} disabled={!selectedClassId} />
          </div>
          <TextField label="Termín" type="datetime-local" value={dueAt} onChange={(event) => setDueAt(event.target.value)} disabled={!selectedClassId} />
          <Button type="submit" loading={loading} disabled={!selectedClassId || !assignmentLessonId}>Uložit koncept</Button>
        </form>
      </div>
      <div className="mt-5"><FormMessage error={error} success={success} /></div>
      {!selectedClassId ? <div className="mt-5"><EmptyState title="Vyberte třídu" description="Úlohu lze vytvořit jen pro třídu, ke které máte přístup." icon={<InboxIcon />} /></div> : null}
    </Card>
  );
}
