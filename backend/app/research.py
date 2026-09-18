import json
import math
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas import Features

FEATURE_NAMES = list(Features.model_fields)


def feature_vector(row: dict) -> list[float]:
    """Accept numeric CSV strings and JSON numeric/boolean features, then validate bounds."""
    validated = Features.model_validate({key: float(row[key]) for key in FEATURE_NAMES}).model_dump()
    return [float(validated[key]) for key in FEATURE_NAMES]


class RiskModel(BaseModel):
    """Coefficient-only artifact: no executable pickle and no sklearn runtime dependency."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    version: int = 1
    feature_names: list[str]
    coefficients: list[float] = Field(max_length=100)
    intercept: float
    training_rows: int = Field(ge=1)
    evaluation_rows: int = Field(ge=1)
    metrics: dict[str, float]

    @model_validator(mode="after")
    def schema_matches(self) -> "RiskModel":
        if (
            self.version != 1
            or self.feature_names != FEATURE_NAMES
            or len(self.coefficients) != len(FEATURE_NAMES)
        ):
            raise ValueError("Risk model feature schema mismatch")
        return self

    @classmethod
    def load(cls, path: str) -> "RiskModel":
        file = Path(path)
        if file.stat().st_size > 100_000:
            raise ValueError("Risk artifact too large")
        return cls.model_validate_json(file.read_text(encoding="utf-8"))

    def predict(self, features: Features) -> float:
        row = features.model_dump()
        logit = self.intercept + sum(
            coef * float(row[key]) for key, coef in zip(self.feature_names, self.coefficients, strict=True)
        )
        return 1 / (1 + math.exp(-max(-700, min(700, logit))))


def read_rows(path: str) -> list[dict]:
    import csv

    with open(path, encoding="utf-8") as file:
        return (
            list(csv.DictReader(file))
            if path.endswith(".csv")
            else [json.loads(line) for line in file if line.strip()]
        )
