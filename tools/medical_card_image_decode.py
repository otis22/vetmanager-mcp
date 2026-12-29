"""Validate one bounded PNG or JPEG received over a private process pipe."""

from binascii import crc32
import struct
import sys
import zlib


MAX_IMAGE_BYTES = 2 * 1024 * 1024
UNSUPPORTED_IMAGE = 2
_MAX_SIDE = 2048
_PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
_PNG_UNSUPPORTED_CHUNKS = {b"acTL", b"fcTL", b"fdAT", b"iCCP", b"iTXt", b"zTXt"}
_MAX_PNG_CHUNKS = 1024
_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
_ADAM7_PASSES = (
    (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
    (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2),
)


class UnsupportedPreview(ValueError):
    """Image geometry or representation outside the preview contract."""


class InvalidPreviewImage(ValueError):
    """Malformed data in an external preview file."""


def _validate_size(width: int, height: int) -> None:
    if not (0 < width <= _MAX_SIDE and 0 < height <= _MAX_SIDE):
        raise UnsupportedPreview()


def _png_scanline_size(data: bytes) -> int:
    width, height, depth, color, compression, filter_method, interlace = struct.unpack_from(
        ">IIBBBBB", data, len(_PNG_HEADER),
    )
    _validate_size(width, height)
    if (depth not in {1, 2, 4, 8, 16} or color not in _PNG_CHANNELS
            or compression != 0 or filter_method != 0 or interlace not in {0, 1}):
        raise InvalidPreviewImage()
    bits_per_pixel = depth * _PNG_CHANNELS[color]
    passes = _ADAM7_PASSES if interlace else ((0, 0, 1, 1),)
    size = 0
    for x, y, x_step, y_step in passes:
        if x < width and y < height:
            columns = (width - x + x_step - 1) // x_step
            rows = (height - y + y_step - 1) // y_step
            size += rows * (1 + (columns * bits_per_pixel + 7) // 8)
    return size


def _validate_png(data: bytes) -> None:
    if not data.startswith(_PNG_HEADER):
        raise InvalidPreviewImage()
    scanline_size = _png_scanline_size(data)
    cursor = 8
    view = memoryview(data)
    compressed = bytearray()
    for _ in range(_MAX_PNG_CHUNKS):
        length, chunk = struct.unpack_from(">I4s", view, cursor)
        end = cursor + length + 12
        if end > len(data):
            raise InvalidPreviewImage()
        if chunk in _PNG_UNSUPPORTED_CHUNKS:
            raise UnsupportedPreview()
        expected_crc, = struct.unpack_from(">I", view, end - 4)
        if crc32(view[cursor + 4:end - 4]) != expected_crc:
            raise InvalidPreviewImage()
        if chunk == b"IDAT":
            compressed.extend(view[cursor + 8:end - 4])
        if chunk == b"IEND":
            if length != 0 or end != len(data):
                raise InvalidPreviewImage()
            decoder = zlib.decompressobj()
            decoded_size = len(decoder.decompress(compressed, scanline_size + 1))
            if decoded_size != scanline_size or not decoder.eof or decoder.unused_data:
                raise InvalidPreviewImage()
            pyspng.load(data)
            return
        cursor = end
    raise InvalidPreviewImage()


def _validate_jpeg_markers(data: bytes) -> None:
    if not data.startswith(b"\xff\xd8"):
        raise InvalidPreviewImage()
    cursor = 2
    in_scan = False
    frames = 0
    scanned = False
    while cursor < len(data):
        offset = data.find(b"\xff", cursor) if in_scan else cursor
        if offset < 0 or data[offset] != 0xFF:
            break
        cursor = offset + 1
        while cursor < len(data) and data[cursor] == 0xFF:
            cursor += 1
        if cursor == len(data):
            break
        marker = data[cursor]
        cursor += 1
        if marker == 0x01 or (in_scan and (marker == 0 or 0xD0 <= marker <= 0xD7)):
            continue
        if marker == 0xD9 and cursor == len(data) and frames == 1 and scanned:
            return
        if marker == 0 or 0xD0 <= marker <= 0xD9:
            break
        length, = struct.unpack_from(">H", data, cursor)
        if length < 2 or cursor + length > len(data):
            break
        if 0xC0 <= marker <= 0xCF and marker not in {0xC4, 0xC8, 0xCC}:
            frames += 1
        in_scan = marker == 0xDA
        scanned = scanned or in_scan
        cursor += length
    raise InvalidPreviewImage()


def _validate_jpeg(data: bytes) -> None:
    _validate_jpeg_markers(data)
    height, width, colorspace, _ = simplejpeg.decode_jpeg_header(data, strict=True)
    _validate_size(width, height)
    target_colorspace = "CMYK" if colorspace in {"CMYK", "YCCK"} else "RGB"
    simplejpeg.decode_jpeg(data, colorspace=target_colorspace, strict=True)


def main(mime: str) -> int:
    """Return only a status code and keep the original file in the parent."""
    data = sys.stdin.buffer.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        return UNSUPPORTED_IMAGE
    try:
        if mime == "image/png":
            _validate_png(data)
        elif mime == "image/jpeg":
            _validate_jpeg(data)
        else:
            return UNSUPPORTED_IMAGE
    except UnsupportedPreview:
        return UNSUPPORTED_IMAGE
    except (OSError, ValueError, RuntimeError, struct.error, zlib.error):
        return 1
    return 0


if __name__ == "__main__":
    import pyspng
    import simplejpeg

    raise SystemExit(main(sys.argv[1]))
