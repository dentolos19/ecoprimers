"""Uploaded assets in the Worker's R2 bucket."""

import uuid
from collections.abc import Collection

from flask import Flask, Response, abort
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from lib import env

image_extensions = {"png", "jpg", "jpeg", "gif"}
video_extensions = {"mp4"}
media_extensions = image_extensions.union(video_extensions)
cache_control = "public, max-age=31536000, immutable"


def init(app: Flask) -> None:
    app.add_url_rule("/assets/<asset_id>", "asset", get_asset)


def check_format(file: FileStorage, allowed_extensions: Collection[str]) -> bool:
    filename = file.filename or ""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


def upload_asset(file: FileStorage) -> str:
    from pyodide.ffi import run_sync

    name = secure_filename(file.filename or "") or "upload"
    asset_id = str(uuid.uuid4())
    file.stream.seek(0)
    data = file.stream.read()
    options = {
        "httpMetadata": {
            "cacheControl": cache_control,
            "contentDisposition": f'inline; filename="{name}"',
            "contentType": file.mimetype or "application/octet-stream",
        },
        "customMetadata": {"name": name},
    }
    # The Workers SDK converts the bytes and options to JavaScript.
    run_sync(env.binding("BUCKET").put(asset_id, data, options))
    return f"/assets/{asset_id}"


def get_asset(asset_id: str):
    from pyodide.ffi import run_sync

    stored = run_sync(env.binding("BUCKET").get(asset_id))
    if stored is None:
        abort(404)

    metadata = stored.httpMetadata or {}
    body = run_sync(stored.arrayBuffer())
    return Response(
        body.to_bytes() if hasattr(body, "to_bytes") else bytes(body),
        content_type=metadata.get("contentType") or "application/octet-stream",
        headers={
            "Cache-Control": metadata.get("cacheControl") or cache_control,
            "Content-Disposition": metadata.get("contentDisposition") or "inline",
        },
    )
