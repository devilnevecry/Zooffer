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


def test_no_imagemath_execution_surface() -> None:
    """Known CVE mitigation: application does not import or call PIL.ImageMath.

    Pillow 13.0.0 currently has no fixed release for its integer division
    crash advisory. The review exception expires; keep this regression guard.
    """
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for directory in (root / "backend" / "zooffer", root / "bot" / "zooffer_bot"):
        for source in directory.rglob("*.py"):
            tree = ast.parse(source.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    assert all("ImageMath" not in alias.name for alias in node.names), source
                    if isinstance(node, ast.ImportFrom):
                        assert "ImageMath" not in (node.module or ""), source
                if isinstance(node, ast.Attribute):
                    assert node.attr != "ImageMath", source


def test_pixel_cap_applies_before_verify(monkeypatch) -> None:
    from zooffer.config import settings

    monkeypatch.setattr(settings, "max_image_pixels", 1_000)
    content = MediaDecoderTests.image_bytes("PNG")
    from PIL import PngImagePlugin

    with patch.object(PngImagePlugin.PngImageFile, "verify") as verify:
        with unittest.TestCase().assertRaises(ValidationAppError) as caught:
            _validate_and_normalise(content)
        assert caught.exception.code == "image_too_large"
        verify.assert_not_called()
