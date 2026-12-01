import hashlib
import json
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any, get_args

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from sklearn.pipeline import Pipeline
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from oc_p05_attrition_ml_deployment.auth import find_active_key_id
from oc_p05_attrition_ml_deployment.db import get_engine, get_session, missing_tables
from oc_p05_attrition_ml_deployment.features import build_inputs
from oc_p05_attrition_ml_deployment.models import ApiError, ModelInput, ModelOutput
from oc_p05_attrition_ml_deployment.schemas import (
    EmployeeInput,
    Environment,
    HealthOutput,
    PredictionOutput,
)

DEFAULT_MODEL_DIR = "models/"
PIPELINE_FILE = "attrition_pipeline.joblib"
METADATA_FILE = "attrition_metadata.json"

DATABASE_UNAVAILABLE = "The database is unavailable, so no prediction can be made."

INVALID_API_KEY = "Invalid or missing API key."

INTERNAL_ERROR = "Internal server error."

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="API key issued to the client. It is checked against its stored hash.",
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LoadedModel:
    """The pipeline with what the endpoints need to answer."""

    pipeline: Pipeline
    threshold: float
    version: str


def load_model(model_dir: Path) -> LoadedModel:
    """Load the pipeline and its metadata, and compute the model version."""
    pipeline_path = model_dir / PIPELINE_FILE
    metadata_path = model_dir / METADATA_FILE
    for path in (pipeline_path, metadata_path):
        if not path.is_file():
            raise FileNotFoundError(f"Model file not found: {path}. Check MODEL_DIR.")
    metadata = json.loads(metadata_path.read_text())
    digest = hashlib.sha256(pipeline_path.read_bytes()).hexdigest()[:8]
    return LoadedModel(
        pipeline=joblib.load(pipeline_path),
        threshold=metadata["threshold"],
        version=f"{metadata['model_version']}-{digest}",
    )


def read_environment() -> Environment:
    """Return APP_ENV; raise RuntimeError when it is missing or unknown."""
    value = os.environ.get("APP_ENV")
    allowed = get_args(Environment)
    if value not in allowed:
        raise RuntimeError(f"APP_ENV must be one of: {', '.join(allowed)}.")
    return value


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Check the environment, load the model and check the tables before the first request."""
    app.state.environment = read_environment()
    app.state.model = load_model(Path(os.environ.get("MODEL_DIR", DEFAULT_MODEL_DIR)))
    missing = missing_tables(get_engine())
    if missing:
        raise RuntimeError(
            f"Missing tables: {', '.join(missing)}. "
            "Run the init step: python -m oc_p05_attrition_ml_deployment.cli init"
        )
    yield


APP_VERSION = version("oc-p05-attrition-ml-deployment")

app = FastAPI(
    title="Futurisys attrition API",
    description="API serving the employee attrition classifier.",
    version=APP_VERSION,
    lifespan=lifespan,
)


@app.get("/health")
def health(request: Request) -> HealthOutput:
    """Report that the API is running, which version it is and in which environment."""
    return HealthOutput(status="ok", version=APP_VERSION, environment=request.app.state.environment)


def store_error(
    session: Session, request: Request, status_code: int, detail: dict[str, Any] | list[Any]
) -> None:
    """Commit one failed call; a database failure is logged and never raised."""
    try:
        session.add(
            ApiError(
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                api_key_id=getattr(request.state, "api_key_id", None),
                detail=detail,
            )
        )
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        logger.exception("Could not store the API error")


def record_validation_error(request: Request, errors: list[dict[str, Any]]) -> None:
    """Store a 422 in its own session, without anything the client typed."""
    detail = [
        {
            # The location of an unknown field is its name, which the client chose.
            "loc": ["body", "<extra>"] if error["type"] == "extra_forbidden" else error["loc"],
            "type": error["type"],
            "msg": error["msg"],
        }
        for error in errors
    ]
    with contextmanager(get_session)() as session:
        store_error(session, request, 422, detail)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    """Log the invalid request, then answer as FastAPI does by default when it can."""
    # In a thread, so that a slow database does not block the event loop.
    await run_in_threadpool(record_validation_error, request, error.errors())
    try:
        return await request_validation_exception_handler(request, error)
    except ValueError:
        # Invalid bytes, NaN or a lone surrogate in a submitted value cannot be sent back as JSON.
        errors = [
            {key: value for key, value in item.items() if key != "input"} for item in error.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


def record_unexpected_error(request: Request, error: Exception) -> None:
    """Store a 500 in its own session, with the exception class name only."""
    with contextmanager(get_session)() as session:
        store_error(session, request, 500, {"reason": type(error).__name__})


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Store the failed call, then answer 500 without any detail of the error."""
    # Starlette raises the exception again after this response, so the server logs it.
    await run_in_threadpool(record_unexpected_error, request, error)
    return JSONResponse(status_code=500, content={"detail": INTERNAL_ERROR})


def authenticate(
    request: Request,
    key: Annotated[str | None, Security(api_key_header)],
    session: Annotated[Session, Depends(get_session)],
) -> int:
    """Return the id of the active key sent in X-API-Key; answer 401 or 503 otherwise."""
    # The same answer for a missing, unknown or revoked key, so it reveals nothing about keys.
    unauthorized = HTTPException(
        status_code=401, detail=INVALID_API_KEY, headers={"WWW-Authenticate": "APIKey"}
    )
    if not key:
        store_error(session, request, 401, {"reason": "missing"})
        raise unauthorized
    try:
        key_id = find_active_key_id(session, key)
    except SQLAlchemyError as error:
        logger.exception("Could not check the API key")
        raise HTTPException(status_code=503, detail=DATABASE_UNAVAILABLE) from error
    if key_id is None:
        store_error(session, request, 401, {"reason": "invalid"})
        raise unauthorized
    request.state.api_key_id = key_id
    return key_id


def store_input(session: Session, employee: EmployeeInput, api_key_id: int) -> int:
    """Commit the raw input with the key that sent it; answer 503 if the database fails."""
    try:
        record = ModelInput(**employee.model_dump(), api_key_id=api_key_id)
        session.add(record)
        # Read the id before the commit, which expires the object.
        session.flush()
        input_id = record.id
        session.commit()
    except SQLAlchemyError as error:
        logger.exception("Could not store the model input")
        raise HTTPException(status_code=503, detail=DATABASE_UNAVAILABLE) from error
    return input_id


def store_output(session: Session, input_id: int, output: PredictionOutput) -> None:
    """Commit the output linked to its input; answer 503 if the database fails."""
    try:
        session.add(
            ModelOutput(
                input_id=input_id,
                score=output.score,
                alert=output.alert,
                model_version=output.model_version,
            )
        )
        session.commit()
    except SQLAlchemyError as error:
        logger.exception("Could not store the model output")
        raise HTTPException(status_code=503, detail=DATABASE_UNAVAILABLE) from error


@app.post(
    "/predict",
    responses={
        401: {
            "description": (
                "The X-API-Key header is missing, unknown or revoked. The response carries a "
                "WWW-Authenticate: APIKey header."
            ),
            "headers": {
                "WWW-Authenticate": {
                    "description": "The authentication scheme expected: APIKey.",
                    "schema": {"type": "string"},
                }
            },
        },
        500: {"description": "Unexpected error: no prediction is returned."},
        503: {"description": "The database is unavailable: no prediction is made or returned."},
    },
)
def predict(
    employee: EmployeeInput,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    api_key_id: Annotated[int, Depends(authenticate)],
) -> PredictionOutput:
    """Predict the attrition risk of one employee.

    Takes the raw employee fields and returns a model score between 0 and 1, an alert flag
    (true when the score is at or above the alert threshold stored with the model)
    and the version of the model that answered. Invalid fields give a 422 response.

    The call needs a valid key in the X-API-Key header, otherwise the response is a 401.
    The key that made the call is stored with the input.

    Every call goes through the database: the input is stored before the model runs and
    the output is stored before the answer is returned. If the database is unavailable,
    the response is a 503 and no prediction is returned. An input whose output could not
    be produced or stored stays in the database without an output.
    """
    model: LoadedModel = request.app.state.model
    input_id = store_input(session, employee, api_key_id)
    inputs = build_inputs(pd.DataFrame([employee.model_dump()]))
    probability = float(model.pipeline.predict_proba(inputs)[0, 1])
    output = PredictionOutput(
        score=probability,
        alert=probability >= model.threshold,
        model_version=model.version,
    )
    store_output(session, input_id, output)
    return output
