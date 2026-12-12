from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

class OfferingCreate(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    capacity: int = Field(ge=1, le=100000)
    prerequisites: list[str] = Field(default_factory=list)

    # Normalize course identifiers once at the API boundary for consistent comparisons.
    @field_validator("prerequisites")
    @classmethod
    def clean_prerequisites(cls, values):
        cleaned = [v.strip().upper() for v in values if isinstance(v, str)]
        if len(cleaned) != len(values) or any(not v for v in cleaned):
            raise ValueError("Prerequisite course codes must be non-empty strings")
        return sorted(set(cleaned))

class LearnerUpsert(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    completed_courses: list[str] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def clean_id(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Learner ID cannot be blank")
        return value

    # Canonical uppercase unique course codes avoid case/whitespace eligibility bugs.
    @field_validator("completed_courses")
    @classmethod
    def clean_courses(cls, values):
        cleaned = [v.strip().upper() for v in values if isinstance(v, str)]
        if len(cleaned) != len(values) or any(not v for v in cleaned):
            raise ValueError("Course codes must be non-empty strings")
        return sorted(set(cleaned))

class EnrollmentResult(BaseModel):
    learner_id: str
    status: Literal["ENROLLED", "WAITLISTED", "ALREADY_ENROLLED", "ALREADY_WAITLISTED", "NOT_ELIGIBLE", "DROPPED", "REMOVED_FROM_WAITLIST", "NOT_REGISTERED"]
    position: int | None = None
    promoted: list[str] = Field(default_factory=list)

class OfferingSnapshot(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    offering_id: str
    capacity: int
    seats_available: int
    enrolled: list[str]
    waitlist: list[str]
