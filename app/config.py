from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración leída del entorno o de `.env`."""

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    # Coincide con el servicio `db` de docker-compose.yml.
    database_url: str = "postgresql+psycopg://quirox:quirox@localhost:5432/quirox"

    # `/api/docs` solo en desarrollo: API_DOCS=true.
    api_docs: bool = False

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, url: str) -> str:
        """Render y otros entregan `postgresql://`; aquí el driver es psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url


settings = Settings()
