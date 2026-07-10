from __future__ import annotations

from core.llm import LLMClient
from core.models import CoverLetter, KnowledgeBase, MatchResult, TailoredResume


def generate_cover_letter(
    kb: KnowledgeBase,
    match: MatchResult,
    tailored: TailoredResume,
) -> CoverLetter:
    llm = LLMClient()
    system = (
        "Write a concise, professional cover letter in Russian for a data science / ML position. "
        "Highlight relevant experience matching the vacancy. 200-300 words. "
        "Return JSON: {\"text\": \"...\"}"
    )
    user = (
        f"Vacancy: {match.vacancy.title} at {match.vacancy.company}\n"
        f"Description:\n{match.vacancy.description[:3000]}\n\n"
        f"Candidate: {kb.person.full_name}, {kb.person.title}\n"
        f"Summary: {tailored.summary}\n"
        f"Key skills: {', '.join(tailored.skills[:15])}\n"
        f"Coverage: {match.coverage_percent:.0f}%"
    )
    data = llm.complete_json(system, user)
    return CoverLetter(
        vacancy_id=match.vacancy.id,
        company=match.vacancy.company,
        position=match.vacancy.title,
        text=data.get("text", ""),
    )
