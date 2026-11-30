"""Profile photo checks (owner's choice, the profile page). Pure functions: no database, no files.

A photo is accepted only if its bytes really are a JPEG, PNG or WebP picture (the file name and
the browser's claimed type are ignored), it is at most MAX_PHOTO_BYTES, and it parses cleanly.
Hidden metadata is removed before it is stored, because phone photos often carry the place they
were taken (GPS), the camera and the time:

- JPEG: APP1-APP15 segments (EXIF, XMP, maker notes...) and comments are dropped.
- PNG: eXIf, tEXt, zTXt, iTXt and tIME chunks are dropped.
- WebP: EXIF and XMP chunks are dropped (and their VP8X flags cleared).

Nothing is decoded or redrawn here (no image library), so pixels are untouched. The browser's
cropper (frontend/src/profile.ts) already sends a fresh square picture without metadata.
"""
import struct
import zlib

from .models import MAX_PHOTO_BYTES


class PhotoRejected(ValueError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_DROP = {b"eXIf", b"tEXt", b"zTXt", b"iTXt", b"tIME"}
WEBP_DROP = {b"EXIF", b"XMP "}


def kind(content):
    """The picture type from its first bytes, or None."""
    if content[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if content[:8] == PNG_SIGNATURE:
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def _jpeg(content):
    out = bytearray(b"\xff\xd8")
    at = 2
    while True:
        if at + 2 > len(content) or content[at] != 0xFF:
            raise PhotoRejected("damaged")
        marker = content[at + 1]
        if marker == 0xFF:  # fill byte
            at += 1
            continue
        if marker == 0xD9:  # end of image without scan data
            raise PhotoRejected("damaged")
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:  # markers without a length
            out += content[at:at + 2]
            at += 2
            continue
        if at + 4 > len(content):
            raise PhotoRejected("damaged")
        length = struct.unpack(">H", content[at + 2:at + 4])[0]
        if length < 2 or at + 2 + length > len(content):
            raise PhotoRejected("damaged")
        segment = content[at:at + 2 + length]
        if marker == 0xDA:  # start of scan: the compressed picture follows; keep the rest as it is
            out += content[at:]
            if not content.rstrip(b"\x00").endswith(b"\xff\xd9"):
                raise PhotoRejected("damaged")
            return bytes(out)
        if not (0xE1 <= marker <= 0xEF or marker == 0xFE):  # drop APP1-APP15 and comments
            out += segment
        at += 2 + length


def _png(content):
    out = bytearray(PNG_SIGNATURE)
    at = len(PNG_SIGNATURE)
    seen_header = False
    while at + 12 <= len(content):
        length = struct.unpack(">I", content[at:at + 4])[0]
        name = content[at + 4:at + 8]
        end = at + 12 + length
        if end > len(content) or not name.isalpha():
            raise PhotoRejected("damaged")
        data = content[at + 8:at + 8 + length]
        if struct.unpack(">I", content[at + 8 + length:end])[0] != zlib.crc32(name + data):
            raise PhotoRejected("damaged")
        if not seen_header and name != b"IHDR":
            raise PhotoRejected("damaged")
        seen_header = True
        if name not in PNG_DROP:
            out += content[at:end]
        at = end
        if name == b"IEND":
            return bytes(out)
    raise PhotoRejected("damaged")


def _webp(content):
    size = struct.unpack("<I", content[4:8])[0]
    if size + 8 != len(content) or size < 4:
        raise PhotoRejected("damaged")
    chunks = []
    at = 12
    while at < len(content):
        if at + 8 > len(content):
            raise PhotoRejected("damaged")
        name = content[at:at + 4]
        length = struct.unpack("<I", content[at + 4:at + 8])[0]
        end = at + 8 + length + (length & 1)
        if end > len(content):
            raise PhotoRejected("damaged")
        if name not in WEBP_DROP:
            chunk = bytearray(content[at:end])
            if name == b"VP8X" and length >= 1:
                chunk[8] &= ~0x0C & 0xFF  # clear the EXIF (0x08) and XMP (0x04) flags
            chunks.append(bytes(chunk))
        at = end
    if not chunks:
        raise PhotoRejected("damaged")
    body = b"WEBP" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def clean(content):
    """Returns (content_type, cleaned bytes), or raises PhotoRejected("type"|"size"|"damaged")."""
    if not isinstance(content, (bytes, bytearray)) or not content:
        raise PhotoRejected("type")
    if len(content) > MAX_PHOTO_BYTES:
        raise PhotoRejected("size")
    content = bytes(content)
    found = kind(content)
    if found is None:
        raise PhotoRejected("type")
    cleaned = {"image/jpeg": _jpeg, "image/png": _png, "image/webp": _webp}[found](content)
    return found, cleaned
