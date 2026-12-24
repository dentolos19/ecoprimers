import hashlib
import importlib.util
import io
import re
import shutil
import struct
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from helpers.app import AppTestCase, image_bytes
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from werkzeug.datastructures import FileStorage

from lib import storage
from scripts.patch_pillow import PATCH_FILES, patch_pillow

ROOT = Path(__file__).resolve().parents[1]


class ImageValidationTests(unittest.TestCase):
    def test_the_content_decides_the_type(self):
        for image_format in ("PNG", "JPEG", "GIF"):
            with self.subTest(image_format=image_format):
                upload = FileStorage(
                    stream=io.BytesIO(image_bytes(image_format)),
                    filename="page.html",
                    content_type="text/html",
                )
                _, content_type = storage.read_image(upload)
                self.assertEqual(content_type, f"image/{image_format.lower()}")

    def read(self, data: bytes) -> bytes:
        return storage.read_image(FileStorage(stream=io.BytesIO(data)))[0]

    def test_a_photo_loses_its_location_but_stays_upright(self):
        exif = Image.Exif()
        exif[0x0112] = 6
        exif[0x010F] = "SECRET CAMERA"
        exif.get_ifd(0x8825)[2] = (1.0, 17.0, 30.0)
        original = Image.effect_noise((40, 30), 80).convert("RGB")
        data = io.BytesIO()
        original.save(
            data, "JPEG", exif=exif, comment=b"SECRET COMMENT", icc_profile=b"profile"
        )
        # Phones add a second picture with its own metadata after the end of the first.
        stripped = self.read(data.getvalue() + b"\xff\xd8SECRET FRAME\xff\xd9")
        self.assertNotIn(b"SECRET", stripped)
        with Image.open(io.BytesIO(stripped)) as image:
            self.assertEqual(dict(image.getexif()), {0x0112: 6})
            self.assertEqual(image.info["icc_profile"], b"profile")
            with Image.open(data) as before:
                self.assertEqual(image.tobytes(), before.tobytes())

    def test_a_progressive_photo_keeps_every_scan(self):
        data = io.BytesIO()
        Image.effect_noise((64, 64), 80).save(data, "JPEG", progressive=True)
        with (
            Image.open(io.BytesIO(self.read(data.getvalue()))) as image,
            Image.open(data) as before,
        ):
            self.assertEqual(image.tobytes(), before.tobytes())

    def test_a_png_loses_its_text(self):
        text = PngInfo()
        text.add_text("Author", "SECRET")
        text.add_itxt("Place", "SECRET")
        exif = Image.Exif()
        exif[0x010F] = "SECRET"
        original = Image.new("RGBA", (4, 4), (10, 200, 30, 90))
        data = io.BytesIO()
        original.save(data, "PNG", pnginfo=text, exif=exif)
        stripped = self.read(data.getvalue())
        self.assertNotIn(b"SECRET", stripped)
        with Image.open(io.BytesIO(stripped)) as image:
            self.assertEqual(image.tobytes(), original.tobytes())

    def test_rejects_anything_else(self):
        eps = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 1 1\n%%EndComments\nshowpage\n%%EOF\n"
        self.assertEqual(Image.open(io.BytesIO(eps)).format, "EPS")
        for data in (eps, b"", b"<svg/>", b"<script>alert(1)</script>"):
            upload = FileStorage(
                stream=io.BytesIO(data), filename="x.png", content_type="image/png"
            )
            with self.assertRaises(storage.InvalidImage):
                storage.read_image(upload)
        large = image_bytes() + b"0" * storage.MAX_IMAGE_BYTES
        with self.assertRaises(storage.InvalidImage):
            storage.read_image(FileStorage(stream=io.BytesIO(large)))

    def test_worker_backports_and_guards(self):
        vendor = ROOT / "src" / "python_modules" / "PIL"
        if not (vendor / "GifImagePlugin.py").is_file():
            self.skipTest("Run just build to vendor the Python Worker packages")
        version = re.search(
            r'__version__ = "(\d+)\.(\d+)\.(\d+)"', (vendor / "_version.py").read_text()
        )
        assert version is not None
        if tuple(map(int, version.groups())) >= (13, 0, 0):
            self.skipTest("The Worker already has upstream's patched Pillow")

        temporary_dir = ROOT / ".tmp"
        temporary_dir.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_dir) as directory:
            package = Path(directory)
            shutil.copyfile(vendor / "_version.py", package / "_version.py")
            for name, (original_hash, patched_hash, changes) in PATCH_FILES.items():
                source = (vendor / name).read_bytes()
                if hashlib.sha256(source).hexdigest() == patched_hash:
                    text = source.decode()
                    for before, after in reversed(changes):
                        self.assertEqual(text.count(after), 1)
                        text = text.replace(after, before, 1)
                    source = text.encode()
                self.assertEqual(hashlib.sha256(source).hexdigest(), original_hash)
                (package / name).write_bytes(source)

            patch_pillow(package)
            snapshot = {name: (package / name).read_bytes() for name in PATCH_FILES}
            for name, (_, patched_hash, _) in PATCH_FILES.items():
                self.assertEqual(
                    hashlib.sha256(snapshot[name]).hexdigest(), patched_hash
                )
            patch_pillow(package)
            self.assertEqual(
                snapshot, {name: (package / name).read_bytes() for name in PATCH_FILES}
            )

            Image.init()
            with ExitStack() as stack:
                for name in ("OPEN", "SAVE", "SAVE_ALL", "EXTENSION", "MIME"):
                    stack.enter_context(patch.dict(getattr(Image, name)))
                modules = {}
                for name in PATCH_FILES:
                    spec = importlib.util.spec_from_file_location(
                        "PIL._backport_" + name[:-3], package / name
                    )
                    assert spec is not None and spec.loader is not None
                    module = importlib.util.module_from_spec(spec)
                    stack.enter_context(patch.dict(sys.modules, {spec.name: module}))
                    spec.loader.exec_module(module)
                    modules[name] = module

                data = io.BytesIO()
                Image.new("RGB", (1, 1)).save(data, format="GIF")
                image_data = data.getvalue()
                flags = image_data[10]
                offset = 13 + (3 * (2 << (flags & 7)) if flags & 128 else 0)
                image_data = (
                    image_data[:offset]
                    + b"\x21\xfe\x01A\x00" * 1000
                    + image_data[offset:]
                )
                with Image.open(io.BytesIO(image_data), formats=["GIF"]) as image:
                    self.assertEqual(image.info["comment"], b"\n".join([b"A"] * 1000))

                png = modules["PngImagePlugin.py"]
                data = io.BytesIO()
                data.write(png._MAGIC)
                png.putchunk(
                    data,
                    b"IHDR",
                    png.o32(2**31 - 1),
                    png.o32(1),
                    b"\x08\x06\x00\x00\x00",
                )
                png.putchunk(data, b"acTL", png.o32(2), png.o32(0))
                png.putchunk(
                    data,
                    b"fcTL",
                    png.o32(0),
                    png.o32(1),
                    png.o32(1),
                    png.o32(0),
                    png.o32(0),
                    png.o16(1),
                    png.o16(10),
                    bytes([png.Disposal.OP_BACKGROUND, png.Blend.OP_SOURCE]),
                )
                png.putchunk(data, b"IDAT")
                png.putchunk(data, b"IEND")
                with (
                    patch.object(
                        Image.core,
                        "fill",
                        side_effect=AssertionError("Unsafe APNG allocation"),
                    ),
                    self.assertRaises(Image.DecompressionBombError),
                ):
                    Image.open(data, formats=["PNG"])

                with self.assertRaises(SyntaxError):
                    modules["Image.py"].Exif().load(
                        b"Exif\x00\x00" * 3 + Image.Exif().tobytes()
                    )

                ifd = modules["TiffImagePlugin.py"].ImageFileDirectory_v2()
                entries = (
                    struct.pack("<H", 2)
                    + struct.pack("<HHLL", 0, 1, 30, 0)
                    + struct.pack("<HHLL", 1, 1, 30, 0)
                    + struct.pack("<L", 0)
                )
                with self.assertWarnsRegex(UserWarning, "Tag data larger than file"):
                    ifd.load(io.BytesIO(entries))
                self.assertEqual(len(ifd[0]), 30)
                self.assertNotIn(1, ifd)

            plugin = package / "GifImagePlugin.py"
            plugin.write_bytes(
                snapshot["GifImagePlugin.py"] + b"\n# unexpected change\n"
            )
            with self.assertRaisesRegex(RuntimeError, "Unknown Pillow parser source"):
                patch_pillow(package)
            self.assertEqual(
                plugin.read_bytes(),
                snapshot["GifImagePlugin.py"] + b"\n# unexpected change\n",
            )
            (package / "_version.py").write_text('__version__ = "12.3.0"\n')
            with self.assertRaisesRegex(
                RuntimeError, "Unsupported vendored Pillow version"
            ):
                patch_pillow(package)
            (package / "_version.py").write_text('__version__ = "13.0.0"\n')
            patch_pillow(package)


class AssetTests(AppTestCase):
    def test_only_images_display_and_nothing_runs(self):
        stored = {
            "image": ("image/png", "inline", "image/png"),
            "page": ("text/html", "attachment", "application/octet-stream"),
            "drawing": ("image/svg+xml", "attachment", "application/octet-stream"),
        }

        def get(asset_id):
            if asset_id not in stored:
                return None
            return SimpleNamespace(
                httpMetadata={"contentType": stored[asset_id][0]},
                arrayBuffer=lambda: b"data",
            )

        browser = self.browser(BUCKET=SimpleNamespace(get=get))
        for asset_id, (_, disposition, content_type) in stored.items():
            with self.subTest(asset_id=asset_id):
                response = browser.get(f"/assets/{asset_id}")
                self.assertEqual(response.data, b"data")
                self.assertEqual(response.headers["Content-Type"], content_type)
                self.assertEqual(response.headers["Content-Disposition"], disposition)
                self.assertIn("sandbox", response.headers["Content-Security-Policy"])
                self.assertIn("immutable", response.headers["Cache-Control"])
        missing = browser.get("/assets/missing")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()
