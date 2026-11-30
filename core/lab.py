"""Local Vacancy Engineering Lab / Skill Atlas exchange.

The task/attempt protocol is not an authentication mechanism. Imports are untrusted
self-reports until a human adjudicates them. No code from attempts is executed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from core.lab_bank import task_spec
from core.matcher import match_vacancy
from core.models import (
    AssessmentMode, EvidenceSource, KnowledgeBase, MatchResult, RequirementImportance,
    SKILL_LEVEL_ORDER, Skill, SkillEvidence, SkillLevel, Vacancy, VacancyRequirement,
)
from core.knowledge_base import merge_skills
from core.skill_names import normalize_skill

VERSION = "vel.skill-atlas.v1"
LEVEL_STAGE = {
    SkillLevel.BEGINNER: 1, SkillLevel.INTERMEDIATE: 2,
    SkillLevel.ADVANCED: 4, SkillLevel.EXPERT: 5,
}
START_STAGE = {
    SkillLevel.UNKNOWN: 0, SkillLevel.BEGINNER: 1, SkillLevel.INTERMEDIATE: 2,
    SkillLevel.ADVANCED: 4, SkillLevel.EXPERT: 5,
}


def now() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> str:
    return uuid.uuid4().hex


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Role(str, Enum):
    DATA_SCIENTIST = "data_scientist"
    ML_ENGINEER = "ml_engineer"
    APPLIED_AI_ENGINEER = "applied_ai_engineer"


class Mode(str, Enum):
    SOLO = "solo"
    DOCUMENTATION = "documentation"
    AI_ENGINEERING = "ai_engineering"
    DEFENSE = "defense"


class Criterion(StrictModel):
    id: str
    description: str


class Gap(StrictModel):
    requirement: VacancyRequirement
    original_status: str
    reason: str
    next_stage: int = Field(ge=0, le=5)
    attempts_at_stage: int = Field(default=0, ge=0)
    done: bool = False
    exhausted: bool = False
    work_evidence_needed: bool = False


class Task(StrictModel):
    schema_version: Literal["vel.skill-atlas.v1"] = VERSION
    kind: Literal["task"] = "task"
    pack_id: str
    task_id: str
    role: Role
    skill: str
    stage: int = Field(ge=0, le=5)
    variant: int = Field(ge=0)
    vacancy_context: str = ""
    title: str
    objective: str
    prompt: str
    inputs: str
    constraints: list[str]
    expected_output: str
    criteria: list[Criterion]
    manual_only: bool
    estimated_minutes: int = Field(ge=1)
    repeated: bool
    created_at: datetime = Field(default_factory=now)

    def fingerprint(self) -> str:
        return digest(self.model_dump_json())


class Attempt(StrictModel):
    schema_version: Literal["vel.skill-atlas.v1"] = VERSION
    kind: Literal["attempt"] = "attempt"
    pack_id: str
    task_id: str
    task_fingerprint: str
    mode: Mode
    ai_used: StrictBool
    ai_disclosure: str
    answer: str = ""
    artifact_reference: str = ""
    elapsed_minutes: int = Field(ge=1, le=10080)
    self_confidence: int = Field(ge=0, le=100)
    notes: str = ""

    def validate_submission(self) -> None:
        if not (self.answer.strip() or self.artifact_reference.strip()):
            raise ValueError("An answer or artifact reference is required")
        if not self.ai_disclosure.strip():
            raise ValueError("Explicit AI/documentation disclosure is required")
        if self.mode == Mode.SOLO and self.ai_used:
            raise ValueError("AI usage is incompatible with solo mode; use ai_engineering")
        if self.mode == Mode.AI_ENGINEERING and not self.ai_used:
            raise ValueError("AI engineering mode must disclose AI usage")

    def fingerprint(self) -> str:
        return digest(self.model_dump_json())

    def artifact_keys(self) -> set[str]:
        return {digest(s.strip()) for s in (self.answer, self.artifact_reference) if s.strip()}


class HumanReview(StrictModel):
    schema_version: Literal["vel.skill-atlas.v1"] = VERSION
    kind: Literal["human_review"] = "human_review"
    pack_id: str
    task_id: str
    attempt_fingerprint: str
    reviewer: str
    review_reference: str
    criteria: dict[str, StrictBool]
    feedback: str
    independence_confirmed: StrictBool
    defense_passed: StrictBool

    def validate_for(self, task: Task) -> None:
        if not all(s.strip() for s in (self.reviewer, self.review_reference, self.feedback)):
            raise ValueError("Reviewer, review reference and substantive feedback are required")
        if set(self.criteria) != {c.id for c in task.criteria}:
            raise ValueError("Review must explicitly adjudicate every criterion")


class Receipt(StrictModel):
    task: Task
    attempt: Attempt
    review: HumanReview
    passed: bool
    eligible_independent: bool
    created_at: datetime = Field(default_factory=now)


class Confirmation(StrictModel):
    skill: str
    level: SkillLevel
    reviewer: str
    reference: str
    task_ids: list[str]
    created_at: datetime = Field(default_factory=now)


class Pack(StrictModel):
    schema_version: Literal["vel.skill-atlas.v1"] = VERSION
    kind: Literal["vacancy_pack"] = "vacancy_pack"
    id: str
    role: Role
    vacancy_id: str | None = None
    vacancy_title: str
    company: str
    original_coverage: float
    gaps: list[Gap]
    active_task: Task | None = None
    pending_attempt: Attempt | None = None
    receipts: list[Receipt] = Field(default_factory=list)
    confirmations: list[Confirmation] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=now)


def create_pack(result: MatchResult, role: Role) -> Pack:
    if result.coverage_version != 2:
        raise ValueError("Generate a fresh v2 match first")
    gaps = []
    for m in sorted(result.matches, key=lambda x: x.requirement.importance != RequirementImportance.MUST_HAVE):
        if m.matched:
            continue
        req = m.requirement.model_copy(deep=True)
        gaps.append(Gap(
            requirement=req, original_status=m.status.value, reason=m.reason,
            next_stage=START_STAGE[m.verified_level],
            work_evidence_needed=req.commercial_required or req.min_years is not None,
        ))
    return Pack(
        id=uid(), role=role, vacancy_id=result.vacancy.id, vacancy_title=result.vacancy.title,
        company=result.vacancy.company, original_coverage=result.coverage_percent, gaps=gaps,
    )


def _gap(pack: Pack, skill: str) -> Gap:
    key = normalize_skill(skill)
    matches = [g for g in pack.gaps if normalize_skill(g.requirement.skill) == key]
    if len(matches) != 1:
        raise ValueError("Skill not found uniquely in this vacancy pack")
    return matches[0]


def next_task(pack: Pack) -> Task | None:
    if pack.pending_attempt:
        raise ValueError("Review the submitted attempt before requesting another task")
    if pack.active_task:
        return pack.active_task
    gap = next((g for g in pack.gaps if not g.done and not g.exhausted), None)
    if not gap:
        return None
    stage = gap.next_stage
    prior = [r for r in pack.receipts if normalize_skill(r.task.skill) == normalize_skill(gap.requirement.skill)
             and r.task.stage == stage]
    spec = task_spec(gap.requirement.skill, stage, pack.role.value, len(prior))
    pack.active_task = Task(
        pack_id=pack.id, task_id=uid(), role=pack.role, skill=gap.requirement.skill,
        stage=stage, variant=len(prior), repeated=bool(prior), vacancy_context=gap.requirement.context,
        estimated_minutes=(15, 25, 45, 60, 75, 90)[stage], **spec,
    )
    return pack.active_task


def submit_attempt(pack: Pack, attempt: Attempt) -> None:
    task = pack.active_task
    if not task or pack.pending_attempt:
        raise ValueError("No active task accepting submissions")
    if (attempt.pack_id, attempt.task_id, attempt.task_fingerprint) != (
        pack.id, task.task_id, task.fingerprint()
    ):
        raise ValueError("Attempt is not bound to the issued task")
    attempt.validate_submission()
    pack.pending_attempt = attempt


def review_attempt(pack: Pack, review: HumanReview) -> Receipt:
    task, attempt = pack.active_task, pack.pending_attempt
    if not task or not attempt:
        raise ValueError("Submit a task attempt first")
    if (review.pack_id, review.task_id, review.attempt_fingerprint) != (
        pack.id, task.task_id, attempt.fingerprint()
    ):
        raise ValueError("Review is not bound to the exact pending attempt")
    review.validate_for(task)
    passed = all(review.criteria.values())
    reused = any(attempt.artifact_keys() & r.attempt.artifact_keys() for r in pack.receipts)
    eligible = (
        passed and not task.repeated and not task.manual_only and not reused
        and attempt.mode == Mode.SOLO and not attempt.ai_used
        and review.independence_confirmed and review.defense_passed
    )
    receipt = Receipt(task=task, attempt=attempt, review=review, passed=passed, eligible_independent=eligible)
    pack.receipts.append(receipt)
    gap = _gap(pack, task.skill)
    if passed:
        if task.stage == 5:
            gap.exhausted = True
        else:
            gap.next_stage = task.stage + 1
        gap.attempts_at_stage = 0
    else:
        gap.attempts_at_stage += 1
        # After two failures, use a lower stage (or stop at S0); retries never certify.
        if gap.attempts_at_stage >= 2:
            if task.stage == 0:
                gap.exhausted = True
            else:
                gap.next_stage = task.stage - 1
                gap.attempts_at_stage = 0
    pack.active_task = None
    pack.pending_attempt = None
    return receipt


def eligible_receipts(pack: Pack, skill: str, level: SkillLevel) -> list[Receipt]:
    """Two distinct independently passed stages, at least one at target difficulty.

    This is a conservative eligibility gate, not a grading algorithm.
    """
    if level not in LEVEL_STAGE:
        return []
    target = LEVEL_STAGE[level]
    key = normalize_skill(skill)
    by_stage = {}
    for r in pack.receipts:
        if (normalize_skill(r.task.skill) == key and r.eligible_independent
                and r.task.stage >= max(0, target - 1)):
            by_stage.setdefault(r.task.stage, r)
    if len(by_stage) < 2 or max(by_stage, default=-1) < target:
        return []
    return [by_stage[s] for s in sorted(by_stage)[-2:]]


def confirm_skill(
    pack: Pack, kb: KnowledgeBase, skill: str, level: SkillLevel, reviewer: str, reference: str,
) -> Confirmation:
    if pack.active_task or pack.pending_attempt:
        raise ValueError("Finish the current task before adjudicating skill level")
    if not reviewer.strip() or not reference.strip():
        raise ValueError("Human adjudicator and reference are required")
    gap = _gap(pack, skill)
    receipts = eligible_receipts(pack, skill, level)
    if not receipts:
        raise ValueError("Insufficient independent reviewed tasks at the requested level")
    exact = gap.requirement.skill
    previous = next((c for c in reversed(pack.confirmations) if normalize_skill(c.skill) == normalize_skill(exact)), None)
    task_ids = [r.task.task_id for r in receipts]
    # Retrying the identical adjudication after a partial disk write is safe.
    same_decision = bool(previous and previous.level == level and previous.task_ids == task_ids
                         and previous.reviewer == reviewer and previous.reference == reference)
    conf = previous if same_decision else Confirmation(
        skill=exact, level=level, reviewer=reviewer, reference=reference, task_ids=task_ids
    )
    # Stable per-pack reference: supersede only an earlier decision of this very pack.
    # Preserve the decision history in pack.confirmations and never remove external evidence.
    record_ref = f"vel:{pack.id}:{digest(normalize_skill(exact))[:16]}"
    desc = f"Human adjudication by {reviewer}; reference {reference}; independently reviewed tasks {', '.join(task_ids)}"
    ev = SkillEvidence(
        source=EvidenceSource.ASSESSMENT, description=desc, reference=record_ref,
        assessment_mode=AssessmentMode.INDEPENDENT, verified_level=level,
    )
    existing = kb.find_skill(exact)
    if existing:
        existing.evidence = [e for e in existing.evidence if not (
            e.source == EvidenceSource.ASSESSMENT and e.reference == record_ref
        )]
    merge_skills(kb, [Skill(name=exact, evidence=[ev])])
    if not same_decision:
        pack.confirmations.append(conf)
    # Do not keep training unnecessarily once the required level is adjudicated.
    # Commercial evidence, if required, remains a separate unresolved condition.
    required = gap.requirement.required_level
    gap.done = SKILL_LEVEL_ORDER[level] >= SKILL_LEVEL_ORDER[required]
    return conf


def pack_path(root: Path, pack_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", pack_id):
        raise ValueError("Invalid pack ID")
    return root / "lab" / f"{pack_id}.json"


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".lab-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(content)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def save_pack(pack: Pack, root: Path) -> Path:
    path = pack_path(root, pack.id)
    write_atomic(path, pack.model_dump_json(indent=2))
    return path


def load_pack(root: Path, pack_id: str) -> Pack:
    pack = Pack.model_validate_json(pack_path(root, pack_id).read_text(encoding="utf-8"))
    if pack.id != pack_id:
        raise ValueError("Pack ID mismatch")
    return pack


def export_task(task: Task, path: Path) -> None:
    # Separate envelope with immutable task fingerprint; no KB, answers or credentials.
    data = {"schema_version": VERSION, "kind": "task_envelope",
            "task": task.model_dump(mode="json"), "task_fingerprint": task.fingerprint()}
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=2))


def export_review_packet(pack: Pack, path: Path) -> None:
    task, attempt = pack.active_task, pack.pending_attempt
    if not task or not attempt:
        raise ValueError("No pending attempt")
    data = {
        "schema_version": VERSION, "kind": "review_packet",
        "task": task.model_dump(mode="json"), "task_fingerprint": task.fingerprint(),
        "attempt": attempt.model_dump(mode="json"), "attempt_fingerprint": attempt.fingerprint(),
    }
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=2))


def current_match(pack: Pack, kb: KnowledgeBase) -> MatchResult:
    # This is a gap-only recheck; do not pretend it is the full original vacancy score.
    return match_vacancy(Vacancy(
        id=pack.vacancy_id, title=pack.vacancy_title, company=pack.company,
        requirements=[g.requirement for g in pack.gaps],
    ), kb)
