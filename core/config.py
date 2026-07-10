from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    hh_client_id: str = ""
    hh_client_secret: str = ""
    hh_redirect_uri: str = "http://localhost:8765/callback"
    hh_api_base: str = "https://api.hh.ru"
    hh_oauth_base: str = "https://hh.ru/oauth"
    hh_user_agent: str = "ResumeAdaptor/1.0 (resume-adaptor@local)"

    github_token: str = ""
    github_username: str = ""

    data_dir: Path = Path("./data")
    target_coverage_min: float = 0.70
    target_coverage_max: float = 0.80

    @property
    def knowledge_base_path(self) -> Path:
        return self.data_dir / "knowledge_base.yaml"

    @property
    def applications_dir(self) -> Path:
        return self.data_dir / "applications"

    @property
    def hh_tokens_path(self) -> Path:
        return self.data_dir / "hh_tokens.json"

    @property
    def output_dir(self) -> Path:
        return self.data_dir / "output"


def get_settings() -> Settings:
    return Settings()
