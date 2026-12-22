"""All configuration comes from environment variables (or server/.env locally)."""

from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    # SecretStr prints as '**********', so secrets cannot leak through logs.
    database_url: SecretStr = SecretStr("")

    neo4j_uri: str = ""
    neo4j_username: str = "neo4j"
    neo4j_password: SecretStr = SecretStr("")
    neo4j_database: str = ""  # empty = the instance's default database

    gemini_api_key: SecretStr = SecretStr("")
    llm_model_fast: str = "gemini-3.5-flash-lite"
    llm_model_answer: str = "gemini-3.8-flash"
    embed_model: str = "gemini-embedding-001"

    @field_validator("neo4j_uri")
    @classmethod
    def require_tls(cls, uri: str) -> str:
        if uri and not uri.startswith("neo4j+s://"):
            raise ValueError("NEO4J_URI must start with neo4j+s:// (encrypted)")
        return uri
