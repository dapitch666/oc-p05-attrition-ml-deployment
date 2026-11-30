import json
from collections.abc import Callable
from pathlib import Path

import httpx2
import pytest
from send_examples import main

KEY = "test-key-value"


@pytest.fixture(autouse=True)
def api_key_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", KEY)


@pytest.fixture
def inputs(tmp_path: Path) -> Path:
    path = tmp_path / "inputs.csv"
    path.write_text("age,genre\n30,F\n45,M\n", encoding="utf-8")
    return path


def run(inputs: Path, handler: Callable[[httpx2.Request], httpx2.Response]) -> int:
    return main(["--input", str(inputs)], transport=httpx2.MockTransport(handler))


def prediction(request: httpx2.Request) -> httpx2.Response:
    alert = json.loads(request.content)["age"] < 40
    body = {"score": 0.61 if alert else 0.08, "alert": alert, "model_version": "test"}
    return httpx2.Response(200, json=body)


def test_success_posts_each_row_with_the_key_and_prints_it(inputs, capsys):
    requests = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return prediction(request)

    assert run(inputs, handler) == 0

    assert [str(r.url) for r in requests] == ["http://127.0.0.1:8000/predict"] * 2
    assert [r.headers["X-API-Key"] for r in requests] == [KEY] * 2
    assert json.loads(requests[0].content) == {"age": 30, "genre": "F"}
    output = capsys.readouterr()
    assert "row 1: status 200, score 0.6100, alert True" in output.out
    assert "row 2: status 200, score 0.0800, alert False" in output.out
    assert "2 rows: 2 succeeded, 0 failed, 1 alerts." in output.out
    assert KEY not in output.out + output.err


def test_url_option_changes_the_target(inputs):
    urls = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        urls.append(str(request.url))
        return prediction(request)

    main(
        ["--input", str(inputs), "--url", "http://api.test:9000"],
        transport=httpx2.MockTransport(handler),
    )

    assert urls == ["http://api.test:9000/predict"] * 2


@pytest.mark.parametrize("status", [401, 422])
def test_refused_calls_exit_with_1(inputs, capsys, status):
    assert run(inputs, lambda request: httpx2.Response(status, json={"detail": "no"})) == 1

    output = capsys.readouterr().out
    assert f"row 1: status {status}" in output
    assert "2 rows: 0 succeeded, 2 failed, 0 alerts." in output


def test_one_failure_does_not_stop_the_next_rows(inputs, capsys):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if json.loads(request.content)["age"] == 30:
            raise httpx2.ConnectError("refused", request=request)
        return prediction(request)

    assert run(inputs, handler) == 1

    output = capsys.readouterr().out
    assert "row 1: ConnectError" in output
    assert "row 2: status 200" in output
    assert "2 rows: 1 succeeded, 1 failed, 0 alerts." in output


def test_empty_cell_is_sent_as_null(tmp_path):
    path = tmp_path / "inputs.csv"
    path.write_text("age,genre\n,F\n", encoding="utf-8")
    bodies = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        return httpx2.Response(422)

    assert run(path, handler) == 1
    assert bodies == [{"age": None, "genre": "F"}]


@pytest.mark.parametrize("value", [None, ""])
def test_missing_api_key_stops_before_any_call(inputs, monkeypatch, capsys, value):
    if value is None:
        monkeypatch.delenv("API_KEY")
    else:
        monkeypatch.setenv("API_KEY", value)

    def handler(request: httpx2.Request) -> httpx2.Response:
        pytest.fail("No call is expected without a key.")

    assert run(inputs, handler) == 2
    assert "API_KEY is not set" in capsys.readouterr().err


def test_missing_input_file_is_reported(tmp_path, capsys):
    assert main(["--input", str(tmp_path / "absent.csv")]) == 2
    assert "Input file not found" in capsys.readouterr().err
