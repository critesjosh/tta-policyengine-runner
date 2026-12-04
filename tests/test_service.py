from starlette.testclient import TestClient

from tta_policyengine_runner import service


def test_rejects_invalid_requests_and_keeps_engine_errors_private(monkeypatch):
    def fail(**_):
        raise ValueError("fixture input should stay private")

    monkeypatch.setattr(service.app.state, "simulation", fail, raising=False)
    client = TestClient(service.app)
    assert client.post("/calculate", json={"year": 2025}).status_code == 400
    assert client.post("/calculate", json={"situation": {"oversize": "a" * service.MAX_REQUEST}}).status_code == 413
    failure = client.post("/calculate", json={"situation": {}, "year": 2025, "variables": ["age"]})
    assert failure.status_code == 422
    assert failure.json() == {"error": "calculation_failed"}


def test_returns_values_and_engine_identity(monkeypatch):
    class Simulation:
        def __init__(self, situation, default_input_period):
            assert situation == {"people": {}}
            assert default_input_period == "2025"

        def calculate(self, variable, year):
            assert (variable, year) == ("age", 2025)
            return self

        def sum(self):
            return 42

    engine = {"us": "2.93.2", "core": "3.34.3", "fingerprint": "1" * 64}
    monkeypatch.setattr(service.app.state, "simulation", Simulation, raising=False)
    monkeypatch.setattr(service.app.state, "engine", engine, raising=False)
    client = TestClient(service.app)
    assert client.get("/health").json() == {"engine": engine}
    assert client.post("/calculate", json={
        "situation": {"people": {}}, "year": 2025, "variables": ["age"],
    }).json() == {"engine": engine, "values": {"age": 42}}


def test_uses_requested_year_for_undated_inputs():
    with TestClient(service.app) as client:
        result = client.post("/calculate", json={
            "situation": {"people": {"taxpayer": {"age": {"2025": 35}, "employment_income": 12345}}},
            "year": 2025,
            "variables": ["age", "employment_income"],
        })
    assert result.status_code == 200
    assert result.json()["values"] == {"age": 35, "employment_income": 12345}
