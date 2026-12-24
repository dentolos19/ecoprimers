"""Removes metadata from uploaded photos. A phone writes where and when it took a photo into the file.

It only copies or skips whole blocks of the file, so nothing is decoded and Pillow is not involved. See the image upload
rules in the development guide.
"""

import re
import struct

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_METADATA = {b"eXIf", b"iTXt", b"tEXt", b"tIME", b"zTXt"}
# Application segments that change how a photo looks: JFIF, color profiles, and Adobe's color transform.
JPEG_KEPT = {0xE0: b"", 0xE2: b"ICC_PROFILE\0", 0xEE: b"Adobe"}
JPEG_COMMENT = 0xFE
JPEG_END = 0xD9
JPEG_SCAN = 0xDA
# Inside a scan, `FF` is followed by a zero or a restart marker. Anything else starts the next segment.
NEXT_SEGMENT = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


def _orientation(exif: bytes) -> int:
    """Returns the rotation an Exif segment asks for, or 1 for none."""
    tiff = exif[6:]
    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    if order is None:
        return 1
    try:
        (start,) = struct.unpack_from(f"{order}I", tiff, 4)
        (count,) = struct.unpack_from(f"{order}H", tiff, start)
        for index in range(count):
            tag, _, _, value = struct.unpack_from(
                f"{order}HHIH", tiff, start + 2 + index * 12
            )
            if tag == 0x0112:
                return value if 1 <= value <= 8 else 1
    except struct.error:
        pass
    return 1


def _orientation_segment(orientation: int) -> bytes:
    """Builds an Exif segment that holds only a rotation, so a phone's photo stays upright."""
    tiff = b"MM\0*" + struct.pack(">IHHHIHHI", 8, 1, 0x0112, 3, 1, orientation, 0, 0)
    exif = b"Exif\0\0" + tiff
    return b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif


def _strip_jpeg(data: bytes) -> bytes:
    kept: list[bytes] = []
    orientation = 1
    position = 2
    while (position := data.find(b"\xff", position)) != -1:
        marker = data[position + 1] if position + 1 < len(data) else JPEG_END
        if marker == JPEG_END:
            # Whatever follows the image, such as a phone's second frame with its own metadata, is left out.
            break
        if marker in {0x00, 0x01, 0xFF} or 0xD0 <= marker <= 0xD8:
            position += 1 if marker == 0xFF else 2
            continue
        length = int.from_bytes(data[position + 2 : position + 4])
        end = position + 2 + max(length, 2)
        content = data[position + 4 : end]
        if marker == 0xE1 and content.startswith(b"Exif\0\0"):
            orientation = _orientation(content)
        application = 0xE0 <= marker <= 0xEF
        prefix = JPEG_KEPT.get(marker)
        if marker == JPEG_SCAN:
            following = NEXT_SEGMENT.search(data, end)
            end = following.start() if following else len(data)
        if marker != JPEG_COMMENT and (
            not application or (prefix is not None and content.startswith(prefix))
        ):
            kept.append(data[position:end])
        position = end

    rotation = _orientation_segment(orientation) if orientation != 1 else b""
    return b"\xff\xd8" + rotation + b"".join(kept) + b"\xff\xd9"


def _strip_png(data: bytes) -> bytes:
    kept = [PNG_SIGNATURE]
    position = len(PNG_SIGNATURE)
    while position + 8 <= len(data):
        kind = data[position + 4 : position + 8]
        end = position + 12 + int.from_bytes(data[position : position + 4])
        if kind not in PNG_METADATA:
            kept.append(data[position:end])
        position = end
        if kind == b"IEND":
            break
    return b"".join(kept)


def strip(data: bytes) -> bytes:
    """Returns a PNG or JPEG without its metadata. Other files are returned as they are."""
    if data.startswith(PNG_SIGNATURE):
        return _strip_png(data)
    if data.startswith(b"\xff\xd8"):
        return _strip_jpeg(data)
    return data
