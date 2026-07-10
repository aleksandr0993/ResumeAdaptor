from __future__ import annotations

import contextlib
import io
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from core.models import TailoredResume

_WEASYPRINT_AVAILABLE: bool | None = None


def _check_weasyprint() -> bool:
    global _WEASYPRINT_AVAILABLE
    if _WEASYPRINT_AVAILABLE is not None:
        return _WEASYPRINT_AVAILABLE
    try:
        sink = io.StringIO()
        with contextlib.redirect_stderr(sink), contextlib.redirect_stdout(sink):
            import weasyprint  # noqa: F401
        _WEASYPRINT_AVAILABLE = True
    except (ImportError, OSError):
        _WEASYPRINT_AVAILABLE = False
    return _WEASYPRINT_AVAILABLE


def render_pdf(resume: TailoredResume, output_path: Path, templates_dir: Path | None = None) -> Path:
    templates_dir = templates_dir or Path(__file__).resolve().parents[2] / "templates"
    if _check_weasyprint():
        try:
            return _render_weasyprint(resume, output_path, templates_dir)
        except OSError:
            pass
    return _render_reportlab(resume, output_path)


def _render_weasyprint(resume: TailoredResume, output_path: Path, templates_dir: Path) -> Path:
    from weasyprint import HTML

    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("resume.html")
    html_content = template.render(resume=resume)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_content, base_url=str(templates_dir)).write_pdf(str(output_path))
    return output_path


def _render_reportlab(resume: TailoredResume, output_path: Path) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(output_path), pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Heading1"], fontSize=18, spaceAfter=6)
    heading_style = ParagraphStyle("Section", parent=styles["Heading2"], fontSize=11, spaceBefore=12, spaceAfter=4)
    body_style = styles["BodyText"]

    story = []
    story.append(Paragraph(resume.person.full_name or "Resume", title_style))
    if resume.person.title:
        story.append(Paragraph(resume.person.title, body_style))
    contact = " · ".join(filter(None, [resume.person.email, resume.person.phone, resume.person.location]))
    if contact:
        story.append(Paragraph(contact, body_style))
    story.append(Spacer(1, 8))

    if resume.summary:
        story.append(Paragraph("Summary", heading_style))
        story.append(Paragraph(resume.summary.replace("\n", "<br/>"), body_style))

    if resume.skills:
        story.append(Paragraph("Skills", heading_style))
        story.append(Paragraph(", ".join(resume.skills), body_style))

    if resume.experience:
        story.append(Paragraph("Experience", heading_style))
        for job in resume.experience:
            dates = f"{job.start_date or ''} — {job.end_date or ('present' if job.is_current else '')}"
            story.append(Paragraph(f"<b>{job.position}</b> — {job.company} ({dates})", body_style))
            for ach in job.achievements:
                story.append(Paragraph(f"• {ach}", body_style))
            story.append(Spacer(1, 6))

    if resume.projects:
        story.append(Paragraph("Projects", heading_style))
        for project in resume.projects:
            line = f"<b>{project.name}</b>"
            if project.url:
                line += f" — {project.url}"
            story.append(Paragraph(line, body_style))
            if project.description:
                story.append(Paragraph(project.description, body_style))

    if resume.education:
        story.append(Paragraph("Education", heading_style))
        for edu in resume.education:
            line = edu.institution
            if edu.degree:
                line += f", {edu.degree}"
            if edu.year:
                line += f" ({edu.year})"
            story.append(Paragraph(line, body_style))

    doc.build(story)
    return output_path
