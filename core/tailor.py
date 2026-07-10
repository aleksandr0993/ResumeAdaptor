from __future__ import annotations

from core.llm import LLMClient
from core.models import (
    KnowledgeBase,
    MatchResult,
    TailoredExperience,
    TailoredResume,
)


def tailor_resume(kb: KnowledgeBase, match: MatchResult) -> TailoredResume:
    llm = LLMClient()
    skills_to_add = [
        {
            "skill": m.requirement.skill,
            "placement": m.placement,
            "context": m.requirement.context,
        }
        for m in match.matches
        if m.will_add and not m.matched
    ]

    system = (
        "You tailor a data science / ML resume for a specific job vacancy. "
        "Weave required skills naturally into work experience achievements. "
        "Do not invent companies or job titles — only enhance bullet points with relevant skills. "
        "Return JSON with keys: summary, skills, experience, changes_summary."
    )

    kb_summary = {
        "person": kb.person.model_dump(),
        "skills": [s.model_dump() for s in kb.skills],
        "experience": [e.model_dump() for e in kb.experience],
        "projects": [p.model_dump() for p in kb.projects],
        "education": [e.model_dump() for e in kb.education],
    }

    user = (
        f"Vacancy: {match.vacancy.title} at {match.vacancy.company}\n"
        f"Vacancy description:\n{match.vacancy.description[:4000]}\n\n"
        f"Skills to weave in:\n{skills_to_add}\n\n"
        f"Current knowledge base:\n{kb_summary}\n\n"
        f"Target coverage: 70-80%. Enhance experience bullets to demonstrate these skills realistically."
    )

    data = llm.complete_json(system, user)

    tailored = TailoredResume(
        person=kb.person,
        summary=data.get("summary", kb.person.summary),
        skills=data.get("skills", [s.name for s in kb.skills]),
        education=kb.education,
        projects=kb.projects,
        changes_summary=data.get("changes_summary", []),
        source_vacancy_id=match.vacancy.id,
    )

    for exp_data in data.get("experience", kb.experience):
        if isinstance(exp_data, dict):
            tailored.experience.append(
                TailoredExperience(
                    id=exp_data.get("id", ""),
                    company=exp_data.get("company", ""),
                    position=exp_data.get("position", ""),
                    start_date=exp_data.get("start_date"),
                    end_date=exp_data.get("end_date"),
                    is_current=exp_data.get("is_current", False),
                    achievements=exp_data.get("achievements", []),
                    skills=exp_data.get("skills", []),
                )
            )
        else:
            for orig in kb.experience:
                tailored.experience.append(
                    TailoredExperience(
                        id=orig.id,
                        company=orig.company,
                        position=orig.position,
                        start_date=orig.start_date,
                        end_date=orig.end_date,
                        is_current=orig.is_current,
                        achievements=orig.achievements,
                        skills=orig.skills,
                    )
                )
            break

    if not tailored.experience:
        for orig in kb.experience:
            tailored.experience.append(
                TailoredExperience(
                    id=orig.id,
                    company=orig.company,
                    position=orig.position,
                    start_date=orig.start_date,
                    end_date=orig.end_date,
                    is_current=orig.is_current,
                    achievements=orig.achievements,
                    skills=orig.skills,
                )
            )

    for skill_add in skills_to_add:
        skill_name = skill_add["skill"]
        if skill_name not in tailored.skills:
            tailored.skills.append(skill_name)

    return tailored
