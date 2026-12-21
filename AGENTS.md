# Agent Instructions

Eco Primers is a sustainability community web app where users join events, complete eco-friendly tasks for points, redeem rewards, and connect with each other. It is a Flask app deployed as a Cloudflare Python Worker with Alchemy.

## Commands

- `just setup`: Installs dependencies and builds the client and Worker packages.
- `just install`: Installs Bun and Python dependencies from the lockfiles.
- `just start`: Runs the Worker locally with `alchemy dev` on port 3000, with D1, R2, the Durable Object, and the client bundle in watch mode.
- `just build`: Builds the client bundle and vendors Python packages for the Worker into `src/python_modules`.
- `just check`: Lints, formats, and type-checks the TypeScript and Python code.
- `just test`: Runs the Python unit tests, which need no services.
- `just secure`: Scans for leaked secrets, vulnerable dependencies, workflow issues, and insecure code. Needs Docker.
- `just plan`: Previews what `just deploy` would change. Pass `environment=<stage>` for a stage other than production.
- `just drift`: Checks the production stage for changes made outside Alchemy and reports them without repairing. Pass `environment=<stage>` for another stage.
- `just deploy`: Deploys the production stage, or the stage named by `environment`.
- `just destroy`: Deletes every resource of the stage named by `environment`, and refuses without one.

## Stack

Python Flask with Jinja templates and Bootstrap, SQLAlchemy on D1 through a custom driver, uploads in R2, TypeScript client scripts bundled by Bun, and a Durable Object for real-time messaging. Alchemy declares every Cloudflare resource in `alchemy.run.ts`, and Infisical holds the app secrets.

## Rules

- Always build through `just`; calling Alchemy directly skips the vendoring and Pillow safeguards.
- Do not add image decoding, transforms, or encoding to the Worker without reassessing the Pillow backports.
- D1 runs a session's writes as one batch at commit, so do not read uncommitted writes back, and use SQL expressions and `guard()` instead of row locks. See the [database rules](docs/guides/cloudflare.md#database).
- Change the schema with a new SQL file in `migrations/`, never by editing an applied one, and keep the models in step.

## Documentation

- [Product Specifications](PRODUCT.md)
- [Design System](DESIGN.md)
- [Documentation Guidelines](docs/README.md)
- [Cloudflare Development](docs/guides/cloudflare.md)
- [Deployment](docs/guides/deployment.md)
