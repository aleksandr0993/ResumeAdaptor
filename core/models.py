from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class SkillLevel(str, Enum):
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


class Skill(BaseModel):
    name: str
    level: SkillLevel = SkillLevel.INTERMEDIATE
    confirmed: bool = True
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
        name_lower = name.lower()
        for skill in self.skills:
            if skill.name.lower() == name_lower:
                return skill
        return None


class VacancyRequirement(BaseModel):
    skill: str
    importance: RequirementImportance = RequirementImportance.MUST_HAVE
    context: str = ""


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
    confidence: float = 0.0
    evidence: list[str] = Field(default_factory=list)
    will_add: bool = False
    placement: Optional[str] = None


class MatchResult(BaseModel):
    vacancy: Vacancy
    matches: list[SkillMatch] = Field(default_factory=list)
    coverage_percent: float = 0.0
    must_have_coverage: float = 0.0
    nice_to_have_coverage: float = 0.0
    skills_to_add: list[str] = Field(default_factory=list)
    target_reached: bool = False

    def compute_coverage(self) -> None:
        if not self.matches:
            self.coverage_percent = 0.0
            return

        must_have = [m for m in self.matches if m.requirement.importance == RequirementImportance.MUST_HAVE]
        nice_have = [m for m in self.matches if m.requirement.importance == RequirementImportance.NICE_TO_HAVE]

        def _coverage(items: list[SkillMatch]) -> float:
            if not items:
                return 1.0
            matched = sum(1 for m in items if m.matched or m.will_add)
            return matched / len(items)

        self.must_have_coverage = _coverage(must_have)
        self.nice_to_have_coverage = _coverage(nice_have)

        weights = []
        scores = []
        for match in self.matches:
            weight = 2.0 if match.requirement.importance == RequirementImportance.MUST_HAVE else 1.0
            score = 1.0 if (match.matched or match.will_add) else 0.0
            weights.append(weight)
            scores.append(score)

        total_weight = sum(weights)
        self.coverage_percent = (sum(w * s for w, s in zip(weights, scores)) / total_weight * 100) if total_weight else 0.0
        self.skills_to_add = [m.requirement.skill for m in self.matches if m.will_add and not m.matched]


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
