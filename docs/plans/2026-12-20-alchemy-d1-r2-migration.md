# Alchemy, D1, and R2 Migration

Eco Primers has moved from Wrangler, Neon Postgres through Hyperdrive, and S3-compatible storage to the stack Tekong and Denizen use: Alchemy deploys every Cloudflare resource, Infisical holds application secrets, data lives in D1, and uploads live in R2. See decisions [0003](../decisions/0003-alchemy-and-infisical.md) and [0004](../decisions/0004-d1-and-r2.md). Production switched on December 20, 2026. What remains is retiring Neon a week later, after which this plan and the migration script are deleted.

## Done

- `alchemy.run.ts`, the Justfile recipes, and the Alchemy Deployment, Quality Gate, and Security Checks workflows, copied from Tekong.
- The D1 data layer, SQL migrations, seed import, R2 uploads, and tests that need no services.
- The `ecoprimers` Infisical project with `dev`, `staging`, and `prod` environments. `dev` holds the 14 app keys from the local `.env`, and `prod` the 14 from the local `.env.production`. `staging` is empty, since every stage other than production reads `dev`. The shared GitHub machine identity, which trusts only `main`, is a Viewer of the project.
- The `ALCHEMY_PASSWORD`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and `INFISICAL_IDENTITY_ID` repository secrets, and the `ecoprimers-state` Alchemy state store in Cloudflare.
- [`scripts/migrate-neon.py`](../../scripts/migrate-neon.py), which upserts every Neon table into D1, copies the `assets` bucket into R2 at the same keys, and verifies every row and object. It loaded the production D1 database and R2 bucket, which Alchemy created ahead of the app with `--include Database --include Bucket`.

## Cutover

On December 20, 2026:

1. The `ecoprimers-app` Worker deployed from a workstation on `workers.dev` only, and matched the old release on every signed-in page, including posts with their images, events, rewards, tasks, and messages.
2. A final `sync` ran, and the `ecoprimers.dennise.me` custom domain moved from `ecoprimers` to `ecoprimers-app` at 12:04 SGT with no failed requests. `verify` then confirmed that Neon took no writes before the move.
3. The old `ecoprimers` Worker, which had no cron, was deleted with its `Room` Durable Objects, which stored nothing, and then the `ecoprimers` Hyperdrive configuration, which only it used.

To roll back, recreate a Hyperdrive configuration for Neon's `DATABASE_URL`, put its ID in `wrangler.jsonc` at the last Wrangler release, `192fed9`, and deploy that commit with Wrangler and the `.env.production` values. Then move the domain back with `PUT /accounts/{account}/workers/domains` (`service: "ecoprimers"`, `override_existing_origin: true`). Anything written after the cutover exists only in D1, so copy it back to Neon first.

## After a Week Without Rollback

1. Remove the obsolete secrets from the GitHub `Production` environment: `AWS_ACCESS_KEY_ID`, `AWS_ENDPOINT_URL_S3`, `AWS_SECRET_ACCESS_KEY`, `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `NEWS_API_KEY`, `OPENROUTER_API_KEY`, `OPENWEATHER_API_KEY`, `RESEND_API_KEY`, `SECRET_KEY`, `TURNSTILE_SECRET_KEY`, and `TURNSTILE_SITE_KEY`. Remove its variables too: `AWS_REGION`, `OPENROUTER_MODEL`, `OPENROUTER_REFERER`, `OPENROUTER_TITLE`, `RESEND_FROM_EMAIL`, and `RESEND_FROM_NAME`. Keep the empty environment, which the workflow uses.
2. Remove `DATABASE_URL` and the `AWS_*` keys from local `.env` and `.env.production` files.
3. Retire the Neon project and its `assets` bucket, delete `scripts/migrate-neon.py`, and delete this plan.
