"""Exercise Mac scene visibility checks with generated pixels and temporary run directories."""

import tempfile
import unittest
from pathlib import Path

import framecheck
import scenario
from PIL import Image, ImageDraw


def gradient(divisor: int) -> Image.Image:
    image = Image.new("L", (64, 64))
    image.putdata([(x + y) * 2 // divisor for y in range(64) for x in range(64)])
    return image


class SceneChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)
        self.path = self.run_dir / "scene.png"
        self.plan = self.run_dir / "check.scn"
        self.plan.write_text("save empty\nstate\ncheck visible_frame scene.png\n")

    def test_lit_and_dim_scenes(self):
        for divisor in (1, 6):
            with self.subTest(divisor=divisor):
                ok, message = framecheck.measure(gradient(divisor))
                self.assertTrue(ok, message)

    def test_black_flat_and_hud_only(self):
        for color in (0, 3, 30, 255):
            self.assertFalse(
                framecheck.measure(Image.new("RGB", (100, 100), (color,) * 3))[0]
            )
        hud = Image.new("L", (200, 100), 0)
        draw = ImageDraw.Draw(hud)
        for x in range(5, 190, 20):
            draw.rectangle((x, 85, x + 4, 94), outline=255)
        self.assertFalse(framecheck.measure(hud)[0])

    def test_rejects_corrupt_files_and_links(self):
        self.assertFalse(framecheck.check(self.path)[0])
        self.path.write_bytes(b"partial")
        self.assertFalse(framecheck.check(self.path)[0])
        gradient(1).save(self.path)
        link = self.run_dir / "linked.png"
        link.symlink_to(self.path)
        self.assertFalse(framecheck.check(link)[0])
        self.path.write_bytes(self.path.read_bytes()[:-15])
        self.assertFalse(framecheck.check(self.path)[0])

    def test_scenario_only_accepts_fresh_frames(self):
        gradient(1).save(self.path)
        runner = scenario.Runner(str(self.plan), "cli", str(self.run_dir), True)
        self.assertFalse(runner.final_checks()[0]["ok"])
        gradient(6).save(self.path)
        self.assertTrue(runner.final_checks()[0]["ok"])
        Image.new("L", (128, 128)).save(self.path)
        self.assertFalse(runner.final_checks()[0]["ok"])

    def test_scenario_validates_path_and_arguments(self):
        for bad in (
            "",
            "../a.png",
            "/a.png",
            "a.JPG",
            r"x\\a.png",
            "a.png b.png",
            "a.png min=0",
        ):
            with self.subTest(bad=bad), self.assertRaises(scenario.ScenarioError):
                self.plan.write_text(f"state\ncheck visible_frame {bad}\n")
                scenario.parse(str(self.plan))


if __name__ == "__main__":
    unittest.main()
