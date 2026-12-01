import csv
import io
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from oc_p05_attrition_ml_deployment.db import get_admin_engine
from oc_p05_attrition_ml_deployment.models import ApiError, ApiKey, ModelInput, ModelOutput
from oc_p05_attrition_ml_deployment.schemas import EmployeeInput

SQL_DIR = Path(__file__).parents[1] / "sql"
FIELDS = list(EmployeeInput.model_fields)
EXPORT_COLUMNS = [
    "input_id",
    "received_at",
    "client_name",
    *FIELDS,
    "score",
    "alert",
    "model_version",
    "predicted_at",
]


def run_sql(name: str, *options: str) -> list[list[str]]:
    """Run a file of sql/ with psql on the test database and return its output as CSV rows."""
    url = make_url(os.environ["TEST_DATABASE_URL"])
    connection = {
        "PGHOST": url.host,
        "PGPORT": str(url.port or 5432),
        "PGUSER": url.username,
        "PGPASSWORD": url.password,
        "PGDATABASE": url.database,
    }
    command = ["psql", "--no-psqlrc", "--no-password", "--csv", *options]
    with (SQL_DIR / name).open("rb") as script:
        result = subprocess.run(
            command,
            stdin=script,
            capture_output=True,
            env={**os.environ, **connection, "PGCLIENTENCODING": "UTF8"},
            timeout=30,
        )
    assert result.returncode == 0, result.stderr.decode()
    return list(csv.reader(io.StringIO(result.stdout.decode())))


@pytest.fixture
def logged_calls(employees_frame) -> None:
    """Two clients, three inputs (one without output) and four failed calls, on two days."""
    employee = employees_frame[FIELDS].to_dict("records")[0]
    first_day = datetime(2026, 1, 5, 10, tzinfo=UTC)
    second_day = datetime(2026, 1, 6, 10, tzinfo=UTC)
    with Session(get_admin_engine()) as session:
        alpha = ApiKey(client_name="Alpha", key_hash="a" * 64)
        beta = ApiKey(client_name="Beta's team", key_hash="b" * 64)
        session.add_all([alpha, beta])
        session.flush()
        for key, day, alert in ((alpha, first_day, True), (alpha, second_day, False)):
            record = ModelInput(**employee, api_key_id=key.id, created_at=day)
            record.output = ModelOutput(
                score=0.7 if alert else 0.1, alert=alert, model_version="v1", created_at=day
            )
            session.add(record)
            session.flush()
        session.add(ModelInput(**employee, api_key_id=beta.id, created_at=second_day))
        error = {"method": "POST", "path": "/predict", "created_at": first_day}
        session.add_all(
            [
                ApiError(**error, status_code=401, detail={"reason": "missing"}),
                ApiError(
                    **error,
                    status_code=422,
                    detail=[{"type": "missing"}, {"type": "missing"}, {"type": "int_type"}],
                ),
                ApiError(**error, status_code=422, detail=[{"type": "int_type"}]),
                ApiError(**error, status_code=500, detail={"reason": "RuntimeError"}),
            ]
        )
        session.commit()


def test_every_sql_file_is_covered():
    assert {path.name for path in SQL_DIR.glob("*.sql")} == {
        "alert_rate.sql",
        "calls_per_client.sql",
        "errors_per_day.sql",
        "export_predictions.sql",
        "inputs_without_output.sql",
        "latest_predictions.sql",
    }


def test_latest_predictions_come_newest_first_with_their_inputs(logged_calls):
    header, *rows = run_sql("latest_predictions.sql")

    assert header == [
        "predicted_at",
        "client_name",
        "score",
        "alert",
        "model_version",
        "input_id",
        *FIELDS,
    ]
    assert [row[header.index("input_id")] for row in rows] == ["2", "1"]


def test_alert_rate_is_given_per_day_and_version(logged_calls):
    assert run_sql("alert_rate.sql") == [
        ["day", "model_version", "predictions", "alerts", "alert_rate"],
        ["2026-01-05", "v1", "1", "1", "1.000"],
        ["2026-01-06", "v1", "1", "0", "0.000"],
    ]


def test_calls_are_counted_per_client(logged_calls):
    assert run_sql("calls_per_client.sql") == [
        ["client_name", "calls", "first_call", "last_call"],
        ["Alpha", "2", "2026-01-05 10:00:00", "2026-01-06 10:00:00"],
        ["Beta's team", "1", "2026-01-06 10:00:00", "2026-01-06 10:00:00"],
    ]


def test_errors_are_counted_once_per_reason(logged_calls):
    assert run_sql("errors_per_day.sql") == [
        ["day", "status_code", "reason", "calls"],
        ["2026-01-05", "401", "missing", "1"],
        ["2026-01-05", "422", "int_type", "2"],
        ["2026-01-05", "422", "missing", "1"],
        ["2026-01-05", "500", "RuntimeError", "1"],
    ]


def test_only_the_input_without_output_is_listed(logged_calls):
    assert run_sql("inputs_without_output.sql") == [
        ["input_id", "received_at", "client_name"],
        ["3", "2026-01-06 10:00:00", "Beta's team"],
    ]


def test_export_holds_every_input_with_its_output(logged_calls):
    header, *rows = run_sql("export_predictions.sql")

    assert header == EXPORT_COLUMNS
    assert [row[0] for row in rows] == ["1", "2", "3"]
    assert rows[0][header.index("score")] == "0.7"
    assert rows[0][header.index("statut_marital")] == "Célibataire"
    assert rows[2][header.index("score")] == ""


@pytest.mark.parametrize(("client", "ids"), [("Alpha", ["1", "2"]), ("Beta's team", ["3"])])
def test_export_can_keep_one_client(logged_calls, client, ids):
    header, *rows = run_sql("export_predictions.sql", "-v", f"client={client}")

    assert header == EXPORT_COLUMNS
    assert [row[0] for row in rows] == ids


def test_export_of_an_unknown_client_is_only_a_header(logged_calls):
    assert run_sql("export_predictions.sql", "-v", "client=Nobody") == [EXPORT_COLUMNS]
