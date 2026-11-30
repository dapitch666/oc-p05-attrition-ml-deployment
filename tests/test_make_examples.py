import pandas as pd
import pytest
from make_examples import main, select_examples

from oc_p05_attrition_ml_deployment.features import TARGET
from oc_p05_attrition_ml_deployment.schemas import EmployeeInput


@pytest.fixture
def dataset(employees_frame) -> pd.DataFrame:
    """Thirty invented rows, 15 per outcome; the income tells the rows and outcomes apart."""
    frame = pd.concat([employees_frame] * 10, ignore_index=True)
    frame.index.name = "id_employee"
    frame[TARGET] = ["Oui", "Non"] * 15
    frame["revenu_mensuel"] = [1000 + i if i % 2 == 0 else 50_000 + i for i in range(len(frame))]
    return frame


def test_examples_are_balanced_between_leavers_and_stayers(dataset):
    examples = select_examples(dataset)

    assert len(examples) == 20
    assert (examples["revenu_mensuel"] < 50_000).sum() == 10
    assert examples["revenu_mensuel"].is_unique


def test_examples_hold_the_input_fields_only(dataset):
    examples = select_examples(dataset)

    assert list(examples.columns) == list(EmployeeInput.model_fields)
    assert examples.index.name is None


def test_same_seed_gives_the_same_examples(dataset):
    pd.testing.assert_frame_equal(
        select_examples(dataset, seed=7), select_examples(dataset, seed=7)
    )
    assert not select_examples(dataset, seed=7).equals(select_examples(dataset, seed=8))


def test_too_few_rows_of_one_outcome_is_refused(dataset):
    with pytest.raises(ValueError, match="Oui"):
        select_examples(dataset, per_class=16)


def test_main_writes_a_csv_without_identifier_or_target(dataset, tmp_path):
    data = tmp_path / "employees.parquet"
    dataset.to_parquet(data)
    output = tmp_path / "examples" / "inputs.csv"

    assert main(["--data", str(data), "--output", str(output)]) == 0

    written = pd.read_csv(output)
    assert list(written.columns) == list(EmployeeInput.model_fields)
    assert len(written) == 20


def test_main_reports_a_missing_dataset(tmp_path, capsys):
    assert main(["--data", str(tmp_path / "absent.parquet")]) == 2
    assert "Dataset not found" in capsys.readouterr().err
