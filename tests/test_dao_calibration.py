from unittest.mock import patch

import pytest

from dao.dao_calibration import load_calibration


@pytest.mark.parametrize("entry", [
    {"unrelated": 1},
    {"voter_count": float("inf")},
    {"avg_votes_per_proposal": "high"},
    {"participation_rate": 1.5},
])
def test_strict_calibration_rejects_unusable_first_row(tmp_path, entry):
    pandas = pytest.importorskip("pandas")
    path = tmp_path / "input.parquet"
    path.touch()
    with patch.object(pandas, "read_parquet", return_value=pandas.DataFrame([entry])):
        with pytest.raises(ValueError, match="校准指标"):
            load_calibration(str(path), strict=True)


def test_strict_calibration_keeps_metric_fallback(tmp_path):
    pandas = pytest.importorskip("pandas")
    path = tmp_path / "input.parquet"
    path.touch()
    frame = pandas.DataFrame([{"avg_votes_per_proposal": float("nan"), "participation_rate": 0.9}])
    with patch.object(pandas, "read_parquet", return_value=frame):
        assert load_calibration(str(path), strict=True)["participation_level"] == "high"
