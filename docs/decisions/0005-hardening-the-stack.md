# 0005. Harden the Stack

- Status: Accepted
- Date: 2026-12-21

## Context

An audit of the Alchemy stack found that the `/reset_password` and `/login` routes had no throttle, so a security answer could be guessed at any speed. It also found hand-made Turnstile keys, Flask serving every static file and uploaded image through Python, deploys cancelled by the next push, production data without deletion protection, and no check for changes made outside Alchemy.

## Decision

- **Rate limits.** `/login` and `/reset_password` count requests with two Workers Rate Limit bindings, one by client IP and one by the targeted email, and answer 429 when either is exceeded. A failing binding lets the request through. The alternative, a zone WAF rule, belongs in a shared `dennise.me` stack and may be plan-limited.
- **Turnstile.** `production` declares a `Cloudflare.Turnstile.Widget` and binds its keys as `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`, so the app code reads the same names. Other stages bind Cloudflare's always-pass test keys, and the redemption check skips the action and hostname comparison for the test secret, which answers with `example.com` and no action.
- **Static files.** The Worker no longer runs first and Flask no longer proxies `/static` and `/icon.png`, so the asset layer serves them without starting Python.
- **Cache.** Workers Cache is on, and each version starts with an empty cache. `crossVersionCache` was on at first, but it kept serving old pages after a security fix was deployed, and a zone purge cannot clear it. `/assets/<id>` is immutable, since every upload gets a fresh UUID and the code never overwrites or deletes an object, so its one-year `Cache-Control` stands.
- **Protection.** `production` protects the D1 database, the R2 bucket, and the Worker.
- **CI.** Deploys queue instead of cancelling each other, and a weekly workflow runs `alchemy drift` without repairing.
- **Observability.** The Worker sets `enabled: true`, which the logs, traces, and issues settings already implied.

## Consequences

- The first deploy creates a new Turnstile widget. The deployment token needs the Turnstile edit permission. After the deploy, delete the old dashboard widget and remove `TURNSTILE_SECRET_KEY` and `TURNSTILE_SITE_KEY` from Infisical's `prod` and `dev` environments, which nothing reads now.
- A user who hammers an email address can lock that account out of signing in for a minute.
- An object removed from R2 by hand stays cached at the edge for up to a year.
- `protect` makes a rename or replacement of the database, bucket, or Worker fail until the policy is removed on purpose.
- The drift check fails the job on any difference, including one from an interrupted deploy.
