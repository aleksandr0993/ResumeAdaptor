from __future__ import annotations

import re
import uuid

from core.hh.client import HHClient
from core.models import (
    EvidenceSource,
    KnowledgeBase,
    PersonInfo,
    Skill,
    SkillEvidence,
    SkillLevel,
    WorkExperience,
)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or str(uuid.uuid4())[:8]


def _extract_contacts(resume_data: dict) -> tuple[str, str]:
    email = ""
    phone = ""
    for contact in resume_data.get("contact", []):
        ctype = contact.get("type", {})
        type_id = ctype.get("id", "") if isinstance(ctype, dict) else str(ctype)
        value = contact.get("value", "")
        if type_id == "email":
            if isinstance(value, str):
                email = value
        elif type_id in ("cell", "phone", "home", "work"):
            if isinstance(value, dict):
                phone = value.get("formatted", "") or value.get("number", "")
            elif isinstance(value, str):
                phone = value
    return email, phone


def fetch_hh_resume(resume_id: str | None = None, client: HHClient | None = None) -> KnowledgeBase:
    client = client or HHClient()
    resumes = client.list_resumes()
    if not resumes:
        raise ValueError("No resumes found on hh.ru account. Create a resume first.")

    if resume_id:
        resume_data = client.get_resume(resume_id)
    else:
        resume_data = client.get_resume(resumes[0]["id"])

    kb = KnowledgeBase()
    rid = resume_data.get("id", "")
    email, phone = _extract_contacts(resume_data)
    kb.person = PersonInfo(
        full_name=f"{resume_data.get('first_name', '')} {resume_data.get('last_name', '')}".strip(),
        email=email,
        phone=phone,
        title=resume_data.get("title", ""),
        summary=_strip_html(resume_data.get("skills", "")),
        hh_resume_id=rid,
    )

    for skill_block in resume_data.get("skill_set", []):
        name = skill_block if isinstance(skill_block, str) else skill_block.get("name", "")
        if name:
            kb.skills.append(
                Skill(
                    name=name,
                    level=SkillLevel.INTERMEDIATE,
                    confirmed=True,
                    evidence=[SkillEvidence(source=EvidenceSource.HH_RESUME, description="Listed on hh.ru resume")],
                )
            )

    for exp in resume_data.get("experience", []):
        company = exp.get("company", "Unknown")
        position = exp.get("position", "")
        kb.experience.append(
            WorkExperience(
                id=_slug(f"{company}-{position}"),
                company=company,
                position=position,
                start_date=exp.get("start"),
                end_date=exp.get("end"),
                is_current=not exp.get("end"),
                description=_strip_html(exp.get("description", "")),
                achievements=[],
                skills=[],
            )
        )

    return kb


def _strip_html(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"<[^>]+>", "", text).strip()
