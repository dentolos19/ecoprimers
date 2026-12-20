"""Copies the Neon database into D1 and the `assets` bucket into R2 for one stage (decision 0004).

Deploy the stage first, so Alchemy creates its D1 database with the schema and its R2 bucket. Then run it with the
source and target credentials in the environment:

    uv run --with "psycopg[binary]" --with boto3 --with requests python scripts/migrate-neon.py --stage staging sync
    uv run --with "psycopg[binary]" --with boto3 --with requests python scripts/migrate-neon.py --stage staging verify

- `NEON_DATABASE_URL`: the Neon Postgres connection string, the old `DATABASE_URL`.
- `NEON_S3_ENDPOINT`, `NEON_S3_ACCESS_KEY_ID`, `NEON_S3_SECRET_ACCESS_KEY`, `NEON_S3_REGION`: the old `AWS_*`
  storage values.
- `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`: a token with D1 and R2 write access.

`sync` upserts every table, parents before children, and copies missing or changed objects, so it can run again right
before and after the cutover. It reads Neon in a read-only transaction and never writes to Neon or the old bucket.
`verify` compares every row and every object's size and MD5. Values follow the SQLite conventions in decision 0004:
lowercase text UUIDs, ISO 8601 UTC timestamps with milliseconds, booleans as 0 or 1, and enums as their names.
"""

import argparse
import hashlib
import os
import sys
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal

import boto3  # ty: ignore[import-not-found] - installed with `uv run --with`, as the docstring shows.
import psycopg  # ty: ignore[import-not-found] - installed with `uv run --with`, as the docstring shows.
import requests
from botocore.config import Config  # ty: ignore[import-not-found]

WORKER = "ecoprimers"
SOURCE_BUCKET = "assets"
API = "https://api.cloudflare.com/client/v4"
# D1 binds at most 100 parameters to one statement.
PARAMETER_LIMIT = 100

# Parents before children, so foreign keys hold at every step.
TABLES = [
    "users",
    "events",
    "products",
    "tasks",
    "event_attendees",
    "messages",
    "posts",
    "rooms",
    "task_status",
    "transactions",
    "user_follows",
    "post_comments",
    "post_likes",
    "post_save",
]


def resource_name(stage):
    """Matches `names` in alchemy.run.ts."""
    if stage == "production":
        return WORKER
    return (
        WORKER
        + "-"
        + "".join(c if c.isalnum() or c == "-" else "-" for c in stage.lower())
    )


def convert(value):
    """Converts a Postgres value to its D1 representation."""
    if value is None or isinstance(value, str | int) and not isinstance(value, bool):
        return value
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value).lower()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return (
            value.astimezone(UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Unsupported value {type(value).__name__}")


class Cloudflare:
    def __init__(self, stage):
        self.account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
        self.session = requests.Session()
        self.session.headers["Authorization"] = (
            f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"
        )
        self.name = resource_name(stage)
        databases = self.call("GET", f"/d1/database?name={self.name}")
        matches = [d for d in databases if d["name"] == self.name]
        if len(matches) != 1:
            sys.exit(f"D1 database {self.name} not found; deploy the stage first.")
        self.database = matches[0]["uuid"]

    def call(self, method, path, **kwargs):
        for attempt in range(6):
            response = self.session.request(
                method, f"{API}/accounts/{self.account}{path}", timeout=300, **kwargs
            )
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 5:
                time.sleep(2**attempt)
                continue
            body = response.json()
            if not body.get("success", False):
                raise RuntimeError(
                    f"{method} {path.split('?')[0]} failed: {body.get('errors')}"
                )
            return body["result"]
        raise RuntimeError("unreachable")

    def query(self, sql, params=()):
        result = self.call(
            "POST",
            f"/d1/database/{self.database}/query",
            json={"sql": sql, "params": list(params)},
        )
        return result[-1]["results"]

    def objects(self):
        found, cursor = {}, None
        while True:
            params = {"per_page": 1000, **({"cursor": cursor} if cursor else {})}
            response = self.session.get(
                f"{API}/accounts/{self.account}/r2/buckets/{self.name}/objects",
                params=params,
                timeout=120,
            )
            body = response.json()
            if not body.get("success"):
                raise RuntimeError(f"R2 listing failed: {body.get('errors')}")
            for item in body["result"]:
                found[item["key"]] = {
                    "size": item["size"],
                    "etag": item["etag"].strip('"'),
                }
            info = body.get("result_info") or {}
            cursor = info.get("cursor")
            if not info.get("is_truncated") or not cursor:
                return found

    def put_object(self, key, data, headers):
        path = f"/r2/buckets/{self.name}/objects/{urllib.parse.quote(key, safe='/')}"
        self.call("PUT", path, data=data, headers=headers)


def neon_storage():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["NEON_S3_ENDPOINT"],
        aws_access_key_id=os.environ["NEON_S3_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["NEON_S3_SECRET_ACCESS_KEY"],
        region_name=os.environ.get("NEON_S3_REGION") or None,
        config=Config(
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def connect():
    url = os.environ["NEON_DATABASE_URL"]
    # The app used SQLAlchemy driver URLs, such as `postgresql+psycopg://`, which psycopg itself does not accept.
    scheme, rest = url.split("://", 1)
    connection = psycopg.connect(
        "postgresql://" + rest if scheme.startswith("postgres") else url
    )
    connection.read_only = True
    return connection


def columns(cloudflare, table):
    """The D1 columns, which every Neon table also has."""
    return [
        r["name"]
        for r in cloudflare.query(
            f"select name from pragma_table_info('{table}') order by cid"
        )
    ]


def rows(neon, table, names):
    cursor = neon.execute(f"select {', '.join(names)} from {table} order by id")
    for row in cursor:
        yield [convert(v) for v in row]


def sync_tables(neon, cloudflare):
    """Upserts every row with bound parameters, as many rows per statement as the parameter limit allows."""
    for table in TABLES:
        names = columns(cloudflare, table)
        updates = ", ".join(f"{n}=excluded.{n}" for n in names if n != "id")
        per_statement = max(1, PARAMETER_LIMIT // len(names))
        placeholder = "(" + ", ".join("?" for _ in names) + ")"

        def flush(
            batch, table=table, names=names, updates=updates, placeholder=placeholder
        ):
            values = ", ".join(placeholder for _ in batch)
            cloudflare.query(
                f"INSERT INTO {table} ({', '.join(names)}) VALUES {values} ON CONFLICT(id) DO UPDATE SET {updates}",
                [v for record in batch for v in record],
            )

        batch, count = [], 0
        for record in rows(neon, table, names):
            batch.append(record)
            count += 1
            if len(batch) == per_statement:
                flush(batch)
                batch = []
        if batch:
            flush(batch)
        print(f"  upserted {count} {table} rows", flush=True)


def source_objects(s3):
    found = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=SOURCE_BUCKET):
        for item in page.get("Contents", []):
            found[item["Key"]] = {"size": item["Size"], "etag": item["ETag"].strip('"')}
    return found


def copy_objects(cloudflare, workers=8):
    s3 = neon_storage()
    source = source_objects(s3)
    target = cloudflare.objects()
    pending = [k for k, v in source.items() if target.get(k) != v]
    print(
        f"Objects: {len(source)} in Neon, {len(target)} in R2, {len(pending)} to copy",
        flush=True,
    )

    def copy(key):
        response = s3.get_object(Bucket=SOURCE_BUCKET, Key=key)
        data = response["Body"].read()
        if (
            hashlib.md5(data).hexdigest() != source[key]["etag"]
            or len(data) != source[key]["size"]
        ):
            raise RuntimeError(f"{key} does not match its Neon ETag")
        # The same HTTP metadata that `upload_asset` in src/lib/storage.py sets.
        headers = {
            "Content-Type": response.get("ContentType") or "application/octet-stream"
        }
        for name, field in [
            ("Cache-Control", "CacheControl"),
            ("Content-Disposition", "ContentDisposition"),
        ]:
            if response.get(field):
                headers[name] = response[field]
        cloudflare.put_object(key, data, headers)

    with ThreadPoolExecutor(workers) as pool:
        for done, _ in enumerate(pool.map(copy, pending), 1):
            if done % 50 == 0:
                print(f"  copied {done}/{len(pending)}", flush=True)


def verify(neon, cloudflare):
    """Checks that every Neon row and object is in D1 and R2 unchanged. Rows only in D1, such as the seed rows of a
    stage other than production or writes after the cutover, are counted but allowed."""
    problems = []
    for table in TABLES:
        names = columns(cloudflare, table)
        key = names.index("id")
        expected = {r[key]: r for r in rows(neon, table, names)}
        actual = {
            r["id"]: [r[n] for n in names]
            for r in cloudflare.query(f"select {', '.join(names)} from {table}")
        }
        extra = len(actual.keys() - expected.keys())
        print(f"  {table}: Neon {len(expected)}, D1 {len(actual)}, only in D1 {extra}")
        problems += [
            f"{table} row {k} is missing or differs in D1"
            for k, v in expected.items()
            if actual.get(k) != v
        ]

    source = source_objects(neon_storage())
    target = cloudflare.objects()
    mismatched = [k for k, v in source.items() if target.get(k) != v]
    print(
        f"  objects: Neon {len(source)}, R2 {len(target)}, mismatched {len(mismatched)}"
    )
    problems += [f"Object {k} is missing or differs in R2" for k in mismatched[:20]]
    return problems


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--stage", required=True)
    parser.add_argument("command", choices=["sync", "verify"])
    args = parser.parse_args()
    cloudflare = Cloudflare(args.stage)
    print(f"Target: D1 and R2 {cloudflare.name}", flush=True)

    if args.command == "sync":
        with connect() as neon:
            sync_tables(neon, cloudflare)
        copy_objects(cloudflare)
    with connect() as neon:
        problems = verify(neon, cloudflare)
    if problems:
        print("Verification failed:", *problems[:50], sep="\n  ")
        sys.exit(1)
    print("Verified: every table and object matches.")


if __name__ == "__main__":
    main()
