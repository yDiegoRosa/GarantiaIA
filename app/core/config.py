"""Configurações da aplicação carregadas via variáveis de ambiente (.env)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["anthropic", "openai", "gemini"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Configurações globais do GarantiaIA."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Chaves de API dos provedores (ocultas em repr/logs)
    anthropic_api_key: str = Field(default="", repr=False)
    openai_api_key: str = Field(default="", repr=False)
    gemini_api_key: str = Field(default="", repr=False)

    # Configuração de LLM e Prompt
    llm_provider: LLMProvider = "gemini"
    llm_model: str = ""
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    llm_timeout_seconds: int = Field(default=60, gt=0)
    prompt_version: str = "v3"

    # API e Interface Web
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_base_url: str = "http://localhost:8000"
    max_upload_mb: int = Field(default=5, gt=0)
    limite_usos_dia: int = Field(default=0, ge=0)
    log_level: LogLevel = "INFO"

    # Caminhos de configuração e persistência local
    pricing_config_path: Path = Path("config/pricing.yaml")
    models_config_path: Path = Path("config/models.yaml")

    # OCR: vazio procura o Tesseract no PATH e na pasta padrão do Windows
    tesseract_cmd: str = ""
    tessdata_dir: Path = Path(".tessdata")

    @field_validator("llm_provider", mode="before")
    @classmethod
    def normalize_provider(cls, value: object) -> object:
        """Normaliza o nome do provedor para minúsculas."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Normaliza o nível de log para maiúsculas."""
        if isinstance(value, str):
            return value.strip().upper()
        return value


@lru_cache
def get_settings() -> Settings:
    """Retorna instância cacheada das configurações."""
    return Settings()


settings = get_settings()
