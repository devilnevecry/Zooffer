from __future__ import annotations

import io
import unittest
from unittest.mock import patch

from PIL import Image, TiffImagePlugin

from zooffer.core.errors import ValidationAppError
from zooffer.services.media import _process_bytes, _validate_and_normalise


class MediaDecoderTests(unittest.TestCase):
    @staticmethod
    def image_bytes(fmt: str, *, mode: str = "RGB") -> bytes:
        buffer = io.BytesIO()
        Image.new(mode, (320, 240)).save(buffer, format=fmt)
        return buffer.getvalue()

    def test_supported_formats_still_produce_webp(self) -> None:
        for fmt in ("JPEG", "PNG", "WEBP"):
            with self.subTest(format=fmt):
                full, full_bytes, thumb_bytes = _process_bytes(self.image_bytes(fmt))
                self.assertEqual(full.size, (320, 240))
                for content in (full_bytes, thumb_bytes):
                    with Image.open(io.BytesIO(content)) as output:
                        self.assertEqual(output.format, "WEBP")
                        self.assertEqual(output.size, (320, 240))
                        self.assertEqual(output.mode, "RGB")
                        self.assertFalse(output.getexif())

    def test_tiff_rejected_before_decoder(self) -> None:
        content = self.image_bytes("TIFF", mode="I")
        with (
            patch.object(TiffImagePlugin.TiffImageFile, "_open") as open_tiff,
            self.assertRaises(ValidationAppError) as caught,
        ):
            _validate_and_normalise(content)
        self.assertEqual(caught.exception.code, "invalid_image")
        open_tiff.assert_not_called()

    def test_other_unsupported_formats_rejected(self) -> None:
        for fmt in ("BMP", "GIF"):
            with self.subTest(format=fmt), self.assertRaises(ValidationAppError) as caught:
                _validate_and_normalise(self.image_bytes(fmt))
            self.assertEqual(caught.exception.code, "invalid_image")
