# Agent Instructions

Eco Primers is a sustainability community web app where users join events, complete eco-friendly tasks for points, redeem rewards, and connect with each other. It is a Flask app deployed as a Cloudflare Python Worker with Alchemy.

## Commands

- `just check`: Lints, formats, and type-checks TypeScript and Python. It can rewrite files.
- `just test`: Runs the Python test suites, which need no services.
- `PYTHONPATH=src uv run python -m unittest discover -s tests -p test_<topic>.py`: Runs one test file.
- `just secure`: Scans for leaked secrets, vulnerable dependencies, unsafe workflows, and risky code. Needs Docker.

## Rules

- Always build through `just`; calling Alchemy directly skips the vendoring and Pillow safeguards.
- Import each new module in `src/routes/` from [`src/main.py`](src/main.py), or its routes do not exist. Its `noqa` keeps the linter from removing the import.
- Do not add image decoding, transforms, or encoding to the Worker without reassessing the Pillow backports.
- D1 runs a session's writes as one batch at commit, so do not read uncommitted writes back, and use SQL expressions and `guard()` instead of row locks. See the [database rules](docs/guides/development.md#database).
- Every response goes through [`src/lib/http.py`](src/lib/http.py), which sets the security headers, `no-store`, the error pages, and the cross-site check on every method except `GET`, `HEAD`, and `OPTIONS`. Never change state in a `GET` route, and repeat header changes in `public/_headers`.
- Read the signed-in user from `lib.accounts`, never from `session["user_id"]`, which is only valid with its stamp. See [0007](docs/decisions/0007-sessions-and-reset-links.md).
- Log failures with `log_error("event_name", error, some_id=...)` from [`src/lib/log.py`](src/lib/log.py). Log IDs only, and show users a general message.
- Change the schema with a new SQL file in `migrations/`, never by editing an applied one, and keep the models in step.

## Documentation

- [Product Specifications](PRODUCT.md)
- [Design System](DESIGN.md)
- [Documentation Guidelines](docs/README.md)
- [Local Development](docs/guides/development.md)
- [Deployment](docs/guides/deployment.md)
- [Security Checks](docs/guides/security-checks.md)
