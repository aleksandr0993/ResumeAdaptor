from __future__ import annotations

import re
import uuid

import httpx

from core.config import Settings, get_settings
from core.skill_names import contains_skill
from core.models import (
    EvidenceSource,
    KnowledgeBase,
    PersonInfo,
    Project,
    Skill,
    SkillEvidence,
    SkillLevel,
)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or str(uuid.uuid4())[:8]


def fetch_github_profile(username: str | None = None, settings: Settings | None = None) -> KnowledgeBase:
    settings = settings or get_settings()
    username = username or settings.github_username
    if not username:
        raise ValueError("GITHUB_USERNAME is not set")

    headers = {"Accept": "application/vnd.github+json"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    kb = KnowledgeBase()
    with httpx.Client(timeout=30.0) as client:
        user_resp = client.get(f"https://api.github.com/users/{username}", headers=headers)
        user_resp.raise_for_status()
        user_data = user_resp.json()

        kb.person = PersonInfo(
            full_name=user_data.get("name") or username,
            title=user_data.get("bio") or "Data Scientist / ML Engineer",
            summary=user_data.get("bio") or "",
        )

        repos_resp = client.get(
            f"https://api.github.com/users/{username}/repos",
            headers=headers,
            params={"sort": "updated", "per_page": 30},
        )
        repos_resp.raise_for_status()
        repos = repos_resp.json()

        skill_set: dict[str, Skill] = {}
        for repo in repos:
            if repo.get("fork"):
                continue
            name = repo.get("name", "")
            description = repo.get("description") or ""
            url = repo.get("html_url")
            language = repo.get("language")

            readme_text = ""
            try:
                readme_resp = client.get(
                    f"https://api.github.com/repos/{username}/{name}/readme",
                    headers={**headers, "Accept": "application/vnd.github.raw"},
                )
                if readme_resp.status_code == 200:
                    readme_text = readme_resp.text[:2000]
            except httpx.HTTPError:
                pass

            project_skills = _infer_skills_from_text(f"{name} {description} {readme_text} {language or ''}")
            kb.projects.append(
                Project(
                    id=_slug(name),
                    name=name,
                    description=description,
                    url=url,
                    skills=project_skills,
                    highlights=[readme_text[:300]] if readme_text else [],
                )
            )
            for skill_name in project_skills:
                if skill_name not in skill_set:
                    skill_set[skill_name] = Skill(
                        name=skill_name,
                        level=SkillLevel.UNKNOWN,
                        confirmed=False,
                        evidence=[
                            SkillEvidence(
                                source=EvidenceSource.GITHUB,
                                description=f"Mentioned in repository metadata/README: {name}",
                                url=url,
                            )
                        ],
                    )
                else:
                    skill_set[skill_name].evidence.append(
                        SkillEvidence(
                            source=EvidenceSource.GITHUB,
                            description=f"Mentioned in repository metadata/README: {name}",
                            url=url,
                        )
                    )

        kb.skills = list(skill_set.values())
    return kb


def _infer_skills_from_text(text: str) -> list[str]:
    known = [
        "Python", "PyTorch", "TensorFlow", "Keras", "scikit-learn", "pandas", "NumPy",
        "SQL", "PostgreSQL", "Spark", "Airflow", "MLflow", "Docker", "Kubernetes",
        "FastAPI", "Flask", "XGBoost", "LightGBM", "CatBoost", "NLP", "Transformers",
        "Hugging Face", "OpenCV", "Deep Learning", "Machine Learning", "MLOps",
        "AWS", "GCP", "Azure", "Git", "Linux", "R", "Java", "Scala", "ClickHouse",
        "Redis", "Kafka", "dbt", "Power BI", "Tableau", "LangChain", "LLM",
    ]
    return [skill for skill in known if contains_skill(text, skill)]
