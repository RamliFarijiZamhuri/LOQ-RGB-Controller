from __future__ import annotations

import tempfile
import textwrap
import unittest
from pathlib import Path

from modes.base import PHYSICAL_ZONE_COUNT, VIRTUAL_ZONE_COUNT, RenderContext
from modes.loader import discover_modes


class TestPluginLoader(unittest.TestCase):
    def test_builtin_20_modes_discovered_with_unique_ids_and_valid_render(self) -> None:
        errors: list[str] = []
        modes = discover_modes(search_dirs=[], errors=errors)
        self.assertEqual(errors, [])
        self.assertEqual(len(modes), 20)

        ids = [m.mode_id for m in modes]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("off", {mid.lower() for mid in ids})

        ctx = RenderContext(dt=1 / 60.0, elapsed=0.5, speed=1.0, speed_percent=50, brightness_scale=1.0)
        for mode in modes:
            # Skip live screen capture in ScreenAmbilight to stay hardware/display independent
            if mode.mode_id == "screen_ambilight":
                continue
            out = mode.render(ctx)
            self.assertIn(len(out), (PHYSICAL_ZONE_COUNT, VIRTUAL_ZONE_COUNT), msg=mode.mode_id)
            for r, g, b in out:
                self.assertTrue(0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255, msg=mode.mode_id)

    def test_broken_duplicate_and_reserved_external_plugins_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            d1 = Path(tmp1)
            d2 = Path(tmp2)

            # 1. SyntaxError plugin
            (d1 / "broken_syntax.py").write_text("def oops(:\n  pass\n", encoding="utf-8")

            # 2. Instantiation crash plugin
            (d1 / "broken_init.py").write_text(
                textwrap.dedent(
                    """
                    from modes.base import BaseMode, RenderContext
                    class BadInitMode(BaseMode):
                        mode_id = "bad_init"
                        name = "Bad Init"
                        def __init__(self):
                            raise RuntimeError("init failed")
                        def render(self, ctx: RenderContext):
                            return [(0, 0, 0)] * 4
                    """
                ),
                encoding="utf-8",
            )

            # 3. Duplicate of built-in mode_id ("static")
            (d1 / "dup_static.py").write_text(
                textwrap.dedent(
                    """
                    from modes.base import BaseMode, RenderContext
                    class DupStatic(BaseMode):
                        mode_id = "static"
                        name = "Dup Static"
                        def render(self, ctx: RenderContext):
                            return [(255, 0, 0)] * 4
                    """
                ),
                encoding="utf-8",
            )

            # 4. Reserved mode_id ("off")
            (d1 / "reserved_off.py").write_text(
                textwrap.dedent(
                    """
                    from modes.base import BaseMode, RenderContext
                    class ReservedOff(BaseMode):
                        mode_id = "off"
                        name = "Off Override"
                        def render(self, ctx: RenderContext):
                            return [(0, 0, 0)] * 4
                    """
                ),
                encoding="utf-8",
            )

            # 5. Two valid plugins with the SAME filename in two different directories
            (d1 / "custom.py").write_text(
                textwrap.dedent(
                    """
                    from modes.base import BaseMode, RenderContext
                    class CustomOne(BaseMode):
                        mode_id = "custom_one"
                        name = "Custom One"
                        def render(self, ctx: RenderContext):
                            return [(10, 20, 30)] * 4
                    """
                ),
                encoding="utf-8",
            )
            (d2 / "custom.py").write_text(
                textwrap.dedent(
                    """
                    from modes.base import BaseMode, RenderContext
                    class CustomTwo(BaseMode):
                        mode_id = "custom_two"
                        name = "Custom Two"
                        def render(self, ctx: RenderContext):
                            return [(40, 50, 60)] * 4
                    """
                ),
                encoding="utf-8",
            )

            errors: list[str] = []
            modes = discover_modes(search_dirs=[d1, d2], errors=errors)
            mode_ids = {m.mode_id for m in modes}

            # All 20 built-ins + both valid plugins must load cleanly
            self.assertEqual(len(modes), 22)
            self.assertIn("custom_one", mode_ids)
            self.assertIn("custom_two", mode_ids)
            self.assertNotIn("bad_init", mode_ids)
            self.assertNotIn("off", mode_ids)

            # All 4 failure cases must be explicitly recorded (no silent swallowing)
            joined = "\n".join(errors)
            self.assertIn("broken_syntax.py", joined)
            self.assertIn("bad_init", joined)
            self.assertIn("duplicate", joined.lower())
            self.assertIn("reserved", joined.lower())


if __name__ == "__main__":
    unittest.main()
