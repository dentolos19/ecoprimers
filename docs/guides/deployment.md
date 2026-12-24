# Deployment

A push to `main` deploys production once the [Quality Gate](../../.github/workflows/test.yml) passes. [Alchemy](https://alchemy.run) then uploads the app, applies the migrations, and updates every resource declared in [`alchemy.run.ts`](../../alchemy.run.ts). Preview a deployment with `just plan`.

A second push waits for the running deployment, since stopping one halfway can leave it partly applied. A manual run of the workflow works only from `main`, the one branch Infisical trusts.

## Stages

`just environment=staging deploy` creates a separate copy of the app on a `workers.dev` URL with the demo content from [`scripts/seed.sql`](../../scripts/seed.sql), and `just environment=staging destroy` deletes it with its data. The stack adopts nothing, so a deployment fails when a resource name is already taken.

Production's database, bucket, and Worker are protected: a plan that would replace or delete them, such as after a rename, fails before anything changes. To do it on purpose, deploy without `protect` first.

## Credentials

- Set `ALCHEMY_PASSWORD`, `CLOUDFLARE_ACCOUNT_ID`, and `CLOUDFLARE_API_TOKEN` in the shell. The token needs access to Workers Scripts, Durable Objects, D1, R2, Turnstile, and the zone's Workers routes.
- `ALCHEMY_PASSWORD` encrypts the secrets in the deployment state. Losing it loses them. The state is in the `denizen-state` Worker, which every project shares.
- App secrets are in the `ecoprimers` Infisical project: `prod` for production and `dev` for every other stage. Connect once with `bunx alchemy profile edit --add Infisical`, or export an `INFISICAL_TOKEN`.
- Add a new secret to the Worker's `env`, to [`.env.template`](../../.env.template), and to both Infisical environments. Derive a value that follows from the stage in `alchemy.run.ts` instead. See [0006](../decisions/0006-derived-configuration.md).

## Drift

The [Alchemy Drift workflow](../../.github/workflows/drift.yml) fails, and GitHub emails the owner, when a resource was changed outside Alchemy (exit code 2) or could not be checked (3). Read the printed plan, then undo the change by hand or run `just deploy --detect-drift`. Passing `--yes` or `--repair` to `just drift` changes production.

## Data

Migrations run before the new version serves traffic, so each one must work with the version already running. Export the database from the D1 dashboard before a risky migration. D1 Time Travel can restore an earlier point.
