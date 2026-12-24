# Local Development

This guide covers the local stack, the Python Worker, its data, and checks. Follow the [README Setup](../../README.md#setup) for prerequisites and the first run. Product behavior is in [`PRODUCT.md`](../../PRODUCT.md).

## Local Stack

`just start` runs `alchemy dev` from [`alchemy.run.ts`](../../alchemy.run.ts) for the `dev_<user>` stage, with the client bundle in watch mode. The Worker, D1, R2, and the `Room` Durable Object all run on this machine in workerd, and the stage's state stays in `.alchemy/`. Nothing is created in Cloudflare.

- The local D1 database applies the migrations in `migrations/` and imports [`scripts/seed.sql`](../../scripts/seed.sql) when `just start` begins. Local data persists between runs; delete `.alchemy/` to start over.
- Restart `just start` after changing Python dependencies or when an edit does not reload.

## Secrets

The app reads its secrets from the `ecoprimers` project in [Infisical](https://infisical.com): `just start` and every stage other than `production` use the `dev` environment. A local `.env` replaces Infisical for those stages, so someone without Infisical access can fill in [`.env.template`](../../.env.template) and run `just start`. `alchemy.run.ts` derives the other settings from the stage (see [0006](../decisions/0006-derived-configuration.md)).

## Python Worker

Always build through `just build`, `just start`, `just plan`, or `just deploy`; calling Alchemy directly skips the vendoring and Pillow safeguards. `just build` bundles the client scripts into `public/static/js` and runs [`scripts/vendor.py`](../../scripts/vendor.py), which resolves `pyproject.toml` against the Pyodide wheel index into `src/python_modules` and applies the Pillow backports. Alchemy uploads that folder as-is, together with the `.py` files under `src/` (see [0003](../decisions/0003-alchemy-and-infisical.md)).

- Alchemy uploads only Python files, so `vendor.py` links `src/templates` and `src/prompts` into the vendored `ecoprimers_files` package, and [`lib/files.py`](../../src/lib/files.py) finds them there.
- The compatibility date in `alchemy.run.ts` selects Python 3.14, and `vendor.py` targets the same interpreter and index. Change them together.
- Vendoring runs again when `pyproject.toml` or the vendoring scripts change. Pass `--force` to `scripts/vendor.py` to redo it.
- [`main.py`](../../src/main.py) creates the Flask app and imports every module in [`src/routes/`](../../src/routes/), which registers its routes. A new module there needs a line in that import. Shared code is in [`src/lib/`](../../src/lib/).
- Pyodide's `hashlib` lacks `pbkdf2_hmac`, which Werkzeug's password hashing needs, so [`lib/compat.py`](../../src/lib/compat.py) fills it in with PyCryptodome when the Worker starts.

## Static Files and Caching

Files in `public/` are served by the Workers asset layer before the Worker starts, so CSS, scripts, images, and `icon.png` never boot Python. Templates reach them through `static()` in [`pages.py`](../../src/lib/pages.py), which maps `static('css/base.css')` to `/static/css/base.css` and `static('icon.png')` to `/icon.png`. Flask has no static route, so a missing file is a 404 page from Flask.

Workers Cache is on and starts empty with each deployment, so a response with a public `Cache-Control` is served from the edge without starting the Worker. Only `/assets/<id>` sends one: each upload gets a new UUID that is never overwritten, so its content never changes and it is cached for a year. Every other response says `no-store`, which [`lib/http.py`](../../src/lib/http.py) adds, because Workers Cache keeps a response without the header for two hours, even a signed-in page. Do not send a public `Cache-Control` from another route without checking that it is safe to share between users. `alchemy dev` does not emulate the cache.

## Rate Limits

[`lib/limits.py`](../../src/lib/limits.py) counts requests with Workers Rate Limit bindings. Exceeding one returns a 429 or a message on the page. A failing binding lets the request through, and counts are kept per Cloudflare location.

| Binding              | Limit         | Counts                                                                                  |
| -------------------- | ------------- | --------------------------------------------------------------------------------------- |
| `AUTH_IP_LIMIT`      | 10 per minute | `/login`, `/signup`, and `/reset_password`, each per client IP                          |
| `AUTH_ACCOUNT_LIMIT` | 5 per minute  | The same routes, each per email address                                                 |
| `AI_LIMIT`           | 10 per minute | OpenRouter requests per user: the assistant, task checks, and dashboard recommendations |
| `EMAIL_LIMIT`        | 1 per minute  | Emails per address                                                                      |
| `PUBLISH_LIMIT`      | 30 per minute | Posts, edits, comments, shares, and messages per user                                   |

Production and other stages use separate namespaces, starting at 1400 and 1410, so reserve 1400 to 1499 for this app. See [0005](../decisions/0005-hardening-the-stack.md).

## Messaging

Messages are posted to `/api/messages` and stored in D1. The browser also opens a WebSocket at `/ws/dm/<member>`, which [`worker.py`](../../src/worker.py) handles before Flask, since WSGI cannot answer an upgrade. It checks the `Origin`, the session, and that the member exists, then hands the socket to the pair's `Room` Durable Object with the user's ID. The room only sends: it answers pings, closes a socket that sends more than 256 characters, and allows 10 sockets per member. A page without a socket polls every five seconds.

## Database

The app keeps SQLAlchemy models in [`lib/models.py`](../../src/lib/models.py) and talks to D1 through a small DB-API driver and `sqlite+d1` dialect in [`lib/d1.py`](../../src/lib/d1.py) (see [0004](../decisions/0004-d1-and-r2.md)).

- Follow the SQLite conventions: lowercase text UUIDs, ISO 8601 UTC timestamps with milliseconds, booleans as `0` and `1`, and JSON stored as text.
- Show and group timestamps in Singapore time with [`lib/clock.py`](../../src/lib/clock.py) or the `full_date` and `full_time` filters. Never read the date from a stored timestamp directly, because it is the date in UTC.
- D1 has no interactive transactions or row locks. Reads run immediately, while writes wait until `session.commit()` and run as one atomic batch. A read in the same session does not see uncommitted writes, so commit before reading them back.
- Write balance changes as SQL expressions, such as `User.points - price`, so they apply to the current value. When a write depends on a condition, add `guard(session, condition)` from [`lib/database.py`](../../src/lib/database.py) before it, with the condition as a SQLAlchemy expression rather than raw SQL; a false condition aborts the whole batch.
- Add a row that must exist only once, such as a like or a sign-up, with `add_once(session, Model, ...)`. It checks again inside the batch, so a double click adds one row.
- Search text with `contains(column, text)`. D1 fails on a `LIKE` pattern over 50 bytes, and `contains` also takes `%` and `_` literally.
- Change the schema by adding a numbered SQL file to `migrations/`. Alchemy applies pending files on the next `just start` or `just deploy` and refuses edited ones, so never change an applied file.

## Pillow Backports

The current Pyodide 314.0.7 index supplies Pillow 12.2.0, while the normal Python environment uses Pillow 13. `just build` runs [`scripts/patch_pillow.py`](../../scripts/patch_pillow.py), which applies four upstream Python parser fixes needed by image validation:

- [GIF comment accumulation](https://github.com/python-pillow/Pillow/commit/68a3fe957d8a4d552e8c69d96066d749f0614c7e), addressing [GHSA-74r2-7ff9-mjj2](https://github.com/advisories/GHSA-74r2-7ff9-mjj2).
- [APNG disposal allocation](https://github.com/python-pillow/Pillow/commit/b564ea660bb3d56fcadaa7f29b4fc93a8f9e5c91), addressing [GHSA-5xm2-6676-qcp9](https://github.com/advisories/GHSA-5xm2-6676-qcp9).
- [Repeated EXIF headers](https://github.com/python-pillow/Pillow/commit/806e38381c781f32bbd22f4cd026678acd40fd6c), addressing [GHSA-g4qv-2jxx-769h](https://github.com/advisories/GHSA-g4qv-2jxx-769h), including JPEG's automatic EXIF DPI lookup.
- [Overlapping EXIF tag data](https://github.com/python-pillow/Pillow/commit/4908edaf7f416616784c7c03d8c1a60153710ffb), addressing [GHSA-wqgw-9xfh-qf2g](https://github.com/advisories/GHSA-wqgw-9xfh-qf2g).

The backports check the exact version and each file's source hash, are safe to repeat, and refuse unknown older source. See the [Pillow license](../../scripts/pillow-backport-license.txt).

## Image Uploads

Uploads are stored in the R2 bucket bound as `BUCKET`, keyed by a UUID and served from `/assets/<id>` by [`lib/storage.py`](../../src/lib/storage.py). Image uploads accept PNG, JPEG, and GIF contents up to 8 MB, and the stored type comes from the contents, never from the browser. Any other stored type is only offered as a download, and every asset is served with a `sandbox` policy, so an upload cannot run scripts on this site. Restricting the detected format also prevents EPS files renamed with an allowed extension from reaching the vulnerable EPS parser in Pillow 12.2 ([GHSA-pg7v-jwj7-p798](https://github.com/advisories/GHSA-pg7v-jwj7-p798)).

[`lib/metadata.py`](../../src/lib/metadata.py) then removes the Exif, XMP, and text blocks of PNG and JPEG files, which can hold where a photo was taken. It copies whole blocks and decodes nothing, and it keeps the color profile and rotation. This happens before a photo is stored or sent to the AI provider. See [0008](../decisions/0008-photo-privacy-and-reuse.md).

The backports do not include all security fixes in Pillow 13. The current upload validator opens and verifies images; it does not decode pixels, seek animation frames, transform, or encode images. Do not add those operations to the Worker without reassessing the older wheel. Review the [release notes](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html) when changing image handling or when a compatible Worker wheel becomes available.

## Tests

- `just test` runs the suites in `tests/test_*.py` with `unittest`, against in-memory SQLite and a fake D1 binding, so they need no services.
- Tests that go through the whole app extend `AppTestCase` in [`tests/helpers/app.py`](../../tests/helpers/app.py). It creates the members `alice` and `bob` and the administrator `admin`, signs them in with `self.browser("alice")`, and keeps every test off the network.
- `tests/test_migrations.py` fails until the migrations match the models.

## Checks

- `just check` runs lint fixes, formatting, and type checks for TypeScript (`bun lint --fix`, `bun fmt`, `bun check --no-script`) and Python (`ruff check --fix`, `ruff format`, `ty check`). It can rewrite files. `bunfig.toml` leaves the Jinja templates out of formatting.
- `just secure` runs the [security checks](security-checks.md).
- The [Quality Gate](../../.github/workflows/test.yml) runs `just check` and `just test` on pull requests and before every deployment.
