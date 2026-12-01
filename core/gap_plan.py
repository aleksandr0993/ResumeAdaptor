from __future__ import annotations

from core.models import GapPlan, GapPlanItem, MatchResult, RequirementImportance, SkillMatchStatus


def generate_gap_plan(match: MatchResult) -> GapPlan:
    items = []
    gaps = sorted(
        (m for m in match.matches if not m.matched),
        key=lambda m: m.requirement.importance != RequirementImportance.MUST_HAVE,
    )
    for i, m in enumerate(gaps, start=1):
        req = m.requirement
        tasks = [
            "Review the exact vacancy requirement and identify an appropriate practical task.",
            "Attempt a representative task without AI; record the result and obtain human review.",
            "Record the independently assessed level and a reference to the reviewed artifact.",
        ]
        if m.status == SkillMatchStatus.UNKNOWN:
            tasks.insert(0, "Establish whether the skill has been used before; unknown is not the same as absent.")
        if req.min_years is not None or req.commercial_required:
            tasks.append("Separately verify actual work history and duration; a pet project cannot substitute for commercial tenure.")
        items.append(GapPlanItem(
            skill=req.skill, priority=i,
            project_title=f"{req.skill}: verification and practice",
            project_description=m.reason,
            tasks=tasks,
        ))
    return GapPlan(vacancy_id=match.vacancy.id, items=items)
