"""Course and lesson endpoints for the first learning workflow."""

import json
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.domain_access import course_access_predicate, load_course
from vepna.errors import ConflictError, NotFoundError
from vepna.models import AuditLog, Course, Lesson
from vepna.pagination import PaginationParams
from vepna.policy import require_role

router = APIRouter(prefix="/courses", tags=["courses"])


class CreateCourseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.strip()


class CreateLessonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int = Field(ge=1, le=1000)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(default="", max_length=1000)
    content: dict[str, object] = Field(default_factory=dict)
    estimated_minutes: int = Field(default=15, ge=1, le=600)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("summary")
    @classmethod
    def normalize_summary(cls, value: str) -> str:
        return value.strip()

    @field_validator("content")
    @classmethod
    def bound_content(cls, value: dict[str, object]) -> dict[str, object]:
        if len(value) > 100:
            raise ValueError("content contains too many top-level fields")
        try:
            encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
        except (TypeError, ValueError) as exc:
            raise ValueError("content must be JSON serializable") from exc
        if len(encoded) > 65_536:
            raise ValueError("content exceeds the 65536 byte limit")
        return value


class CourseResponse(BaseModel):
    id: UUID
    title: str
    description: str
    status: str


class LessonResponse(BaseModel):
    id: UUID
    course_id: UUID
    position: int
    title: str
    summary: str
    content: dict[str, object]
    estimated_minutes: int


@router.get("", response_model=list[CourseResponse])
async def list_courses(
    principal: CurrentPrincipal, pagination: PaginationParams
) -> list[CourseResponse]:
    require_role(principal, {"STUDENT", "TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        courses = (
            await session.scalars(
                select(Course)
                .where(
                    Course.organization_id == principal.organization_id,
                    Course.status != "ARCHIVED",
                    course_access_predicate(principal),
                )
                .order_by(Course.title, Course.id)
                .limit(pagination.limit)
                .offset(pagination.offset)
            )
        ).all()
    return [
        CourseResponse(
            id=course.id,
            title=course.title,
            description=course.description,
            status=course.status,
        )
        for course in courses
    ]


@router.post("", response_model=CourseResponse, status_code=201)
async def create_course(
    payload: CreateCourseRequest, principal: CurrentPrincipal
) -> CourseResponse:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        course = Course(
            organization_id=principal.organization_id,
            title=payload.title.strip(),
            description=payload.description.strip(),
            created_by_user_id=principal.user_id,
            status="PUBLISHED",
        )
        session.add(course)
        await session.flush()
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="course.create",
                resource_type="course",
                resource_id=str(course.id),
                event_metadata={},
            )
        )
    return CourseResponse(
        id=course.id,
        title=course.title,
        description=course.description,
        status=course.status,
    )


@router.get("/{course_id}", response_model=CourseResponse)
async def get_course(course_id: UUID, principal: CurrentPrincipal) -> CourseResponse:
    async with db_session(principal.organization_id) as session:
        course = await load_course(session, principal, course_id)
    if course is None:
        raise NotFoundError()
    return CourseResponse(
        id=course.id,
        title=course.title,
        description=course.description,
        status=course.status,
    )


@router.get("/{course_id}/lessons", response_model=list[LessonResponse])
async def list_lessons(
    course_id: UUID, principal: CurrentPrincipal, pagination: PaginationParams
) -> list[LessonResponse]:
    async with db_session(principal.organization_id) as session:
        course = await load_course(session, principal, course_id)
        if course is None:
            raise NotFoundError()
        lessons = (
            await session.scalars(
                select(Lesson)
                .where(
                    Lesson.organization_id == principal.organization_id,
                    Lesson.course_id == course_id,
                )
                .order_by(Lesson.position, Lesson.id)
                .limit(pagination.limit)
                .offset(pagination.offset)
            )
        ).all()
    return [
        LessonResponse(
            id=lesson.id,
            course_id=lesson.course_id,
            position=lesson.position,
            title=lesson.title,
            summary=lesson.summary,
            content=lesson.content,
            estimated_minutes=lesson.estimated_minutes,
        )
        for lesson in lessons
    ]


@router.post("/{course_id}/lessons", response_model=LessonResponse, status_code=201)
async def create_lesson(
    course_id: UUID, payload: CreateLessonRequest, principal: CurrentPrincipal
) -> LessonResponse:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        course = await load_course(session, principal, course_id, require_edit=True)
        if course is None:
            raise NotFoundError()
        duplicate = await session.scalar(
            select(Lesson).where(
                Lesson.organization_id == principal.organization_id,
                Lesson.course_id == course_id,
                Lesson.position == payload.position,
            )
        )
        if duplicate is not None:
            raise ConflictError("Lekce s touto pozicí již existuje.")
        lesson = Lesson(
            organization_id=principal.organization_id,
            course_id=course_id,
            position=payload.position,
            title=payload.title.strip(),
            summary=payload.summary.strip(),
            content=payload.content,
            estimated_minutes=payload.estimated_minutes,
        )
        session.add(lesson)
        await session.flush()
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="lesson.create",
                resource_type="lesson",
                resource_id=str(lesson.id),
                event_metadata={"course_id": str(course_id)},
            )
        )
    return LessonResponse(
        id=lesson.id,
        course_id=lesson.course_id,
        position=lesson.position,
        title=lesson.title,
        summary=lesson.summary,
        content=lesson.content,
        estimated_minutes=lesson.estimated_minutes,
    )
