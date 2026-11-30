from __future__ import annotations

from rich.console import Console
from rich.prompt import Prompt

from core.skill_names import contains_skill
from core.models import EvidenceSource, QAResponse, Skill, SkillEvidence, SkillLevel

console = Console()


def run_interactive_qa() -> tuple[list[Skill], list[QAResponse]]:
    """Collect clarifying answers about skills and experience."""
    console.print("\n[bold]Уточняющие вопросы о вашем опыте[/bold]")
    console.print("Введите пустую строку, чтобы завершить.\n")

    qa_responses: list[QAResponse] = []
    skills: list[Skill] = []

    questions = [
        "Какие ML-фреймворки вы использовали в продакшене?",
        "С какими облачными платформами (AWS/GCP/Azure) работали?",
        "Какие инструменты MLOps применяли (MLflow, Airflow, Kubeflow)?",
        "Опишите самый значимый ML-проект и вашу роль в нём.",
        "Какие навыки из вакансий вы хотите подчеркнуть, но они не отражены в резюме?",
    ]

    for question in questions:
        answer = Prompt.ask(f"[cyan]{question}[/cyan]", default="")
        if not answer:
            continue
        inferred = _extract_skills_from_answer(answer)
        qa_responses.append(QAResponse(question=question, answer=answer, skills_mentioned=inferred))
        for skill_name in inferred:
            skills.append(
                Skill(
                    name=skill_name,
                    level=SkillLevel.UNKNOWN,
                    confirmed=False,
                    evidence=[SkillEvidence(source=EvidenceSource.INFERRED, description=f"Mention in Q&A: {question[:50]}...")],
                )
            )

    while True:
        extra = Prompt.ask("[cyan]Дополнительный навык (или Enter для завершения)[/cyan]", default="")
        if not extra:
            break
        level_str = Prompt.ask("Самооценка (unknown/beginner/intermediate/advanced/expert)", default="unknown")
        try:
            level = SkillLevel(level_str.lower())
        except ValueError:
            level = SkillLevel.UNKNOWN
        skills.append(
            Skill(
                name=extra,
                level=level,
                confirmed=False,
                evidence=[SkillEvidence(source=EvidenceSource.QA, description="Explicit self-report")],
            )
        )

    return skills, qa_responses


def _extract_skills_from_answer(answer: str) -> list[str]:
    known = [
        "Python", "PyTorch", "TensorFlow", "scikit-learn", "pandas", "SQL", "Spark",
        "Airflow", "MLflow", "Docker", "Kubernetes", "FastAPI", "XGBoost", "NLP",
        "Transformers", "AWS", "GCP", "Azure", "LangChain", "LLM", "MLOps",
        "PostgreSQL", "ClickHouse", "Kafka", "dbt", "LightGBM", "CatBoost",
    ]
    return [s for s in known if contains_skill(answer, s)]
