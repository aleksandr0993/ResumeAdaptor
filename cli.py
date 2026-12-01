#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table

from core.application_store import load_application, new_application_id, save_application
from core.config import get_settings
from core.cover_letter import generate_cover_letter
from core.gap_plan import generate_gap_plan
from core.ingest.files import ingest_file
from core.ingest.github import fetch_github_profile
from core.ingest.hh_resume import fetch_hh_resume
from core.ingest.qa import run_interactive_qa
from core.knowledge_base import (
    load_knowledge_base,
    merge_experience,
    merge_projects,
    merge_skills,
    save_knowledge_base,
)
from core.matcher import match_vacancy
from core.models import (
    Application, ApplicationStatus, AssessmentMode, EvidenceSource, Skill, SkillEvidence, SkillLevel,
)
from core.render.pdf import render_pdf
from core.tailor import tailor_resume
from core.vacancy import load_vacancy

app = typer.Typer(help="ResumeAdaptor — адаптация резюме под вакансии DS/ML")
console = Console()

from core.lab_cli import app as lab_app
app.add_typer(lab_app, name="lab")


@app.command()
def ingest(
    source: str = typer.Argument(..., help="Источник: hh, github, file:<path>, qa"),
    resume_id: str = typer.Option(None, "--resume-id", help="ID резюме на hh.ru"),
):
    """Импортировать источники опыта в базу знаний."""
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    kb = load_knowledge_base(settings.knowledge_base_path)

    try:
        if source == "hh":
            console.print("[bold]Импорт резюме с hh.ru...[/bold]")
            fragment = fetch_hh_resume(resume_id)
            kb.person = fragment.person if fragment.person.full_name else kb.person
            merge_skills(kb, fragment.skills)
            merge_experience(kb, fragment.experience)
        elif source == "github":
            console.print("[bold]Импорт профиля GitHub...[/bold]")
            fragment = fetch_github_profile()
            merge_skills(kb, fragment.skills)
            merge_projects(kb, fragment.projects)
        elif source.startswith("file:"):
            path = Path(source[5:])
            console.print(f"[bold]Импорт файла {path}...[/bold]")
            fragment = ingest_file(path)
            if fragment.person.full_name:
                kb.person = fragment.person
            merge_skills(kb, fragment.skills)
            merge_experience(kb, fragment.experience)
            merge_projects(kb, fragment.projects)
        elif source == "qa":
            console.print("[bold]Интерактивные вопросы...[/bold]")
            skills, qa_responses = run_interactive_qa()
            merge_skills(kb, skills)
            kb.qa_responses.extend(qa_responses)
        else:
            console.print(f"[red]Неизвестный источник: {source}[/red]")
            raise typer.Exit(1)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    except FileNotFoundError as e:
        console.print(f"[red]Файл не найден: {e}[/red]")
        raise typer.Exit(1)

    save_knowledge_base(kb, settings.knowledge_base_path)
    console.print(f"[green]База опыта сохранена: {settings.knowledge_base_path}[/green]")
    console.print(f"  Навыков: {len(kb.skills)}, опыт: {len(kb.experience)}, проектов: {len(kb.projects)}")


@app.command()
def auth():
    """Авторизация в hh.ru (OAuth)."""
    from core.hh.auth import HHAuth

    settings = get_settings()
    auth_client = HHAuth(settings)
    token = auth_client.authenticate()
    console.print("[green]Авторизация успешна. Токен сохранён.[/green]")
    console.print(f"  Токен: {token[:20]}...")


@app.command()
def analyze(
    vacancy: str = typer.Argument(..., help="URL/ID вакансии hh.ru или путь к текстовому файлу"),
):
    """Проанализировать вакансию и показать матчинг с базой опыта."""
    settings = get_settings()
    kb = load_knowledge_base(settings.knowledge_base_path)
    if not kb.skills and not kb.experience and not kb.projects:
        console.print("[red]База опыта пуста. Сначала выполните: python cli.py ingest ...[/red]")
        raise typer.Exit(1)

    vac = load_vacancy(vacancy)
    result = match_vacancy(vac, kb, settings)

    table = Table(title=f"Матчинг: {vac.title} @ {vac.company}")
    table.add_column("Навык")
    table.add_column("Важность")
    table.add_column("Статус")
    table.add_column("Подтверждённый уровень")
    table.add_column("Основание")

    labels = {"verified": "подтверждено", "partial": "частично", "declared": "самооценка", "mentioned": "упоминание", "unknown": "неизвестно"}
    for m in result.matches:
        status = labels[m.status.value]
        table.add_row(
            m.requirement.skill,
            m.requirement.importance.value,
            status,
            m.verified_level.value,
            "\n".join([m.reason] + m.evidence),
        )

    console.print(table)
    console.print(Panel(
        f"Подтверждённое покрытие: [bold]{result.coverage_percent:.0f}%[/bold]\n"
        f"Покрытие сведениями (не соответствие): {result.evidence_presence_percent:.0f}%\n"
        f"Must-have: {result.must_have_coverage * 100:.0f}%\n"
        f"Nice-to-have: {result.nice_to_have_coverage * 100:.0f}%\n"
        f"Требуют проверки/развития: {', '.join(result.skills_to_develop) or '—'}",
        title="Итог",
    ))

    vac_cache = settings.data_dir / "vacancies" / f"{vac.id or 'local'}.json"
    vac_cache.parent.mkdir(parents=True, exist_ok=True)
    vac_cache.write_text(json.dumps({"vacancy": vac.model_dump(), "match": result.model_dump()}, indent=2, default=str), encoding="utf-8")
    console.print(f"[dim]Кэш сохранён: {vac_cache}[/dim]")


@app.command()
def tailor(
    vacancy: str = typer.Argument(..., help="URL/ID вакансии hh.ru или путь к текстовому файлу"),
):
    """Адаптировать резюме, сгенерировать письмо и gap-план."""
    settings = get_settings()
    kb = load_knowledge_base(settings.knowledge_base_path)
    vac = load_vacancy(vacancy)
    result = match_vacancy(vac, kb, settings)

    console.print("[bold]Адаптация резюме...[/bold]")
    tailored = tailor_resume(kb, result)

    console.print("[bold]Генерация сопроводительного письма...[/bold]")
    letter = generate_cover_letter(kb, result, tailored)

    console.print("[bold]Генерация gap-плана...[/bold]")
    gaps = generate_gap_plan(result)

    app_id = new_application_id()
    application = Application(
        id=app_id,
        vacancy_id=vac.id or "local",
        vacancy_title=vac.title,
        company=vac.company,
        resume_id=kb.person.hh_resume_id,
        tailored_resume=tailored,
        cover_letter=letter,
        gap_plan=gaps,
        match_result=result,
        status=ApplicationStatus.READY,
    )

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    pdf_name = f"resume_{vac.id or app_id}.pdf"
    pdf_path = settings.output_dir / pdf_name
    render_pdf(tailored, pdf_path)
    application.pdf_path = str(pdf_path)

    save_application(application, settings)
    console.print(f"[green]Готово. Application ID: {app_id}[/green]")
    console.print(f"  PDF: {pdf_path}")

    if tailored.changes_summary:
        console.print("\n[bold]Изменения в резюме:[/bold]")
        for change in tailored.changes_summary:
            console.print(f"  • {change}")

    console.print(Panel(letter.text, title="Сопроводительное письмо"))

    if gaps.items:
        console.print("\n[bold]Gap-план (проекты до собеседования):[/bold]")
        for item in gaps.items:
            console.print(f"  [{item.priority}] {item.skill}: {item.project_title}")
            for task in item.tasks:
                console.print(f"      - {task}")


@app.command()
def apply(
    application_id: str = typer.Argument(..., help="ID заявки из команды tailor"),
    skip_hh_update: bool = typer.Option(False, "--skip-hh-update", help="Не обновлять резюме на hh.ru"),
):
    """Предпросмотр и отправка отклика на hh.ru."""
    settings = get_settings()
    application = load_application(application_id, settings)

    if not application.tailored_resume or not application.cover_letter:
        console.print("[red]Заявка не содержит резюме или письма. Выполните tailor сначала.[/red]")
        raise typer.Exit(1)

    result = application.match_result
    if result is None or result.coverage_version != 2:
        console.print("[red]Устаревшая оценка навыков. Повторите tailor перед отправкой.[/red]")
        raise typer.Exit(1)
    tailored = application.tailored_resume
    letter = application.cover_letter

    coverage_line = (
        f"Подтверждённое покрытие: {result.coverage_percent:.0f}%\n"
        if result
        else "Покрытие: —\n"
    )

    console.print(Panel(
        f"Вакансия: [bold]{application.vacancy_title}[/bold] @ {application.company}\n"
        f"{coverage_line}"
        f"PDF: {application.pdf_path}",
        title=f"Заявка {application_id}",
    ))

    if tailored.changes_summary:
        console.print("\n[bold]Изменения:[/bold]")
        for c in tailored.changes_summary:
            console.print(f"  • {c}")

    console.print(Panel(letter.text, title="Сопроводительное письмо"))

    if application.gap_plan and application.gap_plan.items:
        console.print("\n[bold yellow]Gap-план (навыки для подготовки):[/bold yellow]")
        for item in application.gap_plan.items:
            console.print(f"  • {item.skill}: {item.project_title}")

    if not Confirm.ask("\nОтправить отклик на hh.ru?", default=False):
        console.print("[yellow]Отменено.[/yellow]")
        raise typer.Exit(0)

    if not application.vacancy_id or application.vacancy_id == "local":
        console.print("[red]Нельзя отправить: вакансия не с hh.ru (нет vacancy_id).[/red]")
        raise typer.Exit(1)

    resume_id = application.resume_id or tailored.person.hh_resume_id
    if not resume_id:
        console.print("[red]Не указан resume_id. Импортируйте резюме с hh.ru: python cli.py ingest hh[/red]")
        raise typer.Exit(1)

    from core.hh.client import HHClient

    client = HHClient(settings)

    try:
        if not skip_hh_update:
            console.print("[bold]Обновление резюме на hh.ru...[/bold]")
            payload = client.build_resume_update_payload(
                resume_id,
                {
                    "skills": tailored.skills,
                    "summary": tailored.summary,
                    "experience": [e.model_dump() for e in tailored.experience],
                },
            )
            client.update_resume(resume_id, payload)
            console.print("[green]Резюме обновлено.[/green]")

        console.print("[bold]Отправка отклика...[/bold]")
        response = client.apply_to_vacancy(
            application.vacancy_id,
            resume_id,
            letter.text,
        )
        application.status = ApplicationStatus.SENT
        from datetime import datetime
        application.sent_at = datetime.now()
        application.metadata["hh_response"] = response
        save_application(application, settings)
        console.print("[green]Отклик отправлен![/green]")

    except PermissionError as e:
        error_str = str(e)
        if "test_required" in error_str:
            console.print("[red]Вакансия требует прохождения теста — отклик через API недоступен.[/red]")
            console.print(f"  Откройте вакансию вручную: https://hh.ru/vacancy/{application.vacancy_id}")
        else:
            console.print(f"[red]Ошибка hh.ru: {e}[/red]")
        application.status = ApplicationStatus.FAILED
        save_application(application, settings)
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Ошибка: {e}[/red]")
        application.status = ApplicationStatus.FAILED
        save_application(application, settings)
        raise typer.Exit(1)


@app.command("record-assessment")
def record_assessment(
    skill: str,
    level: SkillLevel,
    reference: str = typer.Option(..., "--reference", help="Ссылка/ID проверенной работы"),
    description: str = typer.Option(..., "--description", help="Что проверено и кем"),
    mode: AssessmentMode = typer.Option(..., "--mode"),
):
    """Record an already human-reviewed assessment, not a self-estimated level."""
    if level == SkillLevel.UNKNOWN or mode == AssessmentMode.UNSPECIFIED or not all(
        v.strip() for v in (skill, reference, description)
    ):
        console.print("[red]Нужны навык, проверенный уровень, режим и ссылка на проверку.[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    kb = load_knowledge_base(settings.knowledge_base_path)
    merge_skills(kb, [Skill(name=skill, evidence=[SkillEvidence(
        source=EvidenceSource.ASSESSMENT, verified_level=level, assessment_mode=mode,
        reference=reference, description=description,
    )])])
    save_knowledge_base(kb, settings.knowledge_base_path)
    console.print("Результат проверки записан. Оценка пересчитывается при analyze.")


@app.command("record-work-evidence")
def record_work_evidence(
    skill: str,
    reference: str = typer.Option(..., "--reference", help="Ссылка/ID проверенного опыта"),
    description: str = typer.Option(..., "--description", help="Что проверено и кем"),
    years: float = typer.Option(..., "--years", min=0),
    commercial: bool = typer.Option(False, "--commercial"),
):
    """Record a human-verified duration and work context; does not verify skill level."""
    import math
    if not all(v.strip() for v in (skill, reference, description)) or not math.isfinite(years):
        console.print("[red]Нужны навык, конечное число лет и ссылка на проверку.[/red]")
        raise typer.Exit(1)
    settings = get_settings()
    kb = load_knowledge_base(settings.knowledge_base_path)
    merge_skills(kb, [Skill(name=skill, evidence=[SkillEvidence(
        source=EvidenceSource.WORK_VERIFICATION, verified_years=years, commercial=commercial,
        reference=reference, description=description,
    )])])
    save_knowledge_base(kb, settings.knowledge_base_path)


@app.command()
def show_kb():
    """Показать текущую базу опыта."""
    settings = get_settings()
    kb = load_knowledge_base(settings.knowledge_base_path)
    console.print(Panel(
        f"Имя: {kb.person.full_name}\n"
        f"Должность: {kb.person.title}\n"
        f"Навыков: {len(kb.skills)}\n"
        f"Опыт: {len(kb.experience)}\n"
        f"Проектов: {len(kb.projects)}",
        title="База опыта",
    ))
    if kb.skills:
        console.print("Навыки: " + ", ".join(s.name for s in kb.skills[:30]))


if __name__ == "__main__":
    app()
