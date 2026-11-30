"""Write a small sample of the project 4 dataset as example inputs for the API."""

import argparse
import sys
from pathlib import Path

import pandas as pd

from oc_p05_attrition_ml_deployment.features import TARGET
from oc_p05_attrition_ml_deployment.schemas import EmployeeInput

DEFAULT_DATASET = Path("data/employees_cleaned.parquet")
DEFAULT_OUTPUT = Path("examples/employee_inputs.csv")
ROWS_PER_CLASS = 10
SEED = 42


def select_examples(
    frame: pd.DataFrame, per_class: int = ROWS_PER_CLASS, seed: int = SEED
) -> pd.DataFrame:
    """Return as many leavers as stayers, shuffled, with the API input fields only."""
    samples = []
    # Outcomes are sampled separately so that the examples are likely to raise both alert values.
    for outcome in ("Oui", "Non"):
        rows = frame[frame[TARGET] == outcome]
        if len(rows) < per_class:
            raise ValueError(f"Fewer than {per_class} rows where {TARGET} is {outcome}.")
        samples.append(rows.sample(n=per_class, random_state=seed))
    mixed = pd.concat(samples).sample(frac=1, random_state=seed)
    return mixed[list(EmployeeInput.model_fields)].reset_index(drop=True)


def main(argv: list[str] | None = None) -> int:
    """Read the dataset, write the example inputs and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATASET, help="Parquet dataset.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="CSV to write.")
    args = parser.parse_args(argv)

    if not args.data.is_file():
        print(f"Dataset not found: {args.data}", file=sys.stderr)
        return 2
    examples = select_examples(pd.read_parquet(args.data))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    examples.to_csv(args.output, index=False)
    print(f"Wrote {len(examples)} rows to {args.output}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
