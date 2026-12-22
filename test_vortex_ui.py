"""Vortex Glass theme: palette, contrast, fallback and resource rules."""
import unittest
from pathlib import Path

import vortex_ui as ui

ROOT = Path(__file__).parent


class ThemeTests(unittest.TestCase):
    def test_palette_is_exact(self):
        self.assertEqual(ui.BACKGROUND, "#080E19")
        self.assertEqual(ui.SURFACE, "#172638")
        self.assertEqual(ui.ELEVATED, "#203448")
        self.assertEqual(ui.BORDER, "#38556B")
        self.assertEqual(ui.HIGHLIGHT, "#668499")
        self.assertEqual(ui.ACCENT, "#69EBC6")
        self.assertEqual(ui.TEXT, "#F1F6FF")
        self.assertEqual(ui.TEXT_SECONDARY, "#A4B7CB")
        self.assertEqual(set(ui.THEME.values()),
                         {ui.BACKGROUND, ui.SURFACE, ui.ELEVATED, ui.BORDER,
                          ui.HIGHLIGHT, ui.ACCENT, ui.TEXT, ui.TEXT_SECONDARY})

    def test_text_contrast_is_readable(self):
        # WCAG AA for normal text is 4.5:1; primary text should clear AAA.
        self.assertGreater(ui.contrast_ratio(ui.TEXT, ui.SURFACE), 7.0)
        self.assertGreater(ui.contrast_ratio(ui.TEXT, ui.BACKGROUND), 7.0)
        self.assertGreater(ui.contrast_ratio(ui.TEXT_SECONDARY, ui.SURFACE), 4.5)
        self.assertGreater(ui.contrast_ratio(ui.ACCENT, ui.BACKGROUND), 4.5)
        self.assertAlmostEqual(ui.contrast_ratio(ui.TEXT, ui.TEXT), 1.0)

    def test_blend_endpoints_and_midpoint(self):
        self.assertEqual(ui.blend_hex("#000000", "#FFFFFF", 0), "#000000")
        self.assertEqual(ui.blend_hex("#000000", "#FFFFFF", 1), "#FFFFFF")
        self.assertEqual(ui.blend_hex("#000000", "#FFFFFF", 0.5), "#808080")
        self.assertEqual(ui.blend_hex("#000000", "#FFFFFF", 5), "#FFFFFF")

    def test_rounded_rectangle_points_stay_in_bounds(self):
        points = ui.rounded_rectangle_points(1, 1, 101, 35, 10)
        self.assertEqual(len(points), 24)
        xs, ys = points[::2], points[1::2]
        self.assertTrue(all(1 <= x <= 101 for x in xs))
        self.assertTrue(all(1 <= y <= 35 for y in ys))
        # Radius larger than the shape is clamped, never negative geometry.
        ui.rounded_rectangle_points(0, 0, 10, 10, 999)

    def test_button_styles(self):
        normal = ui.button_style()
        self.assertEqual(normal["fill"], ui.SURFACE)
        self.assertEqual(normal["border"], ui.BORDER)
        selected = ui.button_style(selected=True)
        self.assertEqual(selected["border"], ui.ACCENT)  # illuminated border
        self.assertEqual(selected["border_width"], 2)
        self.assertEqual(selected["fill"], ui.ELEVATED)
        focused = ui.button_style(focused=True)
        self.assertEqual(focused["border"], ui.ACCENT)  # visible keyboard focus
        disabled = ui.button_style(state="disabled", selected=True)
        self.assertEqual(disabled["text"], ui.TEXT_SECONDARY)
        self.assertNotEqual(disabled["border"], ui.ACCENT)


class FallbackTests(unittest.TestCase):
    def test_glass_button_falls_back_when_drawing_fails(self):
        calls = []

        def broken_factory(parent, text, command, font):
            raise RuntimeError("canvas unavailable")

        def fallback(parent, text, command, font):
            calls.append((parent, text, font))
            return "solid-button"

        result = ui.glass_button("parent", "GAMING", lambda: None,
                                 button_factory=broken_factory,
                                 fallback_factory=fallback)
        self.assertEqual(result, "solid-button")
        self.assertEqual(calls, [("parent", "GAMING", ui.FONT)])

    def test_glass_button_uses_factory_when_it_works(self):
        result = ui.glass_button(
            "parent", "GAMING", lambda: None,
            button_factory=lambda parent, text, command, font: (text, font),
            fallback_factory=lambda *args: self.fail("fallback must not run"))
        self.assertEqual(result, ("GAMING", ui.FONT))


class ResourceRuleTests(unittest.TestCase):
    def test_no_timers_animation_or_image_assets(self):
        source = (ROOT / "vortex_ui.py").read_text()
        for forbidden in (".after(", "PhotoImage", "time.sleep", "picom",
                          "backdrop"):
            self.assertNotIn(forbidden, source)

    def test_build_installs_ui_module(self):
        build = (ROOT / "build.sh").read_text()
        self.assertIn('install -Dm644 "$src/vortex_ui.py" '
                      '"$base/usr/local/lib/vortex/vortex_ui.py"', build)

    def test_game_guide_is_offline_glass(self):
        guide = (ROOT / "rootfs/usr/share/vortex/games.html").read_text()
        self.assertIn("#080E19", guide)
        self.assertIn("#172638", guide)
        for forbidden in ("http://", "https://", "backdrop-filter",
                         "@keyframes", "animation"):
            self.assertNotIn(forbidden, guide)

    def test_icewm_background_matches_and_transparency_stays_off(self):
        prefs = (ROOT / "rootfs/etc/X11/icewm/preferences").read_text()
        self.assertIn('DesktopBackgroundColor="#080E19"', prefs)
        self.assertIn("SupportSemitransparency=0", prefs)
        startup = (ROOT / "rootfs/etc/X11/icewm/startup").read_text()
        self.assertIn("xsetroot -solid '#080E19'", startup)


if __name__ == "__main__":
    unittest.main()
