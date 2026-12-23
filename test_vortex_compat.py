import unittest
from pathlib import Path

import vortex_compat as compat
import vortex_gaming as gaming


def report(**statuses):
    components = [gaming.Component(key, key, status)
                  for key, status in statuses.items()]
    return gaming.GamingReport(components)


FULL = report(vulkan="installed", opengl="installed", dxvk="installed",
              vkd3d_proton="installed", proton="installed",
              ge_proton="installed", steam="installed", lutris="installed",
              heroic="installed", minigalaxy="installed")
NO_VULKAN = report(vulkan="unsupported", opengl="installed",
                   dxvk="installed", vkd3d_proton="missing",
                   proton="missing", ge_proton="missing",
                   steam="missing", lutris="missing", heroic="missing",
                   minigalaxy="installed")


class RendererTests(unittest.TestCase):
    def test_dx11_uses_dxvk_on_hardware_vulkan(self):
        decision = compat.choose_renderer("dx11", FULL)
        self.assertEqual(decision.renderer, "dxvk")
        self.assertEqual(decision.tier, "likely")
        self.assertIn("d3d11", decision.env["WINEDLLOVERRIDES"])

    def test_dx9_falls_back_to_wined3d_without_vulkan(self):
        decision = compat.choose_renderer("dx9", NO_VULKAN)
        self.assertEqual(decision.renderer, "wined3d")
        self.assertEqual(decision.tier, "possible")
        self.assertTrue(decision.warnings)

    def test_dx12_needs_vkd3d_proton(self):
        self.assertEqual(
            compat.choose_renderer("dx12", FULL).renderer, "vkd3d-proton")
        missing = compat.choose_renderer("dx12", NO_VULKAN)
        self.assertEqual(missing.renderer, "none")
        self.assertEqual(missing.tier, "unlikely")

    def test_dx12_with_vulkan_but_no_proton_guides_to_steam(self):
        decision = compat.choose_renderer(
            "dx12", report(vulkan="installed", vkd3d_proton="missing",
                           proton="missing", ge_proton="missing"))
        self.assertEqual(decision.tier, "possible")
        self.assertIn("Proton", decision.warnings[0])

    def test_native_apis(self):
        self.assertEqual(compat.choose_renderer("vulkan", FULL).tier,
                         "native")
        self.assertEqual(compat.choose_renderer("opengl", FULL).renderer,
                         "native-opengl")
        self.assertEqual(
            compat.choose_renderer("vulkan", NO_VULKAN).tier, "unlikely")

    def test_kernel_anticheat_is_blocked(self):
        decision = compat.choose_renderer("dx11", FULL,
                                          kernel_anticheat=True)
        self.assertEqual((decision.renderer, decision.tier),
                         ("none", "blocked"))

    def test_override_respected_but_warned(self):
        decision = compat.choose_renderer("dx11", NO_VULKAN,
                                          override="dxvk")
        self.assertEqual(decision.renderer, "dxvk")
        self.assertTrue(decision.warnings)

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            compat.choose_renderer("dx13", FULL)
        with self.assertRaises(ValueError):
            compat.choose_renderer("dx11", FULL, override="magic")
        with self.assertRaises(ValueError):
            compat.choose_runner("origin", FULL)


class EraAndRunnerTests(unittest.TestCase):
    def test_eras_2005_to_today(self):
        old = compat.era_profile(2007)
        self.assertEqual(old["bitness"], 32)
        self.assertIn("dx9", old["apis"])
        self.assertIn("dx11", compat.era_profile(2013)["apis"])
        self.assertIn("dx12", compat.era_profile(2024)["apis"])
        with self.assertRaises(ValueError):
            compat.era_profile("2013")

    def test_runners_by_source(self):
        self.assertEqual(compat.choose_runner("steam", FULL)["runner"],
                         "steam-ge-proton")
        self.assertEqual(compat.choose_runner("gog", FULL)["runner"],
                         "minigalaxy")
        self.assertEqual(compat.choose_runner("epic", FULL)["runner"],
                         "heroic")
        self.assertEqual(compat.choose_runner("exe", FULL)["runner"],
                         "wine-profile")
        self.assertEqual(compat.choose_runner("steam", NO_VULKAN)["runner"],
                         "wine")

    def test_runtimes_are_guidance_only(self):
        plan = compat.suggested_runtimes("dx9", 2008)
        self.assertIn("d3dx9", plan["verbs"])
        self.assertIn("Only install", plan["note"])


class PlanTests(unittest.TestCase):
    def test_launch_plan_combines_profile(self):
        plan = compat.launch_plan(
            {"api": "dx11", "renderer": "auto", "fps_cap": 60,
             "overlay": True, "gamescope": False,
             "virtual_desktop": None},
            report=FULL, source="steam")
        self.assertEqual(plan["decision"]["renderer"], "dxvk")
        self.assertEqual(plan["env"]["DXVK_FRAME_RATE"], "60")
        self.assertEqual(plan["env"]["MANGOHUD"], "1")
        self.assertIn("tier", compat.format_plan(plan))

    def test_launch_plan_uses_era_when_api_unknown(self):
        plan = compat.launch_plan({}, report=FULL, year=2007)
        self.assertEqual(plan["api"], "dx9")

    def test_performance_profiles(self):
        self.assertEqual(compat.performance_profile("ultra-lite")["fps_cap"],
                         30)
        with self.assertRaises(ValueError):
            compat.performance_profile("turbo")

    def test_build_installs_compat_module(self):
        build = Path("build.sh").read_text()
        self.assertIn("/usr/local/lib/vortex/vortex_compat.py", build)


if __name__ == "__main__":
    unittest.main()
