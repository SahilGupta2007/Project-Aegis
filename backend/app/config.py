import re
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / ".env", extra="ignore")
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-20b"
    hf_token: SecretStr = SecretStr("")
    hf_embedding_model: str = "BAAI/bge-small-en-v1.5"
    hf_embedding_dimension: int = Field(384, ge=1, le=4096)
    hf_nli_model: str = "facebook/bart-large-mnli"
    hf_embedding_url: str = ""
    hf_nli_url: str = ""
    hf_nli_label_map: dict[str, str] = Field(default_factory=dict)
    aegis_primary_verifier: Literal["local_onnx", "huggingface_legacy"] = "local_onnx"
    aegis_embedding_provider: Literal["huggingface", "cloudflare"] = "huggingface"
    cloudflare_account_id: str = ""
    cloudflare_api_token: SecretStr = SecretStr("")
    cloudflare_embedding_model: Literal["@cf/baai/bge-small-en-v1.5"] = "@cf/baai/bge-small-en-v1.5"
    cloudflare_embedding_pooling: Literal["mean", "cls"] = "mean"
    backend_env: str = "development"
    log_level: str = "INFO"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    request_timeout_seconds: float = Field(20, gt=0, le=60)
    evidence_timeout_seconds: float = Field(8, gt=0, le=30)
    inspection_timeout_seconds: float = Field(90, gt=0, le=180)
    max_claims: int = Field(10, ge=1, le=12)
    max_evidence_per_claim: int = Field(3, ge=1, le=4)
    max_concurrency: int = Field(6, ge=1, le=16)
    max_active_inspections: int = Field(4, ge=1, le=16)
    wikimedia_user_agent: str = Field(
        "ProjectAegis/0.1",
        validation_alias=AliasChoices("WIKIMEDIA_USER_AGENT", "WIKIPEDIA_USER_AGENT", "wikimedia_user_agent"),
        min_length=1,
        max_length=300,
    )
    risk_model_path: str = ""
    aegis_learned_verifier_mode: Literal["off", "shadow"] = "off"
    aegis_learned_model_path: str = "benchmark_results/scifact_final_verifier/model_a_frozen.joblib"
    # This opens the historical development diagnostic, independently of the primary verifier.
    aegis_local_nli_enabled: bool = False
    aegis_structured_verification_enabled: bool = False
    aegis_experimental_retrieval_strategy: Literal["baseline", "candidate_v1"] = "baseline"
    aegis_local_nli_model_path: str = ""
    aegis_local_nli_max_length: int = Field(256, ge=16, le=512)
    aegis_local_nli_max_concurrency: int = Field(1, ge=1, le=1)
    aegis_local_nli_cpu_threads: int = Field(2, ge=1, le=4)
    aegis_local_nli_timeout_seconds: float = Field(20, gt=0, le=60)

    @field_validator("wikimedia_user_agent")
    @classmethod
    def safe_user_agent(cls, value: str) -> str:
        if not value.strip() or any(ord(c) < 32 or ord(c) > 126 for c in value):
            raise ValueError("Wikimedia User-Agent must contain printable ASCII text")
        return value.strip()

    @field_validator("cloudflare_account_id")
    @classmethod
    def valid_cloudflare_account_id(cls, value: str) -> str:
        if value and not re.fullmatch(r"[0-9a-fA-F]{32}", value):
            raise ValueError("Cloudflare account ID must be 32 hexadecimal characters")
        return value

    @field_validator("hf_embedding_url", "hf_nli_url")
    @classmethod
    def remote_https(cls, value: str) -> str:
        from urllib.parse import urlsplit

        if value:
            parsed = urlsplit(value)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Remote endpoints must be HTTPS without URL credentials")
        return value

    @field_validator("allowed_origins")
    @classmethod
    def explicit_origins(cls, value: str) -> str:
        from urllib.parse import urlsplit

        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        if not origins:
            raise ValueError("At least one CORS origin is required")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                "*" in origin
                or parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("Use exact HTTP(S) CORS origins without paths or credentials")
        return value
