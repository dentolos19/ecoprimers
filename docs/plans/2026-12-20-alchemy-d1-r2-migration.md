# Alchemy, D1, and R2 Migration

Eco Primers is moving from Wrangler, Neon Postgres through Hyperdrive, and S3-compatible storage to the stack Tekong and Denizen use: Alchemy deploys every Cloudflare resource, Infisical holds application secrets, data lives in D1, and uploads live in R2. See decisions [0003](../decisions/0003-alchemy-and-infisical.md) and [0004](../decisions/0004-d1-and-r2.md). The code is ready on `main` but not pushed or deployed. Delete this plan, and `scripts/migrate-neon.py`, after the cleanup a week past the cutover.

## Done

- `alchemy.run.ts`, the Justfile recipes, and the Alchemy Deployment, Quality Gate, and Security Checks workflows, copied from Tekong.
- The D1 data layer, SQL migrations, seed import, R2 uploads, and tests that need no services. `just start` ran the Worker locally with D1, R2, and the Durable Object; sign-up, sign-in, the seeded rewards, and a reward redemption wrote to local D1.
- The `ecoprimers` Infisical project with `dev`, `staging`, and `prod` environments. `dev` holds the 14 app keys from the local `.env`, and `prod` the 14 from the local `.env.production`. `staging` is empty, since every stage other than production reads `dev`. The shared GitHub machine identity, which trusts only `main`, is a Viewer of the project.
- The `ALCHEMY_PASSWORD`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and `INFISICAL_IDENTITY_ID` repository secrets. The two Cloudflare secrets were overwritten with the workstation's values.
- The `ecoprimers-state` Alchemy state store in Cloudflare, created by the first `just plan`.
- [`scripts/migrate-neon.py`](../../scripts/migrate-neon.py), which upserts every Neon table into D1 and copies the `assets` bucket into R2 at the same keys, then verifies every row and object. It was exercised only against in-memory SQLite, never against Neon or Cloudflare.

`just plan` for production on December 20, 2026 listed three resources to create, `App`, `Bucket`, and `Database`, with the 14 secrets and the `BUCKET`, `DATABASE`, and `ROOMS` bindings. It lists the existing `ecoprimers` Worker as a create, as Tekong's plan did; the stack's adopt policy takes it over at deploy instead of failing on the name.

## Before the Cutover

1. Confirm that the `prod` values in Infisical, which came from the local `.env.production`, match the GitHub `Production` environment's secrets and variables that the old workflow deployed.
2. Check that the Cloudflare plan allows the sign-in CPU time. Werkzeug's PBKDF2 hashing took 2 to 3.5 seconds per sign-up or sign-in under `alchemy dev`; Pyodide lacks `hashlib.pbkdf2_hmac`, and the old Worker's stand-in supported only SHA-256, so its `pbkdf2:sha1` sign-ups and sign-ins failed.
3. Rehearse on a `staging` stage. Deploy it with `just environment=staging deploy`, then copy and check the data with `migrate-neon.py --stage staging sync` and `verify`. Sign in with an existing account on its `workers.dev` URL, and open posts with images, rewards, and messages.

The script reads these from the environment. Map the old values from `.env.production` without printing them:

| Script Variable             | Old Variable            |
| --------------------------- | ----------------------- |
| `NEON_DATABASE_URL`         | `DATABASE_URL`          |
| `NEON_S3_ENDPOINT`          | `AWS_ENDPOINT_URL_S3`   |
| `NEON_S3_ACCESS_KEY_ID`     | `AWS_ACCESS_KEY_ID`     |
| `NEON_S3_SECRET_ACCESS_KEY` | `AWS_SECRET_ACCESS_KEY` |
| `NEON_S3_REGION`            | `AWS_REGION`            |

`CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` need D1 and R2 write access.

## Cutover

Production keeps the `ecoprimers` Worker, its custom domain, and its `Room` Durable Objects, so the switch is one deployment. A push to `main` deploys production, so push only at step 3.

1. Create the production database and bucket ahead of the app with `just deploy --include Database --include Bucket`.
2. Copy the data while the old Worker still serves: `migrate-neon.py --stage production sync`.
3. Push `main`, or run `just deploy` from a workstation. Alchemy adopts the `ecoprimers` Worker and replaces its code and bindings, dropping `HYPERDRIVE`.
4. Run `sync` again at once to bring over anything written to Neon between steps 2 and 3, then `verify`. A row changed in both Neon and D1 inside that window keeps the Neon version.
5. Sign in, open posts with images, redeem a reward, and send a message on `ecoprimers.dennise.me`.

To roll back, use the Worker's Deployments tab to roll back to the last Wrangler version, which restores its Hyperdrive binding and secrets. Anything written after the cutover exists only in D1.

## After a Week Without Rollback

1. Delete the `ecoprimers` Hyperdrive configuration, `37bab04239a542559ad6930ace664775`. It can only go once no Worker version binds it.
2. Remove the obsolete secrets from the GitHub `Production` environment: `AWS_ACCESS_KEY_ID`, `AWS_ENDPOINT_URL_S3`, `AWS_SECRET_ACCESS_KEY`, `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `NEWS_API_KEY`, `OPENROUTER_API_KEY`, `OPENWEATHER_API_KEY`, `RESEND_API_KEY`, `SECRET_KEY`, `TURNSTILE_SECRET_KEY`, and `TURNSTILE_SITE_KEY`. Remove its variables too: `AWS_REGION`, `OPENROUTER_MODEL`, `OPENROUTER_REFERER`, `OPENROUTER_TITLE`, `RESEND_FROM_EMAIL`, and `RESEND_FROM_NAME`. Keep the empty environment, which the workflow uses.
3. Remove `DATABASE_URL` and the `AWS_*` keys from local `.env` and `.env.production` files.
4. Destroy the rehearsal stage with `just environment=staging destroy`.
5. Retire the Neon project and its `assets` bucket, delete `scripts/migrate-neon.py`, and delete this plan.
