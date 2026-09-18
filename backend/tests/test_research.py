import math

import pytest
from pydantic import ValidationError

from app.research import FEATURE_NAMES, RiskModel, feature_vector
from app.schemas import Features


def test_exported_numeric_csv_features_are_valid():
    values = Features(numeric_mismatch=True, max_contradiction=0.95).model_dump()
    csv_values = {key: str(float(value)) for key, value in values.items()}
    vector = feature_vector(csv_values)
    assert vector[FEATURE_NAMES.index("numeric_mismatch")] == 1
    assert vector[FEATURE_NAMES.index("max_contradiction")] == 0.95
    csv_values["numeric_mismatch"] = "2"
    with pytest.raises(ValidationError):
        feature_vector(csv_values)


def test_coefficient_prediction_and_schema(tmp_path):
    # Known coefficients test the loader/math only. No fake classifier is trained or shipped.
    weights = [0.0] * len(FEATURE_NAMES)
    weights[FEATURE_NAMES.index("max_contradiction")] = 2.0
    model = RiskModel(
        feature_names=FEATURE_NAMES,
        coefficients=weights,
        intercept=-1,
        training_rows=1,
        evaluation_rows=1,
        metrics={},
    )
    path = tmp_path / "test-coefficients.json"
    path.write_text(model.model_dump_json(), encoding="utf-8")
    loaded = RiskModel.load(str(path))
    assert loaded.predict(Features(max_contradiction=0.5)) == pytest.approx(0.5)
    assert loaded.predict(Features(max_contradiction=1)) == pytest.approx(1 / (1 + math.exp(-1)))
    invalid = model.model_dump()
    invalid["feature_names"] = ["wrong"]
    with pytest.raises(ValidationError):
        RiskModel.model_validate(invalid)
    invalid = model.model_dump()
    invalid["intercept"] = float("nan")
    with pytest.raises(ValidationError):
        RiskModel.model_validate(invalid)
