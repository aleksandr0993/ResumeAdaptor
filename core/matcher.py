from __future__ import annotations

from difflib import SequenceMatcher

from core.config import Settings, get_settings
from core.models import (
    KnowledgeBase,
    MatchResult,
    RequirementImportance,
    SkillMatch,
    Vacancy,
)


def match_vacancy(
    vacancy: Vacancy,
    kb: KnowledgeBase,
    settings: Settings | None = None,
) -> MatchResult:
    settings = settings or get_settings()
    result = MatchResult(vacancy=vacancy)

    kb_skills = {s.name.lower(): s for s in kb.skills}
    exp_skills: set[str] = set()
    for exp in kb.experience:
        exp_skills.update(s.lower() for s in exp.skills)
    for proj in kb.projects:
        exp_skills.update(s.lower() for s in proj.skills)

    all_known = set(kb_skills.keys()) | exp_skills

    for req in vacancy.requirements:
        skill_lower = req.skill.lower()
        matched = False
        confidence = 0.0
        evidence: list[str] = []

        if skill_lower in kb_skills:
            skill = kb_skills[skill_lower]
            matched = True
            confidence = 0.9 if skill.confirmed else 0.6
            evidence = [e.description for e in skill.evidence]
        else:
            for known in all_known:
                ratio = SequenceMatcher(None, skill_lower, known).ratio()
                if ratio >= 0.85:
                    matched = True
                    confidence = 0.75
                    evidence = [f"Similar to known skill: {known}"]
                    break

        if not matched:
            for exp in kb.experience:
                text = " ".join([exp.description] + exp.achievements).lower()
                if skill_lower in text or any(skill_lower in s.lower() for s in exp.skills):
                    matched = True
                    confidence = 0.7
                    evidence = [f"Mentioned in experience at {exp.company}"]
                    break

        result.matches.append(
            SkillMatch(
                requirement=req,
                matched=matched,
                confidence=confidence,
                evidence=evidence,
            )
        )

    _plan_additions(result, kb, settings)
    result.compute_coverage()
    result.target_reached = result.coverage_percent >= settings.target_coverage_min * 100
    return result


def _plan_additions(result: MatchResult, kb: KnowledgeBase, settings: Settings) -> None:
    """Decide which unmatched skills to add to reach 70-80% coverage."""
    target_min = settings.target_coverage_min

    unmatched = [m for m in result.matches if not m.matched]
    must_have_unmatched = [m for m in unmatched if m.requirement.importance == RequirementImportance.MUST_HAVE]
    nice_unmatched = [m for m in unmatched if m.requirement.importance == RequirementImportance.NICE_TO_HAVE]

    priority_list = must_have_unmatched + nice_unmatched

    for match in result.matches:
        match.will_add = False

    for match in priority_list:
        result.compute_coverage()
        if result.coverage_percent / 100 >= target_min:
            break
        if result.coverage_percent / 100 >= settings.target_coverage_max:
            break

        placement = _find_placement(match.requirement.skill, kb)
        match.will_add = True
        match.placement = placement
        match.confidence = 0.5

    result.compute_coverage()

    while result.coverage_percent / 100 > settings.target_coverage_max:
        removed = False
        for match in reversed(priority_list):
            if match.will_add and match.requirement.importance == RequirementImportance.NICE_TO_HAVE:
                match.will_add = False
                result.compute_coverage()
                removed = True
                if result.coverage_percent / 100 <= settings.target_coverage_max:
                    break
        if not removed:
            break


def _find_placement(skill: str, kb: KnowledgeBase) -> str:
    skill_lower = skill.lower()
    best_id: str | None = None
    best_score = -1

    for exp in kb.experience:
        exp_text = " ".join([exp.position, exp.description] + exp.achievements + exp.skills).lower()
        score = 0
        if skill_lower in exp_text:
            score += 3
        if any(skill_lower in s.lower() or s.lower() in skill_lower for s in exp.skills):
            score += 2
        if any(kw in exp_text for kw in ["ml", "data", "analyst", "engineer", "science", "ai"]):
            score += 1
        if score > best_score:
            best_score = score
            best_id = exp.id

    if best_id:
        return f"experience:{best_id}"
    if kb.experience:
        return f"experience:{kb.experience[0].id}"
    if kb.projects:
        return f"project:{kb.projects[0].id}"
    return "skills"
