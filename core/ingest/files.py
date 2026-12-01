from __future__ import annotations

import re
import uuid
from pathlib import Path

from core.llm import LLMClient
from core.skill_names import contains_skill
from core.models import (
    EvidenceSource,
    KnowledgeBase,
    PersonInfo,
    Project,
    Skill,
    SkillEvidence,
    SkillLevel,
    WorkExperience,
)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or str(uuid.uuid4())[:8]


def parse_resume_text(text: str, source: EvidenceSource = EvidenceSource.OLD_RESUME) -> KnowledgeBase:
    """Parse raw resume text (PDF/DOCX extracted) into structured knowledge base fragment."""
    llm = LLMClient()
    system = (
        "Extract only explicit facts from the resume; do not infer proficiency, achievements or skills. Preserve wording and do not invent facts. "
        "Return JSON with keys: person, skills, experience, projects, education."
    )
    user = f"Extract resume data from this text:\n\n{text[:12000]}"
    data = llm.complete_json(system, user)

    kb = KnowledgeBase()
    if person := data.get("person"):
        kb.person = PersonInfo.model_validate(person)

    for skill_data in data.get("skills", []):
        name = skill_data if isinstance(skill_data, str) else skill_data.get("name", "")
        if not name or not contains_skill(text, name):
            continue
        # An LLM cannot infer a verified proficiency from resume prose.
        level = SkillLevel.UNKNOWN
        kb.skills.append(
            Skill(
                name=name,
                level=level,
                confirmed=False,
                evidence=[SkillEvidence(source=EvidenceSource.INFERRED, description=f"LLM-extracted mention in {source.value}")],
            )
        )

    for exp in data.get("experience", []):
        company = exp.get("company", "Unknown")
        kb.experience.append(
            WorkExperience(
                id=_slug(f"{company}-{exp.get('position', '')}"),
                company=company,
                position=exp.get("position", ""),
                start_date=exp.get("start_date"),
                end_date=exp.get("end_date"),
                is_current=exp.get("is_current", False),
                description=exp.get("description", ""),
                achievements=exp.get("achievements", []),
                skills=exp.get("skills", []),
            )
        )

    for proj in data.get("projects", []):
        name = proj.get("name", "Project")
        kb.projects.append(
            Project(
                id=_slug(name),
                name=name,
                description=proj.get("description", ""),
                url=proj.get("url"),
                skills=proj.get("skills", []),
                highlights=proj.get("highlights", []),
            )
        )

    return kb


def extract_text_from_pdf(path: Path) -> str:
    import pdfplumber

    chunks: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            if text := page.extract_text():
                chunks.append(text)
    return "\n".join(chunks)


def extract_text_from_docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def ingest_file(path: Path) -> KnowledgeBase:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = extract_text_from_pdf(path)
    elif suffix in {".docx", ".doc"}:
        text = extract_text_from_docx(path)
    elif suffix in {".txt", ".md"}:
        text = path.read_text(encoding="utf-8")
    else:
        raise ValueError(f"Unsupported file format: {suffix}")
    return parse_resume_text(text, source=EvidenceSource.OLD_RESUME)
