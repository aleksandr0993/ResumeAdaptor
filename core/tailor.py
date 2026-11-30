from __future__ import annotations

from core.matcher import is_resume_skill
from core.models import KnowledgeBase, MatchResult, TailoredExperience, TailoredResume
from core.skill_names import normalize_skill


def tailor_resume(kb: KnowledgeBase, match: MatchResult) -> TailoredResume:
    """Prioritize existing claims; never generate new skills or achievements."""
    relevant = {normalize_skill(m.requirement.skill) for m in match.matches}
    supported = {}
    for skill in kb.skills:
        if is_resume_skill(skill):
            supported.setdefault(normalize_skill(skill.name), skill.name)
    ordered = sorted(supported, key=lambda key: key not in relevant)
    return TailoredResume(
        person=kb.person,
        summary=kb.person.summary,
        skills=[supported[key] for key in ordered],
        experience=[
            TailoredExperience(
                id=exp.id, company=exp.company, position=exp.position,
                start_date=exp.start_date, end_date=exp.end_date, is_current=exp.is_current,
                achievements=exp.achievements or ([exp.description] if exp.description else []),
                skills=exp.skills,
            )
            for exp in kb.experience
        ],
        projects=kb.projects,
        education=kb.education,
        changes_summary=["Prioritized existing explicitly declared or independently assessed skills. No new claims added."],
        source_vacancy_id=match.vacancy.id,
    )
