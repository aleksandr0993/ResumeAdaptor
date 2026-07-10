from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from core.config import Settings, get_settings
from core.models import Application


def save_application(app: Application, settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    settings.applications_dir.mkdir(parents=True, exist_ok=True)
    path = settings.applications_dir / f"{app.id}.json"
    path.write_text(app.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_application(app_id: str, settings: Settings | None = None) -> Application:
    settings = settings or get_settings()
    path = settings.applications_dir / f"{app_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Application {app_id} not found")
    return Application.model_validate_json(path.read_text(encoding="utf-8"))


def new_application_id() -> str:
    return datetime.now().strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:8]
