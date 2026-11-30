"""Send each row of a CSV of employee inputs to /predict, with the key read from API_KEY."""

import argparse
import os
import sys
from pathlib import Path
from typing import Any

import httpx2
import pandas as pd

DEFAULT_INPUT = Path("examples/employee_inputs.csv")
DEFAULT_URL = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 10


def read_inputs(path: Path) -> list[dict[str, Any]]:
    """Read the CSV as one dictionary per row, with None for the empty cells."""
    frame = pd.read_csv(path)
    # NaN cannot be encoded in JSON: send null and let the API refuse the row.
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


def send_rows(client: httpx2.Client, rows: list[dict[str, Any]]) -> int:
    """Post every row, print one line each and a summary, and return the number of failures."""
    failures = alerts = 0
    for number, row in enumerate(rows, start=1):
        try:
            response = client.post("/predict", json=row)
        except httpx2.RequestError as error:
            failures += 1
            print(f"row {number}: {type(error).__name__}")
            continue
        if response.status_code != 200:
            failures += 1
            print(f"row {number}: status {response.status_code}")
            continue
        result = response.json()
        alerts += result["alert"]
        print(f"row {number}: status 200, score {result['score']:.4f}, alert {result['alert']}")
    print(
        f"{len(rows)} rows: {len(rows) - failures} succeeded, {failures} failed, {alerts} alerts."
    )
    return failures


def main(argv: list[str] | None = None, transport: httpx2.BaseTransport | None = None) -> int:
    """Run the command line and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="CSV of inputs.")
    parser.add_argument("--url", default=DEFAULT_URL, help="Base URL of the API.")
    args = parser.parse_args(argv)

    # Never an argument: it would stay in the shell history and the process list.
    key = os.environ.get("API_KEY")
    if not key:
        print("API_KEY is not set. Export it with the key of a client.", file=sys.stderr)
        return 2
    if not args.input.is_file():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 2
    rows = read_inputs(args.input)
    with httpx2.Client(
        base_url=args.url,
        headers={"X-API-Key": key},
        timeout=TIMEOUT_SECONDS,
        transport=transport,
    ) as client:
        return 1 if send_rows(client, rows) else 0


if __name__ == "__main__":
    sys.exit(main())
