from __future__ import annotations

import re
from pathlib import Path

import httpx

from core.config import Settings, get_settings
from core.llm import LLMClient
from core.models import RequirementImportance, SkillLevel, Vacancy, VacancyRequirement


def _hh_headers(settings: Settings | None = None) -> dict[str, str]:
    settings = settings or get_settings()
    return {"User-Agent": settings.hh_user_agent}


def load_vacancy(source: str, settings: Settings | None = None) -> Vacancy:
    """Load vacancy from hh.ru URL/ID or local text file."""
    settings = settings or get_settings()

    if Path(source).exists():
        text = Path(source).read_text(encoding="utf-8")
        return _parse_vacancy_text(text)

    vacancy_id = _extract_vacancy_id(source)
    if vacancy_id:
        return _fetch_hh_vacancy(vacancy_id, settings)

    return _parse_vacancy_text(source)


def _extract_vacancy_id(source: str) -> str | None:
    patterns = [
        r"hh\.ru/vacancy/(\d+)",
        r"api\.hh\.ru/vacancies/(\d+)",
        r"^(\d+)$",
    ]
    for pattern in patterns:
        if match := re.search(pattern, source):
            return match.group(1)
    return None


def _fetch_hh_vacancy(vacancy_id: str, settings: Settings) -> Vacancy:
    url = f"{settings.hh_api_base}/vacancies/{vacancy_id}"
    with httpx.Client(timeout=30.0, headers=_hh_headers(settings)) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()

    description = _strip_html(data.get("description", ""))
    vacancy = Vacancy(
        id=vacancy_id,
        title=data.get("name", ""),
        company=data.get("employer", {}).get("name", ""),
        description=description,
        url=data.get("alternate_url"),
        raw_text=f"{data.get('name', '')}\n{description}",
    )
    vacancy.requirements = extract_requirements(vacancy.raw_text)
    return vacancy


def _parse_vacancy_text(text: str) -> Vacancy:
    vacancy = Vacancy(raw_text=text, description=text)
    lines = text.strip().split("\n")
    if lines:
        vacancy.title = lines[0][:200]
    vacancy.requirements = extract_requirements(text)
    return vacancy


def extract_requirements(text: str) -> list[VacancyRequirement]:
    llm = LLMClient()
    system = (
        "Extract job requirements for a data science / ML vacancy. "
        "Return JSON: {\"requirements\": [{\"skill\": \"...\", \"importance\": \"must_have\"|\"nice_to_have\", \"context\": \"verbatim vacancy excerpt\", \"required_level\": \"unknown\"|\"beginner\"|\"intermediate\"|\"advanced\"|\"expert\", \"min_years\": null, \"commercial_required\": false}]}. "
        "Extract actual requirements, not every technology mentioned. Preserve explicit proficiency, minimum years and commercial/production experience constraints; never infer them from job title. Use unknown/null/false only when unspecified. Mark mandatory requirements as must_have. Distinguish alternatives in context; do not invent skills."
    )
    data = llm.complete_json(system, f"Vacancy text:\n\n{text}")
    requirements = []
    for item in data.get("requirements", []):
        importance_str = item.get("importance", "must_have")
        try:
            importance = RequirementImportance(importance_str)
        except ValueError:
            importance = RequirementImportance.MUST_HAVE
        requirements.append(
            VacancyRequirement(
                skill=item.get("skill", ""),
                importance=importance,
                context=item.get("context", ""),
                required_level=SkillLevel(item.get("required_level") or "unknown"),
                min_years=item.get("min_years"),
                commercial_required=item.get("commercial_required", False),
            )
        )
    return [r for r in requirements if r.skill]


def _strip_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<li>", "• ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()
