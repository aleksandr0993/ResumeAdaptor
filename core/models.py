from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class SkillLevel(str, Enum):
    UNKNOWN = "unknown"
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    EXPERT = "expert"


class RequirementImportance(str, Enum):
    MUST_HAVE = "must_have"
    NICE_TO_HAVE = "nice_to_have"


class EvidenceSource(str, Enum):
    HH_RESUME = "hh_resume"
    GITHUB = "github"
    OLD_RESUME = "old_resume"
    PORTFOLIO = "portfolio"
    QA = "qa"
    INFERRED = "inferred"
    ASSESSMENT = "assessment"
    WORK_VERIFICATION = "work_verification"


class AssessmentMode(str, Enum):
    INDEPENDENT = "independent"
    AI_ASSISTED = "ai_assisted"
    UNSPECIFIED = "unspecified"


class SkillMatchStatus(str, Enum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    DECLARED = "declared"
    MENTIONED = "mentioned"
    UNKNOWN = "unknown"


SKILL_LEVEL_ORDER = {level: i for i, level in enumerate(SkillLevel)}


class PersonInfo(BaseModel):
    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    title: str = ""
    summary: str = ""
    hh_resume_id: Optional[str] = None


class SkillEvidence(BaseModel):
    source: EvidenceSource
    description: str
    url: Optional[str] = None
    # Only explicitly recorded human-reviewed evidence can verify a requirement.
    reference: Optional[str] = None
    assessment_mode: AssessmentMode = AssessmentMode.UNSPECIFIED
    verified_level: SkillLevel = SkillLevel.UNKNOWN
    verified_years: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    commercial: bool = False


class Skill(BaseModel):
    name: str
    level: SkillLevel = SkillLevel.UNKNOWN
    # Legacy flag retained for deserialization; never used as verification.
    confirmed: bool = False
    evidence: list[SkillEvidence] = Field(default_factory=list)
    years: Optional[float] = None


class WorkExperience(BaseModel):
    id: str
    company: str
    position: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    is_current: bool = False
    description: str = ""
    achievements: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class Project(BaseModel):
    id: str
    name: str
    description: str = ""
    url: Optional[str] = None
    skills: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)


class Education(BaseModel):
    institution: str
    degree: str = ""
    field: str = ""
    year: Optional[int] = None


class QAResponse(BaseModel):
    question: str
    answer: str
    skills_mentioned: list[str] = Field(default_factory=list)


class KnowledgeBase(BaseModel):
    person: PersonInfo = Field(default_factory=PersonInfo)
    skills: list[Skill] = Field(default_factory=list)
    experience: list[WorkExperience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    qa_responses: list[QAResponse] = Field(default_factory=list)
    updated_at: Optional[datetime] = None

    def skill_names(self) -> set[str]:
        return {s.name.lower() for s in self.skills}

    def find_skill(self, name: str) -> Optional[Skill]:
        from core.skill_names import normalize_skill

        name_lower = normalize_skill(name)
        for skill in self.skills:
            if normalize_skill(skill.name) == name_lower:
                return skill
        return None


class VacancyRequirement(BaseModel):
    skill: str
    importance: RequirementImportance = RequirementImportance.MUST_HAVE
    context: str = ""
    required_level: SkillLevel = SkillLevel.UNKNOWN
    min_years: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    commercial_required: bool = False


class Vacancy(BaseModel):
    id: Optional[str] = None
    title: str = ""
    company: str = ""
    description: str = ""
    url: Optional[str] = None
    requirements: list[VacancyRequirement] = Field(default_factory=list)
    raw_text: str = ""


class SkillMatch(BaseModel):
    requirement: VacancyRequirement
    matched: bool = False
    status: SkillMatchStatus = SkillMatchStatus.UNKNOWN
    verified_level: SkillLevel = SkillLevel.UNKNOWN
    reason: str = ""
    # Compatibility field, not a statistical probability.
    confidence: float = 0.0
    evidence: list[str] = Field(default_factory=list)
    will_add: bool = False
    placement: Optional[str] = None


class MatchResult(BaseModel):
    vacancy: Vacancy
    matches: list[SkillMatch] = Field(default_factory=list)
    # Old serialized applications have version 1 and must be regenerated.
    coverage_version: int = 1
    coverage_percent: float = 0.0
    evidence_presence_percent: float = 0.0
    must_have_coverage: float = 0.0
    nice_to_have_coverage: float = 0.0
    skills_to_add: list[str] = Field(default_factory=list)
    skills_to_develop: list[str] = Field(default_factory=list)
    target_reached: bool = False

    def compute_coverage(self) -> None:
        def verified(m: SkillMatch) -> bool:
            return m.status == SkillMatchStatus.VERIFIED and m.matched

        def coverage(items: list[SkillMatch]) -> float:
            return sum(verified(m) for m in items) / len(items) if items else 0.0

        must = [m for m in self.matches if m.requirement.importance == RequirementImportance.MUST_HAVE]
        nice = [m for m in self.matches if m.requirement.importance == RequirementImportance.NICE_TO_HAVE]
        self.must_have_coverage = coverage(must)
        self.nice_to_have_coverage = coverage(nice)
        weights = [2 if m.requirement.importance == RequirementImportance.MUST_HAVE else 1 for m in self.matches]
        total = sum(weights)
        self.coverage_percent = (
            100 * sum(w for m, w in zip(self.matches, weights) if verified(m)) / total
            if total else 0.0
        )
        self.evidence_presence_percent = (
            100 * sum(w for m, w in zip(self.matches, weights) if m.status != SkillMatchStatus.UNKNOWN) / total
            if total else 0.0
        )
        # Plans never count toward current coverage or get inserted into a resume.
        self.skills_to_add = []
        self.skills_to_develop = [m.requirement.skill for m in must + nice if not verified(m)]


class TailoredExperience(BaseModel):
    id: str
    company: str
    position: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    is_current: bool = False
    achievements: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class TailoredResume(BaseModel):
    person: PersonInfo
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experience: list[TailoredExperience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    changes_summary: list[str] = Field(default_factory=list)
    source_vacancy_id: Optional[str] = None


class CoverLetter(BaseModel):
    vacancy_id: Optional[str] = None
    company: str = ""
    position: str = ""
    text: str = ""
    generated_at: datetime = Field(default_factory=datetime.now)


class GapPlanItem(BaseModel):
    skill: str
    priority: int = 1
    project_title: str = ""
    project_description: str = ""
    tasks: list[str] = Field(default_factory=list)
    estimated_hours: int = 8
    github_repo_suggestion: str = ""


class GapPlan(BaseModel):
    vacancy_id: Optional[str] = None
    items: list[GapPlanItem] = Field(default_factory=list)


class ApplicationStatus(str, Enum):
    DRAFT = "draft"
    READY = "ready"
    SENT = "sent"
    FAILED = "failed"


class Application(BaseModel):
    id: str
    vacancy_id: str
    vacancy_title: str = ""
    company: str = ""
    resume_id: Optional[str] = None
    tailored_resume: Optional[TailoredResume] = None
    cover_letter: Optional[CoverLetter] = None
    gap_plan: Optional[GapPlan] = None
    match_result: Optional[MatchResult] = None
    status: ApplicationStatus = ApplicationStatus.DRAFT
    created_at: datetime = Field(default_factory=datetime.now)
    sent_at: Optional[datetime] = None
    pdf_path: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)
