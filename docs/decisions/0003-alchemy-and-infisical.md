# 0003. Deploy With Alchemy and Infisical

- Status: Accepted
- Date: 2026-12-20
- Supersedes: [0001](0001-wrangler-jsonc-for-python-worker.md)

## Context

Eco Primers deployed with Wrangler from `wrangler.jsonc`, vendored Python packages with `pywrangler sync`, and uploaded every key in a local `.env` file as a Worker secret. GitHub Actions rebuilt that file from the `Production` environment's secrets. Tekong and Denizen, the user's other Cloudflare apps, declare their resources with Alchemy and read application secrets from Infisical. The user asked on December 20, 2026 to align Eco Primers with them.

## Decision

[`alchemy.run.ts`](../../alchemy.run.ts) declares every resource: the Python Worker on `ecoprimers.dennise.me`, the D1 database with its migrations, the R2 bucket, and the `Room` Durable Object. `just plan`, `just deploy`, and `just destroy` run Alchemy for a stage chosen by `environment`. The app deploys as a new Worker, `ecoprimers-app` in `production` and `ecoprimers-app-<stage>` elsewhere, and the stack adopts nothing. Adopting the Worker deployed before Alchemy would serve a placeholder that answers with a 503 until the real upload, and renaming a Worker already in state replaces it, deleting the old one. Only `production` is served on `ecoprimers.dennise.me`; other stages use `workers.dev`.

Alchemy runs a `.py` entry point as a Python Worker but uploads only `.py` files, and it uses a ready `src/python_modules` folder as-is. [`scripts/vendor.py`](../../scripts/vendor.py) therefore vendors the packages itself with uv against the Pyodide index, as `pywrangler sync` did, applies the Pillow backports from [0002](0002-pillow-upload-parser-backports.md), and links the templates and prompts into a vendored `ecoprimers_files` package so they reach the Worker.

Application secrets live in the `ecoprimers` Infisical project, `prod` for production and `dev` for every other stage. Stages other than production read a local `.env` instead when one exists. Deployed state lives in the `ecoprimers-state` Worker, encrypted with `ALCHEMY_PASSWORD`; `alchemy dev` keeps its state on the machine. The workflow logs into Infisical with GitHub's OIDC token through the shared GitHub machine identity, which trusts only `main`.

### Alternatives Considered

- **Keep Wrangler.** It works, but D1 and R2 would need separate provisioning, and Eco Primers would be the only project on it.
- **Copy templates into Python modules at build time.** Linking keeps one copy and lets `alchemy dev` reload edited templates.
- **Adopt the `ecoprimers` Worker.** It keeps the name, but the site serves a 503 placeholder during the deploy, as Tekong's first deploy showed.
- **Detach the domain, then deploy.** The site is down until the new Worker attaches it.

## Consequences

- One file describes the infrastructure, and a stage is one command away for testing.
- `just start` runs the real Worker locally in workerd, with D1, R2, and the Durable Object, instead of the Flask development server and Docker services.
- Vendoring resolves the newest matching Pyodide wheels whenever `pyproject.toml` or the vendoring scripts change, as `pywrangler sync` did.
- Losing `ALCHEMY_PASSWORD` loses access to the secrets stored in state.
- The cutover deployed `ecoprimers-app` on `workers.dev` first, then moved the custom domain to it with the Workers domains API and `override_existing_origin`, with no failed requests. The old `ecoprimers` Worker, with its `Room` Durable Objects, which held no data, was then deleted, and Neon retired the same day, so there is no rollback to the Wrangler release.
- The app secrets in the GitHub `Production` environment became unused at the cutover and were removed.
- On December 25, 2026, the production Worker was renamed in place from `ecoprimers-app` to `ecoprimers`, because the app's main resources share its plain name. Cloudflare kept the Worker's ID, domains, and data. Mentions of `ecoprimers-app` in earlier text use the old name.

### References

- [Deployment](../guides/deployment.md).
- [Cloudflare Development](../guides/development.md).
