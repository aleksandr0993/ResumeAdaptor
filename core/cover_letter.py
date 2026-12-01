from __future__ import annotations

from core.models import CoverLetter, KnowledgeBase, MatchResult, TailoredResume
from core.skill_names import normalize_skill


def generate_cover_letter(
    kb: KnowledgeBase, match: MatchResult, tailored: TailoredResume,
) -> CoverLetter:
    """A conservative draft that cannot invent years, employers or proficiency."""
    verified = [m.requirement.skill for m in match.matches if m.matched]
    relevant = {normalize_skill(m.requirement.skill) for m in match.matches}
    verified_keys = {normalize_skill(s) for s in verified}
    declared = [s for s in tailored.skills if normalize_skill(s) in relevant - verified_keys]
    paragraphs = ["Здравствуйте!", f"Меня заинтересовала вакансия «{match.vacancy.title}»."]
    if verified:
        paragraphs.append("По результатам практической проверки подтверждены следующие требования: " + ", ".join(verified) + ".")
    if declared:
        paragraphs.append("В моём резюме также указаны навыки: " + ", ".join(declared) + ".")
    paragraphs.append("Буду рад обсудить мой опыт и выполнить практическое задание.")
    if kb.person.full_name:
        paragraphs.append("С уважением,\n" + kb.person.full_name)
    return CoverLetter(
        vacancy_id=match.vacancy.id, company=match.vacancy.company,
        position=match.vacancy.title, text="\n\n".join(paragraphs),
    )
