"""Tiny synthetic pictures for the profile photo tests (made here, no files, no personal data)."""
import struct
import zlib


def png(extra=b""):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    pixels = zlib.compress(b"\x00\x10\xb9\x81")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + extra + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))


def png_chunk(name, data):
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


def jpeg(app1=b""):
    """A structurally valid JPEG: SOI, APP0, optional APP1 (EXIF-like), a comment, SOS with data, EOI."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    exif = (b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1) if app1 else b""
    comment = b"\xff\xfe" + struct.pack(">H", 9) + b"comment"
    sos = b"\xff\xda" + struct.pack(">H", 8) + b"\x01\x01\x00\x00\x3f\x00"
    return b"\xff\xd8" + app0 + exif + comment + sos + b"\x12\x34\x56" + b"\xff\xd9"


def webp(extra=b""):
    def chunk(name, data):
        return name + struct.pack("<I", len(data)) + data + (b"\x00" if len(data) & 1 else b"")
    flags = 0x08 if extra else 0
    vp8x = chunk(b"VP8X", bytes([flags, 0, 0, 0]) + b"\x00\x00\x00\x00\x00\x00")
    body = b"WEBP" + vp8x + chunk(b"VP8L", b"\x2f\x00\x00\x00\x00") + (chunk(b"EXIF", extra) if extra else b"")
    return b"RIFF" + struct.pack("<I", len(body)) + body
