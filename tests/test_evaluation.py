import json

import pytest

from src.evaluation import DESTINATIONS, run_evaluation


def test_eval_archives_four_verified_mock_cases(tmp_path):
    output = tmp_path / "suite"
    results = run_evaluation(output, mock=True, use_json_word_count=True)
    assert len(results) == 4 and all(result.passed for result in results)
    assert all((output / path / "qa_report.json").is_file() for path in DESTINATIONS.values())
    report = (output / "eval_summary.md").read_text(encoding="utf-8")
    assert "4/4" in report and "离线 Mock" in report
    assert "[luma_unsupported_claim](luma_output/unsupported_claim/qa_report.json)" in report
    assert "[orbit_normal](orbit_output/qa_report.json)" in report
    schema = json.loads((output / "luma_output/missing_data/meta_and_schema.json").read_bytes())
    assert "offers" not in schema["json_ld"]["pdp"]
    assert not (output / ".evaluation.lock").exists()
    with pytest.raises(FileExistsError):
        run_evaluation(output, mock=True)
