# Deployment

[Alchemy](https://alchemy.run) deploys every Cloudflare resource from [`alchemy.run.ts`](../../alchemy.run.ts): the Worker on `ecoprimers.dennise.me`, the D1 database, the R2 bucket, and the `Room` Durable Object. It applies the migrations in `migrations/` to D1 and creates or updates everything in one step. See [0003](../decisions/0003-alchemy-and-infisical.md).

| Command                           | Action                                                               |
| --------------------------------- | -------------------------------------------------------------------- |
| `just plan`                       | Preview the changes `just deploy` would make, with the same options. |
| `just deploy`                     | Deploy the `production` stage with Infisical's `prod` secrets.       |
| `just environment=staging deploy` | Deploy a separate `staging` stage with Infisical's `dev` secrets.    |
| `just environment=<name> destroy` | Delete every resource of a stage. Without `environment`, it refuses. |

## Stages

`environment` selects the stage. An empty environment or `production` deploys the `production` stage; any other name deploys its own stage. `workerName` in `alchemy.run.ts` is the only hard-coded name, and every resource name derives from it. In `production`, the Worker is `ecoprimers-app` and the database and bucket are `ecoprimers`. Every other stage appends its name, so the `staging` stage's Worker is `ecoprimers-app-staging` and its database and bucket are `ecoprimers-staging`. Never rename a deployed Worker: Alchemy replaces it, and a replace deletes the old Worker. Only `production` is served on `ecoprimers.dennise.me`; other stages use their `workers.dev` URL.

Every stage except `production` imports [`scripts/seed.sql`](../../scripts/seed.sql), the demo events, products, and tasks, into its new database. Production keeps its own content.

Cloudflare resources that hold data or state are protected in `production`: the D1 database, the R2 bucket, and the Worker, which hosts the `Room` Durable Object. A plan or deploy that would replace or delete one fails, and `destroy` refuses. Remove `protect` from [`alchemy.run.ts`](../../alchemy.run.ts) on purpose before such a change. Other stages are not protected.

Deployed stages keep their state in Cloudflare, in the `denizen-state` Worker at `state.dennise.me`, which every project shares and the Denizen repository provisions, so CI and every machine with the Cloudflare credentials use the same state. Secrets stored in state are encrypted with `ALCHEMY_PASSWORD`; keep it in a password manager, since losing it loses access to them. The deployment token needs access to Workers Scripts, Durable Objects, D1, R2, Turnstile, and the `dennise.me` zone's Workers routes.

## Secrets

Application secrets live in the `ecoprimers` project in [Infisical](https://infisical.com): the `production` stage reads the `prod` environment, and every other stage reads `dev` unless a local `.env` exists. `production` never reads `.env`. D1 and R2 are bindings, so the app holds no data credentials. The Turnstile keys are not secrets to manage: `production` creates its own widget and binds the keys from it, and every other stage uses Cloudflare's [always-pass test keys](https://developers.cloudflare.com/turnstile/troubleshooting/testing/). The OpenRouter attribution (`OPENROUTER_REFERER`, `OPENROUTER_TITLE`) and the email sender (`RESEND_FROM_EMAIL`, `RESEND_FROM_NAME`) are not secrets either: `alchemy.run.ts` derives them from the stage. Production uses the name `Eco Primers` and the URL `https://ecoprimers.dennise.me`, other stages add `(Development)` or `(Preview)` to the name and use their own URL, and every stage sends email from `apps@dennise.me`. Add any new secret to the Worker's `env` in `alchemy.run.ts`, to [`.env.template`](../../.env.template), and to both Infisical environments.

Supply `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and `ALCHEMY_PASSWORD` through the process environment. Locally, connect a machine identity once with `bunx alchemy profile edit --add Infisical`.

## Automatic Deployment

A push to `main` runs the [Alchemy Deployment workflow](../../.github/workflows/deploy.yml) after the [Quality Gate](../../.github/workflows/test.yml) passes. It uses the GitHub `Production` environment, sets the deployment credentials from repository secrets, logs into Infisical with its OIDC token through the shared GitHub machine identity in `INFISICAL_IDENTITY_ID`, and runs `just deploy --yes`, since a push to `main` approves the plan printed in the log. A second push waits for the running deploy instead of cancelling it. The identity trusts only `main`, so a manual run from another branch fails before deploying.

## Drift Check

The [Alchemy Drift Check workflow](../../.github/workflows/drift.yml) runs `just drift` every Saturday at 00:00 UTC, and on demand. It compares the `production` stage with Cloudflare and never repairs: the job fails and GitHub emails the owner when someone changed a resource outside Alchemy, or when a resource could not be checked because a deploy was interrupted. Read the plan in the log, then undo the dashboard change or run `just deploy` to bring Cloudflare back to the code. Run `just drift` locally for the same check. It does not use the `Production` environment, so it cannot deploy.

## Schema Changes

Migrations apply before the new Worker version is uploaded, so the running version briefly sees the new schema. Keep each migration compatible with the code already deployed: add nullable or defaulted columns and new tables first, and drop or rename only after the code that used them is gone.
