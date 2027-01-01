# Local Development

`just start` runs the Worker, D1, R2, and the `Room` Durable Object on this machine and creates nothing in Cloudflare. It reads secrets from Infisical's `dev` environment. A local `.env` overrides the values it lists. Delete `.alchemy/` to start again with only the demo content from [`scripts/seed.sql`](../../scripts/seed.sql).

Google sign-in is off here, because its Google Cloud project is in production. Sign in with a password instead.

Restart `just start` after changing Python dependencies, or when an edit does not reload.

## Secrets

Connect Alchemy to Infisical once.

```sh
bunx alchemy profile edit --add Infisical
```

To try another value, set only that one in `.env`. Without Infisical access, copy [`.env.template`](../../.env.template) to `.env` and fill in your own keys, or ask the owner for them. Production never reads `.env`.

## Python Worker

The Worker runs on Pyodide, so its packages come from the Pyodide wheel index. Every `just` recipe that builds runs [`scripts/vendor.py`](../../scripts/vendor.py), which puts them into `src/python_modules` with the [Pillow backports](#pillow-backports) applied. See [0003](../decisions/0003-alchemy-and-infisical.md).

- The compatibility date in `alchemy.run.ts` selects Python 3.14, and `vendor.py` targets the same version. Change them together.
- Vendoring runs again only when `pyproject.toml` or its scripts change. Pass `--force` to `vendor.py` to redo it.
- Alchemy uploads only Python files from `src/`, so `vendor.py` links the templates and prompts into a vendored package. Read them through [`files.py`](../../src/lib/files.py), and link any other kind of file the same way.
- Pyodide's `hashlib` lacks `pbkdf2_hmac`, which checks every password, so [`compat.py`](../../src/lib/compat.py) adds it.

## Caching

Workers Cache answers a request without starting the Worker, and it keeps a response without a `Cache-Control` header for two hours, even a signed-in page. That is why [`http.py`](../../src/lib/http.py) adds `no-store` to every response except `/assets/<id>`, whose content never changes. Do not send a public `Cache-Control` from another route unless every user may see the response. `just start` does not emulate this cache.

## Rate Limits

A failing limiter lets the request through, and counts are kept per Cloudflare location, so do not rely on [`limits.py`](../../src/lib/limits.py) for exact numbers. Production uses namespaces from 1400 and other stages from 1410. See [0005](../decisions/0005-hardening-the-stack.md).

## Messaging

Messages are posted to `/api/messages` and stored in D1. The WebSocket at `/ws/dm/<member>` only delivers them, and a page without one polls every five seconds. [`worker.py`](../../src/worker.py) handles it before Flask, since WSGI cannot answer an upgrade, so Flask's checks do not apply: the origin, session, and member are checked there.

## Database

[`models.py`](../../src/lib/models.py) reaches D1 through a small SQLAlchemy driver in [`d1.py`](../../src/lib/d1.py). See [0004](../decisions/0004-d1-and-r2.md).

- Change the schema with a new numbered SQL file in `migrations/`, and keep the models in step, which a test checks. The migration applies on the next `just start` or deployment. Never edit one that has been applied.
- D1 is SQLite. Store UUIDs as lowercase text, timestamps as UTC ISO 8601 text with milliseconds, booleans as `0` and `1`, and JSON as text.
- Show and group timestamps in Singapore time with [`clock.py`](../../src/lib/clock.py) or the `full_date` and `full_time` filters. The date in a stored timestamp is the date in UTC.
- D1 has no interactive transactions or row locks. Reads run immediately, while writes wait for `session.commit()` and run as one atomic batch, so commit before reading them back.
- Write balance changes as SQL expressions, such as `User.points - price`, so they apply to the current value. When a write depends on a condition, add `guard(session, condition)` from [`database.py`](../../src/lib/database.py) before it, with a SQLAlchemy expression rather than raw SQL. A false condition aborts the whole batch.
- Add a row that must exist only once, such as a like, with `add_once(session, Model, ...)`, so a double click adds one row.
- Search text with `contains(column, text)`. D1 fails on a `LIKE` pattern over 50 bytes, and `contains` also takes `%` and `_` literally.

## Image Uploads

- The stored type comes from the file's contents, never from the browser. Allowing only PNG, JPEG, and GIF also keeps renamed EPS files from the vulnerable EPS parser in Pillow 12.2 ([GHSA-pg7v-jwj7-p798](https://github.com/advisories/GHSA-pg7v-jwj7-p798)).
- [`storage.py`](../../src/lib/storage.py) serves uploads with a `sandbox` policy, and any other stored type only as a download, so an upload cannot run scripts on this site.
- [`metadata.py`](../../src/lib/metadata.py) removes the Exif, XMP, and text blocks of PNG and JPEG files, which can hold where a photo was taken, before a photo is stored or sent to the AI provider. It keeps the color profile and rotation, and decodes nothing. See [0008](../decisions/0008-photo-privacy-and-reuse.md).

## Pillow Backports

Pyodide 314.0.7 supplies Pillow 12.2.0, while tests use Pillow 13. [`scripts/patch_pillow.py`](../../scripts/patch_pillow.py) applies four upstream fixes that opening and verifying an upload needs, and refuses source it does not know:

- [GIF comment accumulation](https://github.com/python-pillow/Pillow/commit/68a3fe957d8a4d552e8c69d96066d749f0614c7e), addressing [GHSA-74r2-7ff9-mjj2](https://github.com/advisories/GHSA-74r2-7ff9-mjj2).
- [APNG disposal allocation](https://github.com/python-pillow/Pillow/commit/b564ea660bb3d56fcadaa7f29b4fc93a8f9e5c91), addressing [GHSA-5xm2-6676-qcp9](https://github.com/advisories/GHSA-5xm2-6676-qcp9).
- [Repeated EXIF headers](https://github.com/python-pillow/Pillow/commit/806e38381c781f32bbd22f4cd026678acd40fd6c), addressing [GHSA-g4qv-2jxx-769h](https://github.com/advisories/GHSA-g4qv-2jxx-769h), including JPEG's automatic EXIF DPI lookup.
- [Overlapping EXIF tag data](https://github.com/python-pillow/Pillow/commit/4908edaf7f416616784c7c03d8c1a60153710ffb), addressing [GHSA-wqgw-9xfh-qf2g](https://github.com/advisories/GHSA-wqgw-9xfh-qf2g).

Pillow 13 has more security fixes than these. The Worker is safe without them only because it never decodes pixels, seeks animation frames, transforms, or encodes an image. Check the [release notes](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html) before adding any of that, and remove the backports and their [license](../../scripts/pillow-backport-license.txt) once Pyodide has a Pillow 13 wheel.

## Tests

Tests that go through the whole app extend `AppTestCase` in [`tests/helpers/app.py`](../../tests/helpers/app.py). It signs in the members `alice` and `bob` and the administrator `admin` with `self.browser("alice")`, and keeps every test off the network.
