from __future__ import annotations

import json
import os
import site
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from app.config import Settings

DEPENDENCY_GROUPS = {
    "runtime": ("fastapi", "uvicorn", "pydantic-settings", "httpx", "numpy"),
    "development": ("pytest", "pytest-asyncio", "ruff"),
    "research_benchmark": ("joblib", "scikit-learn"),
}


def package_versions() -> dict[str, dict[str, str | None]]:
    result = {}
    for group, packages in DEPENDENCY_GROUPS.items():
        result[group] = {}
        for package in packages:
            try:
                result[group][package] = version(package)
            except PackageNotFoundError:
                result[group][package] = None
    return result


def environment_report() -> dict:
    settings = Settings()
    backend = Path(__file__).resolve().parents[1]
    return {
        "python": {
            "version": sys.version,
            "executable": sys.executable,
            "prefix": sys.prefix,
            "base_prefix": sys.base_prefix,
            "isolated_virtual_environment": sys.prefix != sys.base_prefix,
            "site_packages": site.getsitepackages(),
            "user_site_enabled": site.ENABLE_USER_SITE,
        },
        "dependency_groups": package_versions(),
        "configuration": {
            "dotenv_exists": (backend / ".env").exists(),
            "groq_api_key_configured": bool(settings.groq_api_key.get_secret_value()),
            "hf_token_configured": bool(settings.hf_token.get_secret_value()),
            "hf_embedding_url_configured": bool(settings.hf_embedding_url),
            "hf_nli_url_configured": bool(settings.hf_nli_url),
            "risk_model_path_configured": bool(settings.risk_model_path),
        },
        "environment_isolation_inputs": {
            name: bool(os.environ.get(name))
            for name in (
                "PYTHONPATH",
                "PYTHONHOME",
                "VIRTUAL_ENV",
                "CONDA_PREFIX",
                "PIP_CONFIG_FILE",
                "PIP_REQUIRE_VIRTUALENV",
            )
        },
        "note": "Secret values are intentionally omitted.",
    }


if __name__ == "__main__":
    print(json.dumps(environment_report(), indent=2))
