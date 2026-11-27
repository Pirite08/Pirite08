import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from update_ps_tier import parse_badge, update_cards


SVG = "{http://www.w3.org/2000/svg}"


def pastel_badge(tier="Silver1", handle="Pirite"):
    return f"""<svg xmlns="http://www.w3.org/2000/svg">
  <text class="tier-text">{tier}</text>
  <text class="boj-handle">{handle}</text>
  <text class="subtitle">rate</text><text class="rate value">669</text>
  <text class="subtitle">solved</text><text class="solved value">114</text>
  <text class="subtitle">class</text><text class="class value">2+</text>
  <text class="percentage">13%</text><text class="progress">669 / 800</text>
</svg>""".encode()


class ParseBadgeTests(unittest.TestCase):
    def test_converts_source_tier_to_display_label(self):
        for raw, label in (
            ("Silver1", "Silver I"),
            ("Bronze5", "Bronze V"),
            ("Gold4", "Gold IV"),
            ("Platinum3", "Platinum III"),
            ("Diamond2", "Diamond II"),
            ("Ruby1", "Ruby I"),
            ("Master", "Master"),
            ("Unrated", "Unrated"),
        ):
            with self.subTest(tier=raw):
                self.assertEqual(parse_badge(pastel_badge(raw), "image/svg+xml", "max-age=3599"), label)

    def test_rejects_missing_or_stale_cache_metadata(self):
        for cache_control in ("", "no-store", "max-age=0", "no-store, max-age=3600"):
            with self.subTest(cache_control=cache_control):
                with self.assertRaises(ValueError):
                    parse_badge(pastel_badge(), "image/svg+xml", cache_control)

    def test_rejects_wrong_account_and_unknown_tier(self):
        for body in (pastel_badge(handle="pirite"), pastel_badge("Unknown"), pastel_badge("Silver0")):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    parse_badge(body, "image/svg+xml", "max-age=3600")

    def test_rejects_non_svg_responses(self):
        for body, content_type in (
            (pastel_badge(), "text/html"),
            (b"<svg>", "image/svg+xml"),
            (b"<html/>", "image/svg+xml"),
        ):
            with self.subTest(content_type=content_type, body=body):
                with self.assertRaises(ValueError):
                    parse_badge(body, content_type, "max-age=3600")


class UpdateCardsTests(unittest.TestCase):
    def test_renders_changed_tier_in_both_variants(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            update_cards(assets, "Silver I")
            self.assertTrue(update_cards(assets, "Gold II"))

            for filename, motion in (("ps-tier-card.svg", False), ("ps-tier-card-motion.svg", True)):
                with self.subTest(filename=filename):
                    root = ElementTree.parse(assets / filename).getroot()
                    self.assertEqual(root.attrib["viewBox"], "0 0 228 72")
                    self.assertEqual(root.findtext(f"{SVG}title"), "Pirite · solved.ac PS 티어 Gold II")
                    self.assertEqual(root.findtext(f"{SVG}text[@class='tier']"), "Gold II")
                    self.assertEqual(root.findtext(f"{SVG}text[@class='division']"), "II")
                    style = root.findtext(f"{SVG}style")
                    self.assertIn("prefers-color-scheme: dark", style)
                    self.assertEqual("@keyframes ps-sweep" in style, motion)

    def test_does_not_replace_assets_with_unchanged_tier(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            self.assertTrue(update_cards(assets, "Silver I"))
            originals = {path: path.stat().st_mtime_ns for path in assets.iterdir()}

            self.assertFalse(update_cards(assets, "Silver I"))

            self.assertEqual({path: path.stat().st_mtime_ns for path in assets.iterdir()}, originals)
