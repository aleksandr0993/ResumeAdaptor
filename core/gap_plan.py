from __future__ import annotations

from core.llm import LLMClient
from core.models import GapPlan, GapPlanItem, MatchResult


def generate_gap_plan(match: MatchResult) -> GapPlan:
    skills_to_close = [
        m.requirement.skill
        for m in match.matches
        if m.will_add and not m.matched
    ]

    if not skills_to_close:
        return GapPlan(vacancy_id=match.vacancy.id, items=[])

    llm = LLMClient()
    system = (
        "Create a learning plan with small pet projects to gain real experience with missing skills "
        "before a job interview. Each project should be buildable in 1-2 days with AI assistance. "
        "Return JSON: {\"items\": [{\"skill\": \"...\", \"priority\": 1, \"project_title\": \"...\", "
        "\"project_description\": \"...\", \"tasks\": [\"...\"], \"estimated_hours\": 8, "
        "\"github_repo_suggestion\": \"repo-name\"}]}"
    )
    user = (
        f"Vacancy: {match.vacancy.title} at {match.vacancy.company}\n"
        f"Skills to develop real experience in:\n{skills_to_close}\n"
        f"Vacancy context:\n{match.vacancy.description[:2000]}"
    )
    data = llm.complete_json(system, user)

    items = []
    for i, item in enumerate(data.get("items", []), start=1):
        items.append(
            GapPlanItem(
                skill=item.get("skill", ""),
                priority=item.get("priority", i),
                project_title=item.get("project_title", ""),
                project_description=item.get("project_description", ""),
                tasks=item.get("tasks", []),
                estimated_hours=item.get("estimated_hours", 8),
                github_repo_suggestion=item.get("github_repo_suggestion", ""),
            )
        )

    # Fallback if LLM returns empty
    if not items:
        for i, skill in enumerate(skills_to_close, start=1):
            items.append(
                GapPlanItem(
                    skill=skill,
                    priority=i,
                    project_title=f"{skill} practice project",
                    project_description=f"Build a small end-to-end project demonstrating {skill} skills relevant to {match.vacancy.title}.",
                    tasks=[
                        f"Research {skill} best practices",
                        f"Implement a minimal working example with {skill}",
                        "Document results in README",
                        "Push to GitHub",
                    ],
                    estimated_hours=8,
                    github_repo_suggestion=f"{skill.lower().replace(' ', '-')}-practice",
                )
            )

    return GapPlan(vacancy_id=match.vacancy.id, items=items)
