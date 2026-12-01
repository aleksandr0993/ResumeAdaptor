from __future__ import annotations

from core.config import Settings, get_settings
from core.models import (
    AssessmentMode,
    EvidenceSource,
    KnowledgeBase,
    MatchResult,
    RequirementImportance,
    SKILL_LEVEL_ORDER,
    Skill,
    SkillEvidence,
    SkillLevel,
    SkillMatch,
    SkillMatchStatus,
    Vacancy,
    VacancyRequirement,
)
from core.skill_names import contains_skill, normalize_skill


def _independent_assessment(e: SkillEvidence) -> bool:
    return (
        e.source == EvidenceSource.ASSESSMENT
        and e.assessment_mode == AssessmentMode.INDEPENDENT
        and e.verified_level != SkillLevel.UNKNOWN
        and bool((e.reference or "").strip())
        and bool(e.description.strip())
    )


def is_declared(e: SkillEvidence) -> bool:
    return e.source in {EvidenceSource.HH_RESUME, EvidenceSource.OLD_RESUME, EvidenceSource.PORTFOLIO} or (
        e.source == EvidenceSource.QA
        and e.description in {"Manually confirmed", "Explicit self-report"}
    )


def is_resume_skill(skill: Skill) -> bool:
    """An existing explicit claim or independent assessment, not an inference."""
    return any(is_declared(e) or _independent_assessment(e) for e in skill.evidence)


def _requirements(vacancy: Vacancy) -> list[VacancyRequirement]:
    """Deduplicate aliases without discarding the stricter requirement."""
    by_key: dict[str, VacancyRequirement] = {}
    for requirement in vacancy.requirements:
        key = normalize_skill(requirement.skill)
        if not key:
            continue
        if key not in by_key:
            by_key[key] = requirement.model_copy(deep=True)
            continue
        previous = by_key[key]
        if requirement.importance == RequirementImportance.MUST_HAVE:
            previous.importance = RequirementImportance.MUST_HAVE
        previous.required_level = max(
            (previous.required_level, requirement.required_level), key=SKILL_LEVEL_ORDER.__getitem__
        )
        years = [y for y in (previous.min_years, requirement.min_years) if y is not None]
        previous.min_years = max(years) if years else None
        previous.commercial_required |= requirement.commercial_required
        if requirement.context and requirement.context != previous.context:
            previous.context = " | ".join(filter(None, (previous.context, requirement.context)))
    return list(by_key.values())


def _match_requirement(req: VacancyRequirement, kb: KnowledgeBase) -> SkillMatch:
    key = normalize_skill(req.skill)
    skills = [s for s in kb.skills if normalize_skill(s.name) == key]
    evidence = [e for s in skills for e in s.evidence]
    details = [
        f"{e.source.value}: {e.description}" + (f" [{e.reference or e.url}]" if e.reference or e.url else "")
        for e in evidence
    ]
    assessed = [e.verified_level for e in evidence if _independent_assessment(e)]
    # Conflicting assessments cannot silently upgrade the verified level.
    level = min(assessed, key=SKILL_LEVEL_ORDER.__getitem__) if assessed else SkillLevel.UNKNOWN
    level_ok = bool(assessed) and SKILL_LEVEL_ORDER[level] >= SKILL_LEVEL_ORDER[req.required_level]
    needs_work = req.min_years is not None or req.commercial_required
    work_ok = not needs_work or any(
        e.source == EvidenceSource.WORK_VERIFICATION
        and bool((e.reference or "").strip())
        and bool(e.description.strip())
        and (not req.commercial_required or e.commercial)
        and (req.min_years is None or (e.verified_years is not None and e.verified_years >= req.min_years))
        for e in evidence
    )
    if level_ok and work_ok:
        status = SkillMatchStatus.VERIFIED
        reason = "Independent assessed level and any explicit experience constraints are supported."
    elif assessed or any(
        e.source in {EvidenceSource.ASSESSMENT, EvidenceSource.WORK_VERIFICATION}
        and bool((e.reference or "").strip()) and bool(e.description.strip())
        for e in evidence
    ):
        status = SkillMatchStatus.PARTIAL
        reasons = []
        if not level_ok:
            reasons.append("Independent required level not verified")
        if not work_ok:
            reasons.append("Required work experience not verified")
        reason = "; ".join(reasons)
    elif any(is_declared(e) for e in evidence):
        status = SkillMatchStatus.DECLARED
        reason = "Self-reported; practical level and independence have not been verified."
    else:
        mentions = []
        for exp in kb.experience:
            if any(normalize_skill(s) == key for s in exp.skills) or contains_skill(
                " ".join([exp.description] + exp.achievements), req.skill
            ):
                mentions.append(f"Mention in experience: {exp.company}")
        for project in kb.projects:
            if any(normalize_skill(s) == key for s in project.skills) or contains_skill(
                " ".join([project.name, project.description] + project.highlights), req.skill
            ):
                mentions.append(f"Mention in project: {project.name}")
        details.extend(mentions)
        if skills or mentions:
            status = SkillMatchStatus.MENTIONED
            reason = "A mention or imported entry is not evidence of ability; it may even be a negation."
        else:
            status = SkillMatchStatus.UNKNOWN
            reason = "No reliable evidence in the knowledge base; ability is unknown."
    return SkillMatch(
        requirement=req,
        matched=status == SkillMatchStatus.VERIFIED,
        status=status,
        verified_level=level,
        confidence=1.0 if status == SkillMatchStatus.VERIFIED else 0.0,
        evidence=list(dict.fromkeys(details)),
        reason=reason,
    )


def match_vacancy(
    vacancy: Vacancy, kb: KnowledgeBase, settings: Settings | None = None,
) -> MatchResult:
    settings = settings or get_settings()
    requirements = _requirements(vacancy)
    result = MatchResult(
        vacancy=vacancy.model_copy(update={"requirements": requirements}),
        coverage_version=2,
        matches=[_match_requirement(req, kb) for req in requirements],
    )
    result.compute_coverage()
    # No target-driven skill insertion and no passing with an unverified must-have.
    result.target_reached = (
        bool(result.matches)
        and result.coverage_percent >= settings.target_coverage_min * 100
        and all(m.matched for m in result.matches if m.requirement.importance == RequirementImportance.MUST_HAVE)
    )
    return result
