"""Typer commands for the private local lab exchange."""
from __future__ import annotations

import json
from pathlib import Path

import typer

from core.config import get_settings
from core.knowledge_base import load_knowledge_base, save_knowledge_base
from core.lab import (
    Attempt, HumanReview, Role, confirm_skill, create_pack, current_match,
    eligible_receipts, export_task, export_review_packet, load_pack, next_task, review_attempt,
    save_pack, submit_attempt,
)
from core.matcher import match_vacancy
from core.models import SkillLevel, Vacancy
from core.vacancy import load_vacancy

app = typer.Typer(help="Vacancy Engineering Lab / Skill Atlas JSON exchange")


def _fail(exc: Exception) -> None:
    typer.echo(f"Ошибка: {exc}", err=True)
    raise typer.Exit(1)


def _vacancy(source: str) -> Vacancy:
    path = Path(source)
    if path.suffix.lower() == ".json" and path.is_file():
        payload = json.loads(path.read_text(encoding="utf-8"))
        # Recompute the match from the current KB, never trust cached coverage.
        return Vacancy.model_validate(payload.get("vacancy", payload))
    return load_vacancy(source)


@app.command("start")
def start(source: str, role: Role = typer.Option(..., "--role")):
    """Create a private pack from a vacancy or cached vacancy JSON."""
    settings = get_settings()
    try:
        kb = load_knowledge_base(settings.knowledge_base_path)
        pack = create_pack(match_vacancy(_vacancy(source), kb, settings), role)
        path = save_pack(pack, settings.data_dir)
        typer.echo(f"Pack ID: {pack.id}\nГрупп требований к проверке: {len(pack.gaps)}\n{path}")
        typer.echo(f"Следующее задание: python cli.py lab next {pack.id} --output task.json")
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command("next")
def next_command(pack_id: str, output: Path = typer.Option(..., "--output")):
    """Issue one task (or re-export the same active task)."""
    settings = get_settings()
    try:
        pack = load_pack(settings.data_dir, pack_id)
        task = next_task(pack)
        if task is None:
            typer.echo("Нет доступных заданий. Проверьте lab status и отдельные требования к стажу.")
            return
        save_pack(pack, settings.data_dir)
        export_task(task, output)
        typer.echo(f"{task.title}\n{task.prompt}\n{task.inputs}\n{task.expected_output}")
        typer.echo(f"JSON: {output}\nОткрыть в lab/skill-atlas-bridge.html.")
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command("submit")
def submit(pack_id: str, attempt_file: Path, review_output: Path = typer.Option(..., "--review-output")):
    """Import an untrusted attempt; does not change the knowledge base."""
    settings = get_settings()
    try:
        pack = load_pack(settings.data_dir, pack_id)
        attempt = Attempt.model_validate_json(attempt_file.read_text(encoding="utf-8"))
        submit_attempt(pack, attempt)
        save_pack(pack, settings.data_dir)
        export_review_packet(pack, review_output)
        typer.echo(f"Попытка зарегистрирована, ожидает проверки: {review_output}. База навыков не изменена.")
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command("review-packet")
def review_packet(pack_id: str, output: Path = typer.Option(..., "--output")):
    """Re-export the pending attempt packet if its first export was interrupted."""
    settings = get_settings()
    try:
        export_review_packet(load_pack(settings.data_dir, pack_id), output)
        typer.echo(str(output))
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command("schema")
def schema(output: Path = typer.Option(..., "--output")):
    """Export model schemas for an authorized Skill Atlas native adapter."""
    from core.lab import VERSION, Pack, Task, write_atomic
    payload = {"schema_version": VERSION, "task": Task.model_json_schema(),
               "attempt": Attempt.model_json_schema(), "human_review": HumanReview.model_json_schema(),
               "vacancy_pack": Pack.model_json_schema()}
    write_atomic(output, json.dumps(payload, ensure_ascii=False, indent=2))
    typer.echo(str(output))


@app.command("review")
def review(pack_id: str, review_file: Path):
    """Record a human review, advance difficulty and create a local receipt."""
    settings = get_settings()
    try:
        pack = load_pack(settings.data_dir, pack_id)
        decision = HumanReview.model_validate_json(review_file.read_text(encoding="utf-8"))
        receipt = review_attempt(pack, decision)
        save_pack(pack, settings.data_dir)
        typer.echo(f"Pass: {receipt.passed}; independent evidence eligible: {receipt.eligible_independent}")
        typer.echo("База навыков не изменена. Уровень фиксируется отдельной командой confirm.")
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command("confirm")
def confirm(
    pack_id: str, skill: str, level: SkillLevel,
    reviewer: str = typer.Option(..., "--reviewer"),
    reference: str = typer.Option(..., "--reference"),
):
    """Explicit human adjudication; no automatic promotion from an attempt."""
    settings = get_settings()
    try:
        pack = load_pack(settings.data_dir, pack_id)
        kb = load_knowledge_base(settings.knowledge_base_path)
        conf = confirm_skill(pack, kb, skill, level, reviewer, reference)
        # Write the local audit before updating the KB; both writes are private.
        save_pack(pack, settings.data_dir)
        save_knowledge_base(kb, settings.knowledge_base_path)
        typer.echo(f"Подтверждённый уровень: {conf.skill} — {conf.level.value}")
        typer.echo("Коммерческий опыт не изменён. Повторите analyze для полного пересчёта вакансии.")
    except (ValueError, OSError) as exc:
        _fail(exc)


@app.command("status")
def status(pack_id: str):
    """Show evidence, blockers and next action without exposing answers."""
    settings = get_settings()
    try:
        pack = load_pack(settings.data_dir, pack_id)
        kb = load_knowledge_base(settings.knowledge_base_path)
        result = current_match(pack, kb)
        typer.echo(f"{pack.vacancy_title} | {pack.role.value} | {pack.id}")
        typer.echo(f"Попыток проверено: {len(pack.receipts)}; решений об уровне: {len(pack.confirmations)}")
        for gap, m in zip(pack.gaps, result.matches):
            levels = [level.value for level in SkillLevel if eligible_receipts(pack, gap.requirement.skill, level)]
            typer.echo(
                f"{gap.requirement.skill}: {m.status.value}; next S{gap.next_stage}; "
                f"eligible for human review: {', '.join(levels) or '—'}; "
                f"work evidence: {'separate check' if gap.work_evidence_needed else 'not specified'}; "
                f"done={gap.done}, exhausted={gap.exhausted}"
            )
        if pack.pending_attempt:
            typer.echo("Следующее действие: review")
        elif pack.active_task:
            typer.echo(f"Следующее действие: submit ({pack.active_task.task_id})")
        else:
            typer.echo("Следующее действие: confirm при достаточных доказательствах, иначе next")
    except (ValueError, OSError) as exc:
        _fail(exc)
