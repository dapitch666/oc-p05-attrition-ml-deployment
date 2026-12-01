"""Send example inputs, or invalid calls with --errors, to /predict, with the key in API_KEY."""

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import pandas as pd

DEFAULT_INPUT = Path("examples/employee_inputs.csv")
DEFAULT_URL = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 10
UNKNOWN_KEY = "unknown-example-key"


@dataclass(frozen=True)
class ErrorCase:
    """One invalid call and the status the API must answer."""

    name: str
    expected_status: int
    body: str
    headers: dict[str, str]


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


def error_cases(row: dict[str, Any], key: str) -> list[ErrorCase]:
    """Build one invalid call per case from a valid row, changed in one field each."""
    json_type = {"Content-Type": "application/json"}
    with_key = {**json_type, "X-API-Key": key}

    def encode(body: dict[str, Any]) -> str:
        return json.dumps(body)

    without_age = {name: value for name, value in row.items() if name != "age"}
    too_many_years = row["annees_experience_totale"] + 1
    return [
        ErrorCase("no key", 401, encode(row), json_type),
        ErrorCase("unknown key", 401, encode(row), {**json_type, "X-API-Key": UNKNOWN_KEY}),
        ErrorCase("missing field", 422, encode(without_age), with_key),
        ErrorCase("unknown field", 422, encode({**row, "champ_inconnu": 1}), with_key),
        ErrorCase("value outside list", 422, encode({**row, "genre": "X"}), with_key),
        ErrorCase(
            "inconsistent years",
            422,
            encode({**row, "annees_dans_l_entreprise": too_many_years}),
            with_key,
        ),
        ErrorCase("invalid JSON", 422, encode(row).removesuffix("}"), with_key),
    ]


def send_errors(client: httpx2.Client, cases: list[ErrorCase]) -> int:
    """Post every case, print one line each and a summary, and return the number of failures."""
    failures = 0
    for case in cases:
        try:
            response = client.post("/predict", content=case.body, headers=case.headers)
        except httpx2.RequestError as error:
            failures += 1
            print(f"{case.name}: {type(error).__name__}")
            continue
        failures += response.status_code != case.expected_status
        print(f"{case.name}: status {response.status_code}, expected {case.expected_status}")
    print(
        f"{len(cases)} calls: {len(cases) - failures} got the expected status, {failures} did not."
    )
    return failures


def main(argv: list[str] | None = None, transport: httpx2.BaseTransport | None = None) -> int:
    """Run the command line and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="CSV of inputs.")
    parser.add_argument("--url", default=DEFAULT_URL, help="Base URL of the API.")
    parser.add_argument(
        "--errors",
        action="store_true",
        help="Send invalid calls built from the first row, instead of the inputs. "
        "The exit code is 1 when a call does not get its expected status.",
    )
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
    if args.errors and not rows:
        print(f"No data row in the input file: {args.input}", file=sys.stderr)
        return 2
    with httpx2.Client(
        base_url=args.url,
        # Each error case sets its own key header, and one of them sends none.
        headers={} if args.errors else {"X-API-Key": key},
        timeout=TIMEOUT_SECONDS,
        transport=transport,
    ) as client:
        if args.errors:
            failures = send_errors(client, error_cases(rows[0], key))
        else:
            failures = send_rows(client, rows)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
