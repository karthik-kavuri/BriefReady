"""Application configuration loaded from environment variables."""
from functools import lru_cache
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "BriefReady API"
    environment: str = "development"
    app_revision: str = "development"

    # --- Database -------------------------------------------------------
    database_url: str = "sqlite:///./briefready.db"

    # --- Anonymous sessions --------------------------------------------
    session_cookie: str = "br_session"
    session_max_age: int = 60 * 60 * 24 * 180  # 180 days
    cookie_secure: bool = False
    # Set to the frontend origin when the API is served cross-site.
    allowed_origins: str = "http://localhost:3000"

    collaboration_key: str = ""

    # --- AI provider ----------------------------------------------------
    ai_provider: Literal["gemini", "adaption"] = "adaption"
    adaption_api_key: str = ""
    adaption_model: str = "glm-5.3-flash"
    adaption_review_model: str = ""
    adaption_sharing_review_model: str = ""
    adaption_sharing_review_fallback_model: str = ""
    adaption_fallback_model: str = "gemma-4-26b-a4b-it"
    adaption_timeout_seconds: float = 120.0
    adaption_sharing_review_timeout_seconds: float = 20.0
    adaption_max_output_tokens: int = 8192
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    gemini_timeout_seconds: float = 60.0
    analysis_job_timeout_seconds: float = 300.0
    ai_required: bool = False
    ai_enabled: bool = True
    # Hard cap so a hostile or huge request cannot burn the free tier.
    max_ai_input_chars: int = 12000

    # --- Limits ---------------------------------------------------------
    max_request_chars: int = 8000
    rate_limit_per_minute: int = 40

@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
