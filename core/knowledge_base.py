from __future__ import annotations

from datetime import datetime
from pathlib import Path

import yaml

from core.models import KnowledgeBase


def load_knowledge_base(path: Path) -> KnowledgeBase:
    if not path.exists():
        return KnowledgeBase()
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return KnowledgeBase.model_validate(data)


def save_knowledge_base(kb: KnowledgeBase, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    kb.updated_at = datetime.now()
    payload = kb.model_dump(mode="json")
    with path.open("w", encoding="utf-8") as f:
        yaml.dump(payload, f, allow_unicode=True, sort_keys=False, default_flow_style=False)


def merge_skills(kb: KnowledgeBase, new_skills: list) -> None:
    from core.models import Skill

    for item in new_skills:
        skill = item if isinstance(item, Skill) else Skill.model_validate(item)
        existing = kb.find_skill(skill.name)
        if existing:
            if not existing.confirmed and skill.confirmed:
                existing.confirmed = True
            existing.evidence.extend(skill.evidence)
            level_order = {"beginner": 0, "intermediate": 1, "advanced": 2, "expert": 3}
            if level_order.get(skill.level.value, 0) > level_order.get(existing.level.value, 0):
                existing.level = skill.level
            if skill.years and (not existing.years or skill.years > existing.years):
                existing.years = skill.years
        else:
            kb.skills.append(skill)


def merge_experience(kb: KnowledgeBase, new_experience: list) -> None:
    from core.models import WorkExperience

    existing_ids = {e.id for e in kb.experience}
    for item in new_experience:
        exp = item if isinstance(item, WorkExperience) else WorkExperience.model_validate(item)
        if exp.id not in existing_ids:
            kb.experience.append(exp)
            existing_ids.add(exp.id)


def merge_projects(kb: KnowledgeBase, new_projects: list) -> None:
    from core.models import Project

    existing_ids = {p.id for p in kb.projects}
    for item in new_projects:
        proj = item if isinstance(item, Project) else Project.model_validate(item)
        if proj.id not in existing_ids:
            kb.projects.append(proj)
            existing_ids.add(proj.id)
