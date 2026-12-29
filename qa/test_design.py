"""Portable checks for the design contract, independent of the JS toolchain."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "apps/web/public"


def luminance(value: str) -> float:
    rgb = [channel / 255 for channel in bytes.fromhex(value)]
    return sum(
        weight * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
        for weight, x in zip((0.2126, 0.7152, 0.0722), rgb, strict=True)
    )


class Design(unittest.TestCase):
    def test_contrast(self) -> None:
        css = (PUBLIC / "tokens.css").read_text()
        themes = re.findall(r":root[^{]*\{([^}]+)", css)
        self.assertEqual(len(themes), 2)
        for theme in themes:
            bounds = {
                "ink": ["canvas", "surface", "tint"],
                "muted": ["canvas", "surface", "tint", "critical"],
                "primary": ["surface", "canvas", "tint", "on-primary"],
                "hover": ["on-primary"],
                "danger": ["surface", "critical"],
                "success": ["good"],
                "control": ["surface", "canvas"],
            }
            colors = dict(re.findall(r"--([a-z-]+):\s*#([a-f0-9]{6})", theme))
            for fg, backgrounds in bounds.items():
                for bg in backgrounds:
                    a, b = sorted(luminance(colors[k]) for k in (fg, bg))
                    ratio = (b + 0.05) / (a + 0.05)
                    with self.subTest(color=colors[fg], bg=colors[bg]):
                        self.assertGreaterEqual(ratio, 3 if fg == "control" else 4.5)

    def test_boards(self) -> None:
        for name in ("A", "B", "C", "kit-light", "kit-dark"):
            img = (ROOT / "docs/design" / f"{name}.png").read_bytes()
            self.assertEqual(img[1:4], b"PNG")
            self.assertGreaterEqual(int.from_bytes(img[16:20]), 1200)

    def test_fonts(self) -> None:
        for name in ["latin", "cyrillic"]:
            self.assertEqual((PUBLIC / f"fonts/{name}.woff2").read_bytes()[:4], b"wOF2")
        self.assertIn("SIL OPEN FONT LICENSE", (PUBLIC / "fonts/LICENSE").read_text().upper())
