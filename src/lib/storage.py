"""Uploaded images in the Worker's R2 bucket."""

import io
import uuid

from flask import Flask, Response, abort
from PIL import Image, UnidentifiedImageError
from werkzeug.datastructures import FileStorage

from lib import env, metadata

MAX_IMAGE_BYTES = 8 * 1024 * 1024
# Pillow's format names. `MPO` is a JPEG with a second frame, which many phones take.
IMAGE_TYPES = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "MPO": "image/jpeg",
    "GIF": "image/gif",
}
# Types stored before uploads were limited to images keep displaying; anything else is only downloaded.
DISPLAYED_TYPES = {*IMAGE_TYPES.values(), "image/jpg", "image/webp", "video/mp4"}
CACHE_CONTROL = "public, max-age=31536000, immutable"
INVALID_IMAGE = "Choose a PNG, JPEG, or GIF image under 8 MB."


class InvalidImage(ValueError):
    pass


def init(app: Flask) -> None:
    app.add_url_rule("/assets/<asset_id>", "asset", get_asset)


def read_image(file: FileStorage) -> tuple[bytes, str]:
    """Returns an upload's bytes without metadata, and the type of image they hold.

    The browser's name and type are not trusted.
    """
    data = file.stream.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidImage
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "GIF"]) as image:
            content_type = IMAGE_TYPES[image.format or ""]
            image.verify()
    except (
        OSError,
        ValueError,
        KeyError,
        SyntaxError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
    ) as error:
        raise InvalidImage from error
    return metadata.strip(data), content_type


def upload_image(file: FileStorage) -> str:
    """Stores an uploaded image and returns the path it is served from."""
    from pyodide.ffi import run_sync

    data, content_type = read_image(file)
    asset_id = str(uuid.uuid4())
    options = {
        "httpMetadata": {"cacheControl": CACHE_CONTROL, "contentType": content_type}
    }
    # The Workers SDK converts the bytes and options to JavaScript.
    run_sync(env.binding("BUCKET").put(asset_id, data, options))
    return f"/assets/{asset_id}"


def get_asset(asset_id: str):
    from pyodide.ffi import run_sync

    stored = run_sync(env.binding("BUCKET").get(asset_id))
    if stored is None:
        abort(404)

    content_type = (stored.httpMetadata or {}).get("contentType")
    displayed = content_type in DISPLAYED_TYPES
    body = run_sync(stored.arrayBuffer())
    return Response(
        body.to_bytes() if hasattr(body, "to_bytes") else bytes(body),
        content_type=content_type if displayed else "application/octet-stream",
        headers={
            "Cache-Control": CACHE_CONTROL,
            "Content-Disposition": "inline" if displayed else "attachment",
            # Uploads come from users, so nothing in one may run on this site.
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; sandbox",
        },
    )
