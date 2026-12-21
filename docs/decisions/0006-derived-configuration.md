# 0006. Derive Configuration From the Stage

- Status: Accepted
- Date: 2026-12-21

## Context

Infisical held `OPENROUTER_REFERER`, `OPENROUTER_TITLE`, `RESEND_FROM_EMAIL`, and `RESEND_FROM_NAME` as secrets, although none of them is secret. The referer is the URL the app is served at, the title and sender name are the app's name, and the sender address never changes. Keeping them in Infisical meant setting them by hand in each environment, and every stage reported itself as production.

## Decision

`alchemy.run.ts` computes the four values and binds them to the Worker as plain variables under the same names, so the app code and `src/lib/env.py` read them as before.

- `OPENROUTER_REFERER` is `https://ecoprimers.dennise.me` in `production` and the Worker's own URL elsewhere: the `workers.dev` URL when deployed and the local server under `alchemy dev`.
- `OPENROUTER_TITLE` and `RESEND_FROM_NAME` are `Eco Primers` in `production`, `Eco Primers (Development)` under `alchemy dev`, and `Eco Primers (Preview)` on any other deployed stage.
- `RESEND_FROM_EMAIL` is always `apps@dennise.me`.

API keys, `SECRET_KEY`, and the model name stay in Infisical.

## Consequences

- After the deploy, delete `OPENROUTER_REFERER`, `OPENROUTER_TITLE`, `RESEND_FROM_EMAIL`, and `RESEND_FROM_NAME` from Infisical's `prod` and `dev` environments, which nothing reads now.
- A local `.env` no longer needs these keys, and any it still has are ignored.
- Changing the app's name or sender address is a code change and a deploy.
