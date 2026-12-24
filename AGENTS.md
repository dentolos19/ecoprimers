# Agent Instructions

Eco Primers is a sustainability community where members join events, complete eco-friendly tasks for points, redeem rewards, and message each other. It is a Flask app that runs as a Cloudflare Python Worker with D1 and R2.

## Commands

- `just check`: Lints, formats, and type checks TypeScript and Python. It can rewrite files.
- `just test`: Runs every test. It needs no services.
- `PYTHONPATH=src uv run python -m unittest discover -s tests -p test_<topic>.py`: Runs one test file.
- `just secure`: Runs the [security checks](docs/guides/security-checks.md). It needs Docker and uv.

## Rules

- Pushing to `main` deploys production.
- Always build through `just`. Calling Alchemy directly skips the vendoring and the Pillow security fixes.
- Do not decode, transform, or encode images in the Worker, because its Pillow is an older, partly patched version. See [Pillow Backports](docs/guides/development.md#pillow-backports).
- Import each new module in `src/routes/` from [`src/main.py`](src/main.py), or its routes do not exist.
- Follow the [database rules](docs/guides/development.md#database). D1 runs a session's writes as one batch at commit, so uncommitted writes cannot be read back.
- Every response goes through [`src/lib/http.py`](src/lib/http.py), which adds the security headers, `no-store`, and a cross-site check on every method except `GET`, `HEAD`, and `OPTIONS`. Never change state in a `GET` route, and repeat header changes in `public/_headers`, which covers static files.
- Read the signed-in user from `lib.accounts`, never from `session["user_id"]`, which is only valid with its stamp. See [0007](docs/decisions/0007-sessions-and-reset-links.md).
- Log failures with `log_error` from [`src/lib/log.py`](src/lib/log.py). Log IDs only, and show users a general message.
- Rate limiter `namespaceId`s are shared by every Worker in the Cloudflare account. Eco Primers uses the 1400s.

## Documentation

- [Product Specifications](PRODUCT.md)
- [Design System](DESIGN.md)
- [Documentation Guidelines](docs/README.md)
- [Local Development](docs/guides/development.md)
- [Deployment](docs/guides/deployment.md)
- [Security Checks](docs/guides/security-checks.md)
