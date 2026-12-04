# SPDX-License-Identifier: AGPL-3.0-only
# Fingerprinting and calculation derived from tta.pe_runner, Copyright Josh Crites.
"""Call PolicyEngine and return the values and identity of the engine used."""

from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import json
import math
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

MAX_REQUEST = 64 * 1024
DISTS = ("policyengine-us", "policyengine-core")


def engine_identity() -> dict[str, str]:
    """Hash the installed engine files using the same algorithm as the local TTA runner."""
    digest = hashlib.sha256()
    versions = {}
    for key, name in zip(("us", "core"), DISTS, strict=True):
        dist = metadata.distribution(name)
        versions[key] = dist.version
        if dist.files is None:
            raise RuntimeError(f"{name} has no installed-files record")
        for entry in sorted(dist.files, key=str):
            rel = str(entry)
            if "__pycache__" in rel or rel.endswith(".pyc") or ".dist-info/" in rel:
                continue
            path = entry.locate()
            digest.update(f"{name}/{rel}\0".encode())
            digest.update(path.read_bytes() if path.is_file() else b"\0missing")
    return {**versions, "fingerprint": digest.hexdigest()}


def calculate_values(simulation, situation: dict, year: int, variables: list[str]) -> dict[str, float]:
    sim = simulation(situation=situation, default_input_period=str(year))
    values = {var: float(sim.calculate(var, year).sum()) for var in variables}
    if not all(math.isfinite(value) for value in values.values()):
        raise ValueError("Engine returned a non-finite value.")
    return values


def valid(body: object) -> bool:
    return (
        isinstance(body, dict) and set(body) == {"situation", "year", "variables"}
        and isinstance(body["situation"], dict)
        and type(body["year"]) is int and 1900 <= body["year"] <= 2100
        and isinstance(body["variables"], list) and 0 < len(body["variables"]) <= 128
        and all(isinstance(var, str) and len(var) <= 128 and var.isidentifier() for var in body["variables"])
        and len(body["variables"]) == len(set(body["variables"]))
    )


async def calculate(request: Request) -> JSONResponse:
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        return JSONResponse({"error": "invalid_request"}, status_code=415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_REQUEST:
            return JSONResponse({"error": "request_too_large"}, status_code=413)
        body.extend(chunk)
    try:
        parsed = json.loads(body)
    except (ValueError, RecursionError):
        return JSONResponse({"error": "invalid_request"}, status_code=400)
    if not valid(parsed):
        return JSONResponse({"error": "invalid_request"}, status_code=400)
    try:
        values = await run_in_threadpool(calculate_values, request.app.state.simulation, **parsed)
    except Exception:
        # Engine errors can include inputs. Return and log no payload.
        return JSONResponse({"error": "calculation_failed"}, status_code=422)
    return JSONResponse({"engine": request.app.state.engine, "values": values})


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"engine": request.app.state.engine})


@asynccontextmanager
async def lifespan(app: Starlette):
    from policyengine_us import Simulation

    app.state.simulation = Simulation
    app.state.engine = engine_identity()
    yield


app = Starlette(routes=[Route("/health", health), Route("/calculate", calculate, methods=["POST"])],
                lifespan=lifespan)
