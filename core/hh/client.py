from __future__ import annotations

from typing import Any

import httpx

from core.config import Settings, get_settings
from core.hh.auth import HHAuth


class HHClient:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.auth = HHAuth(self.settings)
        self.base_url = self.settings.hh_api_base

    def _headers(self) -> dict[str, str]:
        token = self.auth.get_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "User-Agent": self.settings.hh_user_agent,
        }

    def _request(self, method: str, path: str, *, _retried: bool = False, **kwargs) -> Any:
        url = f"{self.base_url}{path}"
        with httpx.Client(timeout=30.0) as client:
            resp = client.request(method, url, headers=self._headers(), **kwargs)
            if resp.status_code == 401 and not _retried:
                try:
                    self.auth.refresh_access_token()
                except httpx.HTTPStatusError:
                    pass
                else:
                    return self._request(method, path, _retried=True, **kwargs)
            if resp.status_code == 403:
                error = resp.json() if resp.content else {}
                raise PermissionError(f"HH API forbidden: {error}")
            resp.raise_for_status()
            if resp.content:
                return resp.json()
            return {}

    def list_resumes(self) -> list[dict]:
        data = self._request("GET", "/resumes/mine")
        return data.get("items", data if isinstance(data, list) else [])

    def get_resume(self, resume_id: str) -> dict:
        return self._request("GET", f"/resumes/{resume_id}")

    def update_resume(self, resume_id: str, payload: dict) -> dict:
        return self._request("PUT", f"/resumes/{resume_id}", json=payload)

    def get_vacancy(self, vacancy_id: str) -> dict:
        return self._request("GET", f"/vacancies/{vacancy_id}")

    def apply_to_vacancy(
        self,
        vacancy_id: str,
        resume_id: str,
        message: str,
    ) -> dict:
        return self._request(
            "POST",
            "/negotiations",
            data={
                "vacancy_id": vacancy_id,
                "resume_id": resume_id,
                "message": message,
            },
        )

    def build_resume_update_payload(self, resume_id: str, tailored_data: dict) -> dict:
        """Build minimal update payload from tailored resume for hh.ru form."""
        current = self.get_resume(resume_id)
        payload = dict(current)

        if tailored_data.get("skills"):
            payload["skill_set"] = [{"name": s} for s in tailored_data["skills"]]

        if tailored_data.get("summary"):
            payload["skills"] = tailored_data["summary"]

        if tailored_data.get("experience"):
            exp_list = []
            for exp in tailored_data["experience"]:
                description = "\n".join(f"• {a}" for a in exp.get("achievements", []))
                exp_list.append(
                    {
                        "company": exp.get("company", ""),
                        "position": exp.get("position", ""),
                        "start": exp.get("start_date"),
                        "end": exp.get("end_date") if not exp.get("is_current") else None,
                        "description": description,
                    }
                )
            payload["experience"] = exp_list

        return payload
