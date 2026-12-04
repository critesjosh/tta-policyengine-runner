# TTA PolicyEngine runner

This internal service runs PolicyEngine-US calculations for TTA's synthetic federal lead sheet. TTA supplies a
PolicyEngine situation, tax year, and the variables to calculate. The service returns numeric values and the
versions and installed-files fingerprint of PolicyEngine-US and PolicyEngine-Core. TTA uses that identity to
verify that the same engine passed its return gates.

## Run locally

Build with `docker build -t tta-policyengine-runner .` and run with
`docker run --rm -p 127.0.0.1:8080:8080 tta-policyengine-runner`.
In Compose, keep the port private to the worker's internal network. The service expects synthetic inputs from its
trusted caller. Give it no storage credentials or external network access.

- `GET /health` returns the engine identity once PolicyEngine has loaded.
- `POST /calculate` accepts JSON with `situation` (object), `year` (integer), and `variables` (list of names).
  The requested year is the default period for values without an explicit period.
  It returns `{"engine": {"us": "...", "core": "...", "fingerprint": "..."}, "values": {...}}`.

Run tests with `uv run --locked pytest`. This source is licensed under AGPL-3.0-only.
